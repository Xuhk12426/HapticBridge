"""Choose offline research checkpoint using reserved development data only."""
import argparse,shutil
from pathlib import Path
from local_guard import atomic,read,digest
from teacher_learning_gate import summarize
def select(dev,records,out,min_step=0):
    base=summarize(read(dev/'v2.json'));candidates=[]
    for folder in records:
        for row in read(folder/'train.json')['curve']:
            step=row['step'];cp=folder/f'step-{step:04d}.pt'
            if not cp.exists() or step<min_step:continue
            metric=row['validation'];a=metric['all'];q=metric['quiet']
            # Balance measured retention, quiet retention, and nuisance
            # reduction; cap suppression at early six-dB target so silence
            # cannot dominate. Use actual development renderer scores only.
            score=min(a['relaxed']/max(1,base['all']['relaxed']),q['relaxed']/max(1,base['quiet']['relaxed']),max(0,min(1,a['attenuation_db']/6)))
            candidates.append(dict(step=step,folder=folder.name,checkpoint=digest(cp),score=score,metrics=metric,path=cp))
    if not candidates:raise ValueError('no checkpoints')
    winner=max(candidates,key=lambda c:(c['score'],c['metrics']['all']['strict'],c['metrics']['quiet']['strict'],-c['step']))
    out.mkdir(exist_ok=False);shutil.copyfile(winner['path'],out/'decoder.pt')
    report=dict(rule='max min(relaxed/V2,quiet-relaxed/V2,clamped attenuation/6); tie strict, quiet strict, earlier step',baseline=base,
        candidate=[{k:v for k,v in c.items() if k!='path'} for c in candidates],selected={k:v for k,v in winner.items() if k!='path'},dev_cache=digest(dev/'cache.json'),min_step=min_step)
    atomic(out/'select.json',report);print(report['selected'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('dev',type=Path);p.add_argument('out',type=Path);p.add_argument('records',type=Path,nargs='+');p.add_argument('--min-step',type=int,default=0);a=p.parse_args();select(a.dev,a.records,a.out,a.min_step)
