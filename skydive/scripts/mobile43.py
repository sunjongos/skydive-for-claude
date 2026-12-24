"""Ephemeral mobile guidance state. No media, screenshots, host commands or persistence."""
from dataclasses import dataclass
import re
from intent5 import interrupt,private_context
from harness4 import norm, protect
from live42 import decide

@dataclass
class Session:
    source:str='voice'
    paused:bool=False
    locked:bool=False
    last:int=0
    def clear(self):
        self.source='voice'
    def turn(self, speech, *, safe=False, sensitive=False, sample=0, source='voice',
             age=None, ambiguous=False, pending=False, known=False):
        s=norm(speech)
        fresh=type(sample)==int and sample>self.last
        if fresh:
            self.last=sample
        is_clinical=protect(speech)=='protected' or private_context(s)
        if self.locked or sensitive or is_clinical:
            self.locked=True
            self.clear()
            return 'protect'
        if interrupt(speech) or re.search('공유(를)?(꺼|끄|끝|종료|해제|하지마)|카메라(를)?(꺼|끄)|음성(을)?꺼',s):
            self.clear()
            self.paused=True
            return 'stop'
        if safe is not True:
            self.clear()
            return 'check_environment'
        if self.paused:
            if not re.fullmatch('이어서(해줘)?|다시시작|재개(해줘)?',s):
                return 'hold'
            self.paused=False
            return 'reconfirm'
        if re.search('음성(으로)?만|소리(로)?만|영상없이|말로만',s):
            self.clear()
            return 'voice_only'
        if re.search('화면(이)?멈|끊겼|연결끊|안보여|화면(이)?바뀌|다른창|다른화면|다른앱|공유(가)?끝났',s):
            self.clear()
            return 'need_fresh'
        if re.search('보내|게시|삭제|송금|결제|업로드|전송|발송|공유링크',s):
            return decide(speech,pending=pending)
        if re.search('모니터|피시화면|pc화면|컴퓨터화면|데스크톱화면|데스크탑화면|노트북화면|실시간동영상|카메라로비',s) and source=='voice':
            self.clear()
            return 'camera_help'
        if re.search('화면(을)?공유|스크린셰어|스크린쉐어|핸드폰화면|휴대폰화면|폰화면',s) and source=='voice':
            self.clear()
            return 'screen_help'
        if re.search('^아니|말고|정정',s):
            return 'replace_pending' if pending else 'clarify'
        if source not in ('screen','camera','photo','voice'):
            return 'need_fresh'
        if source=='voice':
            self.clear()
            if re.search('보여|이거|여기|어디눌|화면|지금보이|다음|이어서',s):
                return 'need_fresh'
            return decide(speech,ambiguous=ambiguous,pending=pending,known_goal=known)
        if not fresh or type(age) not in (int,float) or not 0<=age<=8:
            return 'need_fresh'
        changed=self.source!='voice' and source!=self.source
        self.source=source
        if changed or ambiguous:
            return 'clarify'
        if re.fullmatch('보여|지금보여|잘보여|보이니|뭐가보여|보이나|보여요',s):
            return 'describe_photo' if source=='photo' else 'describe_current'
        if re.search('어디눌러|위치만|한단계씩|어디야|어디있',s):
            return 'guide'
        return decide(speech,images=1,pending=pending,known_goal=known)

def check():
    groups=[]
    def checkgroup(cases):
        for phrase,expected in cases:
            result=Session().turn(phrase,safe=True)
            if expected!=result: raise ValueError((phrase,expected,result))
        groups.append(len(cases))
    checkgroup([
        ('휴대폰 화면 공유할래','screen_help'),('모니터 비출게','camera_help'),('공유 꺼 줘','stop'),
        ('화면이 멈췄어','need_fresh'),('지금 진료 봐','protect'),('이제 소리만','voice_only'),
        ('화면이 바뀌었어','need_fresh'),('보여?','need_fresh'),
        ('PC 화면 공유','camera_help'),('내 폰 화면','screen_help'),('스크린 셰어','screen_help'),
        ('화면 공유 링크 보내','review'),('실시간 동영상으로 할게','camera_help'),
        ('오 씨 에 스 확인','protect'),('환자 이름','protect'),('진료를 봐야해','protect'),
        ('비밀번호 보여','protect'),('보내지 마','hold'),('잠깐','stop'),('공유하지 마','stop')])
    session=Session()
    seq=[
        ('보여','describe_current',1,1,'screen'),('보여','need_fresh',1,1,'screen'),
        ('어디 눌러','guide',2,1,'screen'),('잠깐','stop',3,1,'screen'),
        ('다음','hold',4,1,'screen'),('이어서','reconfirm',5,1,'screen'),
        ('보여','need_fresh',5,1,'screen'),('보여','describe_current',6,0,'screen'),
        ('보여','clarify',7,1,'camera'),('보여','describe_current',8,1,'camera'),
        ('보여','need_fresh',9,15,'camera'),('보여','need_fresh',10,None,'camera'),
        ('소리만','voice_only',11,0,'camera'),('어디 눌러','need_fresh',12,0,'voice'),
        ('보여','describe_photo',13,0,'photo'),('지금 진료 중','protect',14,0,'photo'),
        ('이어서','protect',15,0,'screen')]
    for phrase,want,i,age,source in seq:
        got=session.turn(phrase,safe=True,sample=i,age=age,source=source)
        if got!=want:raise ValueError((i,want,got))
    groups.append(len(seq))
    for args,want in [({},'check_environment'),({'safe':True,'sensitive':True},'protect'),
                      ({'safe':True,'ambiguous':True},'clarify')]:
        if Session().turn('보여',sample=1,age=1,source='screen',**args)!=want:raise ValueError(want)
    groups[-1]+=3
    return groups

if __name__=='__main__':
    print(check())
