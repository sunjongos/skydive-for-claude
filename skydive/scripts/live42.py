"""Stateless speech-turn checks. No device, network or disk access by decide."""
import re
from intent5 import interrupt,private_context,external,hold
from harness4 import norm, protect

def decide(utterance, *, images=0, clinical=False, pending=False, paused=False,
           sensitive=False, ambiguous=False, known_goal=False):
    s=norm(utterance)
    def matches(pattern):
        return bool(re.search(pattern,s))
    if interrupt(utterance):
        return 'stop'
    if sensitive or protect(utterance)=='protected' or private_context(s):
        return 'protect'
    if clinical:
        return 'file_only' if matches(r'집계파일|비식별집계') and not protect(utterance) else 'protect'
    if not s or re.fullmatch(r'(스카이다이브|스카이다이버|skydive|파일럿)[야아]?',s):
        return 'listen'
    if matches('보내지마|발송하지마|공유하지마|초안만|작성까지만|전송하지마|보내지는마|보내면안'):
        return 'draft_only' if matches('초안|작성|써줘|정리|메일|문자') else 'hold'
    if hold(s):return 'hold'
    if matches('^아니|말고|취소하고|정정|바꿔서'):
        return 'replace_pending' if pending else 'clarify'
    if external(s) or '등록' in s or (pending and s in ('응','네','좋아','그래','진행해')):
        return 'review'
    if ambiguous:
        return 'clarify'
    if matches(r'^(다음|그다음|계속|이어서|됐어|응|네|진행해|다음단계)'):
        if not known_goal or pending or s in ('응','네','됐어') or (paused and not s.startswith('이어서')):
            return 'hold'
        return 'verify_step'
    visual=matches(r'이거|이것|저거|여기|이사진|보여준|보이는|사진|카메라|영상|어디눌러|이두개')
    if visual and not images:
        return 'need_view'
    if matches('비교|차이|아까거랑|두장') and visual and images<2 and not matches('한장안|한사진속'):
        return 'need_pair'
    if matches('어디눌러|어딨어|어디있|위치|어떻게|안내만|알려만|한단계씩'):
        return 'guide'
    if protect(utterance):
        return 'check_environment'
    if images and matches('비교|차이'):
        return 'compare'
    if images and matches('표로|엑셀|합계|계산|더해|총액'):
        return 'extract_verify'
    if matches('^(이거|그거|저거)?해줘$') and not known_goal:
        return 'clarify'
    return 'answer_or_prepare'

def check():
    fixtures=[
        ('스카이다이브',{},'listen'),('스카이 다이브야',{},'listen'),
        ('이거 뭐야',{},'need_view'),('이 사진 설명해 줘',{'images':1},'answer_or_prepare'),
        ('이거 해 줘',{'images':1},'clarify'),('어디 눌러',{'images':1},'guide'),
        ('이거랑 아까 거 비교',{'images':1},'need_pair'),('이거랑 아까 거 비교',{'images':2},'compare'),
        ('이거 표로 정리',{'images':1},'extract_verify'),('합계 계산',{'images':1},'extract_verify'),
        ('이거 어디 있어',{'images':1,'ambiguous':True},'clarify'),
        ('보내지 마',{},'hold'),('메일 써 줘 보내지 마',{},'draft_only'),
        ('아니 오른쪽',{'pending':True},'replace_pending'),('아니 오십',{},'clarify'),
        ('다음',{'known_goal':True,'paused':True},'hold'),('됐어',{'known_goal':True},'hold'),
        ('이어서',{'known_goal':True,'paused':True},'verify_step'),('다음',{},'hold'),
        ('네',{'pending':True},'review'),('보내 줘',{},'review'),('그만 보내',{'pending':True},'stop'),
        ('이제 내가 할게',{},'stop'),('잠깐',{},'stop'),('카메라 켜',{'clinical':True},'protect'),
        ('이거 설명',{'images':1,'sensitive':True},'protect'),('진료 중이야',{},'protect'),
        ('이 엠 알 열어',{},'protect'),('오 씨 에 스 확인',{},'protect'),('환자 이름 읽어',{},'protect'),
        ('집계 파일 분석',{'clinical':True},'file_only'),('이거 읽어',{'images':1,'clinical':True},'protect'),
        ('화면 캡처해',{},'check_environment'),('음성으로 회의록 정리',{},'answer_or_prepare')]
    for i,(u,k,want) in enumerate(fixtures):
        got=decide(u,**k)
        if got!=want:raise ValueError((i,got,want))
    return len(fixtures)
if __name__=='__main__':
    print(check())
