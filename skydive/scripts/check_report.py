"""Run only the newly built headless analyzer on synthetic Windows fixtures."""
from pathlib import Path
import csv, sys, subprocess, tempfile, zipfile, datetime, unittest, io
EXE=Path(sys.argv[1]).resolve() if __name__=="__main__" else None
class Reports(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.out=self.folder/"report.html"
    def check(self,rows,expected=None,day='2026-12-02',sheet=None):
        f=self.folder/"source.csv"
        if isinstance(rows,bytes):
            f=f.with_suffix(".xlsx")
            f.write_bytes(rows)
        else:f.write_text(rows,encoding="utf-8-sig")
        orig=f.read_bytes()
        run=subprocess.run([str(EXE),str(f),day,str(self.out)]+([sheet] if sheet else []),
           capture_output=True,timeout=10,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertEqual(orig,f.read_bytes())
        self.assertEqual(run.returncode,1 if expected is None else 0,run.stderr.decode("utf8","replace"))
        self.assertNotIn(b"SECRET",run.stderr+run.stdout)
        if expected is None:
            self.assertFalse(self.out.exists())
        else:
            page=self.out.read_text(encoding='utf8')
            self.assertNotIn('<script',page)
            self.assertNotIn("SECRET",page)
            for term in expected:self.assertIn(term,page)
    def book(self,formula=False,multi=False,old=False):
        out=io.BytesIO()
        ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
        rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
        second='<sheet name="B" r:id="r2"/>' if multi else ''
        code='<f>1+1</f>' if formula else ''
        serial=(datetime.date(2026,12,1)-datetime.date(1899,12,30)).days-1462*old
        with zipfile.ZipFile(out,'w') as z:
            z.writestr("xl/workbook.xml",f'<workbook xmlns="{ns}" xmlns:r="{rel}"><workbookPr date1904="{int(old)}"/><sheets><sheet name="집계" r:id="r1"/>{second}</sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels",'<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr("xl/sharedStrings.xml",f'<sst xmlns="{ns}"><si><t>매출액</t></si><si><t>SECRET</t></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml",f'<worksheet xmlns="{ns}"><sheetData><row><c r="A1" t="s"><v>0</v></c><c r="B1" t="inlineStr"><is><t>일자</t></is></c></row><row><c r="A2">{code}<v>3456</v></c><c r="B2"><v>{serial}</v></c></row></sheetData></worksheet>')
        return out.getvalue()
    def test_compare(self):
        self.check('날짜,부서,매출액(원)\n2026-11-01,가,50\n2026-11-02,가,50\n2026-12-01,가,"1,100"\n2026-12-02,가,-50\n2026-12-03,가,5000\n',["1,050원","+950원","+950.0%","기간 밖 1행"])
    def test_gap(self):self.check("date,revenue\n20261202,123\n",["123원","비교 불가","빈 날짜"])
    def test_previous_zero(self):self.check("날짜,매출\n20261201,123\n20261101,0",["기준 매출 0 이하"],"2026-12-01")
    def test_new_year(self):self.check("날짜,매출\n20260101,50\n20251201,100",["-50.0%"],"2026-01-01")
    def test_short_month(self):self.check("날짜,매출\n20240331,50\n20240229,100",["02.29","일수 확인"],"2024-03-31")
    def test_no_month(self):self.check("날짜,매출\n20261101,100")
    def test_duplicate(self):self.check("날짜,매출\n20261201,100\n20261201,200")
    def test_missing_unit(self):self.check("날짜,부서,매출\n20261201,가,100\n20261101,나,10",["부서 누락","일수 확인"],"2026-12-01")
    def test_private(self):self.check("날짜,환자명,매출액\n20261201,SECRET,200")
    def test_mixed(self):self.check("날짜,부서,매출액\n20261201,가,1\n20261201,총계,1")
    def test_injection(self):self.check("날짜,부서,매출액\n20261201,<script>SECRET,1")
    def test_invalid_money(self):self.check('날짜,매출\n20261201,"2,00"')
    def test_bad_day(self):self.check("날짜,매출\n20260229,100")
    def test_csv_formula(self):self.check("날짜,매출\n20261201,=1+2")
    def test_xlsx(self):self.check(self.book(),["3,456원"])
    def test_1904(self):self.check(self.book(old=True),["3,456원"])
    def test_formula(self):self.check(self.book(formula=True))
    def test_bad_archive(self):self.check(b'not a workbook')
    def test_sheet_required(self):self.check(self.book(multi=True))
    def test_chosen_sheet(self):self.check(self.book(multi=True),["3,456원"],sheet="집계")
    def test_exclusive_save(self):
        self.out.write_bytes(b"KEEP")
        f=self.folder/'input.csv'
        f.write_bytes(b'date,revenue\n20261201,100')
        result=subprocess.run([str(EXE),str(f),"2026-12-01",str(self.out)],capture_output=True,timeout=10,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertEqual((result.returncode,self.out.read_bytes()),(1,b"KEEP"))
if __name__=="__main__":
    unittest.main(argv=[sys.argv[0]])
