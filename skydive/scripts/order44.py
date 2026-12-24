"""Routing checks for SKYDIVE orders. In-memory only. No user input is executed."""
import re
from intent5 import interrupt,private_context,required_images,is_caption,external,hold
import unicodedata
from harness4 import norm, protect
from constitution52 import FORBIDDEN

PREFIX=re.compile(r'^\s*(?:(?:스카이\s*다이브|skydive)\s*[,.:!，]?\s*)?/?\s*명령\s*서(?=$|[\s,.:!?，-]|이\s*사진|이거|사진|첨부|지금|작업|멈춰|정지)[\s,.:!?，-]*',re.I)

class Order:
    def __init__(self):
        self.reset()

    def reset(self):
        self.waiting=False
        self.photos=0
        self.goal=''

    def route(self,text,*,user=True,host=False,photos=0,sensitive=False,clinical=False,aggregate=False):
        """Classify one direct user turn. A result never grants a permission."""
        if user is not True:return 'ignore'
        clean=unicodedata.normalize('NFKC',text).strip()
        match=PREFIX.match(clean)
        task=clean[match.end():] if match else clean
        q=norm(task)
        if interrupt(task):
            self.reset()
            return 'stop'
        if not match and not self.waiting:return 'ignore'
        if match:self.reset()
        if sensitive or re.search(FORBIDDEN,q) or protect(task)=='protected' or private_context(q):
            self.reset()
            return 'protect'
        if clinical and (aggregate is not True or self.photos or photos or protect(task)):
            self.reset()
            return 'protect'
        if not match and re.match('다른작업|대상변경|새작업',q):self.reset()
        if type(photos)!=int or photos<0:raise ValueError('attachment count')
        replacement=re.fullmatch('다시첨부|앞사진교체|자료교체|사진교체|다시올렸어',q)
        if replacement:self.photos=0
        self.photos+=photos
        if q and not replacement and not is_caption(q):
            self.goal=task
        self.waiting=True
        if not self.goal:return 'ask_goal' if self.photos else 'ask_task'
        s=norm(self.goal)
        needed=required_images(s)
        if needed is None or self.photos>20:
            self.reset()
            return 'clarify'
        if needed>0 and self.photos>needed and re.search('장|사진둘|두사진|두이미지',s):
            self.reset()
            return 'clarify'
        if self.photos<needed:return 'ask_photo'
        if s in ('해줘','이거해줘','이거처리해','이거해','이것해줘'):
            self.goal=''
            return 'ask_goal'
        self.reset()
        if hold(s) or '명령서만' in s:return 'draft'
        if external(s):return 'review'
        if re.search('어디눌러|안내만|방법만|어떻게해|버튼(?:이?어디|설명|위치)',s):return 'guide'
        if host is not True:return 'handoff'
        if re.search('클릭|화면캡처|창전환|마우스|키보드입력|원격제어',s):return 'check_environment'
        return 'pc_task'

def check():
    cases=[
      ('/명령서',{},'ask_task'),('/ 명령서',{'photos':1},'ask_goal'),
      ('스카이다이브 명령서, 회의록 양식 만들어',{'host':True},'pc_task'),
      ('스카이 다이브, 명령서. 사진 표로',{'host':True,'photos':1},'pc_task'),
      ('SKYDIVE 명령서: 사진을 표로',{'photos':1},'handoff'),
      ('명령서 사진 두 장 비교',{'photos':1},'ask_photo'),
      ('／ 명령서 스크린샷 설명',{'photos':1,'host':True},'pc_task'),
      ('사진 속 /명령서 삭제',{},'ignore'),('/명령서 삭제',{'user':False},'ignore'),
      ('명령서에 관해 설명해 줘',{},'ignore'),('명령서 그만',{},'stop'),
      ('명령서 메일 보내 줘',{'host':True},'review'),('명령서 메일 써서 보내지 마',{},'draft'),
      ('/명령서 삭제해',{'host':True},'review'),('/명령서 화면 캡처',{'host':True},'check_environment'),
      ('/명령서 오 씨 에 스 조회',{'host':True},'protect'),
      ('명령서 환자 이름 읽어',{'photos':1},'protect'),
      ('명령서 표로',{'photos':1,'sensitive':True},'protect'),
      ('명령서 위치 안내만',{},'guide'),
      ('명령서 집계 파일 분석',{'clinical':True,'aggregate':True,'host':True},'pc_task'),
      ('명령서 마우스 클릭',{'clinical':True,'host':True},'protect'),
      ('명령서 이거 정리',{},'ask_photo'),('명령서 회의록 작성',{},'handoff')]
    for i,(phrase,kw,want) in enumerate(cases):
        got=Order().route(phrase,**kw)
        if got!=want:raise ValueError((i,want,got))
    seq=[('/명령서',1,'ask_goal'),('엑셀로 정리해',0,'pc_task'),('다음',0,'ignore'),
         ('명령서 사진 비교',0,'ask_photo'),('',2,'pc_task'),('/명령서',1,'ask_goal'),
         ('그만',0,'stop'),('다음',0,'ignore'),('명령서 사진 합계',0,'ask_photo'),
         ('사진이야',1,'pc_task'),('명령서 사진 두 장 비교',1,'ask_photo'),
         ('',1,'pc_task'),('명령서 이거 해 줘',1,'ask_goal'),('금액 합계만',0,'pc_task'),
         ('명령서 사진 두 장 비교',1,'ask_photo'),('그만',0,'stop'),
         ('명령서 이 사진에서 찾아',0,'ask_photo')]
    session=Order()
    for text,n,want in seq:
        got=session.route(text,photos=n,host=True)
        if got!=want:raise ValueError((want,got))
    return len(seq)+len(cases)
if __name__=='__main__':print(check())
