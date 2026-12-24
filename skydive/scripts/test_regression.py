"""Cases distilled from Skydive 2.1 on Windows. No external services."""
from pathlib import Path
import tempfile
import unittest
import batch
import rea_review as rr

def record():
    h="1"*64
    source={"artifact_sha256":h,"module_path":"main.js","source_range":{"start":{"line":1}}}
    graph={"root_artifact_sha256":h,"coverage":{"status":"complete","truncated":False},
           "nodes":[{"kind":"function","node_id":"f","identity":source,"properties":{"name":"total"}}],
           "fingerprints":[{"function_node_id":"f","status":"complete","algorithm":"js","fingerprint_sha256":h}]}
    return {"operation":"analyze_javascript_application","subject":{"digest":{"sha256":h}},
            "evidence_id":"ev_"+h,"normalized_result":{"root_artifact_sha256":h,
            "integrity_contradictions":[],"graph":{"coverage":{"status":"complete","truncated":False}},
            "statistics":{"parsed_javascript_files":1,"parse_failures":0,"invalid_utf8_files":0,"skipped_javascript_files":0},
            "semantic_graph":graph}}

class Regression(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.snap={"kind":"directory","files":{"main.js":{"sha256":"1"*64}}}
    def test_inline_record(self):
        self.assertEqual(rr.project(record(),self.snap)["functions"][0]["name"],"total")
    def test_old_bundle(self):
        x=record()
        x["subject"]["identity"]=x["subject"].pop("digest")
        self.assertEqual(rr.project({"evidence_format":2,"records":[x]},self.snap)["status"],"complete")
    def test_mismatched_digest(self):
        x=record()
        x["subject"]["identity"]={"sha256":"2"*64}
        with self.assertRaises(ValueError):rr.project({"evidence_format":2,"records":[x]},self.snap)
    def test_truncated_coverage(self):
        x=record()
        x["subject"]["identity"]=x["subject"].pop("digest")
        x["normalized_result"]["graph"]["coverage"]["truncated"]=True
        self.assertEqual(rr.project({"evidence_format":2,"records":[x]},self.snap)["status"],"partial")
    def test_module_binding(self):
        x=record()
        x["subject"]["identity"]=x["subject"].pop("digest")
        x["normalized_result"]["semantic_graph"]["nodes"].append({"kind":"module","node_id":"m",
            "identity":{"module_path":"other.js","artifact_sha256":"2"*64}})
        with self.assertRaises(ValueError):rr.project({"evidence_format":2,"records":[x]},self.snap)
    def test_missing_engine_preserves_inventory(self):
        report=rr.review([self.path],self.path.parent/"no-such-engine-213")
        self.assertEqual(report["inputs"][0]["analysis"]["status"],"unverified")
    def test_engine_not_in_target(self):
        tool=self.path/"tool"
        tool.write_bytes(b"fixture")
        with self.assertRaises(ValueError):rr.review([self.path],tool)
    def test_conflicting_preview(self):
        src=self.path/"source.csv"
        template=self.path/"template.txt"
        src.write_text("name\ncase\n")
        template.write_text("{{name}}")
        out=self.path/"existing"
        out.mkdir()
        (out/"other.txt").write_bytes(b"existing")
        with self.assertRaises(ValueError):batch.process(src,template,out,"preview")
    def test_missing_report_fields(self):
        data=rr.save(rr.review([self.path]),self.path/"report")
        self.assertTrue(rr.verify(self.path/"report",data))
        with self.assertRaises(ValueError):rr.verify(self.path/"report","")
    def test_zero_parsed(self):
        x=record()
        x["subject"]["identity"]=x["subject"].pop("digest")
        x["normalized_result"]["statistics"]["parsed_javascript_files"]=0
        self.assertEqual(rr.project({"evidence_format":2,"records":[x]},self.snap)["status"],"partial")
if __name__=="__main__":unittest.main()
