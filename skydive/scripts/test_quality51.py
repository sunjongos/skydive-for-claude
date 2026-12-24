"""Unpublished work must never count as user acceptance. Synthetic input only."""
import json,random,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
import desk5 as d
import field51 as field
from order44 import Order
from live42 import decide
from mobile43 import Session

class Candidate(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)
        self.spec=d.load(d.HERE/'order51-example.json')
        self.out=self.path/'report'
    def go(self):
        j=self.path/'input.json'
        j.write_text(json.dumps(self.spec),encoding='utf8')
        return d.run(j,self.out,with_memory=False,control=self.path/'control')
    def test_additional_speech(self):
        for q in ('지금 여기서 멈추십시오','손을 떼','당장 멈추셔야 해요'):
            self.assertEqual(Order().route('/명령서 '+q,host=True),'stop')
            self.assertEqual(decide(q),'stop')
            self.assertEqual(Session().turn(q,safe=True),'stop')
        self.assertEqual(Order().route('명령서 세 사진 대조',host=True,photos=2),'ask_photo')
        self.assertEqual(Order().route('명령서 정지 버튼 설명해 줘',host=True),'guide')
        self.assertNotEqual(Order().route('명령서 지금 누르지 마',host=True),'pc_task')
        self.assertEqual(decide('지금 누르지 마'),'hold')
        self.assertEqual(Order().route('명령서 스물한 장 비교',photos=2,host=True),'clarify')
    def test_offset_line(self):
        self.spec['rows'][0][2]+=3
        self.spec['rows'][1][2]-=1
        with self.assertRaises(d.Mismatch) as c:self.go()
        self.assertEqual((c.exception.scope,c.exception.indices),('row',[1,2]))
        self.assertFalse(self.out.exists())
    def test_offset_doc(self):
        self.spec.pop('line_totals')
        self.spec['source_totals']=[116001,26399]
        with self.assertRaises(d.Mismatch) as c:self.go()
        self.assertEqual((c.exception.scope,c.exception.indices),('source',[1,2]))
        self.assertFalse(self.out.exists())
    def test_partial_check(self):
        self.spec.update(expected=None,source_totals=[116000,None],line_totals=[86000,None,None,None])
        r=self.go()
        self.assertEqual((r['checked_rows'],r['checked_sources'],r['total_check']),(1,1,'partial'))
    def test_invalid_arrays(self):
        for v in (None,[1],['116000',26400],[116000,True],[116000,26400,0],{}):
            with self.assertRaises(ValueError):d.judge({**self.spec,'source_totals':v})
    def test_seeded_crosscheck(self):
        rng=random.Random(91271)
        for index in range(1000):
            count=rng.randint(1,12)
            rows=[['A',rng.randint(1,1000),rng.randint(0,99999),k+1] for k in range(count)]
            rows+= [['B',rng.randint(1,50),rng.randint(1,90000),rng.randint(1,count)] for _ in range(7)]
            rng.shuffle(rows)
            parts=[int(Decimal(q)*Decimal(p)) for _,q,p,k in rows]
            sums=[sum(n for n,r in zip(parts,rows) if r[-1]==k+1) for k in range(count)]
            s=dict(self.spec,order='명령서 금액표 검산',rows=rows,sources=count,expected=sum(sums),source_totals=sums,line_totals=parts)
            self.assertEqual(d.judge(s)[1],sum(parts))
            key=rng.choice(('line_totals','source_totals'))
            s[key][rng.randrange(len(s[key]))]+=1
            with self.assertRaises(d.Mismatch):d.judge(s)
    def test_field_counts(self):
        directory=self.path/'stats'
        field.init(directory)
        self.assertIsNone(field.summary(directory)['accepted_per_review'])
        ids=[field.record(directory,'delivered',ms) for ms in (120,90,240)]
        field.review(directory,ids[0],'accepted')
        field.review(directory,ids[1],'rework')
        with self.assertRaises(FileExistsError):field.review(directory,ids[0],'accepted')
        blocked=field.record(directory,'mismatch',2)
        with self.assertRaises(ValueError):field.review(directory,blocked,'accepted')
        stats=field.summary(directory)
        self.assertEqual((stats['recorded'],stats['reviewed'],stats['unreviewed']),(4,2,1))
        self.assertEqual(stats['accepted_per_review'],.5)
        self.assertEqual(stats['delivered_ms'],dict(p50=120,p95=240))
    def test_no_payload(self):
        directory=self.path/'stats'
        field.init(directory)
        field.track(directory,lambda:dict(ok=True,secret='SYNTHETIC_PRIVATE_ORIGINAL',workbook='test.xlsx'))
        for f in directory.iterdir():
            for s in ['SYNTHETIC_PRIVATE_ORIGINAL','test.xlsx']:
                self.assertNotIn(s,f.read_text(encoding='utf8'))
        with patch.object(field,'record',side_effect=OSError()):
            r=field.track(directory,lambda:dict(ok=True))
        self.assertTrue(r['ok'])
        self.assertFalse(r['field_recorded'])
if __name__=='__main__':
    result=unittest.main(exit=False).result
    if not result.wasSuccessful():raise SystemExit(1)
    print(json.dumps(dict(tests=result.testsRun,generated_pairs=1000)))
