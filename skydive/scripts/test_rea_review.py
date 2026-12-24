import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import rea_review as rr

class Review(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name)
        self.a=self.base/'A'
        self.b=self.base/'B'
        self.a.mkdir()
        self.b.mkdir()
        (self.a/'note').write_bytes(b'a')
        (self.b/'notice').write_bytes(b'a')

    def test_move(self):
        self.assertEqual(rr.review([self.a,self.b])['diff']['moved'],[['note','notice']])
    def test_duplicates_not_inferred(self):
        (self.b/'other').write_bytes(b'a')
        self.assertFalse(rr.review([self.a,self.b])['diff']['moved'])
    def test_stable(self):
        self.assertEqual(rr.inventory(self.a),rr.inventory(self.a))
        self.assertEqual(rr.review([self.a,self.a])['diff']['unchanged'],1)
    def test_changed(self):
        (self.b/'note').write_bytes(b'new')
        self.assertEqual(rr.review([self.a,self.b])['diff']['changed'],['note'])
    def test_link(self):
        link=self.a/'link'
        try:
            link.symlink_to(self.b,target_is_directory=True)
        except OSError as exc:
            if getattr(exc,'winerror',None)!=1314:raise
            link.mkdir()
            original=Path.is_symlink
            with patch.object(Path,'is_symlink',lambda p:p==link or original(p)):
                with self.assertRaises(ValueError):rr.inventory(self.a)
        else:
            with self.assertRaises(ValueError):rr.inventory(self.a)
    def test_path(self):
        for name in ('../outside','/root','ok/../../bad','a\\b','b\u202e.zip'):
            with self.assertRaises(ValueError):rr.check_name(name)
    def bundle(self,name,data=b'contents'):
        f=self.base/'demo.jar'
        with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:z.writestr(name,data)
        return f
    def test_zip(self):
        self.assertEqual(rr.inventory(self.bundle('folder/a'))['files']['folder/a']['bytes'],8)
        self.assertFalse((self.base/'folder').exists())
    def test_reject_bad_zip(self):
        with self.assertRaises(ValueError):rr.inventory(self.bundle('../other'))
    def test_zip_limit(self):
        with self.assertRaises(ValueError):rr.inventory(self.bundle('large',b'a'*2100000))
    def test_file(self):
        self.assertEqual(rr.review([self.a/'note',self.b/'notice'])['diff']['unchanged'],1)
    def test_unavailable(self):
        self.assertIsNone(rr.function_diff({'status':'unverified'},{},{}))
    def test_uncertain(self):
        f=dict(name='duplicate',module='index.js',hash='a',algorithm='a')
        result=rr.function_diff({'functions':[f,f]},{'functions':[f]},{'moved':[]})
        self.assertEqual(result['ambiguous'],1)
        self.assertFalse(result['changed'])
    def test_name_change(self):
        f=dict(name='named',module='index.js',hash='a',algorithm='a')
        self.assertEqual(rr.function_diff({'functions':[f]},{'functions':[dict(f,module='next.js')]},
                                         {'moved':[['index.js','next.js']]})['matched'],1)
    def test_output_integrity(self):
        out=self.base/'output'
        d=rr.review([self.a])
        check=rr.save(d,out)
        self.assertEqual(check,rr.verify(out,check))
        with self.assertRaises(FileExistsError):rr.save(d,out)
        with self.assertRaises(ValueError):rr.verify(out,'bad')
        (out/'report.html').write_bytes(b'edited')
        with self.assertRaises(ValueError):rr.verify(out)
    def test_no_raw_text(self):
        rendered=rr.render(rr.review([self.bundle('<script>',b'sample-private-text')]))
        self.assertIn(b'&lt;script&gt;',rendered)
        self.assertNotIn(b'<script>',rendered)
        self.assertNotIn(b'sample-private-text',rendered)
    def test_input_mutation(self):
        def edit(_,p,snapshot):
            (p/'note').write_bytes(b'changed')
        with patch.object(rr,'analyze',edit),self.assertRaises(ValueError):
            rr.review([self.a])
    def test_bad_evidence(self):
        with self.assertRaises(ValueError):rr.project({'evidence_format':1},{})
    def test_bad_provider(self):
        with patch.object(rr.subprocess,'run',side_effect=OSError):
            self.assertEqual(rr.analyze('rea',self.a,{})['status'],'unverified')

if __name__=='__main__':unittest.main()
