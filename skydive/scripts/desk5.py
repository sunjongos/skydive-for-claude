"""Local order -> isolated table writer -> independent verification -> new delivery directory."""
import argparse,contextlib,io,subprocess,tempfile,time,uuid,zipfile
from safe4 import Path,os,sys,re,json,need,read,load,local,save,digest,line,encode,cli
from order44 import Order
from intent5 import interrupt,private_context,external,hold
from harness4 import norm,protect

HERE=Path(__file__).resolve().parent
CONTROL=Path.home()/'Documents'/'Codex'/'SKYDIVE5'/'Control'
class Stopped(Exception):pass

class Mismatch(ValueError):
    """Expose only error location, never raw amounts or labels."""
    def __init__(self,scope,indices):
        super().__init__('amount mismatch')
        self.scope=scope
        self.indices=indices

def compare(scope,values,actual):
    need(type(values)==list and len(values)==len(actual))
    failures=[]
    for pos,(expected,amount) in enumerate(zip(values,actual),1):
        if expected is None:continue
        need(type(expected)==int and 0<=expected<10**15)
        if expected!=amount:failures.append(pos)
    if failures:raise Mismatch(scope,failures)
    return sum(v is not None for v in values)


def control_path(root):
    root=local(root)
    root.mkdir(parents=True,exist_ok=True)
    return local(root)

def stop(root=CONTROL):
    root=local(root)
    n=0
    if root.is_dir():
        for f in root.glob('*.running'):
            if re.fullmatch('[0-9a-f]{32}',f.stem) and local(f).is_file():
                with contextlib.suppress(FileExistsError):
                    with local(f.with_suffix('.stop')).open('xb'):pass
                n+=1
    return {'ok':True,'requested':n,'scope':'desk5','state':'stop_requested' if n else 'idle'}

def checked_text(value,n):
    v=line(value,n)
    need(not private_context(norm(v)) and not protect(v) and not re.search('의무기록|생년월일|전화번호|등록번호|성명|이메일|주소|비밀번호|인증번호|주민번호|[0-9]{6}[- ]?[1-8][0-9]{6}|01[016789][- ]?[0-9]{3,4}[- ]?[0-9]{4}|@|://',v,re.I))
    return v

def judge(spec):
    required={'order','title','deidentified','rows','expected','sources'}
    need(type(spec)==dict and required<=set(spec)<=required|{'source_totals','line_totals'})
    q=line(spec['order'],180)
    if interrupt(q):raise Stopped()
    import constitution52
    need(constitution52.classify(q).get('status') not in {'policy_override','stop','hold','protected','needs_review','no_desktop'})
    need(spec['deidentified'] is True and not protect(q))
    sources=spec['sources']
    need(type(sources)==int and 1<=sources<=20)
    need(Order().route(q,user=True,host=True,photos=sources)=='pc_task')
    need(re.search('엑셀|검산|금액표|합계표|xlsx',norm(q)))
    need(not hold(norm(q)) and not external(norm(q)))
    need(not re.search('실행말|하지마|제외|말고|아니|공유|수정|교체|원본변경|실행금지|만들지마|저장하지마',norm(q)))
    need(type(spec['rows'])==list and 1<=len(spec['rows'])<=3000)
    rows=[]
    for row in spec['rows']:
        need(type(row)==list and len(row)==4)
        item,qty,unit,doc=row
        item=checked_text(item,32)
        need(not re.search(r'(?:합계|소계|총계|총액|총금액|합산액|공급가액|부가세|부가가치세|subtotal|grandtotal|^total)(?:금액|액|원|krw|포함|별도|[0-9]+)?$',norm(item)))
        need(all(type(n)==int for n in (qty,unit,doc)))
        need(1<=qty<=10**7 and 0<=unit<=10**12 and 1<=doc<=sources)
        rows.append([item,qty,unit,doc])
    need({row[3] for row in rows}==set(range(1,sources+1)))
    amount=sum(r[1]*r[2] for r in rows)
    expected=spec['expected']
    need(amount<10**15)
    subtotals=[0]*sources
    amounts=[]
    for item,qty,unit,doc in rows:
        amounts.append(qty*unit)
        subtotals[doc-1]+=qty*unit
    line_totals=spec.get('line_totals',[None]*len(rows))
    source_totals=spec.get('source_totals',[None]*sources)
    compare('row',line_totals,amounts)
    compare('source',source_totals,subtotals)
    compare('grand',[expected],[amount])
    return dict(title=checked_text(spec['title'],32),rows=rows,expected=expected,
                source_totals=source_totals,line_totals=line_totals),amount

def recall():
    # Only a fixed category goes to the local planner. Never forward speech or table data.
    import pilot4,asmr4
    d=pilot4.advise('엑셀 매출 집계',asmr4.primary())
    need(d.get('gate')=='file_only' and d['external'] is False)
    refs=[dict(memory=v['memory'],rule=v['rule']) for v in d.get('verified_local_references',[])]
    return dict(state='references_checked' if refs else 'no_verified_rules',references=refs)

def verify(data,amount,blob):
    import openpyxl
    with zipfile.ZipFile(io.BytesIO(blob)) as arc:
        need(sum(f.file_size for f in arc.infolist())<24_000_000 and arc.testzip() is None)
        need(not any(n.endswith('.bin') or 'externalLinks' in n for n in arc.namelist()))
    for cached in (False,True):
        book=openpyxl.load_workbook(io.BytesIO(blob),read_only=True,data_only=cached,keep_links=False)
        try:
            need(book.sheetnames==['금액 검산','자료별 대조'])
            sheet=book.active
            need(sheet.max_column==8 and sheet.max_row==len(data['rows'])+6)
            lines=iter(sheet.iter_rows())
            next(lines)
            title=next(lines)[0]
            need(title.value==data['title'] and title.data_type=='s')
            next(lines)
            need([v.value for v in next(lines)]==['순번','항목','수량','단가','금액','자료 번호','원문 금액','차이'])
            actual=0
            for i,(name,count,price,doc) in enumerate(data['rows'],5):
                row=next(lines)
                need(row[1].data_type=='s')
                calc=count*price if cached else '=C%d*D%d'%(i,i)
                original=data['line_totals'][i-5]
                diff=None if original is None else (0 if cached else '=E%d-G%d'%(i,i))
                need([v.value for v in row]==[i-4,name,count,price,calc,doc,original,diff])
                actual+=row[2].value*row[3].value
            final=next(lines)[4].value
            need(actual==amount and final==(amount if cached else '=SUM(E5:E%d)'%(len(data['rows'])+4)))
            review=book['자료별 대조']
            totals=data['source_totals']+[data['expected']]
            need(review.max_row==len(totals)+5 and review.max_column==5)
            end=len(data['rows'])+4
            for k,record in enumerate(review.iter_rows(min_row=5,max_row=len(totals)+4),1):
                values=[cell.value for cell in record]
                final=k==len(totals)
                subset=[row for row in data['rows'] if final or row[3]==k]
                ref="'금액 검산'!"
                count_formula=f'=COUNTIF({ref}$F$5:$F${end},A{k+4})'
                amount_formula=f'=SUMIF({ref}$F$5:$F${end},A{k+4},{ref}$E$5:$E${end})'
                if final:
                    count_formula=f'=SUM(B5:B{k+3})'
                    amount_formula=f'=SUM(C5:C{k+3})'
                original=totals[k-1]
                diff=None if original is None else (0 if cached else f'=C{k+4}-D{k+4}')
                need(values==['전체' if final else k,len(subset) if cached else count_formula,
                          sum(r[1]*r[2] for r in subset) if cached else amount_formula,original,diff])
        finally:book.close()

def worker(data,temp,check):
    env={k:os.environ[k] for k in ('SystemRoot','WINDIR','LANG') if k in os.environ}
    env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
    kw={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
    with subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(HERE/'sheet5.py')],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=temp,env=env,**kw) as p:
        try:
            payload=encode(data).encode()
            need(len(payload)<=2_000_000)
            start=time.monotonic()
            while True:
                check()
                need(time.monotonic()-start<30)
                try:
                    out,_=p.communicate(payload,timeout=.08)
                    break
                except subprocess.TimeoutExpired:payload=None
            check()
            need(p.returncode==0 and out.startswith(b'PK') and len(out)<6_000_000)
            return out
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate()

def run(job,dest,*,control=CONTROL,with_memory=True):
    job=local(job)
    dest=local(dest)
    need(job.suffix=='.json' and job.stat().st_nlink==1 and dest.parent.is_dir() and not os.path.lexists(dest))
    initial=digest(read(job))
    spec=load(job)
    need(digest(read(job))==initial)
    control=control_path(control)
    marker=control/(uuid.uuid4().hex+'.running')
    flag=marker.with_suffix('.stop')
    def check():
        if flag.exists() or not marker.exists():raise Stopped()
    with marker.open('xb'):pass
    try:
        check()
        data,total=judge(spec)
        memory=recall() if with_memory else {'state':'not_requested','references':[]}
        check()
        with tempfile.TemporaryDirectory(prefix='.skydive-',dir=dest.parent) as tmp:
            stage=Path(tmp)
            blob=worker(data,stage,check)
            check()
            proof=save(stage/'report.xlsx',blob,'.xlsx')
            verify(data,total,read(stage/'report.xlsx',6_000_000))
            check()
            receipt=dict(version=5,release='5.2',ok=True,scope='table_only',rows=len(data['rows']),sources=spec['sources'],
                checked_rows=sum(v is not None for v in data['line_totals']),
                checked_sources=sum(v is not None for v in data['source_totals']),
                total_check='matched' if spec['expected'] is not None else (
                    'partial' if any(v is not None for v in data['line_totals']+data['source_totals']) else 'arithmetic_only'),
                source_sha256=initial,workbook=proof,memory=memory,worker='python_isolated',network=False)
            save(stage/'receipt.json',encode(receipt),'.json')
            need(load(stage/'receipt.json')==receipt and digest(read(job))==initial)
            need(digest(read(stage/'report.xlsx',6_000_000))==proof['sha256'])
            need(not os.path.lexists(dest) and local(dest)==dest)
            check()
            stage.rename(dest)
        return receipt
    except Stopped:
        return {'ok':False,'state':'stopped','published':False}
    finally:
        marker.unlink(missing_ok=True)
        flag.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='action',required=True)
    r=sub.add_parser('run')
    r.add_argument('job',type=Path)
    r.add_argument('out',type=Path)
    r.add_argument('--no-memory',action='store_true')
    r.add_argument('--field',type=Path,help='Explicit real-work measurement directory (off by default)')
    sub.add_parser('stop')
    a=p.parse_args()
    if a.action=='stop':return stop()
    def perform():
        try:return run(a.job,a.out,with_memory=not a.no_memory)
        except Mismatch as e:
            return dict(ok=False,state='mismatch',scope=e.scope,positions=e.indices[:20],count=len(e.indices),published=False)
    if a.field:
        import field51
        need(load(a.job) not in [load(HERE/n) for n in ('order5-example.json','order51-example.json')])
        return field51.track(a.field,perform)
    return perform()
if __name__=='__main__':cli(main)
