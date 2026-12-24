"""A bounded, evidence-only improvement cycle. No automatic mutation of the plugin."""
from safe4 import *
import cycle,research4,argparse,sqlite3,contextlib,datetime
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--state',type=Path,required=True)
    p.add_argument('--data',type=Path,default=Path(__file__).with_name('samples.json'))
    p.add_argument('--rea',type=Path)
    p.add_argument('--node',type=Path)
    a=p.parse_args()
    state=local(a.state)
    evidence=research4.experiment(load(a.data))
    old=cycle.source_id()
    checks=cycle.run(state,a.rea,a.node)
    need(old==cycle.source_id())
    with contextlib.closing(cycle.connect(state)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS sky4_trials(run INTEGER PRIMARY KEY, dataset TEXT, payload TEXT)')
        prev=db.execute('SELECT payload FROM sky4_trials WHERE dataset=? AND run<? ORDER BY run DESC LIMIT 1',(evidence['dataset_sha256'],checks['run'])).fetchone()
        last=json.loads(prev[0])['best'] if prev else evidence['baseline']
        ok=checks['gate']=='pass' and evidence['candidate']>=last and evidence['candidates'][evidence['chosen_on_tune']]['safe']
        result=dict(ok=ok,run=checks['run'],tested=checks['tested'],passed=checks['passed'],gate=checks['gate'],
              failed=checks['failed'],missing=checks['missing'],recovered=checks['recovered'],next_checks=checks['next_checks'],
              source=old,benchmark=evidence,prior_best=last,best=max(last,evidence['candidate']) if ok else last,
              decision='block' if not ok else 'review_improvement' if evidence['candidate']>last else 'retain',rea=checks['rea'])
        db.execute('INSERT INTO sky4_trials VALUES (?,?,?)',(checks['run'],evidence['dataset_sha256'],encode(result)))
        db.commit()
    return result
if __name__=='__main__':cli(main)
