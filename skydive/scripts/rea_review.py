"""Read-only artifact inventory and REA comparison. Python 3.9+."""
import argparse
import collections
import hashlib
import html
import json
import os
import re
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path

LIMIT = 512 * 1024 * 1024
MAX_FILES = 20000
MAX_BUNDLE = 80 * 1024 * 1024
DIGEST = re.compile(r"[0-9a-f]{64}")
ARCHIVES = {".zip", ".apk", ".jar", ".aab", ".whl", ".ipa", ".vsix", ".xpi"}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def stream_hash(reader, budget):
    size = 0
    h = hashlib.sha256()
    while True:
        data = reader.read(262144)
        if not data:
            return {"bytes": size, "sha256": h.hexdigest()}
        size += len(data)
        require(size <= budget, "파일 용량 한도 초과")
        h.update(data)

def linked(path):
    return path.is_symlink() or bool(getattr(path.lstat(),"st_file_attributes",0)&1024)

def filehash(path, budget=LIMIT):
    require(not linked(path) and path.is_file(), "일반 파일만 지원합니다")
    with path.open("rb") as f:
        return stream_hash(f, budget)

def check_name(name):
    require(name and len(name) <= 1500 and not re.search(r"[\\:\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", name)
            and all(s not in ("", ".", "..") for s in name.split("/")), "안전하지 않은 경로")

def inventory(path):
    require(not linked(path), "링크는 지원하지 않습니다")
    rows = {}
    left = LIMIT
    if path.is_dir():
        def fail(err):
            raise err
        count = 0
        for root, dirs, names in os.walk(path, onerror=fail):
            count += len(dirs) + len(names)
            require(count <= MAX_FILES, "항목 수 한도 초과")
            for d in dirs:
                require(not linked(Path(root) / d), "링크가 포함된 폴더")
            for name in names:
                f = Path(root) / name
                key = f.relative_to(path).as_posix()
                check_name(key)
                rows[key] = filehash(f, left)
                left -= rows[key]["bytes"]
        kind = "directory"
        digest = sha(canonical(rows))
    else:
        raw = filehash(path)
        digest = raw["sha256"]
        if path.suffix.lower() in ARCHIVES:
            kind = "zip"
            with zipfile.ZipFile(path) as z:
                require(len(z.filelist) <= MAX_FILES, "압축 항목 수 한도 초과")
                seen = set()
                for item in z.infolist():
                    name = item.filename.removesuffix("/")
                    check_name(name)
                    require(name not in seen and item.orig_filename == item.filename, "중복 또는 비정상 이름")
                    seen.add(name)
                    require(not (item.flag_bits & 1) and not stat.S_ISLNK(item.external_attr >> 16),
                            "암호화 또는 링크 항목")
                    if item.is_dir():
                        continue
                    require(item.file_size <= left and item.file_size <= max(1048576, item.compress_size * 200),
                            "압축 해제 한도 초과")
                    with z.open(item) as f:
                        rows[name] = stream_hash(f, left)
                    require(rows[name]["bytes"] == item.file_size, "항목 길이 불일치")
                    left -= item.file_size
        else:
            kind = "file"
            rows["[artifact]"] = raw
    return dict(kind=kind, sha256=digest, files=dict(sorted(rows.items())))

def file_diff(old, new):
    a,b = old["files"],new["files"]
    removed,added = set(a)-set(b),set(b)-set(a)
    moved = []
    def groups(table):
        g = collections.defaultdict(list)
        for p,row in table.items():
            g[row["sha256"]].append(p)
        return g
    left,right = groups(a),groups(b)
    for key in sorted(left.keys() & right.keys()):
        if len(left[key]) == len(right[key]) == 1:
            x,y = left[key][0],right[key][0]
            if x in removed and y in added:
                moved.append([x,y])
                removed.remove(x)
                added.remove(y)
    changed = sorted(k for k in a.keys() & b.keys() if a[k]!=b[k])
    return dict(added=sorted(added), removed=sorted(removed), changed=changed,
                moved=sorted(moved), unchanged=len(a.keys() & b.keys())-len(changed))

def project(bundle, snapshot):
    if bundle.get("operation")=="analyze_javascript_application" and "evidence_format" not in bundle:
        bundle={"evidence_format":2,"records":[bundle]}
    require(bundle["evidence_format"] == 2, "지원하지 않는 근거 형식")
    candidates = [r for r in bundle["records"] if r["operation"]=="analyze_javascript_application"]
    require(len(candidates)==1, "REA 분석 기록이 없거나 중복됩니다")
    r = candidates[0]
    n = r["normalized_result"]
    root = n["root_artifact_sha256"]
    identities=[r["subject"][key]["sha256"] for key in ("digest","identity") if key in r["subject"]]
    require(DIGEST.fullmatch(root) and identities and all(x==root for x in identities)
            and not n["integrity_contradictions"], "REA 근거 불일치")
    if snapshot["kind"] == "file":
        require(root == snapshot["sha256"], "입력 파일 해시 불일치")
    graph = n["semantic_graph"]
    require(graph["root_artifact_sha256"] == root, "그래프 원본 불일치")
    if "application_graph_id" in graph:
        require(graph["application_graph_id"]==n["graph"]["graph_id"],"분석 그래프 연결 오류")
    if snapshot["kind"]=="directory":
        for item in graph["nodes"]:
            if item["kind"] not in ("module","function"):continue
            ident=item["identity"]
            check_name(ident["module_path"])
            require(snapshot["files"].get(ident["module_path"],{}).get("sha256")==ident["artifact_sha256"],
                    "모듈 해시 불일치")
    functions = {item["node_id"]:item for item in graph["nodes"] if item["kind"]=="function"}
    require(len(functions)==sum(i["kind"]=="function" for i in graph["nodes"]),"중복 함수 식별자")
    found = []
    seen = set()
    for fp in graph["fingerprints"]:
        ident = fp["function_node_id"]
        require(ident not in seen, "중복 함수 지문")
        seen.add(ident)
        fn = functions[ident]
        origin = fn["identity"]
        module = origin["module_path"]
        check_name(module)
        if fp["status"]!="complete":
            continue
        require(DIGEST.fullmatch(fp["fingerprint_sha256"]), "함수 지문 형식 오류")
        line = origin["source_range"]["start"]["line"]
        require(isinstance(line,int) and line>0, "위치 정보 오류")
        label = fn.get("properties",{}).get("name")
        if not isinstance(label,str) or not re.fullmatch(r"[\w$.-]{1,120}",label):
            label = ""
        found.append(dict(module=module,name=label,line=line,hash=fp["fingerprint_sha256"],
                          algorithm=fp["algorithm"]))
    st = n["statistics"]
    stats = {k:st[k] for k in ("parsed_javascript_files","skipped_javascript_files","parse_failures","invalid_utf8_files")}
    coverage = graph["coverage"]
    require(all(type(v) is int and v>=0 for v in stats.values()),"잘못된 분석 통계")
    partial = (not stats["parsed_javascript_files"] or n["graph"]["coverage"].get("truncated") or
               coverage["truncated"] or coverage["status"]!="complete" or
               n["graph"]["coverage"]["status"]!="complete" or
               any(stats[k] for k in stats if k!="parsed_javascript_files") or len(found)!=len(functions))
    return dict(status="partial" if partial else "complete", stats=stats, id=r["evidence_id"],
                root=root, graph_status=coverage["status"], omitted=len(functions)-len(found),
                functions=sorted(found,key=lambda x:(x["module"],x["line"],x["hash"])))

def analyze(engine, path, snapshot):
    if not engine or not (path.is_dir() or path.suffix.lower()==".asar"):
        return {"status":"inventory"}
    try:
        with tempfile.TemporaryDirectory() as temp:
            evidence = Path(temp)/"evidence.json"
            prefix=engine if isinstance(engine,list) else [str(engine)]
            args = prefix+["analyze-javascript-application",str(path),"--json"]
            with evidence.open("xb") as dest:
                run = subprocess.run(args, cwd=temp, stdout=dest, shell=False,
                                     stderr=subprocess.DEVNULL, timeout=180, stdin=subprocess.DEVNULL)
            require(run.returncode==0 and evidence.is_file(), "REA 실행 실패")
            require(evidence.stat().st_size<=MAX_BUNDLE,"근거 파일 크기 초과")
            raw = evidence.read_bytes()
            data = project(json.loads(raw),snapshot)
            data["bundle_sha256"] = sha(raw)
            return data
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired,
            AttributeError, RecursionError) as exc:
        return {"status":"unverified","reason":type(exc).__name__}

def function_diff(a,b,delta):
    if not all("functions" in x for x in (a,b)):
        return None
    def index(items, rename):
        table=collections.defaultdict(list)
        for f in items:
            table[(rename.get(f["module"],f["module"]),f["name"])].append(f)
        return table
    old,new=index(a["functions"],dict(delta["moved"])),index(b["functions"],{})
    result=dict(changed=[], only_before=[], only_after=[], matched=0, ambiguous=0)
    for key in sorted(old.keys()|new.keys()):
        left,right=old[key],new[key]
        if not key[1] or len(left)>1 or len(right)>1:
            result["ambiguous"]+=1
        elif not left:
            result["only_after"].append(right[0])
        elif not right:
            result["only_before"].append(left[0])
        elif left[0]["algorithm"]!=right[0]["algorithm"]:
            result["ambiguous"]+=1
        elif left[0]["hash"]!=right[0]["hash"]:
            result["changed"].append([left[0],right[0]])
        else:
            result["matched"]+=1
    return result

def review(paths,engine=None,node=None):
    require(1<=len(paths)<=2 and (engine or not node),"입력과 분석기 조합을 확인하세요")
    require(not any(linked(p) for p in paths),"링크 입력 거부")
    paths=[p.resolve(strict=True) for p in paths]
    version=None
    unavailable=False
    if engine:
        tools=[Path(x) for x in ([node,engine] if node else [engine])]
        for tool in tools:
            require(tool.is_absolute() and all(tool.resolve()!=p and p not in tool.resolve().parents for p in paths),
                    "독립적으로 설치된 REA 경로를 사용하세요")
            if os.name=="nt":
                require(tool.suffix.lower() not in (".cmd",".bat",".ps1"),"Windows에서는 --node와 rea.mjs를 지정하세요")
        if node:require(tools[-1].name=="rea.mjs","REA Node 진입점이 필요합니다")
        engine=[str(t) for t in tools]
        try:
            with tempfile.TemporaryDirectory() as temp:
                raw=subprocess.check_output(engine+["--version"],timeout=15,stderr=subprocess.DEVNULL,
                                            stdin=subprocess.DEVNULL,cwd=temp).decode().strip()
            require(re.fullmatch(r"\d+\.\d+\.\d+",raw),"REA 버전 확인 실패")
            version=raw
        except (OSError,ValueError,subprocess.SubprocessError):
            unavailable=True
    report=dict(schema=1, engine=version, inputs=[])
    for path in paths:
        snapshot=inventory(path)
        snapshot["analysis"]=({"status":"unverified","reason":"engine_unavailable"}
                              if unavailable else analyze(engine,path,snapshot))
        report["inputs"].append(snapshot)
    for path,rec in zip(paths,report["inputs"]):
        require(inventory(path)["sha256"]==rec["sha256"],"분석 중 입력 변경")
    if len(paths)==2:
        a,b=report["inputs"]
        require(a["kind"]==b["kind"],"같은 형식의 두 입력을 선택하세요")
        report["diff"]=file_diff(a,b)
        report["functions"]=function_diff(a["analysis"],b["analysis"],report["diff"])
    return report

def render(r):
    def esc(t):
        return html.escape(str(t))
    def where(f):
        return f'{f["module"]} · {f["line"]}행 · {f["name"] or "이름 미확인"}'
    def block(title,rows):
        if not rows:
            return ""
        return f'<h3>{esc(title)} <b>{len(rows)}</b></h3><ul>'+''.join(
            '<li>'+esc(x)+'</li>' for x in rows[:100])+'</ul>'+(
                '<small>처음 100개만 표시합니다. 전체 내용은 JSON에 있습니다.</small>' if len(rows)>100 else '')
    parts=['''<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Skydive · 정적 분석</title><style>
body{font:16px/1.65 system-ui,sans-serif;background:#f2f4fb;color:#152443;margin:0;overflow-wrap:anywhere;word-break:keep-all}
main{max-width:800px;margin:auto;padding:24px 14px}section,header{background:white;border-radius:20px;padding:22px;margin-bottom:14px}
header{background:#1f2454;color:white}header small{color:#c2c9ff;letter-spacing:.12em}
h1,h2,h3,p{margin:0 0 10px}h1{font-size:26px}h2{font-size:20px}h3{margin-top:16px;font-size:16px}
ul{padding:0;list-style:none;margin:0}li{border-top:1px solid #e7e9f4;padding:8px 0;font-size:14px}
small,code{color:#506081}b{font-size:14px;color:#493cc1;background:#f0efff;padding:2px 7px;border-radius:7px}
code{display:block;white-space:normal;font-size:12px;word-break:break-all}
summary{cursor:pointer;color:#5142bc}aside{padding:12px 14px;background:#fff2d9;color:#704510;border-radius:10px}
</style><main><header><small>SKYDIVE　/　REA</small>''']
    delta = r.get("diff")
    parts.append('<h1>'+('두 버전의 차이' if delta else '빌드 구성 확인')+'</h1>')
    if delta:
        parts.append('<p>변경 %d　추가 %d　제외 %d　이동 후보 %d</p>'%tuple(len(delta[k]) for k in ('changed','added','removed','moved')))
    if delta and any(s['analysis']['status']!='complete' for s in r['inputs']):
        parts.append('<p>파일 기준 집계 · 함수 분석 범위는 아래에서 확인하세요.</p>')
    parts.append('<div>대상 파일을 실행하지 않고 확인한 결과입니다.</div></header>')
    fd=r.get("functions")
    if fd:
        parts.append('<section><h2>함수 구조 비교</h2><p>지문 일치 %d개 · 대응 불명확 %d개</p>'%(fd['matched'],fd['ambiguous']))
        parts.append('<aside>지문은 실행 결과를 보장하지 않습니다. 한쪽에서만 관찰된 함수는 추가·삭제가 확정되지 않았습니다.</aside>')
        parts.append(block('지문 변경',[where(x)+' → '+where(y) for x,y in fd['changed']]))
        for k,title in [('only_before','A에서만 확인'),('only_after','B에서만 확인')]:
            parts.append(block(title,[where(f) for f in fd[k]]))
        parts.append('</section>')
    if delta:
        parts.append('<section><h2>파일 비교</h2><p>동일 경로·동일 내용 %d개</p>'%delta['unchanged'])
        for k,title in [('changed','내용 변경'),('added','B에 추가'),('removed','B에서 제외')]:
            parts.append(block(title,delta[k]))
        parts.append(block('내용이 같은 이동 후보',[x+' → '+y for x,y in delta['moved']]))
        parts.append('</section>')
    modes={'inventory':'파일 목록과 해시만 확인했습니다.','partial':'일부 관계나 함수 정보가 불완전합니다.',
           'complete':'정적 분석 범위에서 완료했습니다.','unverified':'REA 분석을 검증하지 못해 파일 정보만 표시합니다.'}
    for i,s in enumerate(r['inputs']):
        info=s["analysis"]
        parts.append('<section><h2>'+('AB'[i])+' · 파일 '+str(len(s['files']))+'개</h2><aside>'+modes[info["status"]]+'</aside>')
        if 'stats' in info:
            if info['graph_status'] == 'unknown':
                parts.append('<small>REA가 전체 함수 관계의 분석 범위를 확정하지 못했습니다.</small>')
            stat=info['stats']
            parts.append('<p>JS 분석 %d개 · 파싱 실패 %d개 · 건너뜀 %d개 · 지문 미확인 %d개</p>'%(
                stat['parsed_javascript_files'],stat['parse_failures'],stat['skipped_javascript_files'],info['omitted']))
            parts.append('<details><summary>함수별 위치</summary>'+block('확인한 지문',[where(f) for f in info['functions']])+'</details>')
        parts.append('<details><summary>파일 목록 및 근거</summary>SHA-256<code>'+esc(s['sha256'])+'</code>')
        if 'id' in info:
            parts.append('REA '+esc(r['engine'])+'<code>'+esc(info['id'])+'</code>')
        parts.append(block('파일',list(s['files']))+'</details></section>')
    parts.append('<small>폴더 해시는 상대 경로, 길이, 파일별 SHA-256 목록에서 계산합니다. 압축 파일은 원본 바이트와 내부 파일을 구분합니다.</small></main></html>')
    return ''.join(parts).encode()

def save(r,folder):
    body=render(r)
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    for name,data in [('report.json',canonical(r)),('report.html',body)]:
        with (folder/name).open("xb") as f:
            f.write(data)
    sums = {name:sha((folder/name).read_bytes()) for name in ('report.json','report.html')}
    with (folder/'checksums.json').open('xb') as f:
        f.write(canonical(sums))
    return sha(canonical(sums))

def verify(folder,expected=None):
    require(not linked(folder) and not linked(folder/'checksums.json'),"검증 경로에 링크가 있습니다")
    manifest=(folder/'checksums.json').read_bytes()
    if expected is not None:
        require(sha(manifest)==expected,"원래 검증값과 다릅니다")
    require(json.loads(manifest)=={n:filehash(folder/n)["sha256"] for n in ('report.json','report.html')},
            "결과 파일이 변경되었습니다")
    report=json.loads((folder/'report.json').read_bytes())
    require(isinstance(report,dict) and report.get("schema")==1 and
            isinstance(report.get("inputs"),list) and 1<=len(report["inputs"])<=2,"보고서 형식 오류")
    require(render(report)==(folder/'report.html').read_bytes(),"HTML과 분석 결과 불일치")
    return sha(manifest)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("inputs",nargs="*",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--rea",type=Path)
    p.add_argument("--node",type=Path)
    p.add_argument("--verify",type=Path)
    p.add_argument("--expected")
    a=p.parse_args()
    require(not a.node or (a.rea and a.node.is_absolute()),"Node 및 REA의 절대 경로가 필요합니다")
    if a.rea:
        require(a.rea.is_absolute(),"REA는 신뢰하는 설치본의 절대 경로를 지정하세요")
    if a.verify:
        require(not (a.inputs or a.out or a.rea),"검증과 분석을 분리하세요")
        print(verify(a.verify,a.expected))
        return
    require(a.out and len(a.inputs) in (1,2) and not a.expected,"입력 1~2개와 --out 필요")
    require(all(not linked(path) for path in a.inputs),"링크 입력 거부")
    paths=[x.resolve(strict=True) for x in a.inputs]
    out=a.out.resolve()
    require(not out.exists() and not a.out.is_symlink() and all(p not in out.parents for p in paths),
            "입력 폴더 외부의 새 출력 경로가 필요합니다")
    report=review(paths,a.rea,a.node)
    result=verify(out,save(report,out))
    states=[x['analysis']['status'] for x in report['inputs']]
    print(json.dumps(dict(status=states,checksum=result)))
    if 'unverified' in states:
        raise SystemExit(2)

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,subprocess.SubprocessError,KeyError,TypeError,AttributeError) as e:
        raise SystemExit(str(e))
