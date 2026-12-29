"""Single bounded 2x2 diagnostic: early vs terminal, normalized vs scaled.
Same frozen mixture-only features, head/loss, optimizer, family partitions,
steps, target guard and renderer. No tuning after reserved evaluation.
"""
import argparse
from pathlib import Path
from local_guard import atomic,digest,read
from fixture_integrity import panel_sources,require_disjoint_sources
from teacher_mvsep_latent import fit,evaluate,cache

ARMS=(('early','normalized'),('early','scale-adjusted'),('terminal','normalized'),('terminal','scale-adjusted'))

def plan(train,dev,test,out,weights,steps):
    identities=[panel_sources(read(p/'cases.json')) for p in (train,dev,test)]
    for a,b in ((0,1),(0,2),(1,2)):require_disjoint_sources(identities[a],identities[b])
    data=dict(train=digest(train/'cases.json'),development=digest(dev/'cases.json'),reserved_evaluation=digest(test/'cases.json'),
        weights=digest(weights),geometry='aligned-v1',channel_policy='duplicate-silent',steps=steps,arms=[list(x) for x in ARMS],
        selection='Freeze each arm on development; if step 0 wins, evaluate final changed checkpoint as a labeled failed-selection diagnostic.',
        target='exact per-band renderer guard',qualification='research only; no production/student activation')
    out.mkdir(exist_ok=True,parents=True)
    f=out/'probe-plan.json'
    if f.exists():
        if read(f)!=data:raise ValueError('probe plan changed')
    else:atomic(f,data)
    return data

def run(train,train_cache,dev,dev_cache,test,test_cache,weights,out,steps,threads):
    plan(train,dev,test,out,weights,steps)
    choices={}
    for stage,scale in ARMS:
        name=stage+'-'+scale;d=out/name
        report=read(d/'train.json')
        if not report or not report.get('completed'):
            # Resume only if a committed checkpoint is present.
            resume=d.exists() and any(d.glob('step-*.pt'))
            if d.exists() and not resume:raise ValueError('unrecorded fit directory')
            fit(train,train_cache/stage,dev,dev_cache/stage,d,steps,threads,feature_scale=scale,resume=resume)
            report=read(d/'train.json')
        step=report['best_step'];file=d/'best.pt';reason='best development score'
        if step==0:
            step=steps;file=d/f'step-{step:04d}.pt';reason='final changed diagnostic; development selected step zero'
        choices[name]=dict(checkpoint=file.name,sha256=digest(file),step=step,reason=reason)
        print(name,'frozen',choices[name],flush=True)
    choice_file=out/'frozen-choices.json'
    if choice_file.exists() and read(choice_file)!=choices:raise ValueError('held-out checkpoint identity changed')
    atomic(choice_file,choices)
    # Build reserved feature cache only after choices are committed.
    cache(test,weights,test_cache,threads,4,'aligned-v1','both','duplicate-silent')
    results={}
    for stage,scale in ARMS:
        name=stage+'-'+scale;d=out/name
        cp=d/choices[name]['checkpoint']
        if digest(cp)!=choices[name]['sha256']:raise ValueError('frozen checkpoint changed')
        dst=out/(name+'-reserved')
        if not (dst/'result.json').exists():evaluate(test,test_cache/stage,cp,dst,threads)
        results[name]=dict(selection=choices[name],result=read(dst/'result.json'))
        atomic(out/'results.json',dict(arms=results,qualified=False))
    return results

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('train','train_cache','dev','dev_cache','test','test_cache','weights','out'):p.add_argument(k,type=Path)
    p.add_argument('--steps',type=int,default=120);p.add_argument('--threads',type=int,default=4);p.add_argument('--plan-only',action='store_true')
    a=p.parse_args()
    if a.plan_only:plan(a.train,a.dev,a.test,a.out,a.weights,a.steps)
    else:run(a.train,a.train_cache,a.dev,a.dev_cache,a.test,a.test_cache,a.weights,a.out,a.steps,a.threads)
