"""Run with python -B test_flight.py"""
import copy
import json
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import unittest
from flight import execute,plan_of

def planned(*kinds):
    return {"target":"workspace","steps":[{"id":"s"+str(i),"kind":k} for i,k in enumerate(kinds)]}

class Ledger(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.db=Path(self.t.name)/"작업.sqlite"
        self.file=self.db.with_suffix(".txt")
    def do(self,action,rev=None,i=0,proof=None,artifact=None,plan=None):
        return execute(self.db,action,rev,None if action in ("init","status","history") else "s"+str(i),proof,artifact,plan)
    def init(self,*k):
        return self.do("init",plan=planned(*k))
    def test_preview(self):
        self.do("preview",plan=planned("file"))
        self.assertFalse(self.db.exists())
    def test_bad_plan(self):
        for k in [(),("script",)]:
            with self.assertRaises(ValueError):self.init(*k)
        self.assertFalse(self.db.exists())
    def test_duplicate(self):
        p=planned("file","edit")
        p["steps"][1]["id"]="s0"
        self.assertRaises(ValueError,plan_of,p)
    def test_reject_text(self):
        p=planned("read")
        p["steps"][0]["body"]="private"
        self.assertRaises(ValueError,plan_of,p)
    def test_preserve(self):
        self.init("edit")
        self.assertRaises(FileExistsError,self.init,"file")
        self.assertEqual(self.do("status")["next"]["kind"],"edit")
    def test_pause(self):
        self.init("read")
        self.do("pause",0)
        self.assertRaises(ValueError,self.do,"begin",1)
        self.do("resume",1)
        self.assertEqual(self.do("begin",2)["state"],"running")
    def test_crash(self):
        self.init("commit")
        self.do("begin",0)
        self.assertRaises(ValueError,self.do,"begin",1)
        self.do("hold",1,0,"uncertain")
        self.assertRaises(ValueError,self.do,"resume",2)
        self.assertRaises(ValueError,self.do,"finish",2,0,"saved")
        self.assertEqual(self.do("finish",2,0,"receipt_checked")["state"],"complete")
        self.assertRaises(ValueError,self.do,"begin",3)
    def test_not_applied(self):
        self.init("edit")
        self.do("begin",0)
        self.do("pause",1)
        self.assertRaises(ValueError,self.do,"reset",2)
        self.do("reset",2,0,"not_applied")
        self.do("resume",3)
        self.do("begin",4)
        self.do("finish",5,0,"value_checked")
        self.assertEqual(len(self.do("history")),7)
    def test_revise(self):
        self.init("read","edit")
        self.do("begin",0)
        self.do("finish",1,0,"view_checked")
        self.assertRaises(ValueError,self.do,"revise",2,1,plan=planned("edit","edit"))
        self.do("revise",2,1,plan=planned("read","file"))
        self.assertEqual(self.do("status")["next"]["kind"],"file")
    def test_mismatch(self):
        self.init("read","edit")
        self.assertRaises(ValueError,self.do,"begin",0,1)
        self.assertRaises(ValueError,self.do,"begin",3)
        self.assertEqual(self.do("status")["rev"],0)
    def test_file(self):
        self.init("file")
        self.do("begin",0)
        self.file.write_text("",encoding="utf-8")
        self.assertRaises(ValueError,self.do,"finish",1,0,"saved",self.file)
        self.file.write_text("고유 메모 234",encoding="utf-8")
        self.do("finish",1,0,"saved",self.file)
        self.assertTrue(self.do("check",artifact=self.file)["match"])
        self.file.write_text("변경",encoding="utf-8")
        self.assertRaises(ValueError,self.do,"check",artifact=self.file)
        self.assertNotIn("고유 메모".encode(),self.db.read_bytes())
        self.assertNotIn(str(self.file).encode(),self.db.read_bytes())
    def test_race(self):
        self.init("commit")
        def try_begin(i):
            try:return self.do("begin",0)["state"]
            except ValueError:return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(try_begin,range(2))),["running","conflict"])
if __name__=="__main__":unittest.main(verbosity=2)
