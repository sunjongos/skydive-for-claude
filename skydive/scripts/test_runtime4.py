"""Failure injection and cold/resume runs on synthetic data only."""
import unittest,tempfile,shutil,json
from pathlib import Path
import runtime4 as r
from unittest.mock import patch
class Environment(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name)
        self.job=self.base/'job.json'
        self.spec=dict(request='매출 분석',brief='brief.json',agent='agent.json',compare=['a.txt','b.txt'])
        self.write()
        self.a=self.base/'a'
        self.b=self.base/'b'
        self.c=self.base/'c'
        for src,key in [('brief-example.json','brief'),('agent-example.json','agent')]:
            shutil.copyfile(r.HERE/src,self.base/(key+'.json'))
        for f in ('a.txt','b.txt'):(self.base/f).write_text(f)
    def write(self):
        self.job.write_text(json.dumps(self.spec))
    def first(self):return r.run(self.job,self.a)
    def resume(self,prior,repair=False):
        return r.run(self.job,self.b,previous=self.a,seal=prior['checkpoint'],repair=repair)
    def test_cold_and_reuse(self):
        x=self.first()
        self.assertTrue(x['ok'],x)
        y=self.resume(x)
        self.assertTrue(y['ok'])
        self.assertEqual(y['states']['offline'],'reused')
        self.assertEqual(y['states']['release'],'executed')
    def test_input_changed(self):
        x=self.first()
        src=self.base/'brief.json'
        data=r.load(src)
        data['lead']='수정된 설명'
        src.write_text(json.dumps(data))
        y=self.resume(x)
        self.assertEqual(y['states']['brief'],'executed')
        self.assertEqual(y['states']['offline'],'executed')
        self.assertEqual(y['states']['draft'],'reused')
    def test_corruption(self):
        x=self.first()
        (self.a/'brief.html').write_bytes(b'bad')
        y=self.resume(x)
        self.assertFalse(y['ok'])
        self.assertEqual(y['states']['offline'],'blocked')
        self.assertFalse((self.b/'release.json').exists())
        self.assertEqual(y['states']['draft'],'reused')
    def test_repair(self):
        x=self.first()
        (self.a/'brief.html').write_bytes(b'changed')
        y=self.resume(x,True)
        self.assertTrue(y['ok'])
        self.assertEqual(y['states']['offline'],'executed')
        self.assertEqual((self.a/'brief.html').read_bytes(),b'changed')
    def test_resume_failed(self):
        with patch.object(r.eli4,'render',side_effect=ValueError):
            x=self.first()
        self.assertEqual(x['states']['brief'],'failed')
        self.assertEqual(x['states']['draft'],'executed')
        y=self.resume(x)
        self.assertTrue(y['ok'])
        self.assertEqual(y['states']['draft'],'reused')
        self.assertEqual(y['states']['brief'],'executed')
    def test_checkpoint_mismatch(self):
        x=self.first()
        (self.a/'checkpoint.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):self.resume(x)
        self.assertFalse(self.b.exists())
    def test_protection(self):
        self.spec['request']='EMR 내용 확인'
        self.write()
        with self.assertRaises(ValueError):self.first()
        self.assertFalse(self.a.exists())
    def test_commands(self):
        self.spec['cmd']='invalid'
        self.write()
        with self.assertRaises(ValueError):self.first()
    def test_missing_evidence(self):
        x=r.run(self.job,self.a,self.base)
        self.assertEqual(x['states']['memory'],'failed')
        self.assertEqual(x['states']['comparison'],'executed')
        self.assertEqual(x['states']['release'],'blocked')
    def test_input_recheck(self):
        orig=r.eli4.render
        def change(data):
            (self.base/'brief.json').write_text('{}')
            return orig(data)
        with patch.object(r.eli4,'render',side_effect=change):
            x=self.first()
        self.assertFalse(x['ok'])
        self.assertFalse((self.a/'release.json').exists())
    def test_decline_overwrite(self):
        self.a.mkdir()
        with self.assertRaises(ValueError):self.first()
if __name__=='__main__':unittest.main()
