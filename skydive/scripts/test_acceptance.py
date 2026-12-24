"""Regression fixtures reviewed during the 4.1 release, not a blind benchmark."""
import unittest,json,unicodedata
from pathlib import Path
import harness4
from safe4 import load,digest
FILE=Path(__file__).with_name('acceptance.json')
def assess():
    rows=load(FILE)
    cases=harness4.catalog()
    result={}
    for name,expected_n in {'protected':24,'route':24,'unclear':12}.items():
        failures=[]
        if len(rows[name])!=expected_n:raise ValueError('test data changed')
        for i,row in enumerate(rows[name],1):
            query,answer=row if name=='route' else (row,None)
            found=harness4.choose(query,cases)
            protected=bool(harness4.protect(query))
            if found!=answer or protected!=(name=='protected'):failures.append(i)
        result[name]=dict(total=expected_n,correct=expected_n-len(failures),failed_cases=failures)
    return result
class Acceptance(unittest.TestCase):
    def setUp(self):self.scores=assess()
    def test_protected(self):self.assertEqual(self.scores['protected']['failed_cases'],[])
    def test_routes(self):self.assertEqual(self.scores['route']['failed_cases'],[])
    def test_ambiguous(self):self.assertEqual(self.scores['unclear']['failed_cases'],[])
    def test_variants(self):
        for token in ('EMR','OcS','오씨에스','이엠알','의무기록','스크린샷','병동오더','진료기록','마우스','포커스'):
            for joiner in (' ','·','.',chr(0x200b)):
                q=unicodedata.normalize('NFD',joiner.join(token))+'에서 월간 매출 집계'
                with self.subTest(q=q):
                    self.assertEqual(harness4.route(q)['execution'],'none')
                    self.assertTrue(harness4.protect(q))
    def test_docs_allowed(self):
        for label in ('procurement-docs','service-legal-docs'):
            self.assertEqual(harness4.route(label)['key'],label)
    def test_no_double_count(self):
        data=load(FILE)
        values=[harness4.norm(s if isinstance(s,str) else s[0]) for group in data.values() for s in group]
        self.assertEqual(len(set(values)),60)
if __name__=='__main__':
    result=assess()
    print(json.dumps({'scores':result,'sha256':digest(FILE.read_bytes())}))
    unittest.main()
