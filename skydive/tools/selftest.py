"""Offline self-test for the SKYDIVE Claude Code plugin. Synthetic data only."""
from pathlib import Path
import hashlib, importlib.util, json, os, re, shutil, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'skills/skydive/scripts' if (ROOT / 'skills').is_dir() else ROOT / 'scripts'
SECRET = re.compile(r'sk-or-v1-[a-z0-9]{24,}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY|AIza[\w-]{30}', re.I)

def run(script, *args):
    cmd = [sys.executable, '-B', '-X', 'utf8', str(script), *map(str, args)]
    env = dict(os.environ, PYTHONPATH=str(KIT), PYTHONDONTWRITEBYTECODE='1')
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf8', timeout=300, env=env)
    if r.returncode:
        raise RuntimeError('exit %d' % r.returncode)
    return r.stdout.strip()

def layout():
    manifest = json.loads((ROOT / 'build-manifest.json').read_text(encoding='utf8'))
    changed = [k for k, v in manifest['files'].items()
               if not (ROOT / k).is_file() or hashlib.sha256((ROOT / k).read_bytes()).hexdigest() != v]
    if changed:
        raise RuntimeError('files differ from the build: ' + ', '.join(changed[:5]))
    for f in ROOT.rglob('*'):
        if not f.is_file() or '__pycache__' in f.parts or f.suffix.lower() in {'.png', '.ico'}:
            continue
        text = f.read_bytes().decode('utf-8-sig')
        if SECRET.search(text):
            raise RuntimeError('secret signature in ' + f.name)
        if f.name == 'SKILL.md':
            body = text.replace('\r\n', '\n')
            name = 'skydive' if f.parent == ROOT else f.parent.name
            if not body.startswith('---') or ('name: ' + name + '\n') not in body:
                raise RuntimeError('skill identity ' + f.parent.name)
        if f.suffix == '.md':
            for ref in re.findall(r'\]\(([^ )]+)\)', text):
                if ref.startswith(('https://', 'http://', '#')):
                    continue
                if not (f.parent / ref).resolve().is_file():
                    raise RuntimeError('broken local link in %s: %s' % (f.name, ref))
    return dict(files=len(manifest['files']), version=manifest['version'], upstream=manifest['upstream_commit'])

def main():
    env = dict(python='.'.join(map(str, sys.version_info[:3])),
               openpyxl=bool(importlib.util.find_spec('openpyxl')),
               xlsxwriter=bool(importlib.util.find_spec('xlsxwriter')),
               node=bool(shutil.which('node')))
    out = dict(status='fail', environment=env, passed=[], failed=[], skipped=[])
    if sys.version_info < (3, 11):
        out['failed'].append('python 3.11 or newer')
        return out
    def step(name, fn, needs=()):
        missing = [n for n in needs if not env[n]]
        if missing:
            out['skipped'].append(name + ' (needs ' + ', '.join(missing) + ')')
            return
        try:
            ok = fn()
            (out['passed'] if ok else out['failed']).append(name)
        except Exception as e:  # report the bundle name only; details stay local
            out['failed'].append(name + ': ' + type(e).__name__ + ' ' + str(e)[:120])
    info = {}
    step('layout', lambda: info.update(layout()) or True)
    j = lambda *a: json.loads(run(*a))
    sheets = ('openpyxl', 'xlsxwriter')
    step('fast flight 7.1', lambda: int(run(KIT / 'flight71.py')) >= 34)
    step('viewer commands 7.0', lambda: j(KIT / 'test_bridge6.py') == dict(tests=7, intents=13, phrases=55))
    step('jev routing 7.0', lambda: j(KIT / 'test_jev7.py') == dict(tests=6, aliases=55))
    step('whisper transcript replay', lambda: (lambda r: r['cases'] == 135 and r['scores']['ignore'] == 54)(j(ROOT / 'tools/whisper_regression7.py')))
    step('constitution 5.2', lambda: j(KIT / 'test_memory52.py')['tests'] >= 7)
    step('amount regression 5.1', lambda: (lambda b: b['tested'] == b['passed'] == 1000)(j(KIT / 'bench51.py')), sheets)
    step('amount checks 5.1', lambda: (lambda q: q['tests'] >= 8 and q['generated_pairs'] == 1000)(j(KIT / 'test_quality51.py')), sheets)
    step('sheet task and stop 5.0', lambda: (lambda d: d['tests'] >= 13 and d['stop_routes'] >= 60 and d['negative'] >= 10)(j(KIT / 'test_desk5.py')), sheets)
    step('order 4.4', lambda: int(run(KIT / 'order44.py')) >= 40)
    step('mobile 4.3', lambda: (lambda m: len(m) == 2 and min(m) >= 20)(j(KIT / 'mobile43.py')))
    step('live 4.2', lambda: int(run(KIT / 'live42.py')) >= 34)
    step('routing 4.1', lambda: sum(m['correct'] for m in j(KIT / 'test_acceptance.py')['scores'].values()) == 60)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        step('self-verification cycle', lambda: (lambda r: r['ok'] and r['tested'] >= 109 and r['passed'] == r['tested'])(
            j(KIT / 'evolve4.py', '--state', d / 'check.cycle.sqlite')), sheets)
        def resume():
            job = KIT / 'job-example.json'
            cold = j(KIT / 'runtime4.py', job, d / 'cold', '--no-memory')
            warm = j(KIT / 'runtime4.py', job, d / 'warm', '--no-memory', '--resume', d / 'cold', '--checkpoint', cold['checkpoint'])
            return cold['ok'] and warm['ok'] and list(warm['states'].values()).count('reused') == 7
        step('h-100 resume', resume)
    if (ROOT / 'app/test_sheet.py').is_file():
        step('app amount sheet', lambda: (lambda t: t['tests'] >= 8 and t['failures'] == 0)(j(ROOT / 'app/test_sheet.py')), sheets)
    out.update(info)
    out['status'] = 'pass' if not out['failed'] and not out['skipped'] else 'fail' if out['failed'] else 'partial'
    return out

if __name__ == '__main__':
    result = main()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result['status'] == 'pass' else 2)
