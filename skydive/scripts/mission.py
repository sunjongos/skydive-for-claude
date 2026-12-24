"""One pass through local memory, artifact evidence, integrity verification and feedback."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
import zipfile

import coach
import cycle
from flight import require
import rea_review as rr


def assessment(report):
    """Keep inventory, partial coverage, and function evidence distinct."""
    states=[i["analysis"]["status"] for i in report["inputs"]]
    fd=report.get("functions")
    detail={k:len(report["diff"][k]) for k in ("changed","added","removed","moved")} if "diff" in report else None
    level=next(k for k in ("unverified","inventory","partial","complete") if k in states)
    return {"status":level,"inputs":states,"file_changes":detail,
            "fingerprint_changes":len(fd["changed"]) if fd is not None else None,
            "ambiguous":fd["ambiguous"] if fd is not None else None,
            "inspect_positions":[{"before_line":a["line"],"after_line":b["line"]}
                                 for a,b in (fd or {}).get("changed",[])[:5]],
            "runtime_verified":False}


def mission(inputs,out,state,vault=None,topic="Skydive",rea=None,node=None):
    require(len(inputs) in (1,2),"one or two artifacts")
    require(not out.exists() and not out.is_symlink(),"choose a new report folder")
    require(not node or rea,"--node requires --rea")
    require(not state.is_symlink() and state.name.endswith(".cycle.sqlite"),"use a separate *.cycle.sqlite")
    require(out.resolve() not in state.resolve().parents and state.resolve()!=out.resolve(),"separate state")
    protected=[i.resolve(strict=True) for i in inputs]
    if vault:protected.append(vault.resolve(strict=True))
    for dest in (out,state):
        require(all(dest.resolve()!=i and i not in dest.resolve().parents for i in protected),"output overlaps input")
    require(all(not rr.linked(i) for i in inputs),"no links")
    memory=coach.lookup(vault,topic) if vault else None
    prior=coach.advise(state,"rea")
    directives={r["code"] for r in prior["rules"]}
    engine_check="not_needed"
    if "engine" in directives and rea and any(i.is_dir() or i.suffix.lower()==".asar" for i in inputs):
        try:
            # Verify the executable lives outside the user-supplied artifacts before preflight.
            for tool in (rea,node):
                if tool:
                    require(tool.is_absolute() and all(tool.resolve()!=p and p not in tool.resolve().parents for p in protected),
                            "use an independent installation")
            cycle.live(rea,node)
            engine_check="passed"
        except (OSError,ValueError,RuntimeError,TypeError,KeyError):
            engine_check="failed"
    if engine_check=="failed":
        report=rr.review(inputs)
        for item in report["inputs"]:
            item["analysis"]={"status":"unverified","reason":"preflight_failed"}
        if len(inputs)==2:report["functions"]=None
    else:report=rr.review(inputs,rea,node)
    if vault:require(coach.lookup(vault,topic)==memory,"vault links changed during review")
    checksum=rr.save(report,out)
    checked=coach.inspect_report(out,checksum)
    after=coach.advise(state,"rea",checked)
    summary=assessment(report)
    return {"memory":memory,"before":prior,"preflight":engine_check,"result":summary,
            "checksum":checksum,"after":after,"check_changed_lines":bool(
             "coverage" in directives or summary["status"]=="partial")}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs",nargs="+",type=Path)
    for k in ("state","out","vault","rea","node"):
        p.add_argument("--"+k,type=Path,required=k in ("state","out"))
    p.add_argument("--topic",default="Skydive")
    try:
        r=mission(**vars(p.parse_args()))
        print(json.dumps(r,ensure_ascii=False))
        return 2 if r["result"]["status"]=="unverified" else 0
    except (OSError,ValueError,sqlite3.Error,zipfile.BadZipFile,RuntimeError,TypeError,KeyError) as exc:
        print(json.dumps({"error":type(exc).__name__,"reason":str(exc) if isinstance(exc,ValueError) else "check inputs and destination"}),file=sys.stderr)
        return 1

if __name__=="__main__":sys.exit(main())
