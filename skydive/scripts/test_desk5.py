"""Offline release checks for 5.0. Never opens a device, live control folder or user memory."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import desk5 as engine
from intent5 import interrupt
from order44 import Order
from live42 import decide
from mobile43 import Session

STOPS=['멈춰','지금 멈춰 줘','잠깐 멈춰','작업 중지','정지','그만','작업 중단','중지해 주세요',
       '스카이다이브, 일시 정지','내가 할게','스톱','스 탑','진행하지 마','STOP','Pause','일단 대기',
       '중 단 해','지금 정지해','작업 취소해 줘','지금 멈춰주세요']
CONTINUE=['엑셀로 정리해 줘','정지 이미지로 만들어 줘','이거 어디 눌러','사진 정리','음성 안내만','확인','다음','시작','영업 정지일 계산','취소선 추가']

class Gate(unittest.TestCase):
    def test_interrupt(self):
        for q in STOPS:
            with self.subTest(q=q):
                self.assertEqual(Order().route('/명령서 '+q,host=True,photos=1),'stop')
                self.assertEqual(decide(q,images=1),'stop')
                self.assertEqual(Session().turn(q,safe=True,source='camera',age=1,sample=2),'stop')
        for q in CONTINUE:self.assertFalse(interrupt(q),q)
    def test_origin(self):
        self.assertEqual(Order().route('그만',user=False),'ignore')
        self.assertEqual(Order().route('스카이다이브 명령서이 사진 엑셀로',host=True,photos=1),'pc_task')
        self.assertEqual(Order().route('명령서 엑셀로',host='false'),'handoff')
    def test_restore(self):
        o=Order()
        self.assertEqual(o.route('명령서 사진 두 장 비교',photos=1),'ask_photo')
        self.assertEqual(o.route('잠깐 멈춰'),'stop')
        self.assertEqual(o.route('다음',host=True),'ignore')
        self.assertEqual(o.route('명령서 사진 두 장 비교',photos=1),'ask_photo')
        self.assertEqual(o.route('두 번째 사진이야',photos=1,host=True),'pc_task')
    def test_control(self):
        s=Session()
        self.assertEqual(s.turn('작업 중지',safe=True),'stop')
        self.assertEqual(s.turn('계속',safe=True),'hold')
        self.assertEqual(s.turn('이어서',safe=True),'reconfirm')
        self.assertEqual(s.turn('이거',safe=True),'need_fresh')

class Desk(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d=Path(t.name)
        self.control=self.d/'control'
        self.job=self.d/'job.json'
        self.dest=self.d/'new'
        self.spec=engine.load(engine.HERE/'order5-example.json')
    def make(self):
        self.job.write_text(json.dumps(self.spec),encoding='utf8')
        return engine.run(self.job,self.dest,control=self.control,with_memory=False)
    def test_workbook(self):
        r=self.make()
        self.assertEqual(r['total_check'],'matched')
        self.assertEqual(r['rows'],4)
        self.assertEqual(r,engine.load(self.dest/'receipt.json'))
        self.assertEqual(r['workbook']['sha256'],engine.digest((self.dest/'report.xlsx').read_bytes()))
        self.assertEqual(engine.stop(self.control)['requested'],0)
        with self.assertRaises(ValueError):self.make()
    def test_literal(self):
        self.spec.update(expected=None)
        self.spec['rows'][0][0]='=2+2'
        self.assertEqual(self.make()['total_check'],'arithmetic_only')
    def test_refuse(self):
        for edit in [dict(order='명령서 PC 화면 캡처 후 엑셀'),dict(order='명령서 엑셀 외부 발송'),
                     dict(order='명령서 EMR 엑셀'),dict(order='명령서 엑셀 만들지 마'),dict(rows=[]),dict(expected=0),
                     dict(sources=4),dict(command='other'),dict(deidentified=False)]:
            with self.subTest(keys=list(edit)),self.assertRaises(ValueError):engine.judge({**self.spec,**edit})
        for value in ['합계','인증번호','환자 목록','abc@example.org','010-0000-0000']:
            spec=copy.deepcopy(self.spec)
            spec['rows'][0][0]=value
            with self.assertRaises(ValueError):engine.judge(spec)
        for value in [None,True,1.5,-1,10**16]:
            spec=copy.deepcopy(self.spec)
            spec['rows'][1][1]=value
            with self.assertRaises(ValueError):engine.judge(spec)
    def test_voice_priority(self):
        self.spec['order']='명령서 지금 멈춰 줘'
        self.assertEqual(self.make()['state'],'stopped')
        self.assertFalse(self.dest.exists())
    def test_stop_running_worker(self):
        launch=engine.subprocess.Popen
        children=[]
        def cancel(*args,**kw):
            p=launch(*args,**kw)
            children.append(p)
            self.assertIsNone(p.poll())
            self.assertEqual(engine.stop(self.control)['requested'],1)
            return p
        with patch.object(engine.subprocess,'Popen',cancel):
            self.assertEqual(self.make()['state'],'stopped')
        self.assertIsNotNone(children[0].poll())
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.control.iterdir()),[])
        self.assertEqual(list(self.d.glob('.skydive-*')),[])
    def test_stop_before_release(self):
        with patch.object(engine,'verify',side_effect=lambda *args:engine.stop(self.control)):
            self.assertFalse(self.make()['published'])
        self.assertFalse(self.dest.exists())
    def test_tamper(self):
        with patch.object(engine,'verify',side_effect=lambda *args:self.job.write_bytes(b'{}')):
            with self.assertRaises(ValueError):self.make()
        self.assertFalse(self.dest.exists())
    def test_unverified(self):
        with patch.object(engine,'worker',return_value=b'fake'):
            with self.assertRaises(engine.zipfile.BadZipFile):self.make()
        self.assertFalse(self.dest.exists())
    def test_duplicate_key(self):
        self.job.write_bytes(b'{"title":"a","title":"b"}')
        with self.assertRaises(ValueError):engine.load(self.job)

if __name__=='__main__':
    result=unittest.main(exit=False,verbosity=1).result
    if not result.wasSuccessful():raise SystemExit(1)
    print(json.dumps(dict(tests=result.testsRun,stop_routes=len(STOPS)*3,negative=len(CONTINUE))))
