"""Architecture checks. Native execution is separate in check_report.py."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(path):return (ROOT/path).read_text(encoding="utf-8")

class Isolation(unittest.TestCase):
    def test_offline(self):
        body=read("windows/Revenue.cs")
        for name in ("DllImport","Native.","Windows.Forms","AutomationElement","Process.Start","HttpClient","WebClient","Voice.","Microsoft.Office","GetForegroundWindow","CopyFromScreen"):
            self.assertNotIn(name,body)
    def test_separate_build(self):
        config=read("windows/build-report.ps1")
        for name in ("Panel.cs","Skydive.cs","Voice.cs","Microphone.cs","ReadText.cs","Start-Process"):
            self.assertNotIn(name,config)
        self.assertIn("-CliOnly",config)
    def test_no_overwrite(self):
        body=read("windows/Revenue.cs")
        self.assertIn("FileAccess.Read,FileShare.Read",body)
        self.assertIn("FileMode.CreateNew,",body)
        self.assertIn("DtdProcessing.Prohibit",body)
    def test_default_deny(self):
        panel=read("windows/Panel.cs")
        self.assertLess(panel.index("MessageBoxDefaultButton.Button2"),panel.index("Application.Run(new Pilot())"))
        self.assertIn("if(!Scope.Allows(h,owner))",panel)
        self.assertGreaterEqual(read("windows/Skydive.cs").count("Scope.Require(h,pid)"),3)
    def test_policy(self):
        body=read("SKILL.md")
        self.assertLess(body.index("EMR"),body.index("## 대상과 도구"))
        self.assertIn("references/clinic.md",body)
        self.assertIn("Skydive-Analyze.exe",read("references/clinic.md"))
