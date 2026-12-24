"""H-100 checks for local evidence and LUCA records. Python 3.11+, no model or network."""
import argparse,hashlib,json,re,sqlite3,sys
from pathlib import Path
from contextlib import closing
from graphlib import TopologicalSorter

def check(ok):
    if not ok: raise ValueError("inconsistent evidence")

def graph(file):
    data=json.loads(file.read_text(encoding='utf-8-sig'))
    check(isinstance(data,list) and 0<len(data)<=500)
    base=file.resolve().parent
    nodes={}
    for n in data:
        key=n['id']
        check(re.fullmatch('[a-z0-9_-]{1,48}',key) and key not in nodes)
        check(isinstance(n['needs'],list) and len(n['needs'])==len(set(n['needs'])))
        nodes[key]=n
    check(all(set(n['needs'])<=nodes.keys() for n in data))
    order=list(TopologicalSorter({k:v['needs'] for k,v in nodes.items()}).static_order())
    state={}
    for key in order:
        n=nodes[key]
        if any(state[t]!='verified' for t in n['needs']):
            state[key]='blocked'
            continue
        if n.get('result')!='pass':
            state[key]='pending' if n.get('result')=='pending' else 'failed'
            continue
        rel=Path(n['file'])
        check(not rel.anchor and '..' not in rel.parts and ':' not in str(rel))
        p=base/rel
        check(p.resolve().is_relative_to(base) and p.resolve()!=file.resolve())
        for part in [p,*p.parents]:
            if part==base:break
            check(not part.is_symlink() and not getattr(part,'is_junction',lambda:False)())
        if not p.is_file() or not p.stat().st_size:
            state[key]='missing'
            continue
        with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        state[key]='verified' if h==n['sha256'] else 'changed'
    return {'pass':all(v=='verified' for v in state.values()),'nodes':state}

def memory(root,mid,rid):
    check(mid>0 and rid>0)
    db=root/'memory_layer'/'luca_memory.db'
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)) as con:
        con.execute('PRAGMA query_only=ON')
        con.execute('BEGIN')
        row=con.execute('SELECT summary,entities,topics,raw_text FROM memories WHERE id=?',(mid,)).fetchone()
        rule=con.execute('SELECT source_memory_id,action_rule FROM deep_twin_rules WHERE id=?',(rid,)).fetchone()
        links=con.execute('SELECT from_memory_id FROM causal_chains WHERE to_memory_id=?',(mid,)).fetchall()
    check(row and rule and row[0] and rule[1])
    summary,entities,topics,raw=row
    topic=re.search(r'(?m)^title: "([^"\r\n]+)"',raw).group(1)
    check(Path(topic).name==topic and ':' not in topic and '/' not in topic and '\\' not in topic)
    checks={'rule_source':rule[0]==mid,'rule_in_record':rule[1] in raw,
            'unique_links':len(set(links))==len(links) and (mid,) not in links}
    for i,base in enumerate((root,root/'luca_brain'),1):
        v=base/'Luca_Memory_Vault'
        def read(p):return (v/p).read_text(encoding='utf-8-sig')
        try:
            note=read('Wiki/'+topic+'.md')
            m=read('Raw/Memory_'+str(mid)+'.md')
            matrix=read('DeepTwin/CEO_Deep_Twin_Master_Matrix.md')
            part=matrix.split('### Rule #'+str(rid)+' [',1)[1].split('### Rule #',1)[0]
            backlink='[[Memory_'+str(mid)+']]'
            checks['vault'+str(i)]=all((summary in note,summary in m,rule[1] in note,rule[1] in part,
                backlink in part,backlink in read('Wiki/Skydive.md'),'[[Skydive]]' in note))
        except (OSError,IndexError):checks['vault'+str(i)]=False
    expected={f'(m:Memory {{id: {mid}}})'+' MERGE (ent:Entity {name: "'+s+'"}) MERGE (m)-[:MENTIONS]->(ent)' for s in json.loads(entities)}
    expected.update(f'(m:Memory {{id: {mid}}})'+' MERGE (top:Topic {name: "'+s+'"}) MERGE (m)-[:RELATES_TO]->(top)' for s in json.loads(topics))
    expected.update({f'(m:Memory {{id: {mid}}}), (dt:DeepTwinRule {{id: {rid}}}) MERGE (m)-[:CRYSTALLIZES_RULE]->(dt)',
        f'(dt:DeepTwinRule {{id: {rid}}}) MERGE (twin)-[:ENCODES_TACIT_KNOWLEDGE]->(dt)'})
    incoming=set()
    with (root/'neo4j_ontology_sync.cypher').open(encoding='utf-8-sig') as f:
        for line in f:
            if f'id: {mid}}}' in line or f'id: {rid}}}' in line:
                expected={item for item in expected if item not in line}
                match=re.search(r'MATCH \(m1:Memory \{id: (\d+)\}\), \(m2:Memory \{id: (\d+)\}\) MERGE \(m1\)-\[:CAUSES',line)
                if match and int(match[2])==mid:incoming.add((int(match[1]),))
    checks['export_nodes']=not expected
    checks['export_links']=incoming==set(links)
    return {'pass':all(checks.values()),'checks':checks,'memory':mid,'rule':rid,'candidate_links':len(links),'neo4j_live_tested':False}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='mode',required=True)
    sub.add_parser('graph').add_argument('file',type=Path)
    cmd=sub.add_parser('memory')
    cmd.add_argument('root',type=Path)
    cmd.add_argument('mid',type=int)
    cmd.add_argument('rid',type=int)
    a=p.parse_args()
    try:result=graph(a.file) if a.mode=='graph' else memory(a.root,a.mid,a.rid)
    except (ValueError,TypeError,IndexError,KeyError,AttributeError,OSError,sqlite3.Error,RuntimeError):
        result={'pass':False,'error':'invalid or unavailable evidence'}
    print(json.dumps(result))
    sys.exit(0 if result['pass'] else 1)
