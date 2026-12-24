"""Conservative static HTML bundler, only same-folder styles and images."""
from safe4 import *
from html.parser import HTMLParser
import base64,html,argparse
ALLOWED=set('html head title body main header footer article details summary aside nav section h1 h2 h3 h4 h5 h6 p div span pre code b em i u strong small br hr table caption thead tbody tfoot tr th td ul ol li dl dt dd time blockquote figure figcaption img style meta link'.split())
MAGIC={'png':b'\x89PNG\r\n\x1a\n','jpeg':b'\xff\xd8\xff','gif':b'GIF8','webp':b'RIFF'}
def css(s):
    need(not re.search(r'(?is)[\\<]|@import|@namespace|url\s*\(|image-set|expression|behavior|/\*|javascript|https?:|[\x00-\x08]',s))
    return s
def image_data(b,k):
    need(k in MAGIC and b.startswith(MAGIC[k]) and len(b)<=3_000_000)
    if k=='webp':need(b[8:12]==b'WEBP')
    return 'data:image/'+k+';base64,'+base64.b64encode(b).decode()
class Page(HTMLParser):
    def __init__(self,path):
        super().__init__(convert_charrefs=True)
        self.root=local(path).parent
        self.buf=['<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">']
        self.stack=[]
        self.body=False
        self.closed=False
        self.size=0
        self.assets=0
    def add(self,s):
        self.size+=len(s)
        need(self.size<=12_000_000)
        self.buf.append(s)
    def asset(self,s):
        need(re.fullmatch(r'[a-zA-Z0-9가-힣_][a-zA-Z0-9가-힣_. -]{0,119}',s) and '..' not in s)
        p=local(self.root/s)
        need(p.stat().st_nlink==1 and p.resolve().parent==self.root.resolve())
        self.assets+=1
        need(self.assets<=50)
        return read(p,3000000)
    def handle_starttag(self,t,pairs):
        need(t in ALLOWED and not self.closed)
        a=unique(pairs)
        need(all(k in ('lang','dir','id','class','title','style','role','colspan','rowspan','scope','open','datetime','aria-label') or k in {'img':['alt','src','width','height'],'meta':['charset','name','http-equiv','content'],'link':['href','rel']}.get(t,()) for k in a))
        if t=='meta':
            need('http-equiv' not in a or a['http-equiv'].lower()=='content-security-policy')
            return
        if t in ('html','head'):return
        if t=='body':
            need(not self.body and not self.stack)
            self.body=True
            self.add('</head><body>')
            return
        if t=='link':
            need(a['rel']=='stylesheet' and a['href'].lower().endswith('.css'))
            self.add('<style>'+css(self.asset(a['href']).decode('utf-8-sig'))+'</style>')
            return
        if t=='img':
            s=a['src']
            if s.startswith('data:image/'):
                head,b=s.split(',',1)
                need(head.endswith(';base64'))
                a['src']=image_data(base64.b64decode(b,validate=True),head[11:-7])
            else:
                k=Path(s).suffix[1:].lower()
                need(k in ('jpg','jpeg','png','gif','webp'))
                a['src']=image_data(self.asset(s),'jpeg' if k=='jpg' else k)
        if 'style' in a:css(a['style'])
        need(self.body or t in ('style','title'))
        self.add('<'+t+''.join(' '+k+'="'+html.escape(v or '',quote=True)+'"' for k,v in a.items())+'>')
        if t not in ('img','br','hr'):self.stack.append(t)
    def handle_startendtag(self,t,a):
        need(t in ('img','br','hr','link','meta'))
        self.handle_starttag(t,a)
    def handle_endtag(self,t):
        if t in ('html','head'):return
        if t=='body':
            need(self.body and not self.stack)
            self.closed=True
            return
        need(self.stack and self.stack.pop()==t)
        self.add('</'+t+'>')
    def handle_data(self,s):
        self.add(css(s) if self.stack and self.stack[-1]=='style' else html.escape(s,quote=False))
    def handle_decl(self,d):need(d.lower()=='doctype html')
    def handle_pi(self,d):raise ValueError()
    def finish(self):
        self.close()
        need(self.body and self.closed and not self.stack)
        return ''.join(self.buf)+'</body></html>'
def bundle(path,out):
    p=Page(path)
    p.feed(read(path,12000000).decode('utf-8-sig'))
    return dict(save(out,p.finish(),'.html'),assets=p.assets,network=False)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('input')
    parser.add_argument('output')
    a=parser.parse_args()
    return bundle(a.input,a.output)
if __name__=='__main__':cli(main)
