"""Adaptive local regression runs. No task text, user paths or tracebacks in the journal."""
import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

from flight import require
import rea_review as rr

HERE=Path(__file__).resolve().parent
MODULES=("test_flight","test_batch","test_rea_review","test_regression","test_cycle","test_mission","test_clinic","test_sky4","test_runtime4","test_acceptance")
REMEDIES={
 "test_acceptance":"한국어 보호 대상과 업무 분류 및 보류 조건을 확인하세요.",
 "test_runtime4":"체크포인트·입력 해시와 선행 작업의 검증 결과를 다시 확인하세요.",
 "test_sky4":"로컬 기억·업무 분류·보고서의 근거와 보호 검사를 확인하세요.",
 "test_clinic":"진료 보호 우선순위와 파일 분석기의 UI 의존성, 원본 보존을 확인하세요.",
 "test_mission":"근거의 무결성과 학습 반영 순서를 확인하세요.",
 "test_flight":"장부 상태와 재개 전 증빙을 다시 확인하세요.",
 "test_batch":"미리보기와 실제 저장 대상의 차이를 확인하세요.",
 "test_rea_review":"플랫폼 파일 규칙과 보고서 무결성을 확인하세요.",
 "test_regression":"REA 입력 해시·결과 형식과 누락 범위를 대조하세요.",
 "test_cycle":"검사 누락, 기록 순서와 근거 연결을 확인하세요.",
 "live":"실제 REA 버전·출력 형식과 예제 함수 지문을 대조하세요."
}

def priority(stats,key):
    bad,total,last=stats.get(key,(0,0,0))
    return (-last,-(bad+1)/(total+2),-bad,key)

def load_tests():
    def walk(t):
        if isinstance(t,unittest.TestSuite):
            for child in t:yield from walk(child)
        else:yield t
    tests={}
    for name in MODULES:
        module=__import__(name)
        require(Path(module.__file__).resolve()==HERE/(name+".py"),"unexpected test module")
        group=list(walk(unittest.defaultTestLoader.loadTestsFromModule(module)))
        require(group,"empty test module")
        for t in group:
            require(t.id() not in tests,"duplicate test")
            tests[t.id()]=t
    return tests

def source_id():
    h=hashlib.sha256()
    for f in sorted(list(HERE.glob("*.json"))+list(HERE.glob("*.py"))+list((HERE.parent/"windows").glob("*.cs"))+list((HERE.parent/"windows").glob("*.ps1"))+[HERE.parent/"SKILL.md",HERE.parent/"references"/"clinic.md"]):
        h.update(f.relative_to(HERE.parent).as_posix().encode()+b"\0"+hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()

def live(engine,node):
    with tempfile.TemporaryDirectory() as t:
        folders=[]
        for name,body in (("before","a+b"),("after","Math.round(a+b)")):
            d=Path(t)/name
            d.mkdir()
            (d/"main.js").write_text("export function total(a,b){return "+body+";}",encoding="utf8")
            folders.append(d)
        report=rr.review(folders,engine,node)
        changes=(report.get("functions") or {}).get("changed",[])
        require(len(changes)==1 and all(f["name"]=="total" for f in changes[0]),"REA comparison")
        saved=Path(t)/"review"
        rr.verify(saved,rr.save(report,saved))
        return dict(version=report["engine"],fingerprints_changed=1,
                    coverage=[x["analysis"]["status"] for x in report["inputs"]])

def history(con):
    return {key:(failed,total,last) for key,failed,total,last in con.execute(
        "SELECT name,failures,trials,last_failed FROM sk_checks")}

def store(con,values,source,rea=None):
    require(values and all(type(v)==bool for v in values.values()),"empty or invalid results")
    con.execute("BEGIN IMMEDIATE")
    try:
        prev=history(con)
        missing={k for k in prev if k not in values and not k.startswith("live.")}
        broken=sorted(k for k,v in values.items() if not v)
        unresolved=bool(prev.get("live.rea",(0,0,0))[2]) if "live.rea" not in values else not values["live.rea"]
        repaired=sorted(k for k,v in values.items() if v and prev.get(k,(0,0,0))[2])
        for k,v in values.items():
            con.execute("""INSERT INTO sk_checks VALUES(?,?,1,?) ON CONFLICT(name) DO UPDATE SET
              failures=failures+excluded.failures,trials=trials+1,last_failed=excluded.last_failed""",
              (k,int(not v),int(not v)))
        stats=history(con)
        result={"source":source,"rea":rea or {"mode":"not_requested"},"tested":len(values),"passed":sum(values.values()),
                "failed":broken,"missing":sorted(missing),"recovered":repaired,
                "gate":"block" if broken or missing or unresolved else "pass","unresolved_live":unresolved,
                "prioritized":[k for k in values if prev.get(k,(0,0,0))[2]],
                "first_checks":list(values)[:10],
                "next_checks":sorted(values,key=lambda k:priority(stats,k))[:10],
                "suggestions":sorted({REMEDIES.get(k.split('.')[0],"누락 검사를 복원하세요.") for k in set(broken)|missing})}
        stamp=datetime.now(timezone.utc).isoformat()
        cur=con.execute("INSERT INTO sk_cycles(at,summary) VALUES(?,?)",(stamp,json.dumps(result,ensure_ascii=False)))
        result["run"]=cur.lastrowid
        con.commit()
        return result
    except Exception:
        con.rollback()
        raise

def connect(path):
    require(path.name.endswith(".cycle.sqlite") and not path.is_symlink(),"use a separate *.cycle.sqlite")
    con=sqlite3.connect(path,timeout=5)
    con.execute("PRAGMA trusted_schema=OFF")
    con.executescript("""CREATE TABLE IF NOT EXISTS sk_checks(name TEXT PRIMARY KEY,failures INTEGER,trials INTEGER,last_failed INTEGER);
    CREATE TABLE IF NOT EXISTS sk_cycles(run INTEGER PRIMARY KEY,at TEXT,summary TEXT);""")
    return con

def run(path,engine=None,node=None):
    require(not node or engine,"--node requires --rea")
    start=source_id()
    tests=load_tests()
    if engine:tests["live.rea"]=None
    with closing(connect(path)) as con:
        stats=history(con)
        values={}
        extra={"mode":"not_requested"}
        for key in sorted(tests,key=lambda k:priority(stats,k)):
            if key=="live.rea":
                try:
                    extra=live(engine,node)
                    values[key]=True
                except Exception as e:
                    values[key]=False
                    extra={"mode":"unverified","reason":type(e).__name__}
            else:
                result=unittest.TestResult()
                tests[key].run(result)
                values[key]=bool(result.testsRun==1 and result.wasSuccessful() and not result.skipped
                                 and not result.expectedFailures)
        require(source_id()==start,"source changed during checks")
        return store(con,values,start,extra)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state",type=Path,required=True)
    p.add_argument("--rea",type=Path)
    p.add_argument("--node",type=Path)
    args=p.parse_args()
    r=run(args.state,args.rea,args.node)
    print(json.dumps(r,ensure_ascii=False))
    return 0 if r["gate"]=="pass" else 1
if __name__=="__main__":sys.exit(main())
