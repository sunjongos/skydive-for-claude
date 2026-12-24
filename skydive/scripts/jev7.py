"""JEV planning for the host. Model votes and past rules never authorize an action."""
import argparse
import sys

import asmr4 as memory
import bridge6
import constitution52
import memory52
import pilot4
from safe4 import cli, need

def context(root, cloud):
    # Only a viewer rule backed by the same advisory constitution can be cited.
    base = pilot4.advise('운영 헌법 Deep Twin 판단원칙', root)
    if base.get('excluded') or not base.get('verified_local_references'):
        return {'status':'unverified'}
    proof = base['verified_local_references'][0]
    policy = proof['memory'], proof['rule']
    hits = memory.search(root, 'Skydive 사진 뷰어', skydive_only=True,
        applies=lambda domain, trigger: '사진 뷰어' in domain and '뷰어' in trigger)['matches']
    if not hits:
        return {'status':'missing'}
    ref = max(hits, key=lambda hit: hit['memory'])
    mid, rid = ref['memory'], ref['rule']
    row = memory.local_row(root, mid, rid)
    policy_row = memory.local_row(root, *policy)
    data = memory.audit(root, mid, rid, remote=cloud)
    graph = memory52.graph(root, {'constitution':policy, 'viewer':(mid,rid)})
    required = memory52.LAYERS if cloud else memory52.LAYERS[:3]
    if (graph != 'verified' or not all(data['layers'].get(k)=='verified' for k in required)
            or memory.local_row(root, mid, rid) != row or memory.local_row(root, *policy) != policy_row
            or proof['evidence'] != memory.digest(memory.encode(policy_row).encode())):
        return {'status':'unverified'}
    return dict(status='verified',memory=mid,rule=rid,constitution_rule=policy[1],
                layers=data['layers'],grants_permission=False)

def plan(text, *, root=None, cloud=False, paid=False, use_memory=False):
    root = memory.primary() if root is None else root
    def answer(route, **fields):
        return dict(route=route,execution='none',grants_permission=False,**fields)
    if type(text)!=str or not text.strip() or len(text)>4096:
        return answer('hold')
    try:
        suggestion = bridge6.Preview().plan(text)
    except ValueError:
        return answer('hold',reason='invalid_input')
    if suggestion['status']=='stopped':
        return answer('stop')
    if not text.isprintable() or len(text)>96:
        return answer('hold')
    if suggestion['status']=='preview':
        result = answer('local_viewer',intent=suggestion['intent'],manual_confirmation=True)
        if use_memory or cloud:
            record = memory52.probe(context,root,cloud)
            if not isinstance(record,dict) or record.get('status')!='verified':
                return answer('hold',reason='viewer_evidence_unverified')
            result['evidence']=record
        return result
    decision=constitution52.classify(text)
    case=decision.get('case')
    if type(case)!=int or not 1<=case<=100:
        return answer('hold',reason=decision.get('status','unknown'))
    if cloud:
        return answer('hold',reason='viewer_evidence_only')
    if use_memory:
        advice=pilot4.advise(text,root)
        if advice.get('excluded') or not advice.get('verified_local_references'):
            return answer('hold',reason='missing_evidence')
    if case in (32,64):
        return answer('local_file' if case==32 else 'local_memory',case=case)
    # Remote review is an explicit option only for public engineering categories.
    if paid:
        if case not in (21,24,29,31):
            return answer('hold',reason='remote_category_denied')
        try:
            vote=pilot4.jev(case)
            level=vote['level']
            if vote.get('model_response') is not True or level not in ('routine','review'):
                raise ValueError()
        except Exception:
            return answer('hold',reason='review_unavailable')
        return answer('codex_host',case=case,reviewer='openrouter',advisory=level,host_called=False)
    return answer('codex_host',case=case,host_called=False)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--memory',action='store_true')
    parser.add_argument('--cloud',action='store_true')
    parser.add_argument('--allow-paid',action='store_true')
    opts=parser.parse_args()
    need(not(opts.cloud and opts.allow_paid))
    return plan(bridge6.read_request(sys.stdin),use_memory=opts.memory,cloud=opts.cloud,paid=opts.allow_paid)
if __name__=='__main__':
    cli(main)
