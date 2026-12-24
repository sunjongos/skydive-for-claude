"""Explicit local field records. No prompts, names, credentials, paths or table contents in events."""
import argparse,collections,math,time,uuid
from safe4 import local,save,load,need,cli,encode,re

HEADER={'schema':'skydive/field/1','scope':'desk5','purpose':'real-work'}
RESULTS=('accepted','rework','rejected')
STATES=('delivered','mismatch','stopped','invalid','error')

def init(folder):
    d=local(folder)
    d.mkdir(exist_ok=False)
    save(d/'scope.json',encode(HEADER),'.json')
    return {'ok':True,'enabled_for':'explicit --field only'}

def check(folder):
    d=local(folder)
    need(d.is_dir() and load(d/'scope.json')==HEADER)
    return d

def key(value):
    need(type(value)==str and re.fullmatch(r'[0-9a-f]{32}',value))
    return value

def record(folder,state,elapsed):
    d=check(folder)
    need(state in STATES and type(elapsed)==int and elapsed>=0)
    token=uuid.uuid4().hex
    save(d/(token+'.run.json'),encode({'version':'5.2','state':state,'ms':elapsed}),'.json')
    return token

def review(folder,token,result):
    d=check(folder)
    need(result in RESULTS)
    need(load(d/(key(token)+'.run.json'))['state']=='delivered')
    save(d/(token+'.review.json'),encode({'decision':result}),'.json')
    return {'ok':True,'decision':result}

def summary(folder):
    d=check(folder)
    counts=collections.Counter()
    votes=collections.Counter()
    versions=collections.Counter()
    times=[]
    for f in d.glob('*.run.json'):
        token=key(f.name[:-9])
        row=load(f)
        need(set(row)=={'version','state','ms'} and row['version'] in ('5.1','5.2') and row['state'] in STATES)
        need(type(row['ms'])==int and row['ms']>=0)
        versions[row['version']]+=1
        counts[row['state']]+=1
        v=local(d/(token+'.review.json'))
        if row['state']=='delivered':
            times.append(row['ms'])
        if v.exists():
            vote=load(v)
            need(row['state']=='delivered' and set(vote)=={'decision'} and vote['decision'] in RESULTS)
            votes[vote['decision']]+=1
    times.sort()
    n=sum(votes.values())
    def quantile(q):
        return times[math.ceil(q*len(times))-1] if times else None
    def rate(a,b):
        return round(a/b,5) if b else None
    return dict(ok=True,scope='opt_in_desk5_runs',recorded=sum(counts.values()),versions=dict(versions),
                outcomes={s:counts[s] for s in STATES},reviewed=n,
                feedback={k:votes[k] for k in RESULTS},unreviewed=len(times)-n,
                review_coverage=rate(n,len(times)),accepted_per_review=rate(votes['accepted'],n),
                delivered_ms={'p50':quantile(.50),'p95':quantile(.95)})

def track(folder,action):
    check(folder)
    start=time.monotonic()
    try:
        value=action()
        state='delivered' if value.get('ok') else value['state']
    except Exception as exc:
        value={'ok':False,'state':'invalid' if isinstance(exc,ValueError) else 'error'}
        state=value['state']
    try:
        value['field_id']=record(folder,state,round((time.monotonic()-start)*1000))
    except Exception:
        # A statistics write failure never triggers an automatic retry of a finished task.
        value['field_recorded']=False
    return value

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='action',required=True)
    for name in ('init','review','summary'):
        p=sub.add_parser(name)
        p.add_argument('folder')
        if name=='review':
            p.add_argument('token')
            p.add_argument('result',choices=RESULTS)
    args=parser.parse_args()
    if args.action=='init':return init(args.folder)
    if args.action=='review':return review(args.folder,args.token,args.result)
    return summary(args.folder)
if __name__=='__main__':cli(main)
