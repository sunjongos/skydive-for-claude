"""Local-only workflow feedback and LUCA Wiki -> Raw -> DeepTwin lookup."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

import rea_review as rr
from flight import require,TARGETS

GUIDE={
    "focus":"대상 창과 선택 요소를 입력 직전에 다시 읽고 포커스가 바뀌면 중단한다.",
    "uncertain":"작업 전 완료 증빙을 정한다. 재개 시 저장·전송 결과를 먼저 대조하고 불확실하면 반복하지 않는다.",
    "engine":"대상 분석 전에 합성 샘플로 REA 호환성을 확인한다. 실패하면 파일 정보만 보고한다.",
    "coverage":"함수 지문이 달라진 위치를 직접 대조하고 부분 분석을 전체 동작으로 일반화하지 않는다."
}

def read(root,relative):
    item=root
    for part in Path(relative).parts:
        item=item/part
        require(not rr.linked(item),"vault links not supported")
    require(item.resolve().is_relative_to(root) and item.is_file() and item.stat().st_size<=4*1024*1024,
            "invalid vault document")
    return item.read_text(encoding="utf-8-sig")

def lookup(root,topic):
    require(re.fullmatch(r"[\w][\w .-]{0,79}",topic) and ".." not in topic and
            not re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)",topic),"use a Wiki name")
    require(not rr.linked(root),"vault root is a link")
    root=root.resolve(strict=True)
    page=read(root,"Wiki/"+topic+".md")
    ids=set(re.findall(r"\[\[Memory_(\d{1,10})\]\]",page))
    matrix=read(root,"DeepTwin/CEO_Deep_Twin_Master_Matrix.md")
    rules=[]
    for block in re.split(r"(?m)^### Rule #",matrix)[1:]:
        header=re.match(r"(\d{1,10})\s+\[",block)
        source=re.search(r"(?m)^- \*\*원본 메모리\*\*:\s*\[\[Memory_(\d{1,10})\]\]",block)
        if not (header and source and source[1] in ids):continue
        mid=source[1]
        try:raw=read(root,"Raw/Memory_"+mid+".md")
        except FileNotFoundError:continue
        if not raw.startswith("---\n") or not re.search(r"(?m)^id: "+mid+r"\s*$",raw.split("---",2)[1]):continue
        if "[["+topic+"]]" not in raw:continue
        rules.append({"rule":int(header[1]),"memory":int(mid)})
        if len(rules)==5:break
    return {"links":len(ids),"verified_references":rules}

def inspect_ledger(path):
    require(path.suffix==".sqlite" and not rr.linked(path) and path.is_file(),"ledger required")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        rows=db.execute("SELECT rev,at,action,proof,json_extract(body,'$.target'),json_extract(body,'$.state') "
                        "FROM log ORDER BY rev LIMIT 10001").fetchall()
    require(rows and len(rows)<=10000 and rows[0][2]=="init","invalid ledger")
    target=rows[0][4]
    require(target in TARGETS,"invalid target")
    errors=set()
    for i,(rev,at,action,proof,area,state) in enumerate(rows):
        require(i==rev and area==target,"inconsistent ledger")
        if action=="hold" and state=="review":
            if proof=="focus_changed":errors.add("focus")
            if proof=="uncertain":errors.add("uncertain")
        if action=="pause" and state=="review":errors.add("uncertain")
    return target,rr.sha(rr.canonical([target,rows[0][1]])),errors

def inspect_report(path,checksum):
    require(checksum and rr.DIGEST.fullmatch(checksum),"expected checksum required")
    rr.verify(path,checksum)
    report=json.loads((path/"report.json").read_bytes())
    states={i["analysis"]["status"] for i in report["inputs"]}
    require(states and states<={"complete","partial","inventory","unverified"},"unknown status")
    flags=set()
    if "partial" in states:flags.add("coverage")
    if "unverified" in states:flags.add("engine")
    return "rea",checksum,flags

def advise(path,area,event=None):
    require(path.name.endswith(".cycle.sqlite") and not path.is_symlink(),"use *.cycle.sqlite")
    require(area in TARGETS|{"rea"},"unknown area")
    if not event and not path.exists():return {"area":area,"samples":0,"rules":[]}
    with closing(sqlite3.connect(path.resolve().as_uri()+("?mode=rwc" if event else "?mode=ro"),uri=True)) as con:
        con.execute("PRAGMA trusted_schema=OFF")
        if event:
            target,token,flags=event
            require(target==area and rr.DIGEST.fullmatch(token) and set(flags)<=GUIDE.keys(),"invalid event")
            with con:
                con.execute("CREATE TABLE IF NOT EXISTS sk_cases(id INTEGER PRIMARY KEY, area TEXT, token TEXT UNIQUE, flags TEXT)")
                con.execute("INSERT INTO sk_cases(area,token,flags) VALUES(?,?,?) ON CONFLICT(token) DO UPDATE SET flags=excluded.flags",
                            (area,token,json.dumps(sorted(flags))))
                con.execute("DELETE FROM sk_cases WHERE area=? AND id NOT IN (SELECT id FROM sk_cases WHERE area=? ORDER BY id DESC LIMIT 100)",(area,area))
        if not con.execute("SELECT 1 FROM sqlite_schema WHERE name='sk_cases' AND type='table'").fetchone():
            return {"area":area,"samples":0,"rules":[]}
        samples=con.execute("SELECT flags FROM sk_cases WHERE area=? ORDER BY id DESC LIMIT 20",(area,)).fetchall()
    counts=Counter(k for row in samples for k in set(json.loads(row[0])) if k in GUIDE)
    return {"area":area,"samples":len(samples),"rules":[{"code":key,"count":n,"next":GUIDE[key]}
                for key,n in sorted(counts.items(),key=lambda kv:(-kv[1],kv[0]))]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state",type=Path)
    p.add_argument("--vault",type=Path)
    p.add_argument("--topic",default="Skydive")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--ledger",type=Path)
    g.add_argument("--report",type=Path)
    g.add_argument("--area",choices=sorted(TARGETS|{"rea"}))
    p.add_argument("--expected")
    a=p.parse_args()
    require(bool(a.expected)==bool(a.report),"report requires checksum")
    result={}
    if a.vault:result["vault"]=lookup(a.vault,a.topic)
    if a.ledger or a.report or a.area:
        require(a.state,"--state required")
        event=inspect_ledger(a.ledger) if a.ledger else inspect_report(a.report,a.expected) if a.report else None
        result["feedback"]=advise(a.state,event[0] if event else a.area,event)
    require(result,"choose --vault, --ledger, --report or --area")
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    try:main()
    except (ValueError,sqlite3.Error,OSError,KeyError,TypeError) as e:
        print(json.dumps({"error":type(e).__name__}),file=sys.stderr)
        sys.exit(2)
