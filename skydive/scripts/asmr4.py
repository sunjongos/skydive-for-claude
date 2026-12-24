"""Evidence retrieval for Skydive. Queries never prompt an external model."""
from safe4 import *
import argparse,sqlite3,contextlib,http.client,concurrent.futures
from urllib.parse import urlencode
def primary():
    return Path.home()/'Desktop'/'AIagent_antigravity'
def connect(root):
    p=local(root/'memory_layer/luca_memory.db')
    need(p.is_file())
    db=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True,timeout=2)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    return db
def words(t):
    return set(re.findall(r'[a-z0-9]+|[가-힣]+',t.casefold()))
def search(root,query,detail=False,*,skydive_only=False,applies=None):
    terms=words(line(query,100))
    need(terms)
    ranked=[]
    with contextlib.closing(connect(root)) as db:
        for r in db.execute("""SELECT m.id,m.created_at,m.summary,m.entities,m.topics,r.id rid,r.domain,r.context_trigger,r.tacit_principle,r.action_rule
                    FROM memories m JOIN deep_twin_rules r ON r.source_memory_id=m.id
                    WHERE m.source='memory_sync' ORDER BY m.id DESC"""):
            if skydive_only and 'skydive' not in (r['entities'] or '').casefold():continue
            if applies and not applies(r['domain'] or '',r['context_trigger'] or ''):continue
            tag=' '.join([r['entities'] or '',r['topics'] or '',r['domain'] or '']).casefold()
            fact=r['summary'].casefold()
            context=' '.join(r[k] or '' for k in ('context_trigger','tacit_principle','action_rule')).casefold()
            scores=[sum(x in field for x in terms) for field in (fact,context,tag)]
            if sum(scores)==0:continue
            match=sum(any(x in field for field in (fact,context,tag)) for x in terms)
            ranked.append(((match,3*scores[1]+2*scores[0]+scores[2],r['id']),r,scores))
    out=[]
    for _,r,s in sorted(ranked,key=lambda i:i[0],reverse=True)[:6]:
        item=dict(memory=r['id'],rule=r['rid'],when=r['created_at'][:10],fact_hits=s[0],context_hits=s[1],tag_hits=s[2])
        if detail and 'skydive' in (r['entities'] or '').lower():
            item.update({k:line(r[k],1800) for k in ('domain','context_trigger','tacit_principle','action_rule')})
        out.append(item)
    return {'matches':out,'source':'local SQLite','authority':'current instructions first','model_called':False}
def local_row(root,mid,rid):
    with contextlib.closing(connect(root)) as db:
        row=db.execute("""SELECT m.summary,m.raw_text,r.domain,r.action_rule,r.context_trigger,r.tacit_principle
        FROM memories m JOIN deep_twin_rules r ON m.id=r.source_memory_id
        WHERE m.id=? AND r.id=? AND m.source='memory_sync' AND instr(lower(m.entities),'skydive')>0""",(mid,rid)).fetchone()
        need(row and row['action_rule'] and row['action_rule'] in row['raw_text'])
        return dict(row)
def web(con,path,headers={}):
    try:
        con.request('GET',path,headers=headers)
        r=con.getresponse()
        if r.status!=200:return 'HTTP '+str(r.status)
        return json.loads(r.read(250000))
    finally:con.close()
def api(mid,rid,row,root):
    result=web(http.client.HTTPConnection('127.0.0.1',5050,timeout=3),'/skydive/record/'+str(mid))
    if isinstance(result,str):return result
    return 'verified' if result.get('id')==mid and result.get('sha256')==digest(row['summary'].encode()) else 'mismatch'
def normalized(s):
    return s.replace('\r\n','\n').strip()
def vault_copy(v,mid,rid,row):
    raw=read(v/'Raw'/('Memory_%d.md'%mid),5000000).decode('utf-8-sig').replace('\r\n','\n')
    matrix=read(v/'DeepTwin/CEO_Deep_Twin_Master_Matrix.md',5000000).decode('utf-8-sig').replace('\r\n','\n')
    wiki=read(v/'Wiki/Skydive.md').decode('utf-8-sig')
    if not raw.startswith('---\n') or re.findall(r'(?m)^id: *(\d+) *$',raw.split('---',2)[1])!=[str(mid)]:return 'wrong_id'
    if raw.count('\n## Raw Context\n')!=1:return 'raw_missing'
    header,body=raw.split('\n## Raw Context\n')
    if normalized(row['raw_text'])!=normalized(body) or '# Memory %d: %s'%(mid,row['summary']) not in header.splitlines():return 'raw_mismatch'
    parts=[p for p in re.split(r'(?m)^### Rule #',matrix)[1:] if p.startswith(str(rid)+' [')]
    if len(parts)!=1:return 'missing_or_duplicate_rule'
    if parts[0].splitlines()[0]!=str(rid)+' ['+row['domain']+']':return 'domain_mismatch'
    part=parts[0]
    refs=re.findall(r'(?m)^- \*\*원본 메모리\*\*: *\[\[Memory_(\d+)\]\]',part)
    if refs!=[str(mid)] or '[[Memory_%d]]'%mid not in wiki or '[[Skydive]]' not in header:return 'link_mismatch'
    for key,label in [('action_rule','Action Rule'),('context_trigger','Context Trigger'),('tacit_principle','Tacit Principle')]:
        fields=re.findall(r'(?m)^- \*\*[^*\n]*\('+label+r'\)\*\*: *(.*)$',part)
        if fields!=[row[key]] or not row[key] or row[key] not in body:return 'rule_mismatch'
    return 'verified'

def vault(mid,rid,row,root):
    for folder in [root,root/'luca_brain']:
        state=vault_copy(folder/'Luca_Memory_Vault',mid,rid,row)
        if state!='verified':return state
    return 'verified'
def neo(mid,rid,row,root):
    import logging
    logging.getLogger('neo4j').disabled=True
    from neo4j import GraphDatabase
    env=settings(root,['NEO4J_USER','NEO4J_PASS'])
    if not env['NEO4J_PASS']:return 'not_configured'
    with GraphDatabase.driver('bolt://127.0.0.1:7687',auth=(env['NEO4J_USER'] or 'neo4j',env['NEO4J_PASS']),connection_timeout=3,max_transaction_retry_time=0,connection_acquisition_timeout=5) as driver:
        with driver.session(default_access_mode='READ') as s:
            result=list(s.run("""MATCH (m:Memory {id:$mid})-[:CRYSTALLIZES_RULE]->(r:DeepTwinRule {id:$rid})
                <-[:ENCODES_TACIT_KNOWLEDGE]-(:DeepTwin {name:'CEO_Deep_Twin'})
                RETURN m.summary AS summary,r.action_rule AS action_rule,r.context_trigger AS context_trigger,
                r.tacit_principle AS tacit_principle LIMIT 2""",mid=mid,rid=rid))
            if not result:return 'missing'
            if len(result)>1:return 'ambiguous'
            return 'verified' if all(result[0][k]==row[k].replace('\n',' ') for k in result[0].keys()) else 'mismatch'
def cloud(mid,rid,row,root):
    env=settings(root,['SUPABASE_URL','SUPABASE_SERVICE_ROLE_KEY','SUPABASE_SERVICE_KEY','SUPABASE_ANON_KEY'])
    host='ejibkgzcvfkefcpvezqi.supabase.co'
    if env['SUPABASE_URL'].rstrip('/')!='https://'+host:return 'unrecognized_project'
    key=env['SUPABASE_SERVICE_ROLE_KEY'] or env['SUPABASE_SERVICE_KEY'] or env['SUPABASE_ANON_KEY']
    if not key:return 'not_configured'
    h={'apikey':key}
    if key.startswith('eyJ'):h['Authorization']='Bearer '+key
    url='/rest/v1/agent_memories?'+urlencode({'select':'raw_text','source':'eq.memory_sync_jev_deep_twin','order':'created_at.desc','limit':40})
    entries=web(http.client.HTTPSConnection(host,timeout=6),url,h)
    if isinstance(entries,str):return entries
    return 'verified' if any(x.get('raw_text','').strip()==row['raw_text'].strip() for x in entries) else 'not_found_in_recent_40'
def audit(root,mid,rid,remote=False):
    row=local_row(root,mid,rid)
    checks={'port5050':api,'obsidian':vault,'neo4j':neo}
    if remote:checks['supabase']=cloud
    def run(fn):
        try:return fn(mid,rid,row,root)
        except Exception as e:return 'unverified_'+type(e).__name__
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        values=dict(zip(checks,pool.map(run,checks.values())))
    if not remote:values['supabase']='not_requested'
    return dict(memory=mid,rule=rid,local_sqlite='verified',layers=values,all_four=all(v=='verified' for v in values.values()),candidate_links_are_causal_proof=False)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=primary())
    sub=p.add_subparsers(dest='mode',required=True)
    a=sub.add_parser('find')
    a.add_argument('query')
    a.add_argument('--rules',action='store_true')
    b=sub.add_parser('audit')
    b.add_argument('mid',type=int)
    b.add_argument('rid',type=int)
    b.add_argument('--cloud',action='store_true')
    args=p.parse_args()
    root=local(args.root)
    if args.mode=='find':return search(root,args.query,args.rules)
    return audit(root,args.mid,args.rid,args.cloud)
if __name__=='__main__':cli(main)
