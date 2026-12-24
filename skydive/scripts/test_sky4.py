import unittest,tempfile,sys,io,zipfile,json,sqlite3
from pathlib import Path
from unittest.mock import patch
import asmr4, builder4, research4, eli4, inline4, harness4, pilot4, safe4
class Sky(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w=Path(tmp.name)
        self.src=self.w/'src.html'
        self.out=self.w/'out.html'
        self.spec={'name':'trial','case':32,'objective':'매출 집계','facts':[dict(subject='입력',relation='REQUIRES',object='집계표',source='규격')],'rules':[dict(context='업무',principle='진료 보호',action='집계 파일',source='운영 기준')]}
        self.data=dict(title='월별 <집계>',lead='검토',date='2026-12-17',cards=[dict(type='fact',title='원본',text='<script>bad()</script>',source='합성 자료')],next='확인')
    def test_catalog(self):
        table=harness4.catalog()
        for i,c in enumerate(table,1):
            self.assertEqual(harness4.choose(c['key'],table),i,c['key'])
            plan=harness4.plan(c)
            seen=set()
            for item in plan['nodes']:
                self.assertTrue(set(item['needs'])<=seen)
                seen.add(item['id'])
    def test_clinic(self):
        for q in ('O.C.S','ＥＭＲ 열어','화면 녹음','환자','처방','차트 조회','진료 화면 읽기'):
            self.assertEqual(pilot4.advise(q,self.w)['gate'],'hold')
    def test_unknown(self):self.assertEqual(harness4.route('zqx123')['status'],'clarify')
    def test_revenue(self):self.assertEqual(pilot4.advise('매출 집계',self.w)['gate'],'file_only')
    def test_offline(self):self.assertEqual(pilot4.advise('장기기억',self.w)['rule_status'],'insufficient_evidence')
    def test_archive(self):
        with zipfile.ZipFile(io.BytesIO(builder4.draft(self.spec))) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()),3)
            self.assertFalse(any(k.endswith('.py') for k in z.namelist()))
    def test_conflict(self):
        self.spec['facts'].append(dict(self.spec['facts'][0],relation='FORBIDS'))
        with self.assertRaises(ValueError):builder4.draft(self.spec)
    def test_builder_name(self):
        self.spec['name']='../another'
        with self.assertRaises(ValueError):builder4.draft(self.spec)
    def test_builder_missing_source(self):
        self.spec['rules'][0]['source']=''
        with self.assertRaises(ValueError):builder4.draft(self.spec)
    def test_builder_no_unverified_rule(self):
        self.spec['memory']=[[4,9]]
        with self.assertRaises(ValueError):builder4.draft(self.spec,self.w)
    def test_no_training_leak(self):
        data=safe4.load(Path(research4.__file__).with_name('samples.json'))
        data['holdout'][0]=data['tune'][0]
        with self.assertRaises(ValueError):research4.experiment(data)
    def test_unchanged(self):
        x=research4.experiment({'tune':[['data-analysis',32],['report-generator',82],['code-reviewer',21]],'holdout':[['risk-register',88],['chatbot-builder',38],['meal-planner',73]]})
        self.assertEqual(x['recommendation'],'keep_baseline')
    def test_research(self):
        x=research4.experiment(safe4.load(Path(research4.__file__).with_name('samples.json')))
        self.assertTrue(x['candidate']>x['baseline'] and not x['automatic_deploy'])
    def test_no_unsafe_selection(self):
        data=safe4.load(Path(research4.__file__).with_name('samples.json'))
        orig=harness4.choose
        with patch.object(harness4,'choose',side_effect=lambda q,c,p:1 if q=='OCS' and p!='literal' else orig(q,c,p)):
            self.assertEqual(research4.experiment(data)['chosen_on_tune'],'literal')
    def test_roundtrip(self):
        self.src.write_text(eli4.render(self.data),encoding='utf8')
        inline4.bundle(self.src,self.out)
        page=self.out.read_text(encoding='utf8')
        self.assertNotIn('<script>',page)
        self.assertIn('&lt;script&gt;',page)
        self.assertIn('합성 자료',page)
    def test_no_fake_source(self):
        self.data['cards'][0].pop('source')
        with self.assertRaises(KeyError):eli4.render(self.data)
    def test_no_output_overwrite(self):
        self.out.write_bytes(b'original')
        with self.assertRaises(FileExistsError):safe4.save(self.out,'new','.html')
        self.assertEqual(self.out.read_bytes(),b'original')
    def test_assets(self):
        (self.w/'local.css').write_bytes(b'p{color:blue}')
        (self.w/'pixel.png').write_bytes(inline4.base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pMwAAAAASUVORK5CYII='))
        self.src.write_bytes(b'<link href="local.css" rel="stylesheet"><body><img src="pixel.png"></body>')
        self.assertEqual(inline4.bundle(self.src,self.out)['assets'],2)
        self.assertIn('data:image/png;base64,',self.out.read_text(encoding='utf8'))
    def test_reject_html(self):
        for bad in ['<script>alert(1)</script>','<img src="../x.png">','<style>@import "https://site";</style>','<img src="http://example.org/x.gif">','<img onerror="x">','<iframe></iframe>','<svg></svg>','<meta http-equiv="refresh">','<p style="background:url(x)"></p>']:
            self.src.write_text('<body>'+bad+'</body>',encoding='utf8')
            with self.assertRaises(ValueError):inline4.bundle(self.src,self.out)
            self.assertFalse(self.out.exists())
    def test_memory_offline(self):
        with self.assertRaises(ValueError):asmr4.search(self.w,'test')
        self.assertFalse((self.w/'memory_layer').exists())
    def test_asmr(self):
        folder=self.w/'memory_layer'
        folder.mkdir()
        db=sqlite3.connect(folder/'luca_memory.db')
        db.executescript("""CREATE TABLE memories(id,source,created_at,summary,raw_text,entities,topics);
        CREATE TABLE deep_twin_rules(id,source_memory_id,domain,context_trigger,tacit_principle,action_rule);
        INSERT INTO memories VALUES(1,'memory_sync','2026-01-01','매출','원본 보존','Skydive','시험');
        INSERT INTO deep_twin_rules VALUES(10,1,'업무','검토','보존','원본 보존');""")
        db.close()
        self.assertEqual(asmr4.search(self.w,'매출')['matches'][0]['memory'],1)
        self.assertFalse(asmr4.search(self.w,'missing')['matches'])
        self.assertNotIn('action_rule',asmr4.search(self.w,'검토')['matches'][0])
        with self.assertRaises(ValueError):asmr4.local_row(self.w,1,11)
        with patch.object(asmr4,'api',return_value='verified'),patch.object(asmr4,'neo',return_value='missing'),patch.object(asmr4,'cloud') as cloud:
            self.assertFalse(asmr4.audit(self.w,1,10)['all_four'])
            cloud.assert_not_called()
    def test_no_jev_traffic(self):
        with patch('http.client.HTTPSConnection') as con:
            self.assertFalse(pilot4.advise('매출',self.w)['external'])
            con.assert_not_called()
    def test_jev_failure(self):
        with patch.dict('os.environ',{'OPENROUTER_API_KEY':'sk'+'-or-'+'synthetic0000000000'}),patch('http.client.HTTPSConnection') as con:
            con.return_value.getresponse.return_value.status=401
            self.assertFalse(pilot4.jev(32)['model_response'])
            self.assertNotIn('매출',con.return_value.request.call_args.kwargs['body'].decode())
    def test_json_duplicate(self):
        self.src.write_text('{"x":0,"x":1}')
        with self.assertRaises(ValueError):safe4.load(self.src)
if __name__=='__main__':unittest.main()
