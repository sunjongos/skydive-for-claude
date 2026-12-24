"""Skydive 2.0.0 • durable step ledger. Python 3.9+, standard library only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
from datetime import datetime, timezone

KINDS = {"read", "edit", "commit", "file"}
EVENTS = {"url_checked", "view_checked", "value_checked", "test_passed",
          "saved", "receipt_checked", "not_applied", "uncertain", "focus_changed"}
ID = re.compile("[a-z][a-z0-9_-]{0,39}")
TARGETS = {"windows", "cloud", "mac", "browser", "workspace", "connected_app"}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def plan_of(raw):
    require(isinstance(raw, dict) and set(raw)=={"target","steps"}, "target and steps required")
    require(isinstance(raw["target"], str) and raw["target"] in TARGETS, "unknown target")
    steps = raw["steps"]
    require(isinstance(steps, list) and 1 <= len(steps) <= 100, "1..100 steps")
    seen = set()
    for s in steps:
        require(isinstance(s,dict) and set(s)=={"id","kind"}, "invalid step")
        key = s["id"]
        require(isinstance(key,str) and ID.fullmatch(key) and key not in seen, "duplicate or invalid id")
        require(isinstance(s["kind"],str) and s["kind"] in KINDS, "invalid kind")
        seen.add(key)
    return raw

def digest(path):
    p = Path(path)
    st = p.lstat()
    require(stat.S_ISREG(st.st_mode) and not getattr(st,"st_file_attributes",0)&1024, "regular file required")
    require(st.st_size > 0, "empty artifact")
    h = hashlib.sha256()
    with p.open("rb") as f:
        before = os.fstat(f.fileno())
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
        after = os.fstat(f.fileno())
    def stamp(x):
        return (x.st_dev, x.st_ino, x.st_size, x.st_mtime_ns)
    require(stamp(before)==stamp(after)==stamp(p.stat()) and after.st_size, "file changed")
    return {"bytes": after.st_size, "sha256":h.hexdigest()}

def transition(s, action, step=None, proof=None, artifact=None, replacement=None):
    current = s["steps"][len(s["done"])] if len(s["done"]) < len(s["steps"]) else None
    state = s["state"]
    require(current and step == current["id"], "stale or missing step")
    if action == "pause":
        require(state in ("ready","running"), "already stopped")
        s["state"] = "review" if state=="running" else "paused"
    elif action == "resume":
        require(state == "paused", "resolve uncertain effects first")
        s["state"] = "ready"
    elif action == "revise":
        require(state in ("ready","paused"), "finish or reconcile active step first")
        p = plan_of(replacement)
        n = len(s["done"])
        require(p["target"]==s["target"] and p["steps"][:n]==s["steps"][:n]
                and len(p["steps"]) > n, "cannot change target or completed prefix")
        s["steps"] = p["steps"]
    elif action == "begin":
        require(state=="ready", "blocked or already started")
        s["state"]="running"
    elif action in ("hold","reset","finish"):
        require(state in ("running","review"), "step not active")
        if action=="hold":
            require(state=="running" and proof in ("uncertain","focus_changed"), "missing reason")
            s["state"]="review"
        elif action=="reset":
            require(state=="review" and proof=="not_applied", "verify absence first")
            s["state"]="paused"
        else:
            valid = {"read":{"url_checked","view_checked","test_passed"},
                     "edit":{"value_checked","saved","test_passed"},
                     "commit":{"receipt_checked"}, "file":{"saved"}}
            require(proof in valid[current["kind"]], "wrong evidence")
            result = dict(current,proof=proof)
            if current["kind"]=="file":
                require(artifact, "artifact required")
                result.update(digest(artifact))
            s["done"].append(result)
            s["state"]="complete" if len(s["done"])==len(s["steps"]) else "ready"
    else:
        raise ValueError("unknown action")
    return s

def execute(db, action, rev=None, step=None, proof=None, artifact=None, plan=None):
    require(proof is None or proof in EVENTS, "invalid evidence")
    if action=="preview":
        return plan_of(plan)
    require(db, "provide --db")
    path = Path(db)
    require(path.suffix==".sqlite" and not path.is_symlink(), "use a dedicated .sqlite file")
    if action=="init":
        plan_of(plan)
        with path.open("xb"):
            pass
    else:
        require(path.is_file(), "no ledger")
    con = sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True, timeout=3)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        con.execute("BEGIN IMMEDIATE")
        if action=="init":
            con.execute("CREATE TABLE log(rev INTEGER PRIMARY KEY, at TEXT, action TEXT, step TEXT, proof TEXT, body TEXT)")
            s = dict(plan, rev=0, state="ready", done=[])
        else:
            row = con.execute("SELECT body FROM log ORDER BY rev DESC LIMIT 1").fetchone()
            require(row, "no checkpoint")
            s=json.loads(row[0])
            plan_of({"steps":s["steps"],"target":s["target"]})
            if action=="status":
                return s
            if action=="history":
                return con.execute("SELECT rev,at,action,step,proof FROM log ORDER BY rev").fetchall()
            if action=="check":
                hit=next((i for i in s["done"] if i["id"]==step and i["kind"]=="file"),None)
                require(hit and artifact, "no completed artifact")
                now = digest(artifact)
                require(now["sha256"]==hit["sha256"], "artifact drift")
                return {"id":step,"match":True,**now}
            require(rev==s["rev"], "revision conflict; read status")
            transition(s,action,step,proof,artifact,plan)
            s["rev"]+=1
        s["next"] = s["steps"][len(s["done"])] if s["state"]!="complete" else None
        con.execute("INSERT INTO log VALUES(?,?,?,?,?,?)",(s["rev"],datetime.now(timezone.utc).isoformat(),
                    action,step,proof,json.dumps(s,sort_keys=True)))
        con.commit()
        return s
    finally:
        con.close()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices="preview init begin pause resume hold reset finish status revise history check".split())
    for field in ("db","plan","step","proof","artifact"):
        ap.add_argument("--"+field)
    ap.add_argument("--rev",type=int)
    args=vars(ap.parse_args())
    try:
        if args["plan"]:
            args["plan"]=json.loads(Path(args["plan"]).read_text(encoding="utf-8-sig"))
        print(json.dumps(execute(**args),ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError) as exc:
        print(json.dumps({"error":str(exc)},ensure_ascii=True),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    sys.exit(main())
