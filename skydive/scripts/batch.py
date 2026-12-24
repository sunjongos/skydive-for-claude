"""Create UTF-8 drafts from CSV using literal {{column}} fields. No evaluation."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from flight import require,digest

def build(source,template):
    for p in (source,template):
        require(p.is_file() and p.stat().st_size<=2_000_000,"inputs must be files up to 2 MB")
    data=csv.reader(io.StringIO(source.read_text(encoding="utf-8-sig"),newline=""),strict=True)
    heads=next(data,[])
    require(heads and len(heads)==len(set(heads)) and all(h.strip() for h in heads),"invalid headers")
    body=template.read_text(encoding="utf-8-sig")
    fields=re.compile(r"\{\{([^{}\r\n]+)\}\}")
    tags=fields.findall(body)
    rest=fields.sub("",body)
    require(tags and "{{" not in rest and "}}" not in rest and set(tags)<=set(heads),"check template fields")
    chunks=[]
    total=0
    for i,row in enumerate(data,1):
        require(i<=500 and len(row)==len(heads),"limit 500 rows; check row "+str(i))
        values=dict(zip(heads,row))
        require(all(values[t].strip() for t in tags),"blank field at row "+str(i))
        require(len(rest)+sum(len(values[t]) for t in tags)<=1_000_000,"draft too large")
        block=fields.sub(lambda m:values[m[1]],body).encode("utf-8")
        total+=len(block)
        require(total<=25_000_000,"batch exceeds 25 MB")
        chunks.append(("draft-%03d.txt"%i,block,hashlib.sha256(block).hexdigest()))
    require(chunks,"no rows")
    return chunks

def process(src,template,out,mode="preview"):
    chunks=build(src,template)
    require(mode in ("preview","create","check","resume"),"unknown mode")
    require(not out.is_symlink() and not getattr(out,"is_junction",lambda:False)(),"invalid output")
    if mode=="create":
        out.mkdir(exist_ok=False)
    if mode in ("check","resume") or (mode=="preview" and out.exists()):
        require(out.is_dir(),"missing directory")
        require({p.name for p in out.iterdir()}<={c[0] for c in chunks},"unexpected files")
    missing=[]
    for name,b,h in chunks:
        path=out/name
        if path.is_symlink() or path.exists():
            require(digest(path)["sha256"]==h,"conflict "+name)
        else:missing.append((name,b,h))
    require(mode!="check" or not missing,"missing drafts")
    if mode in ("create","resume"):
        for name,b,h in missing:
            with (out/name).open("xb") as stream:
                stream.write(b)
            require(digest(out/name)["sha256"]==h,"verification failed "+name)
    return dict(mode=mode,count=len(chunks),matched=len(chunks)-len(missing),
                next_action=("resume" if out.exists() else "create") if mode=="preview" else "check",
                created=len(missing) if mode in ("create","resume") else 0,
                batch_sha256=hashlib.sha256("".join(c[2] for c in chunks).encode()).hexdigest())

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["preview","create","resume","check"])
    for key in ("src","template","out"):p.add_argument(key,type=Path)
    try:print(json.dumps(process(**vars(p.parse_args()))))
    except (OSError,ValueError,csv.Error) as e:
        print(json.dumps({"error":str(e)}),file=sys.stderr)
        sys.exit(2)
