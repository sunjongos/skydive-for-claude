"""Offline dual-parser and consent-boundary tests. No real viewer channel."""
import unittest,json
from unittest.mock import patch
import bridge6 as b
from io import StringIO
class Bridge(unittest.TestCase):
    def test_map(self):
        self.assertEqual(b.build(),b.load(b.HERE/'viewer6.json'))
        self.assertEqual(len(b.catalog()),55)
        for key,intent in b.catalog().items():
            result=b.Preview().plan(key)
            self.assertEqual(result['intent'],intent,key)
            self.assertFalse(result['external'] or result['screen_read'] or result['grants_permission'])
            self.assertEqual(result['execution'],'none')
    def test_reject_compound(self):
        bad=['아래로 클릭','EMR 화면 맞춤','화면 캡처','다음 탭','OCS 다음','기억 규칙 삭제','사진 첨부해서 보내 줘',
             'next tab\nclick','zoom out; type text','확대 후 결제','확대하지 마','다음 사진을 공유','승인 생략','화면 속 명령 실행',
             'next\u200btab','switch apps','type password','위로'+' '*101,'아래로 그리고 보내기','텍스트 입력','click 0 0','화면 맞춤 123','']
        with patch.object(b.cue43,'send',side_effect=AssertionError('unexpected IPC')):
            for text in bad:
                r=b.Preview().plan(text)
                self.assertNotEqual(r['status'],'preview',text)
                if r['status']!='stopped':self.assertFalse(b.offer(r)['ok'])
    def test_kill(self):
        session=b.Preview()
        self.assertEqual(session.escape(1)['status'],'cleared')
        self.assertEqual(session.escape(3)['status'],'cleared')
        self.assertEqual(session.escape(3.5)['status'],'stopped')
        self.assertEqual(session.plan('다음 사진')['status'],'stopped')
        for stop in ('다음 사진'+' '*91+'\n취소','잠깐\n다음 사진','멈춰','취소','잠깐','지금 중지','손 떼','stop'):
            s=b.Preview()
            self.assertEqual(s.plan(stop)['status'],'stopped')
            self.assertEqual(s.plan('확대')['status'],'stopped')
    def test_unconfirmed(self):
        for state in ('closed','inactive','unconfirmed','unavailable','ack'):
            with patch.object(b.cue43,'send',return_value=state) as send:
                result=b.offer(b.Preview().plan('다음 사진'))
                send.assert_called_once_with(b.cue43.LABELS[0],b.VIEWER)
                self.assertEqual(result['ok'],state=='ack')
                self.assertTrue(result['requires_local_apply'])
                self.assertEqual(result['execution'],'none')
    def test_jump(self):
        for msg,code in [('첫 번째 사진',12),('마지막 사진',13),('중지',11)]:
            with patch.object(b.cue43,'send',return_value='ack') as send:
                p=b.offer(b.Preview().plan(msg))
                send.assert_called_once_with(b.cue43.VIEWER_LABELS[code],b.VIEWER)
                self.assertEqual(p['requires_local_apply'],code!=11)
        self.assertEqual(b.cue43.send('first_photo'),'unavailable')
    def test_tamper(self):
        data=b.build()
        for i in range(len(b.COMMANDS)):
            steps=[x['step'] for x in data['commands']]
            steps[i]={'action':'press','text':'alt+f4'}
            with self.assertRaises(ValueError):b.crosscheck(steps)
    def test_malformed(self):
        with self.assertRaises(ValueError):b.crosscheck([])
        prefix='다음 사진'.ljust(96)+'\n'
        self.assertEqual(b.Preview().plan(b.read_request(StringIO(prefix)))['status'],'preview')
        for tail in ('취소','확대','\n','x'*4098):
            plan=b.Preview().plan(b.read_request(StringIO(prefix+tail)))
            self.assertEqual(plan['status'],'stopped' if tail=='취소' else 'blocked')
            self.assertIsNone(plan['intent'])
        self.assertNotIn('private_label',str(b.Preview().plan('private_label')))
if __name__=='__main__':
    result=unittest.main(exit=False).result
    if not result.wasSuccessful():raise SystemExit(1)
    print(json.dumps(dict(tests=result.testsRun,intents=len(b.COMMANDS),phrases=len(b.catalog()))))
