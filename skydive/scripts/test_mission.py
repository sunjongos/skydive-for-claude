import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import coach
import mission
import rea_review as rr

class Mission(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d=self.d=Path(tmp.name)
        self.a=d/"A"
        self.b=d/"B"
        self.a.mkdir()
        self.b.mkdir()
        (self.a/"sample.js").write_text("one")
        (self.b/"sample.js").write_text("two")
        self.db=d/"m.cycle.sqlite"
    def run_pair(self,f,**kwargs):
        return mission.mission([self.a,self.b],self.d/f,self.db,**kwargs)
    def test_chain(self):
        res=self.run_pair("result")
        self.assertEqual(res["result"]["file_changes"]["changed"],1)
        self.assertIsNone(res["result"]["fingerprint_changes"])
        self.assertEqual(res["result"]["status"],"inventory")
        self.assertFalse(res["result"]["runtime_verified"])
        self.assertEqual(rr.verify(self.d/"result",res["checksum"]),res["checksum"])
        self.assertEqual(self.run_pair("again")["after"]["samples"],1)
    def test_input_read_only(self):
        with self.assertRaises(ValueError):self.run_pair("A/out")
        with self.assertRaises(ValueError):mission.mission([self.a],self.d/"out",self.a/"x.cycle.sqlite")
        self.assertFalse(self.db.exists())
    def test_failure_not_learned(self):
        with patch.object(coach,"inspect_report",side_effect=ValueError):
            with self.assertRaises(ValueError):self.run_pair("out")
        self.assertFalse(self.db.exists())
    def test_remember_engine(self):
        r=self.run_pair("out",rea=self.d/"absent")
        self.assertEqual(r["result"]["status"],"unverified")
        with patch.object(mission.cycle,"live",side_effect=ValueError) as pre:
            next_run=self.run_pair("r2",rea=self.d/"absent")
        pre.assert_called_once()
        self.assertEqual(next_run["preflight"],"failed")
        self.assertEqual(next_run["result"]["file_changes"]["changed"],1)
    def test_case_does_not_launch_embedded(self):
        coach.advise(self.db,"rea",("rea","1"*64,{"engine"}))
        with patch.object(mission.cycle,"live") as pre:
            self.run_pair("x",rea=self.a/"sample.js")
        pre.assert_not_called()
    def test_partial_flag(self):
        coach.advise(self.db,"rea",("rea","a"*64,{"coverage"}))
        self.assertTrue(self.run_pair("out")["check_changed_lines"])
    def test_existing_output(self):
        self.run_pair("test")
        with self.assertRaises(ValueError):self.run_pair("test")
    def test_memory_ref_integrity(self):
        v=self.d/"V"
        v.mkdir()
        with patch.object(coach,"lookup",side_effect=[{"links":1},{"links":2}]):
            with self.assertRaises(ValueError):self.run_pair("out",vault=v)
        self.assertFalse((self.d/"out").exists())
if __name__=="__main__":unittest.main()
