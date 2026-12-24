import unittest
import tempfile
from pathlib import Path
from batch import process

class Batch(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d=Path(t.name)
        self.src=d/"일정.csv"
        self.src.write_text('업무,메모\n회의,"안건, 점검"\n보고,{{업무}}\n',encoding="utf-8-sig")
        self.tpl=d/"양식.txt"
        self.tpl.write_text("{{업무}} / {{메모}}",encoding="utf8")
        self.out=d/"drafts"
    def apply(self,m):return process(self.src,self.tpl,self.out,m)
    def test_preview(self):
        self.assertEqual(self.apply("preview")["count"],2)
        self.assertFalse(self.out.exists())
    def test_verify(self):
        self.assertEqual(self.apply("create")["created"],2)
        self.assertEqual(self.apply("check")["matched"],2)
        self.assertEqual((self.out/"draft-002.txt").read_text(encoding="utf8"),"보고 / {{업무}}")
        self.assertRaises(FileExistsError,self.apply,"create")
    def test_resume(self):
        self.out.mkdir()
        (self.out/"draft-001.txt").write_text("회의 / 안건, 점검",encoding="utf8")
        self.assertEqual(self.apply("resume")["created"],1)
        self.assertEqual(self.apply("resume")["created"],0)
    def test_conflict(self):
        self.out.mkdir()
        (self.out/"draft-002.txt").write_text("keep")
        self.assertRaises(ValueError,self.apply,"resume")
        self.assertFalse((self.out/"draft-001.txt").exists())
    def test_bad_fields(self):
        self.tpl.write_text("{{unknown}}")
        self.assertRaises(ValueError,self.apply,"create")
        self.assertFalse(self.out.exists())
if __name__=="__main__":unittest.main(verbosity=2)
