"""Small, bounded exact-renderer objective ablation.

After input-field surrogate collapse, learn calibration of the existing
source-conditioned estimates using the actual strict paired renderer metric.
This is diagnostic, not a claim of semantic source separation. Search only
training data; freeze one choice, evaluate development exactly once.
"""
import argparse, itertools, time
from pathlib import Path
import torch
from local_guard import atomic,digest,read
from teacher_source_adapter import prepare,render,key
from teacher_learning_gate import summarize,compare

def predict(c,o,choice):
    # Never exceed the observed per-band level, never invent direction.
    # Restoration can recover underestimated estimates only when mixture-only
    # source confidence supports it; independent per-grip and per-band.
    base=c[...,choice['base'],:]
    conf=(base[...,0]/o[...,0].clamp_min(1e-6)).clamp(0,1)
    rise_conf=(base[...,1]/o[...,1].clamp_min(1e-6)).clamp(0,1)
    g=torch.sigmoid((torch.maximum(conf,rise_conf)-choice['threshold'])*12)*choice['restore']
    level=base[...,0]+g*(o[...,0]-base[...,0])
    rise=torch.minimum(base[...,1]+g*choice['rise']*(o[...,1]-base[...,1]),level)
    return torch.stack((level,rise),-1)
def main(train,cache,dev,dcache,out,threads):
    torch.set_num_threads(threads);out.mkdir(exist_ok=False,parents=True)
    _,c,o,_=prepare(train,cache,False);_,vc,vo,_=prepare(dev,dcache,False)
    baseline=summarize(read(train/'v2.json'));rows=[];best=None
    # Factorial design, including a no-restoration control. No development
    # metrics are accessed during fit. Exact renderer measures every proposal.
    options=[dict(base=b,threshold=t,restore=r,rise=1.) for b,t,r in itertools.product((2,3),(.2,.55),(0.,.35,.7))]
    for i,ch in enumerate(options):
        y=predict(c,o,ch);stats=render(train,out,f'train-{i:02d}',y);k=key(stats,baseline)
        row=dict(choice=ch,score=k,metrics=stats);rows.append(row)
        if best is None or k>best[0]:best=(k,ch,i)
        atomic(out/'search.json',dict(rows=rows,best=best,training=digest(train/'cases.json'),production_qualified=False))
        print(i,row,flush=True)
    y=predict(vc,vo,best[1]);s=render(dev,out,'dev-selected',y)
    b=summarize(read(dev/'v2.json'));original=compare(read(dev/'v2.json'),read(out/'dev-selected.json'))
    atomic(out/'result.json',dict(choice=best[1],training_index=best[2],training_score=best[0],dev=s,baseline=b,gate=bool(key(s,b)[0]) and original['credible_learnability'],production_qualified=False))
    print('selected',best,s,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('train','cache','dev','dev_cache','out'):p.add_argument(k,type=Path)
    p.add_argument('--threads',type=int,default=2);a=p.parse_args()
    main(a.train.resolve(),a.cache.resolve(),a.dev.resolve(),a.dev_cache.resolve(),a.out.resolve(),a.threads)
