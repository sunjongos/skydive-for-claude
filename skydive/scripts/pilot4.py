"""Skydive local planner. Remote transport accepts catalog identifiers only."""
from safe4 import *
import constitution52 as policy
import asmr4,harness4, argparse,http.client
def jev(case=None):
    base=Path.home()/'Desktop'/'luca연구에이전트'
    key=os.getenv('OPENROUTER_API_KEY') or settings(base,['OPENROUTER_API_KEY'])['OPENROUTER_API_KEY']
    need(re.fullmatch(r'sk-or-[a-zA-Z0-9_-]{16,}',key))
    con=http.client.HTTPSConnection('openrouter.ai',timeout=12)
    headers={'Authorization':'Bearer '+key}
    if case is None:
        response=asmr4.web(con,'/api/v1/key',headers)
        valid=isinstance(response,dict) and isinstance(response.get('data'),dict)
        return dict(ok=valid,provider='openrouter',authenticated=valid,model_called=False)
    need(type(case)==int and 1<=case<=100)
    # Do not send user text, memory, records, names, files or the contents of a local config.
    topic=harness4.catalog()[case-1]['key']
    need(re.fullmatch('[a-z0-9-]+',topic))
    body={'model':'google/gemini-2.5-flash','max_tokens':160,'response_format':{'type':'json_object'},
        'messages':[{'role':'user','content':'Classify only the following public workflow label as routine or review. Reply as JSON with one field: level. Label: '+topic}]}
    try:
        con.request('POST','/api/v1/chat/completions',body=json.dumps(body).encode(),headers={**headers,'Content-Type':'application/json'})
        r=con.getresponse()
        if r.status!=200:return {'ok':False,'http_status':r.status,'model_response':False}
        obj=json.loads(r.read(100000))
        tag=json.loads(obj['choices'][0]['message']['content'])['level']
        need(tag in ('routine','review'))
        return dict(model_response=True,provider='openrouter',model=line(obj['model']),level=tag,execution='none')
    finally:con.close()
def advise(q,root):
    decision=policy.classify(line(q))
    defaults=dict(execution='none',external=False,authority='advisory_only',
                  limits=['stop_first','no_clinical_access','no_ui','current_request_first','no_automatic_write'])
    if not decision.get('case'):
        return dict(gate='hold',reason=decision['status'],verified_local_references=[],
                    rule_status='not_consulted',**defaults)
    scope,search_terms,pattern=policy.scope(decision)
    rules=[]
    skipped=0
    try:
        # Retrieve only identifiers. No raw instructions enter the result or a planner prompt.
        terms=search_terms if pattern else q
        eligible=lambda domain,context: not pattern or policy.related(scope,pattern,domain,context)
        matches=asmr4.search(local(root),terms,skydive_only=True,applies=eligible)['matches']
    except (OSError,ValueError,asmr4.sqlite3.Error):
        matches=[]
    for m in matches:
        mid,rid=m['memory'],m['rule']
        try:
            row=asmr4.local_row(root,mid,rid)
            if pattern and not policy.related(scope,pattern,row['domain'],row['context_trigger']):continue
            if not pattern and not m['context_hits']:continue
            if asmr4.vault(mid,rid,row,root)!='verified':
                skipped+=1
                continue
            # Bind the proof to the same row after the Vault reads.
            if row!=asmr4.local_row(root,mid,rid):
                skipped+=1
                continue
            rules.append(dict(memory=mid,rule=rid,scope=scope,
                              evidence=digest(encode(row).encode()),grant=False))
        except (OSError,ValueError,asmr4.sqlite3.Error,KeyError,TypeError):
            skipped+=1
    if skipped and scope in ('policy','aggregate','memory'):rules=[]
    rules.sort(key=lambda x:(x['memory'],x['rule']),reverse=True)
    return dict(gate='file_only' if decision['case']==32 else 'review_plan',
                workflow=decision,verified_local_references=rules[:3],excluded=skipped,
                rule_status='check_applicability' if rules else 'insufficient_evidence',**defaults)
def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='mode',required=True)
    a=sub.add_parser('advise')
    a.add_argument('query')
    a.add_argument('--root',type=Path,default=asmr4.primary())
    sub.add_parser('auth')
    a=sub.add_parser('jev')
    a.add_argument('--case',type=int,required=True)
    a.add_argument('--allow-paid',action='store_true',required=True)
    a=p.parse_args()
    if a.mode=='advise':return advise(a.query,a.root)
    if a.mode=='auth':return jev()
    return jev(a.case)
if __name__=='__main__':cli(main)
