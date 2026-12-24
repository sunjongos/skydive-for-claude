from contextlib import closing
from pathlib import Path
import tempfile
import unittest
import cycle
import coach
import flight

class Cycle(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db=Path(folder.name)/"check.cycle.sqlite"
        self.con=cycle.connect(self.db)
        self.addCleanup(self.con.close)
    def test_priority(self):
        result=cycle.store(self.con,{"a":True,"z":False},"x")
        self.assertEqual(result["gate"],"block")
        self.assertEqual(result["next_checks"][0],"z")
        with closing(cycle.connect(self.db)) as con:
            second=cycle.store(con,{"z":True,"a":True},"y")
            self.assertEqual(second["recovered"],["z"])
            self.assertEqual(second["gate"],"pass")
            self.assertEqual(cycle.history(con)["z"],(1,2,0))
    def test_removed_cases_block_pass(self):
        cycle.store(self.con,{"a":True,"z":False},"x")
        report=cycle.store(self.con,{"a":True},"x")
        self.assertEqual(report["missing"],["z"])
        self.assertEqual(report["gate"],"block")
    def test_empty_blocked(self):
        with self.assertRaises(ValueError):cycle.store(self.con,{},"a")
        self.assertFalse(cycle.history(self.con))
    def test_separate_state(self):
        with self.assertRaises(ValueError):cycle.connect(self.db.parent/"flight.sqlite")
    def test_stale_engine_failure(self):
        cycle.store(self.con,{"live.rea":False,"a":True},"x")
        self.assertEqual(cycle.store(self.con,{"a":True},"y")["gate"],"block")
    def test_deduplicate(self):
        case=("windows","a"*64,{"focus"})
        for _ in range(3):result=coach.advise(self.db,"windows",case)
        self.assertEqual(result["samples"],1)
        self.assertEqual(result["rules"][0]["code"],"focus")
        self.assertFalse(coach.advise(self.db,"cloud")["rules"])
    def test_feedback_from_ledger(self):
        ledger=self.db.parent/"task.sqlite"
        flight.execute(ledger,"init",plan={"target":"windows","steps":[{"id":"note","kind":"edit"}]})
        flight.execute(ledger,"begin",0,"note")
        flight.execute(ledger,"hold",1,"note","focus_changed")
        area,token,observed=coach.inspect_ledger(ledger)
        self.assertEqual((area,observed),("windows",{"focus"}))
        self.assertNotIn("note",token)
    def test_forget_stale_advice(self):
        for i in range(21):coach.advise(self.db,"rea",("rea","%064x"%i,{"engine"} if i==0 else set()))
        self.assertEqual(coach.advise(self.db,"rea")["rules"],[])
    def test_verified_report_only(self):
        d=self.db.parent
        f=d/"note.txt"
        f.write_text("private content")
        report=coach.rr.review([f])
        report["inputs"][0]["analysis"]={"status":"unverified"}
        token=coach.rr.save(report,d/"out")
        self.assertEqual(coach.inspect_report(d/"out",token)[2],{"engine"})
        with self.assertRaises(ValueError):coach.inspect_report(d/"out","a"*64)
    def test_vault(self):
        root=self.db.parent
        for name in ("Wiki","DeepTwin","Raw"):(root/name).mkdir()
        (root/"Wiki/Skydive.md").write_text("[[Memory_7]]")
        (root/"DeepTwin/CEO_Deep_Twin_Master_Matrix.md").write_text(
            "### Rule #5 [example]\n- **원본 메모리**: [[Memory_7]]\n",encoding="utf8")
        raw=root/"Raw/Memory_7.md"
        raw.write_text("---\nid: 7\n---\n[[Skydive]]")
        self.assertEqual(coach.lookup(root,"Skydive")["verified_references"],[{"rule":5,"memory":7}])
        raw.write_text("---\nid: 6\n---\n[[Skydive]]")
        self.assertFalse(coach.lookup(root,"Skydive")["verified_references"])
        with self.assertRaises(ValueError):coach.lookup(root,"../secret")
if __name__=="__main__":unittest.main()
