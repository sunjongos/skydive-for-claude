"""Source-labelled, single-page Korean brief. Output has no script or external fonts."""
from safe4 import *
import html,argparse
CSS="""*{box-sizing:border-box}body{margin:0;background:#f5f4ee;color:#152d32;font:16px/1.65 'Malgun Gothic',sans-serif;word-break:keep-all;overflow-wrap:anywhere}main{max-width:1060px;margin:auto;padding:48px 5%}header{border-top:5px solid #133f41;padding:19px 0 26px}nav,footer,small{font-size:13px;color:#425e61}nav{display:flex;justify-content:space-between;font-weight:700;letter-spacing:.11em}h1{font-size:clamp(30px,5vw,54px);line-height:1.22;letter-spacing:-.055em;margin:36px 0 14px}p{margin:6px 0}header p{font-size:19px;max-width:48em}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:15px;margin:12px 0 25px}article{background:white;padding:23px;border-radius:12px;border:1px solid #d9dfd8;display:flex;flex-direction:column;align-items:flex-start}h2{font-size:20px;line-height:1.45;margin:17px 0 9px}strong{font-size:33px;line-height:1.2;color:#00685e;letter-spacing:-.04em}span{font-weight:700;color:#13615a;background:#dff3eb;border-radius:4px;padding:3px 9px;font-size:13px}.pending span{color:#884312;background:#ffedd5}.idea span{color:#46418a;background:#ebe9ff}article p{flex:1;padding:8px 0 14px}small{border-top:1px solid #d8e4e0;width:100%;padding-top:12px}aside{background:#133f41;color:#fff;padding:22px 25px;border-radius:12px}aside b{color:#8ce3c6}footer{margin:23px 0}details{padding:10px 0;width:100%}summary{cursor:pointer;color:#19645d;font-weight:bold}@media print{main{padding:12px}article{break-inside:avoid}details>*{display:block}body{print-color-adjust:exact}}"""
def esc(s,n=180):
    return html.escape(line(s,n))
def render(d):
    need(set(d)=={'title','lead','cards','next','date'} and isinstance(d['cards'],list) and 1<=len(d['cards'])<=12)
    from datetime import date
    date.fromisoformat(d['date'])
    title=esc(d['title'],90)
    cards=[]
    tags={'fact':('확인','fact'),'pending':('확인 필요','pending'),'idea':('제안','idea')}
    for i,c in enumerate(d['cards'],1):
        need(set(c)<={'type','title','text','source','metric','more'})
        label,cl=tags[c['type']]
        metric='<strong>'+esc(c['metric'],40)+'</strong>' if 'metric' in c else ''
        more='<details><summary>자세히 보기</summary><p>'+esc(c['more'],600)+'</p></details>' if 'more' in c else ''
        cards.append(f'<article class="{cl}"><span>{i:02d} &nbsp; {label}</span><h2>{esc(c["title"],65)}</h2>{metric}<p>{esc(c["text"],350)}</p>{more}<small>근거 &nbsp; {esc(c["source"],120)}</small></article>')
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:"><title>{title}</title><style>{CSS}</style></head>
<body><main><header><nav>SKYDIVE &nbsp; / &nbsp; 04 <time>{d["date"]}</time></nav><h1>{title}</h1><p>{esc(d["lead"],250)}</p></header>
<section>{''.join(cards)}</section><aside><b>다음 행동</b><p>{esc(d["next"],250)}</p></aside><footer>SKYDIVE 4.0 &nbsp; · &nbsp; 로컬 브리핑 &nbsp; · &nbsp; 표기된 근거는 제공된 자료 기준입니다.</footer></main></body></html>"""
def main():
    p=argparse.ArgumentParser()
    p.add_argument('input')
    p.add_argument('output')
    a=p.parse_args()
    return save(a.output,render(load(a.input)),'.html')
if __name__=='__main__':cli(main)
