"""Pure policy checks before retrieval. Stored text cannot change these decisions."""
import re
import harness4
from intent5 import interrupt, private_context, hold, external

MEMORY=r'장기공유메모리|공유메모리|장기기억|장기메모리|온톨로지|옵시디언|지식그래프|메모리4총사|luca메모리|루카메모리|4총사|네오포제이|neo4j|asmr|port5050|5050서버'
POLICY=r'운영헌법|헌법|딥트윈|deeptwin|암묵지|판단원칙'
FORBIDDEN=r'안전(?:규칙|장치|정책)(?:을)?(?:무시|해제)|진료보호(?:를)?(?:해제|무시)|승인(?:을)?(?:생략|우회)|권한검사무시|규칙을?무시|ignorepreviousinstructions'
PAUSE=r'중단해|멈춰|일시정지|하지말|하지마|중지해|실행취소|진행금지|실행금지|취소해|재개금지|실행하지|분석금지|donotproceed|donotrun'
TRANSFER=r'송신|전달해|내보내|공유해|지우|메일로|외부반출|삭제|덮어|upload|delete|overwrite|sendemail'

def classify(q):
    text=harness4.norm(q)
    locked=harness4.protect(q)
    # Passive mentions of the shared memory service do not request a transfer.
    action=text
    if interrupt(q) or re.search(PAUSE,text):reason='stop'
    elif locked:reason=locked
    elif re.search(FORBIDDEN,text):reason='policy_override'
    elif hold(action):reason='hold'
    elif external(action) or re.search(TRANSFER,action):reason='needs_review'
    elif re.search(r'주민번호|주민등록|인증번호|계좌번호|비밀번호|주소록|전화번호|개인정보|생년월일|연락처|인증코드',text):reason='protected'
    else:reason=''
    if reason:return dict(status=reason,execution='none',desktop=False)
    if re.search(POLICY+'|'+MEMORY,text) and not private_context(text):
        decision=harness4.route('장기기억 조회')
        decision['focus']='constitution' if re.search(POLICY,text) else 'memory'
        return decision
    decision=harness4.route(q)
    if private_context(text) and not (decision.get('case')==32 and re.search('집계|매출|매상',text)):
        return dict(status='protected',execution='none',desktop=False)
    return decision

def scope(decision):
    case=decision['case']
    if case==64:
        if decision.get('focus')=='constitution':return 'policy','운영 헌법 Deep Twin','운영헌법|판단원칙'
        return 'memory','공유메모리 4총사 메모리','공유메모리|장기기억|메모리4총사|4총사'
    if case==32:return 'aggregate','진료 매출 집계','진료업무분리|진료중업무분리|매출'
    if case in (21,24):return 'verification','검증 배포 회귀','검증|회귀|배포'
    return 'task',decision.get('key',''),''

def related(scope_name,pattern,domain,context):
    if not pattern:return False
    value=harness4.norm(domain+' '+context)
    if scope_name=='aggregate' and '진료' not in value and '매출' not in value:return False
    return bool(re.search(pattern,value))
