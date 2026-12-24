"""Synthetic and transport-free tests for viewer-only voice and routing."""
import json
import unittest
from unittest.mock import patch
import jev7 as j
import whisper7 as w

class Decisions(unittest.TestCase):
    def test_voice_parity(self):
        for key, intent in j.bridge6.catalog().items():
            self.assertEqual(w.interpret(key+'.'),intent)
            self.assertEqual(j.plan(key)['intent'],intent)

    def test_nondirectives(self):
        for s in (' ','다음 사진은 아니야','전송','확대하지 마','이전\n다음','확대하고 전송','[다음 사진]',
                  '마지막 사진 말고','처방 확인','EMR 열어','다음\u200b사진','첫 사진'+' '*110):
            self.assertEqual(w.interpret(s),'none',s)
            self.assertEqual(j.plan(s)['route'],'hold',s)

    def test_stops(self):
        with patch.object(j,'context',side_effect=AssertionError()),patch.object(j.pilot4,'jev',side_effect=AssertionError()):
            for s in ('정지','그만','멈춰','중단','스톱','잠깐','중지','취소','다음 사진 멈춰'):
                self.assertEqual(w.interpret(s),'stop')
                self.assertEqual(j.plan(s,paid=True,use_memory=True)['route'],'stop')

    def test_local(self):
        with patch.object(j.pilot4,'jev',side_effect=AssertionError()):
            for s,r in [('엑셀 매출 집계','local_file'),('Deep Twin','local_memory'),('회귀검사','codex_host'),
                        ('첫 사진','local_viewer'),('진료 중 회귀검사','hold'),('OCS 엑셀','hold')]:
                p=j.plan(s)
                self.assertEqual(p['route'],r)
                self.assertEqual(p['execution'],'none')
                self.assertFalse(p['grants_permission'])
            for s in ('환자 코드리뷰','진료 중 회귀검사','이엠알 테스트자동화','계좌번호 코드검토'):
                self.assertEqual(j.plan(s,paid=True)['route'],'hold')

    def test_advisory(self):
        with patch.object(j.pilot4,'jev',return_value={'model_response':True,'level':'review'}) as oracle:
            p=j.plan('회귀검사',paid=True)
            oracle.assert_called_once_with(24)
            self.assertFalse(p['host_called'] or p['grants_permission'])
            self.assertEqual(p['advisory'],'review')
        for value in ({},{'model_response':True,'level':'execute'}):
            with patch.object(j.pilot4,'jev',return_value=value):
                self.assertEqual(j.plan('코드리뷰',paid=True)['route'],'hold')
        with patch.object(j.pilot4,'jev',side_effect=TimeoutError()):
            self.assertEqual(j.plan('코드리뷰',paid=True)['route'],'hold')

    def test_evidence(self):
        with patch.object(j,'context',side_effect=TimeoutError()):
            self.assertEqual(j.plan('첫 사진',cloud=True)['route'],'hold')
        row={'action_rule':'DO_NOT_RETURN'}
        ref={'memory':1,'rule':2,'evidence':j.memory.digest(j.memory.encode(row).encode())}
        layers=dict.fromkeys(j.memory52.LAYERS,'verified')
        with patch.object(j.pilot4,'advise',return_value={'verified_local_references':[ref]}), \
             patch.object(j.memory,'search',return_value={'matches':[{'memory':3,'rule':4}]}), \
             patch.object(j.memory,'audit',return_value={'layers':layers}), \
             patch.object(j.memory,'local_row',return_value=row), \
             patch.object(j.memory52,'graph',return_value='verified') as graph:
            r=j.plan('첫 사진',cloud=True)
            self.assertNotIn('DO_NOT_RETURN',str(r))
            self.assertEqual(r['evidence']['rule'],4)
            self.assertFalse(r['evidence']['grants_permission'])
            graph.return_value='unproven'
            self.assertEqual(j.plan('첫 사진',cloud=True)['route'],'hold')
            graph.return_value='verified'
            layers['supabase']='offline'
            self.assertEqual(j.plan('첫 사진',cloud=True)['route'],'hold')
            with patch.object(j.memory,'local_row',side_effect=[row,row,{}]):
                self.assertEqual(j.plan('첫 사진',use_memory=True)['route'],'hold')
if __name__=='__main__':
    result=unittest.main(exit=False).result
    if not result.wasSuccessful():raise SystemExit(1)
    print(json.dumps({'tests':result.testsRun,'aliases':len(j.bridge6.catalog())}))
