"""SKYDIVE viewer command compiler and preview-only stdio bridge. No desktop driver."""
import argparse, functools, json, os, re, shutil, subprocess, sys, unicodedata
import cue43
from pathlib import Path
from safe4 import read, load, digest, need, encode
from intent5 import interrupt
from constitution52 import classify
from vendor6.freefall.commands import parse_line, Command
from vendor6.freefall.safety.killswitch import KillSwitch

HERE=Path(__file__).resolve().parent
# Intent, OpenSky input, expected interpretation, Korean aliases. Only literal phrases reach Node.
COMMANDS=(
    ('next','next tab','ctrl+tab','다음|다음 사진|다음 장|다음 이미지'),
    ('previous','previous tab','ctrl+shift+tab','이전|이전 사진|이전 장|앞 사진'),
    ('zoom_in','zoom in','ctrl+=','확대|크게|크게 보기|확대해 줘'),
    ('zoom_out','zoom out','ctrl+-','축소|작게|작게 보기|축소해 줘'),
    ('fit','reset zoom','ctrl+0','원래 크기|화면 맞춤|전체 보기|처음 크기'),
    ('top','scroll to the top','ctrl+home','맨 위로|처음으로|맨 위'),
    ('bottom','scroll to the bottom','ctrl+end','맨 아래로|맨 아래|끝으로'),
    ('up','scroll up',-600,'위로|위로 이동|위로 올려 줘'),
    ('down','scroll down',600,'아래로|아래로 이동|아래로 내려 줘'),
    ('left','press left arrow','left','왼쪽|왼쪽으로'),
    ('right','press right arrow','right','오른쪽|오른쪽으로'),
    ('first_photo','tab 1','ctrl+1','첫 사진|처음 사진|첫 번째 사진'),
    ('last_photo','last tab','ctrl+9','마지막 사진|끝 사진|맨 끝 사진'),
)
def verify_sources():
    base=HERE/'vendor6'
    manifest=load(base/'sources.json')
    need(set(manifest)=={'opensky','freefall'})
    for product,source in manifest.items():
        for path,item in source['files'].items():
            need(digest(read(base/product/path))==item['sha256'],'source drift')

def crosscheck(steps):
    need(type(steps)==list and len(steps)==len(COMMANDS))
    for (_,_,expected,_),step in zip(COMMANDS,steps):
        if type(expected)==int:
            need(step==dict(action='scroll',dy=expected))
            cmd=parse_line('scroll 0 0 0 '+str(expected),width=1,height=1)
            need(isinstance(cmd,Command) and cmd.verb=='scroll' and cmd.args==dict(x=0,y=0,dx=0,dy=expected))
        else:
            need(isinstance(step,dict) and set(step)=={'action','text'} and step['action']=='press')
            chord=step['text'].replace('primary+','ctrl+')
            need(chord==expected)
            cmd=parse_line('press '+chord)
            need(isinstance(cmd,Command) and cmd.verb=='press' and cmd.args['keys']==expected.replace('ctrl','control').split('+'))
    return True

def build():
    verify_sources()
    exe=shutil.which('node')
    need(exe and Path(exe).is_absolute())
    env={key:os.environ[key] for key in ('SystemRoot','WINDIR','TEMP','TMP') if key in os.environ}
    js="""const {shortcut}=require('./vendor6/opensky/shortcuts.js');
    const s=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    process.stdout.write(JSON.stringify(s.map(x=>shortcut(x,'win32'))));"""
    data=json.dumps([x[1] for x in COMMANDS])
    r=subprocess.run([exe,'-e',js],input=data,cwd=HERE,capture_output=True,encoding='utf8',env=env,timeout=8,check=True,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    steps=json.loads(r.stdout)
    crosscheck(steps)
    return dict(version=7,commands=[dict(id=i,aliases=aliases.split('|')+[english],step=step)
                for (i,english,_,aliases),step in zip(COMMANDS,steps)])

def compact(s):
    return re.sub(' +','',unicodedata.normalize('NFKC',s).strip(' .!?').lower())

@functools.lru_cache(maxsize=1)
def catalog():
    verify_sources()
    doc=load(HERE/'viewer6.json')
    need(doc['version']==7)
    crosscheck([entry['step'] for entry in doc['commands']])
    result={}
    for entry,(kind,english,_,aliases) in zip(doc['commands'],COMMANDS):
        need(entry['id']==kind and entry['aliases']==aliases.split('|')+[english])
        for s in entry['aliases']:
            key=compact(s)
            need(key and key not in result)
            result[key]=kind
    return result

class Preview:
    def __init__(self):
        self.stop=KillSwitch()
    def cancel(self):
        self.stop.trigger('user stop')
        return self.answer('stopped')
    def escape(self,now):
        self.stop.on_escape(now)
        return self.answer('stopped' if self.stop.stopped else 'cleared')
    def answer(self,status,intent=None):
        return dict(status=status,intent=intent,scope='skydive_viewer_only',
                    execution='none',screen_read=False,external=False,grants_permission=False)
    def plan(self,text):
        if self.stop.stopped:return self.answer('stopped')
        if type(text)!=str or not text.strip() or len(text)>4096:return self.answer('blocked')
        if interrupt(text) or (not text.isprintable() and any(interrupt(line) for line in text.splitlines())):
            return self.cancel()
        if len(text)>96 or not text.isprintable():return self.answer('blocked')
        key=compact(text)
        candidate=catalog().get(key)
        if not candidate:
            return self.answer('blocked' if classify(text).get('status') not in ('clarify',None) else 'unsupported')
        return self.answer('preview',candidate)

VIEWER=r'Local\SkydiveViewer6'
def offer(plan,name=VIEWER):
    # Distinct from the position guide. The twelfth code also signals a stale receiver.
    ids=[x[0] for x in COMMANDS]
    # Preserve the old stop code and first eleven signals. v6 rejects codes 12/13.
    ids.insert(11,None)
    if plan['status']=='stopped':idx=11
    elif plan['status']=='preview' and plan['intent'] and plan['intent'] in ids:idx=ids.index(plan['intent'])
    else:return dict(plan,delivery='not_sent',ok=False)
    status=cue43.send(cue43.VIEWER_LABELS[idx],name)
    return dict(plan,delivery=status,ok=status=='ack',requires_local_apply=idx!=11)

def server():
    from mcp.server.fastmcp import FastMCP
    m=FastMCP('SKYDIVE viewer preview')
    preview=Preview()
    @m.tool()
    def skydive_preview(phrase:str)->dict:
        """Preview a single navigation phrase in the SKYDIVE viewer. Never capture, act, or send data."""
        return preview.plan(phrase)
    @m.tool()
    def skydive_offer_preview(phrase:str)->dict:
        """Offer a navigation preview to an explicitly enabled local viewer. No action before local confirmation."""
        if preview.stop.stopped:return preview.answer('stopped')
        return offer(preview.plan(phrase))
    @m.tool()
    def skydive_stop_preview()->dict:
        """Stop only this preview session. A new connection is required to resume."""
        return preview.cancel()
    m.run(transport='stdio')

def read_request(stream):
    # Allow a single line terminator. A valid prefix cannot hide more input.
    s=stream.read(4098)
    return s.removesuffix('\n')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['preview','offer','check','compile','stdio'])
    args=p.parse_args()
    if args.mode=='stdio':return server()
    if args.mode=='compile':return print(encode(build()))
    if args.mode=='check':
        need(build()==load(HERE/'viewer6.json'))
        return print(encode(dict(verified=True,intents=len(COMMANDS),phrases=len(catalog()))))
    answer=Preview().plan(read_request(sys.stdin))
    if args.mode=='offer':answer=offer(answer)
    print(encode(answer))
    if answer.get('ok') is False:raise SystemExit(2)
if __name__=='__main__':main()
