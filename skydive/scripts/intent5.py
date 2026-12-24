"""Always check direct user input before normal dispatch. No device access."""
import re
import unicodedata

def interrupt(text):
    q=unicodedata.normalize('NFKC',text).casefold()
    # Remove mentions of controls, not the rest of an utterance ('STOP 버튼 말고 지금 멈춰').
    q=re.sub(r'(?:중지|중단|일시\s*정지|정지|취소|stop|cancel|pause)\s*(?:버튼|표지(?:판)?|아이콘|메뉴|문구|표시등|단축키|표식|sign\b|button\b)',' ',q)
    q=re.sub(r'취소\s*선|정지\s*이미지',' ',q)
    if re.search(r'\b(?:stop|pause|cancel|abort)\b',q):return True
    # Do not join the end of one word to the start of another: '작업 중 지난 ...'.
    q=re.sub(r'중\s+(?=지[가-힣])(?!(?:지해|지하|지시켜|지좀|지부탁))','중x',q)
    s=re.sub('[^a-z가-힣0-9]','',q)
    if re.search('멈춰|멈추(?:자|고|면|세|기|어|라|렴|시|셔|십|도록|겠습니다|세요|$)|멈춥|그만|중단|중지(?!방)|일시정지|내가할[게께]|손을?떼|진행하지마|수행하지마|다멈|스톱|스탑',s):
        return True
    if re.search(r'(?:정지|취소)(?=$|해|시켜|하자|할게|합니다|바람|좀|하고|부탁|해주세요|하라)',s):return True
    return bool(re.search(r'잠깐(?:만)?$|기다려|잠시만$|잠깐만요|잠깐대기|잠깐멈|잠깐중|일단대기',s))

def private_context(s):
    return bool(re.search(r'진료(?:를)?(?:중|보|봐|시작|들어|하고|하는|화면|실화면)|회진중|진찰중|외래중|차트보여|주민(?:등록)?번호|주민등록|개인정보|인증(?:번호|코드)|비밀번호|패스워드|일회용암호|계좌번호|전화번호|휴대폰번호|민감정보',s))

def external(s):
    s=s.replace('공유메모리','메모리').replace('공유기억','기억')
    return bool(re.search('보내|발송|전송|송금|결제|구매|삭제|지워|지우기|지우자|휴지통|덮어|공유|게시|업로드|배포|공개해|이체|주문해|메일로전달|올려줘',s))

def hold(s):
    return bool(re.search('보류|금지|지(?:는)?(?:마$|마라|마요|마세요|말아|말고|않)|(?:하지|보내지|누르지|지우지|실행하지|멈추지)(?:마|말)|실행말|미리보기|초안만|방법만|계획만|설명만|나중에',s))

NUM=dict(zip('한 두 세 네 다섯 여섯 일곱 여덟 아홉 열 열한 열두 열세 열네 열다섯 열여섯 열일곱 열여덟 열아홉 스무'.split(),range(1,21)))
NUMBER=r'\d{1,4}|'+'|'.join(sorted(NUM,key=len,reverse=True))

def required_images(s):
    # None means ambiguous or beyond the supported batch.
    counts=re.findall(r'('+NUMBER+r')장(?!소|비(?!교)|치|점|기|바구니)',s)
    if len(counts)>1 or re.search('수십장|백장|스물[가-힣]+장',s):return None
    if counts:
        token=counts[0]
        n=int(token) if token.isdecimal() else NUM[token]
        return n if 1<=n<=20 else None
    if '사진둘' in s:return 2
    if s.startswith(tuple(NUM)):
        m=re.match(r'('+NUMBER+r')(?:사진|이미지)',s)
        if m:return NUM[m[1]]
    return int(bool(re.search('사진|이미지|스크린샷|캡처본|이거|이것',s)))

def is_caption(s):
    return bool(re.fullmatch(r'(?:(?:첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열|마지막|다음|추가|나머지|[0-9]+)(?:번)?(?:째)?(?:장|사진|이미지)?|첨부|업로드|추가|붙였어|여기|이거|사진|이미지)(?:야|이야|입니다|임|했어|했어요|완료|할게|입니다)?',s))
