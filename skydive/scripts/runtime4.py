"""H-100 local task environment. Only named built-in stages, no commands from data."""
from safe4 import *
import argparse,concurrent.futures,graphlib,shutil,tempfile
import harness4,eli4,inline4,asmr4,pilot4,research4,builder4,rea_review,proof4
HERE=Path(__file__).resolve().parent
LIMIT=16_000_000
def fingerprint(data):
    return digest(encode(data).encode())
def source():
    names='runtime4.py safe4.py constitution52.py intent5.py harness4.py eli4.py inline4.py asmr4.py pilot4.py research4.py builder4.py rea_review.py proof4.py cases.json samples.json'
    return fingerprint({n:digest(read(HERE/n)) for n in names.split()})
def snapshot(f):
    m=load(f)
    need(m.get('version')==1 and isinstance(m['nodes'],dict))
    return m['nodes']
def same_job(old,seal):
    f=local(old)/'checkpoint.json'
    b=read(f)
    need(seal and digest(b)==seal)
    return json.loads(b,object_pairs_hook=unique)['nodes']
def run(job,out,root=None,previous=None,seal=None,repair=False):
    spec=load(job)
    base=local(job).parent
    need(type(spec)==dict and set(spec)<={'request','brief','agent','compare','experiment'} and spec.get('request'))
    q=line(spec['request'],150)
    gate=pilot4.policy.classify(q)
    need(gate.get('case') and not harness4.protect(q))
    need(not repair or previous)
    out=local(out)
    need(not out.exists() and out.parent.is_dir())
    history=same_job(previous,seal) if previous else {}
    code=source()
    def file(name):
        need(type(name)==str and re.fullmatch(r'[a-zA-Z0-9가-힣_-][a-zA-Z0-9가-힣_. -]{0,115}',name) and '..' not in name)
        f=local(base/name)
        need(f.is_file() and f.stat().st_nlink==1 and f.resolve().parent==base.resolve())
        return f
    stages={}
    def stage(k,deps,ext,inputs,work):
        stages[k]=dict(needs=deps,ext=ext,inputs=inputs,fn=work)
    stage('route',[],'.json',lambda:gate,lambda data:data)
    def recall():
        if not root:return {'status':'not_requested','rules':[]}
        p=pilot4.advise(q,local(root))
        return {'status':p['rule_status'],'rules':[{'memory':r['memory'],'rule':r['rule'],'fingerprint':fingerprint(r)} for r in p['verified_local_references']]}
    def verify_recall(d):
        need(not root or d['rules'])
        return d
    stage('memory',['route'],'.json',recall,verify_recall)
    if 'experiment' in spec:
        need(spec['experiment'] is True or type(spec['experiment']) is str)
        stage('experiment',['route'],'.json',lambda:load(HERE/'samples.json' if spec['experiment'] is True else file(spec['experiment'])),research4.experiment)
    if 'compare' in spec:
        names=spec['compare']
        need(isinstance(names,list) and len(names)==2)
        def compare_inputs():
            return [{'hash':digest(read(file(s),LIMIT)),'suffix':Path(s).suffix} for s in names]
        def compare(s):
            r=rea_review.review([file(x) for x in names])
            need(compare_inputs()==s)
            return {'coverage':'inventory_only','input_hashes':s,'changes':{k:len(r['diff'][k]) for k in ('changed','added','removed','moved')},'identical':s[0]['hash']==s[1]['hash']}
        stage('comparison',['route'],'.json',compare_inputs,compare)
    if 'agent' in spec:
        def agent_data():
            data=load(file(spec['agent']))
            need(data['case']==gate['case'] and not data.get('memory'))
            return data
        stage('draft',['memory'],'.zip',agent_data,builder4.draft)
    if 'brief' in spec:
        stage('brief',['memory'],'.html',lambda:load(file(spec['brief'])),eli4.render)
        def pack(_):
            with tempfile.TemporaryDirectory(dir=out) as t:
                target=Path(t)/'page.html'
                inline4.bundle(out/'brief.html',target)
                return read(target,LIMIT)
        stage('offline',['brief'],'.html',lambda:{},pack)
    prior=list(stages)
    stage('release',prior,'.json',lambda:{'scope':'local_files_only','case':gate['case']},lambda d:d)
    dag=graphlib.TopologicalSorter({k:v['needs'] for k,v in stages.items()})
    dag.prepare()
    out.mkdir(exist_ok=False)
    nodes={}
    def record():
        name='checkpoint.json'
        body=encode({'version':1,'source':code,'nodes':nodes})
        temp=out/('state-'+str(len(nodes))+'.tmp')
        save(temp,body,'.tmp')
        os.replace(temp,out/name)
        return digest(body.encode())
    def one(k):
        stage=stages[k]
        dest=k+stage['ext']
        needs=stage['needs']
        result={'needs':needs,'file':dest}
        try:
            if any(nodes[t]['result']!='pass' for t in needs):
                return dict(result,result='blocked')
            upstream={}
            for t in needs:
                e=nodes[t]
                need(digest(read(out/e['file'],LIMIT))==e['sha256'])
                upstream[t]=[e['key'],e['sha256']]
            data=stage['inputs']()
            key=fingerprint([code,k,data,upstream])
            result.update(key=key)
            saved=history.get(k,{})
            if saved.get('result')=='pass' and saved.get('key')==key and k!='release' and not any(nodes[t].get('repaired') for t in needs):
                try:
                    raw=read(local(previous)/dest,LIMIT)
                    need(digest(raw)==saved['sha256'])
                except Exception:
                    if not repair:return dict(result,result='changed')
                    result['repaired']=True
                else:
                    return dict(result,**save(out/dest,raw,stage['ext']),result='pass',mode='reused')
            if any(nodes[t].get('repaired') for t in needs):result['repaired']=True
            payload=stage['fn'](data)
            if k=='release':
                for dep in prior:
                    rec=nodes[dep]
                    stamped={p:[nodes[p]['key'],nodes[p]['sha256']] for p in rec['needs']}
                    need(fingerprint([code,dep,stages[dep]['inputs'](),stamped])==rec['key'])
                need(code==source())
                payload={**payload,'verified':upstream}
            if stage['ext']=='.json':payload=encode(payload)
            return dict(result,**save(out/dest,payload,stage['ext']),result='pass',mode='executed')
        except Exception as e:
            return dict(result,result='failed',error=type(e).__name__)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        while dag.is_active():
            ready=dag.get_ready()
            work=[(k,pool.submit(one,k)) for k in ready]
            for k,future in work:nodes[k]=future.result()
            seal_now=record()
            if __name__=='__main__':print('checkpoint',seal_now,file=sys.stderr,flush=True)
            dag.done(*ready)
    evidence=[{'id':k,**{f:v.get(f) for f in ['result','needs','file','sha256']}} for k,v in nodes.items()]
    save(out/'evidence.json',encode(evidence),'.json')
    proof=proof4.graph(out/'evidence.json')
    return {'ok':proof['pass'],'states':{k:r.get('mode',r['result']) for k,r in nodes.items()},
        'checkpoint':seal_now,'execution':'local_files_only','proof':proof}
def main():
    p=argparse.ArgumentParser()
    p.add_argument('job',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--root',type=Path,default=asmr4.primary())
    p.add_argument('--no-memory',action='store_true')
    p.add_argument('--resume',type=Path)
    p.add_argument('--checkpoint')
    p.add_argument('--repair',action='store_true')
    a=p.parse_args()
    return run(a.job,a.out,None if a.no_memory else a.root,a.resume,a.checkpoint,a.repair)
if __name__=='__main__':cli(main)
