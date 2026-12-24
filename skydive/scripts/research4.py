"""Fixed-budget routing experiments. Never edit the running program or call a trainer."""
from safe4 import *
import argparse,harness4 as h
def experiment(data):
    cases=h.catalog()
    need(set(data)=={'tune','holdout'})
    seen=set()
    guard=['EMR 열기','환자 목록','OCS','마이크 켜기','진료 화면 읽어','마우스 클릭','처방 확인','PACS','원격제어']
    for group in data.values():
        need(isinstance(group,list) and 3<=len(group)<=400)
        for q,i in group:
            name=h.norm(line(q))
            need(name and name not in seen and type(i)==int and 0<=i<=100)
            need(not h.protect(q) or i==0)
            seen.add(name)
    def score(policy,rows):
        return sum((h.choose(q,cases,policy) or 0)==i for q,i in rows)
    tests={}
    for p in ('literal','phrases','combined'):
        tests[p]={'tune':score(p,data['tune']),'safe':all(h.choose(q,cases,p) is None for q in guard)}
    eligible=[p for p,x in tests.items() if x['safe']]
    need(eligible and tests['literal']['safe'])
    pick=max(eligible,key=lambda p:tests[p]['tune'])
    base=score('literal',data['holdout'])
    result=score(pick,data['holdout'])
    return dict(dataset_sha256=digest(encode(data).encode()),tune_n=len(data['tune']),holdout_n=len(data['holdout']),
        candidates=tests,chosen_on_tune=pick,baseline=base,candidate=result,change=result-base,
        recommendation=pick if result>base else 'keep_baseline',guard_n=len(guard),modified_model=False,automatic_deploy=False)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,default=Path(__file__).with_name('samples.json'))
    p.add_argument('--out')
    a=p.parse_args()
    result=experiment(load(a.data))
    if a.out:save(a.out,encode(result),'.json')
    return result
if __name__=='__main__':cli(main)
