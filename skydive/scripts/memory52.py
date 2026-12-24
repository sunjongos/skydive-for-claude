"""Read-only LUCA preflight. No queries, prompts, paths, or memory contents in reports."""
import argparse, contextlib, sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
import asmr4 as a
import pilot4
from safe4 import cli, settings, local, need

QUESTIONS={'memory':'장기공유메모리 4총사 확인','constitution':'운영 헌법 Deep Twin 판단원칙','aggregate':'비식별 매출 집계'}
LAYERS=('port5050','obsidian','neo4j','supabase')
def probe(fn,*args):
    try:return fn(*args)
    except (TimeoutError,ConnectionRefusedError):return 'offline'
    except FileNotFoundError:return 'file_missing'
    except ModuleNotFoundError:return 'dependency_missing'
    except (ValueError,KeyError,TypeError,sqlite3.Error):return 'invalid_evidence'
    except Exception as e:
        return {'AuthError':'authentication_failed','ServiceUnavailable':'offline',
                'SessionExpired':'offline'}.get(type(e).__name__,'unavailable')

def replica(path,mid,rid,row):
    file=local(path)
    if not file.is_file():return 'file_missing'
    with contextlib.closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        rec=db.execute("""SELECT m.summary,m.raw_text,r.domain,r.action_rule,r.context_trigger,r.tacit_principle
             FROM memories m JOIN deep_twin_rules r ON r.source_memory_id=m.id
             WHERE m.id=? AND r.id=? AND m.source='memory_sync'""",(mid,rid)).fetchone()
        return 'verified' if rec and dict(rec)==row else 'out_of_sync'

def graph(root,pairs):
    from neo4j import GraphDatabase
    cfg=settings(root,['NEO4J_USER','NEO4J_PASS'])
    if not cfg['NEO4J_PASS']:return 'not_configured'
    with GraphDatabase.driver('bolt://127.0.0.1:7687',auth=(cfg['NEO4J_USER'] or 'neo4j',cfg['NEO4J_PASS']),
        connection_timeout=3,connection_acquisition_timeout=5,max_transaction_retry_time=0) as driver:
        with driver.session(default_access_mode='READ') as session:
            result=list(session.run("""MATCH (p:Constitution {id:'skydive-5.2', grants_permission:false, scope:'advisory'})
               -[:GROUNDED_IN]->(base:DeepTwinRule {id:$base})
               WITH p MATCH (p)-[:GOVERNS]->(r:DeepTwinRule)<-[:CRYSTALLIZES_RULE]-(m:Memory)
               WHERE r.id IN $ids
               RETURN m.id AS mid,r.id AS rid LIMIT 12""",base=pairs['constitution'][1],ids=[v[1] for v in pairs.values()]))
            actual=sorted((x['mid'],x['rid']) for x in result)
            return 'verified' if actual==sorted(pairs.values()) else 'unproven'

def remote(root):
    # Single constrained GET shared across all records. Never send local memory text.
    host='ejibkgzcvfkefcpvezqi.supabase.co'
    cfg=settings(root,['SUPABASE_URL','SUPABASE_SERVICE_ROLE_KEY','SUPABASE_SERVICE_KEY','SUPABASE_ANON_KEY'])
    if cfg['SUPABASE_URL'].rstrip('/')!='https://'+host:return 'unrecognized_project'
    key=cfg['SUPABASE_SERVICE_ROLE_KEY'] or cfg['SUPABASE_SERVICE_KEY'] or cfg['SUPABASE_ANON_KEY']
    if not key:return 'not_configured'
    headers={'apikey':key}
    if key.startswith('eyJ'):headers['Authorization']='Bearer '+key
    path='/rest/v1/agent_memories?'+urlencode(dict(select='raw_text',source='eq.memory_sync_jev_deep_twin',order='created_at.desc',limit=40))
    entries=a.web(a.http.client.HTTPSConnection(host,timeout=6),path,headers)
    if not isinstance(entries,list):return 'request_failed'
    return {a.digest(a.normalized(item['raw_text']).encode()) for item in entries if isinstance(item.get('raw_text'),str)}

def result(report):
    checks=list(report['records'].values())
    all_four=set(report['records'])==set(QUESTIONS) and not report['unresolved'] and all(all(x['layers'].get(k)=='verified' for k in LAYERS) for x in checks)
    ready=all_four and report['graph_policy']=='verified' and all(x['stable'] and x['replicas'] and
            all(v=='verified' for v in x['replicas'].values()) for x in checks)
    report.update(all_four=all_four,ready=ready,ok=ready,execution='none',grants_permission=False)
    return report

def run(root,cloud=False):
    root=local(root)
    pairs={}
    rows={}
    report=dict(records={},unresolved=[],graph_policy='not_checked',scope='selected_records_only',
                cloud_requested=cloud,api_scope='summary_sha256',cloud_scope='recent_40_full_text')
    for topic,q in QUESTIONS.items():
        plan=pilot4.advise(q,root)
        refs=plan['verified_local_references']
        if not refs or plan.get('excluded'):
            report['unresolved'].append(topic)
            continue
        mid,rid=refs[0]['memory'],refs[0]['rule']
        row=a.local_row(root,mid,rid)
        need(refs[0]['evidence']==a.digest(a.encode(row).encode()))
        rows[topic]=row
        pairs[topic]=(mid,rid)
    if not pairs:return result(report)
    mirrors={'brain':root/'luca_brain/luca_memory.db','workspace':root/'luca_memory.db'}
    if root==a.primary() and a.os.name=='nt':mirrors['runtime']=Path('C:/luca-runtime/luca_memory.db')
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks={}
        web=pool.submit(probe,remote,root) if cloud else None
        g=pool.submit(probe,graph,root,pairs) if 'constitution' in pairs else None
        for topic,(mid,rid) in pairs.items():
            tasks[topic]={name:pool.submit(probe,fn,mid,rid,rows[topic],root)
                for name,fn in [('port5050',a.api),('obsidian',a.vault),('neo4j',a.neo)]}
        for topic,(mid,rid) in pairs.items():
            row=rows[topic]
            layers={k:t.result() for k,t in tasks[topic].items()}
            entries=web.result() if web else 'not_requested'
            if isinstance(entries,set):
                entries='verified' if a.digest(a.normalized(row['raw_text']).encode()) in entries else 'not_found_in_recent_40'
            layers['supabase']=entries
            replicas={key:probe(replica,f,mid,rid,row) for key,f in mirrors.items()}
            stable=row==probe(a.local_row,root,mid,rid)
            report['records'][topic]=dict(memory=mid,rule=rid,layers=layers,replicas=replicas,stable=stable)
        if g:report['graph_policy']=g.result()
    return result(report)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cloud',action='store_true',help='Compare to the approved LUCA project')
    args=p.parse_args()
    return run(a.primary(),args.cloud)
if __name__=='__main__':cli(main)
