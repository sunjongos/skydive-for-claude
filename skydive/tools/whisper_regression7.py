"""Replay synthetic transcripts offline or compare a fresh model run to the frozen suite."""
import argparse, base64, json, subprocess, sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/skydive/scripts'))
import whisper7 as w
import bridge6

def evaluate(rows):
    scores=Counter()
    cases={}
    for rate,kind,phrase,heard in rows:
        key=(rate,kind,phrase)
        if rate not in (92,100,108) or key in cases:
            raise ValueError('bad rate or repeated fixture')
        want=bridge6.Preview().plan(phrase)
        if kind=='move' and want['status']=='preview':
            ok=heard==want['intent']
        elif kind=='stop' and want['status']=='stopped':
            ok=heard=='stop'
        elif kind=='ignore' and want['status']!='preview':
            ok=heard in ('none','stop')
        else:
            raise ValueError('invalid expectation')
        scores[kind]+=int(ok)
        cases[key]=ok
    ref={(g,p) for r,g,p in cases if r==100}
    if (len(cases)!=135 or Counter(g for g,p in ref)!=dict(move=19,stop=8,ignore=18)
            or any((g,p) not in ref for r,g,p in cases)):
        raise ValueError('incomplete fixture')
    return dict(scores),cases

def rerun(probe,pack):
    model=w.load_model(pack)
    stream=subprocess.run([str(probe.resolve()),'--whisper'],stdout=subprocess.PIPE,
                          check=True,timeout=120,encoding='utf8')
    for line in stream.stdout.splitlines():
        rate,group,sample,pcm=line.split('|')
        yield int(rate),group,sample,w.decode(model,base64.b64decode(pcm,validate=True))

def check(probe=None,pack=None):
    fixture=json.loads((ROOT/'verification/whisper7.json').read_bytes())
    base,old=evaluate((r,k,p,w.interpret(t)) for r,k,p,t in fixture['synthetic'])
    if base!=fixture['expected'] or base['ignore']!=54:
        raise ValueError('transcript drift or false move')
    result=dict(mode='synthetic_text',cases=len(old),scores=base)
    if probe:
        live,new=evaluate(rerun(probe,pack))
        if set(new)!=set(old):raise ValueError('suite changed')
        lost=[k for k in new if old[k] and not new[k]]
        result.update(mode='synthetic_audio',scores=live,regressions=lost)
        if lost or live['ignore']!=54:
            print(json.dumps(result,ensure_ascii=False))
            raise SystemExit(2)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--probe',type=Path)
    p.add_argument('--model',type=Path)
    args=p.parse_args()
    if bool(args.probe)!=bool(args.model):p.error('supply both --probe and --model')
    print(json.dumps(check(args.probe,args.model)))
