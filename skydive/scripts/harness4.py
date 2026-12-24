"""100 Korean recipes. Reference metadata only, no shell dispatch."""
from safe4 import *
import argparse,unicodedata
CAT=Path(__file__).with_name('cases.json')
def catalog():
    cases=load(CAT)
    need(len(cases)==100 and [r['id'] for r in cases]==list(range(1,101)) and len({r['key'] for r in cases})==100)
    return cases
def norm(text):
    return re.sub(r'[^a-z0-9가-힣]','',unicodedata.normalize('NFKC',text).lower())
def protect(q):
    s=norm(re.sub(r'\bdocs\b','documents',unicodedata.normalize('NFKC',q),flags=re.I))
    clinical=('이엠알','이엠아르','오씨에스','오시에스','진료기록','병동오더','전산오더','clinicalchart','patientrecord','medicalrecord')
    desk=('캡쳐','스크린샷','포커스','클립보드','단축키','screenshot','microphone','mouseclick','switchwindow','readscreen')
    if any(x in s for x in clinical) or re.search(r'차트[을를가]?(열|조회|읽|입력|수정|검색|저장)',s):return 'protected'
    if any(x in s for x in desk) or re.search(r'창(을|으로|으로의)?(전환|바꿔|이동|활성)|브라우저.{0,15}(열|실행|조작)',s):return 'no_desktop'
    if any(x in s for x in ('emr','ocs','pacs','ehr','환자','처방','의무기록','진료화면','진료창','차트조회')):return 'protected'
    if any(x in s for x in ('화면','마이크','창전환','키보드','마우스','클릭','캡처','녹음','원격제어')):return 'no_desktop'
    return ''
ALIASES={1:'유튜브 동영상대본',3:'뉴스레터',6:'브랜딩',13:'발표자료 슬라이드 피피티',14:'번역 현지화',19:'데이터베이스 DB설계',21:'코드리뷰 소스검토 코드검토',24:'회귀검사 단위시험 테스트자동화 회귀테스트',25:'장애분석 사후분석',27:'데이터파이프라인',29:'속도개선 성능최적화',31:'실험비교 가설검증',32:'엑셀 매출 매상 수익집계 데이터분석 CSV',34:'데이터이전',39:'릴리스노트 변경내역',42:'대시보드',44:'시장조사',49:'고객지원 고객상담',52:'시나리오',53:'재무모델',63:'문헌조사',64:'장기기억 장기메모리 기억검색 온톨로지 지식그래프 지식베이스 옵시디언',66:'계약검토 계약서',69:'개인정보',81:'기술문서',82:'보고서 리포트 브리핑',83:'표준절차',84:'회의록 회의준비',86:'제안서',88:'리스크 위험등록',91:'신입교육',92:'운영매뉴얼',93:'피드백',94:'감사보고서',98:'학술논문'}
EXTRA={14:'영어로옮 영문으로옮 한글로옮 한국어로옮',24:'단위테스트 유닛테스트',27:'데이터처리파이프라인 ETL',32:'excel revenue spreadsheet 스프레드시트',42:'현황판 dashboard'}
def choose(q,cases,policy='combined'):
    need(policy in ('literal','phrases','combined'))
    if protect(q):return None
    s=norm(q)
    if not s or s in ('자료','파일','해줘','분석','요청','처리','실행','검토','확인','작업','테스트','추천','다시','보고','진행','정리'):return None
    weights=[]
    for r in cases:
        key=norm(r['key'])
        score=200 if key==s else 110 if key in s else 0
        for t in re.findall(r'[a-z0-9가-힣]{2,}',q.lower()):
            if t in r['summary'].lower() or t in r['key'].split('-'):score+=min(10,len(t))
        if policy!='literal':
            hits=[norm(a) for a in (ALIASES.get(r['id'],'')+' '+EXTRA.get(r['id'],'')).split() if norm(a) in s]
            if hits:score+=30+sum(len(x) for x in hits)
        if policy=='combined':
            dash=any(t in s for t in ('대시보드','dashboard','현황판'))
            if r['id']==32 and any(t in s for t in ('매출','수익집계')) and not dash:score+=55
            if r['id']==64 and ('기억' in s or '메모리' in s) and '검증' in s:score+=42
            if r['id']==42 and dash:score+=60
        if score>0:weights.append((score,r['id']))
    weights.sort(reverse=True)
    if not weights or len(weights)>1 and weights[0][0]==weights[1][0]:return None
    return weights[0][1]
def plan(case):
    roles=case['roles']
    steps=[{'id':'input','needs':[],'task':'허용된 자료와 기준일, 완료 조건 확인'}]
    for i,role in enumerate(roles):
        steps.append(dict(id='review'+str(i+1),needs=['input'],task=role+' 관점에서 근거 및 누락 검토'))
    steps.append(dict(id='verify',needs=[x['id'] for x in steps[1:]],task='서로 다른 주장과 원본을 대조하고 불확실성 표시'))
    steps.append(dict(id='deliver',needs=['verify'],task='확인된 내용으로 결과 작성'))
    return dict(case=case['id'],key=case['key'],purpose=case['summary'],nodes=steps,execution='plan_only',desktop=False)
def route(q):
    cases=catalog()
    i=choose(line(q),cases)
    if not i:return dict(status=protect(q) or 'clarify',execution='none',desktop=False)
    result=plan(cases[i-1])
    result['next_step']={32:'지정된 비식별 일별 매출 자료만 clinic.md 절차로 검증',64:'출처가 있는 기억과 적용 조건 검색',82:'근거별 요약 후 오프라인 문서 생성'}.get(i,'자료와 검증 기준 지정')
    return result
def main():
    p=argparse.ArgumentParser()
    p.add_argument('query',nargs='?')
    p.add_argument('--id',type=int,choices=range(1,101))
    p.add_argument('--list',action='store_true')
    a=p.parse_args()
    if a.list:return {'cases':[{k:r[k] for k in ('id','key','summary')} for r in catalog()]}
    if a.id and not a.query:return plan(catalog()[a.id-1])
    return route(a.query)
if __name__=='__main__':cli(main)
