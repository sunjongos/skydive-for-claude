"""Shared input limits and exclusive output for Skydive 4."""
import os,sys,json,hashlib,re,stat
from pathlib import Path
def need(ok,msg='invalid input'):
    if not ok:raise ValueError(msg)
def local(path):
    raw=os.fspath(path)
    need(not raw.startswith(('\\\\','//')) and '..' not in Path(raw).parts)
    p=Path(raw).absolute()
    need(':' not in str(p)[len(p.anchor):])
    if os.name=='nt':
        import ctypes
        need(len(p.drive)==2 and ctypes.windll.kernel32.GetDriveTypeW(p.anchor)==3)
    for q in reversed([p,*p.parents]):
        if os.path.lexists(q):
            need(not q.is_symlink() and not getattr(q.lstat(),'st_file_attributes',0)&0x1400,'linked or offline path')
    return p
def read(f,cap=2_000_000):
    p=local(f)
    need(p.is_file() and p.stat().st_size<=cap,'missing or oversized file')
    with p.open('rb') as fd:b=fd.read(cap+1)
    need(len(b)<=cap)
    return b
def unique(pairs):
    d=dict(pairs)
    need(len(d)==len(pairs),'duplicate key')
    return d
def load(f):
    return json.loads(read(f).decode('utf-8-sig'),object_pairs_hook=unique)
def digest(b):return hashlib.sha256(b).hexdigest()
def encode(d):return json.dumps(d,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)
def save(f,data,ext):
    p=local(f)
    need(p.suffix.lower()==ext and p.parent.is_dir(),'check output path')
    b=data.encode() if isinstance(data,str) else data
    with p.open('xb') as out:out.write(b)
    need(digest(read(p,max(2000000,len(b))))==digest(b))
    return {'sha256':digest(b),'bytes':len(b)}
def line(x,n=220):
    need(isinstance(x,str) and 0<len(x.strip())<=n and not re.search(r'[\x00-\x1f]|sk-or-|-----BEGIN|Bearer\s+|://\S+:\S+@',x,re.I),'invalid or sensitive field')
    return x.strip()
def settings(root,allowed):
    out={}
    for row in read(local(root)/'.env',150000).decode('utf-8-sig').splitlines():
        key,_,value=row.partition('=')
        if key.strip() in allowed:out[key.strip()]=value.strip().strip("'\"")
    return {k:os.environ.get(k) or out.get(k,'') for k in allowed}
def cli(main):
    try:
        data=main()
        print(encode(data))
        if data.get('ok') is False:raise SystemExit(2)
    except Exception as e:
        print(json.dumps({'ok':False,'error':type(e).__name__,'detail':str(e) if type(e) is ValueError and str(e) in ('linked or offline path','duplicate key','invalid or sensitive field','check output path','missing or oversized file') else 'check input, permissions or service status'}))
        raise SystemExit(2)
