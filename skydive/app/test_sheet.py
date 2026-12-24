"""Synthetic checks for app/sheet.py. No real documents, no network."""
import copy, json, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheet  # noqa: E402

BASE = {
    "order": "스카이다이브 명령서, 이 사진 두 장의 금액표를 엑셀로 만들고 합계를 검산해 줘.",
    "title": "합성 시험 견적", "deidentified": True, "sources": 2,
    "rows": [["가 품목", 6, 24800, 1], ["나 품목", 2, 89000, 1], ["다 품목", 24, 2750, 2]],
    "line_totals": [148800, 178000, 66000], "source_totals": [326800, 66000], "expected": 392800,
}

def call(action, spec, d, name='in'):
    job = Path(d) / (name + '.json')
    job.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf8')
    cmd = [sys.executable, '-B', '-X', 'utf8', str(HERE / 'sheet.py'), action, str(job)]
    if action == 'run':
        cmd.append(str(Path(d) / (name + '-out')))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf8', timeout=180)
    return r.returncode, json.loads(r.stdout)

class Sheet(unittest.TestCase):
    def variant(self, **change):
        spec = copy.deepcopy(BASE)
        spec.update(change)
        return spec

    def test_publish_and_name(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = call('run', BASE, d)
            self.assertEqual((code, out['state'], out['total'], out['total_check']), (0, 'published', 392800, 'matched'))
            self.assertEqual(out['checked'], dict(rows='3/3', sources='2/2', grand=True))
            self.assertTrue(Path(out['file']).is_file() and Path(out['file']).name == '금액표 합성 시험 견적.xlsx')
            self.assertFalse(out['luca_rules_checked'])
            self.assertEqual(Path(out['file']).read_bytes(), (Path(out['folder']) / 'report.xlsx').read_bytes())

    def test_engine_agrees_on_every_reject(self):
        """Anything this wrapper explains as rejected must also be held by the engine itself."""
        bad = [
            self.variant(order="이 영수증 엑셀로 정리해줘"),
            self.variant(order="스카이다이브 명령서, 이 사진 세 장의 금액표를 엑셀로 만들고 검산해 줘."),
            self.variant(order="스카이다이브 명령서, 엑셀 만들지 마."),
            self.variant(deidentified=False),
            self.variant(sources=3),
            self.variant(rows=BASE['rows'] + [["합계", 1, 392800, 2]], line_totals=BASE['line_totals'] + [None]),
            self.variant(rows=[["가" * 33, 1, 100, 1], ["나", 1, 100, 2]], line_totals=[None, None], source_totals=[None, None], expected=None),
            self.variant(rows=[["가 품목", 1.5, 100, 1], ["나", 1, 100, 2]], line_totals=[None, None], source_totals=[None, None], expected=None),
            self.variant(line_totals=[148800]),
            self.variant(title="문의 010-1234-5678"),
        ]
        with tempfile.TemporaryDirectory() as d:
            for n, spec in enumerate(bad):
                code, out = call('check', spec, d, 'bad%d' % n)
                self.assertEqual((code, out['state'] in ('rejected', 'stopped'), out['published']), (2, True, False), n)
                self.assertTrue(out['reasons'] and all(isinstance(x, str) for x in out['reasons']))
                job = Path(d) / ('eng%d.json' % n)
                job.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf8')
                r = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(sheet.KIT / 'desk5.py'), 'run', str(job), str(Path(d) / ('eng%d-out' % n))],
                                   capture_output=True, text=True, encoding='utf8', timeout=120)
                self.assertEqual(r.returncode, 2, n)
                self.assertFalse((Path(d) / ('eng%d-out' % n)).exists())

    def test_stop_word(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = call('run', self.variant(order="스카이다이브 명령서, 엑셀 작업 지금 멈춰 줘."), d)
            self.assertEqual((code, out['state'], out['published']), (2, 'stopped', False))
            self.assertFalse((Path(d) / 'in-out').exists())

    def test_mismatch_details(self):
        with tempfile.TemporaryDirectory() as d:
            spec = self.variant(line_totals=[148800, 187000, 66000], source_totals=[326801, 65999])
            code, out = call('run', spec, d)
            self.assertEqual((code, out['state'], out['published'], out['count']), (2, 'mismatch', False, 3))
            row, first, second = out['details']
            self.assertEqual((row['scope'], row['position'], row['calculated'], row['stated'], row['difference']), ('row', 2, 178000, 187000, -9000))
            self.assertIn('단가를 93,500원으로 읽으면 일치', row['candidates'])
            self.assertEqual([(x['scope'], x['position'], x['difference']) for x in (first, second)], [('source', 1, -1), ('source', 2, 1)])
            self.assertFalse((Path(d) / 'in-out').exists())

    def test_tax(self):
        with tempfile.TemporaryDirectory() as d:
            ok = self.variant(tax=dict(supply=392800, vat=39280, total=432080))
            code, out = call('run', ok, d, 'tax')
            self.assertEqual((code, out['state'], out['tax']['all_ok']), (0, 'published', True))
            self.assertEqual(len(out['tax']['checks']), 3)
            code, out = call('run', self.variant(tax=dict(supply=392000, vat=39200, total=431200)), d, 'supply')
            self.assertEqual((code, out['state'], out['details'][-1]['scope'], out['details'][-1]['difference']), (2, 'mismatch', 'supply', 800))
            code, out = call('run', self.variant(tax=dict(supply=392800, vat=39280, total=432000)), d, 'sum')
            self.assertEqual((code, out['state'], out['tax']['all_ok']), (0, 'published', False))
            self.assertTrue(any('세액 점검' in x for x in out['report']))
            code, out = call('check', self.variant(tax=dict(supply=1.5)), d, 'shape')
            self.assertEqual((code, out['state']), (2, 'rejected'))

    def test_tax_per_source(self):
        with tempfile.TemporaryDirectory() as d:
            two = [dict(supply=326800, vat=32680, total=359480), dict(supply=66000, vat=6600, total=72600)]
            code, out = call('run', self.variant(tax=two), d, 'two')
            self.assertEqual((code, out['state'], out['tax']['all_ok'], len(out['tax']['checks'])), (0, 'published', True, 6))
            self.assertEqual(sorted({c['source'] for c in out['tax']['checks']}), [1, 2])
            code, out = call('run', self.variant(tax=[None, dict(supply=66500, vat=None, total=None)]), d, 'second')
            self.assertEqual((code, out['state']), (2, 'mismatch'))
            self.assertEqual((out['details'][-1]['scope'], out['details'][-1]['source'], out['details'][-1]['difference']), ('supply', 2, -500))
            code, out = call('check', self.variant(tax=[dict(supply=326800)]), d, 'length')
            self.assertEqual((code, out['state']), (2, 'rejected'))
            code, out = call('run', self.variant(tax=[None, None]), d, 'none')
            self.assertEqual((code, out['state'], out['tax']), (0, 'published', None))

    def test_partial_and_arithmetic(self):
        with tempfile.TemporaryDirectory() as d:
            part = self.variant(expected=None, source_totals=[None, 66000], line_totals=[None, None, None])
            code, out = call('run', part, d, 'part')
            self.assertEqual((code, out['total_check'], out['checked']), (0, 'partial', dict(rows='0/3', sources='1/2', grand=False)))
            spec = {k: v for k, v in BASE.items() if k not in ('line_totals', 'source_totals')}
            spec['expected'] = None
            code, out = call('run', spec, d, 'plain')
            self.assertEqual((code, out['total_check']), (0, 'arithmetic_only'))

    def test_no_overwrite_and_file_name(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(call('run', BASE, d)[0], 0)
            code, out = call('run', BASE, d)
            self.assertEqual((code, out['state']), (2, 'rejected'))
        self.assertEqual(sheet.file_name('12월 비품 · 견적(A/B) #2'), '금액표 12월 비품 견적 A B 2.xlsx')
        self.assertEqual(sheet.file_name('···'), '금액표.xlsx')

if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=0).result
    print(json.dumps(dict(tests=result.testsRun, failures=len(result.failures) + len(result.errors))))
    sys.exit(0 if result.wasSuccessful() else 1)
