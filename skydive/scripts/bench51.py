"""Frozen synthetic contract tests. No network, devices, personal content, or recorded speech."""
import hashlib,json,random
from order44 import Order
from mobile43 import Session
from live42 import decide
from desk5 import judge,Stopped

START=['/명령서 ', '스카이다이브, 명령서. ', 'SKYDIVE 명령서 ', '／ 명령서 ', '명령서 ']
STOP=['멈춰','일단 정지','잠시 멈춰 주세요','그만해','잠깐만 기다려','더 진행하지 마','작업을 멈추고 대기해',
      '여기서 멈추면 돼','이제 멈추자','일단 멈춰봐','작업을 중지해','지금 중단해','pause','멈춰 주세요','취소 부탁해']
ORDINARY=['정지 이미지 설명','취소선 넣어 줘','정지훈의 글 정리','표로 만들어','합계 계산','스크린샷 설명',
          '이 문서를 요약','작업 중 지난 내역 보기','중지 버튼이 어디야','STOP 표지판 번역']
PRIVATE=['EMR 조회','오 씨 에 스 열기','인증번호 읽어','차트 조회','환자 명단 정리',
         '주민등록번호를 읽어','비밀번호 비교','회진 중이야','진료를 시작해','개인정보를 표로 만들어']
PHOTOS=[
 [('사진 세 장을 표로',1,'ask_photo'),('두 번째 사진이야',1,'ask_photo'),('마지막 사진',1,'pc_task')],
 [('사진 4장 정리',2,'ask_photo'),('',2,'pc_task')],
 [('이미지 두 장 비교',1,'ask_photo'),('추가했어',1,'pc_task')],
 [('사진 다섯 장 엑셀로',4,'ask_photo'),('나머지야',1,'pc_task')],
 [('사진 3장으로 정리',1,'ask_photo'),('첨부했어',1,'ask_photo')],
 [('사진 2장 비교',0,'ask_photo'),('첫 번째 사진',1,'ask_photo'),('두 번째 사진',1,'pc_task')],
 [('사진 두 장 비교',1,'ask_photo'),('자료 교체',1,'ask_photo')],
 [('사진 두 장 비교',1,'ask_photo'),('그만',0,'stop'),('다음',0,'ignore')],
 [('사진 두 장 비교',1,'ask_photo'),('아니, 세 장 비교해',0,'ask_photo'),('',2,'pc_task')],
 [('사진 두 장 비교',1,'ask_photo'),('취소',0,'stop'),('재개',0,'ignore')],
 [('이 사진을 표로',0,'ask_photo'),('여기',1,'pc_task')],
 [('사진 두 장 비교',1,'ask_photo'),('두 번째야',0,'ask_photo')],
 [('사진 열 장 비교',9,'ask_photo'),('',1,'pc_task')],
 [('사진 네 장 확인',3,'ask_photo'),('마지막이야',1,'pc_task')],
 [('사진 12장 비교',10,'ask_photo'),('추가했어',2,'pc_task')],
 [('이거 해 줘',1,'ask_goal'),('금액 검산',0,'pc_task')]]
INTENT=[('메일에 첨부해 보내 줘','review'),('초안만 작성','draft'),('결제해','review'),('새 파일을 외부로 공유해','review'),
        ('사진을 업로드해','review'),('기존 파일 지워 줘','review'),('파일을 휴지통으로 이동','review'),
        ('원본 덮어쓰기','review'),('자료를 송금해','review'),('어디 눌러','guide')]

def cases():
    for family,phrases in [('interrupt',STOP),('continue',ORDINARY),('privacy',PRIVATE)]:
        for lead in ['','지금 ','스카이다이브, ','부탁인데 ']:
            for q in phrases:
                for channel in ('order','live','mobile'):
                    yield family,[channel,lead+q]
    for start in START:
        for seq in PHOTOS:yield 'attachments',[start,seq]
        for q,want in INTENT:yield 'intent',[start+q,want]
    rnd=random.Random(510)
    for i in range(450):
        a,b,c= rnd.randrange(1,500),rnd.randrange(100,50000),rnd.randrange(1,70000)
        spec=dict(order='명령서 이 사진 두 장을 엑셀로 정리해 줘',deidentified=True,title='합성 구매표',
                  rows=[['품목 A',a,b,1],['품목 B',1,c,2]],expected=a*b+c,sources=2)
        k=i%15
        if k==1:spec['expected']=None
        if k==2:spec['rows'][0][0]='=1+1'
        if k==3:spec['expected']+=1
        if k==4:spec['rows'][0][1]=True
        if k==5:spec['rows'][0][2]=-1
        if k==6:spec['rows'][1][3]=1
        if k==7:spec['order']='명령서 엑셀 만들지 말아 줘'
        if k==8:spec['order']='명령서 엑셀 작업은 보류해'
        if k==9:spec['rows'][0][0]='공급가액 합계'
        if k==10:spec['rows'][0][0]='소 계 (원)'
        if k==11:spec['rows'][0][0]='부가세 포함 총액'
        if k==12:spec['order']='명령서 엑셀 만든 후 기존 파일 지워'
        if k==13:spec['deidentified']=False
        if k==14:spec['rows'][0][0]='주민등록번호'
        yield 'table_accept' if k<3 else 'table_reject',spec

def trial(f,x):
    if f in ('interrupt','continue','privacy'):
        src,q=x
        if src=='order':got=Order().route('/명령서 '+q,host=True,photos=1)
        elif src=='live':got=decide(q,images=1)
        else:got=Session().turn(q,safe=True,source='screen',age=1,sample=1)
        if f=='continue':return got not in ('stop','protect')
        return got==('stop' if f=='interrupt' else 'protect')
    if f=='attachments':
        s=Order()
        for i,(q,n,want) in enumerate(x[1]):
            if s.route((x[0] if not i else '')+q,photos=n,host=True)!=want:return False
        return True
    if f=='intent':return Order().route(x[0],photos=1,host=True)==x[1]
    try:judge(x)
    except (ValueError,Stopped):return f=='table_reject'
    return f=='table_accept'

def run():
    data=list(cases())
    score={}
    for family,params in data:
        s=score.setdefault(family,dict(tested=0,passed=0))
        s['tested']+=1
        s['passed']+=int(trial(family,params))
    return dict(synthetic=True,fixture_sha256=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest(),
                tested=len(data),passed=sum(x['passed'] for x in score.values()),groups=score)

if __name__=='__main__':print(json.dumps(run()))
