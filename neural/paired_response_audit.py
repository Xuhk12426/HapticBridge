"""Same-nuisance amplitude/position perturbation evaluation.
A paired strict event can coincidentally match changing interference. Probe
the same source/background at several levels and onsets, report actual
renderer response. Old panels are diagnostics, not tuning or qualification.
"""
import argparse
from pathlib import Path
import numpy as np
from local_guard import atomic,digest,read
from fixture_integrity import zero_shift
from teacher_source_conditioned import CONTEXT,CLIP,CENTER,pcm
from final_mixture_eval import render_frozen_panel,assess,directional_metrics,observable_direction
from semantic_render import run,PROFILE
from evaluate import envelope


def freeze_sweep(source,out,ids=(0,3)):
    source=Path(source);meta=read(source/'cases.json')
    if meta['context']!=digest(source/'context.pcm'):raise ValueError('changed context')
    a=np.fromfile(source/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('float64')/32768
    if (source/'true-stems.pcm').exists():
        p=np.fromfile(source/'true-stems.pcm','<i2').reshape(len(a),3,CONTEXT,2).astype('float64')/32768
        def clean(i):return p[2*i,0]
    else:
        def clean(i):return a[2*i]-a[2*i+1]
    out.mkdir(exist_ok=False,parents=True)
    contexts=[];clean_rows=[];cases=[]
    for i in ids:
        f=clean(i);n=a[2*i+1];row=meta['cases'][i]
        shifts=(0,2400);gains=(0.,.25,.5,1.,1.5)
        varied=[(s,g,zero_shift(f,s)*g) for s in shifts for g in gains]
        peak=max(float(np.max(abs(v))) for s,g,fx in varied for v in (n,fx+n,fx))
        common=min(1.,.94/max(peak,1e-9))
        for shift,gain,fx in varied:
            x,b,r=map(pcm,((fx+n)*common,n*common,fx*common))
            contexts.extend((x,b));clean_rows.extend((r[CENTER:CENTER+CLIP],np.zeros((CLIP,2),'<i2')))
            cases.append(dict(row,level=.1 if gain<.5 else .5,sweep_source=i,sweep_gain=gain,
                              shift_samples=shift,common_gain=common))
    a=np.stack(contexts);a.tofile(out/'context.pcm');a[:,CENTER:CENTER+CLIP].copy().tofile(out/'mixed.pcm');np.stack(clean_rows).tofile(out/'clean.pcm')
    atomic(out/'cases.json',dict(cases=cases,diagnostic=True,parent=digest(source/'cases.json'),
        mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),context=digest(out/'context.pcm')))
    render_frozen_panel(out)

def analyze(root,raw):
    meta=read(root/'cases.json');n=2*len(meta['cases'])
    ref=envelope(root/'clean-reference.raw',n*160).reshape(n,160,2)
    y=envelope(raw,n*160).reshape(n,160,2)
    rows=[];old_dir=correct=resolved=0
    for i,case in enumerate(meta['cases']):
        j=2*i;p=np.maximum(0,y[j]-y[j+1]);r=ref[j];side=case['side']
        rd=observable_direction(r,y[j],y[j+1]);od=directional_metrics(r,y[j],y[j+1])
        resolved+=rd['resolvable'];correct+=rd['correct'];old_dir+=od['direction_correct']
        t=r[:,side];v=p[:,side];threshold=max(1,.2*float(t.max()))
        a=np.flatnonzero(t>=threshold);b=np.flatnonzero(v>=threshold)
        rows.append(dict(source=case['sweep_source'],gain=case['sweep_gain'],shift_samples=case['shift_samples'],
                         ref_norm=float(np.linalg.norm(t)),candidate_contrast_norm=float(np.linalg.norm(v)),
                         lag_ms=int(b[0]-a[0])*5 if len(a) and len(b) else None,
                         zero_pair_exact=bool(np.array_equal(y[j],y[j+1])) if case['sweep_gain']==0 else None,
                         direction=rd))
    violations=[]
    for i in sorted({r['source'] for r in rows}):
        for shift in sorted({r['shift_samples'] for r in rows}):
            a=sorted([r for r in rows if r['source']==i and r['shift_samples']==shift],key=lambda r:r['gain'])
            for x,y in zip(a,a[1:]):
                if y['ref_norm']>x['ref_norm']+1e-7 and y['candidate_contrast_norm']+1e-7<x['candidate_contrast_norm']:
                    violations.append(dict(source=i,shift=shift,lower=x['gain'],upper=y['gain']))
    return dict(rows=rows,monotonicity_violations=violations,direction=dict(resolvable=resolved,
        old_correct=old_dir,observable_correct=correct,observable_accuracy=correct/resolved if resolved else None),
        exact_zero_pairs=sum(r['zero_pair_exact'] is True for r in rows))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    freeze_sweep(a.source,a.out)
    arms={'v2':a.out/'v2.raw','per-band':a.out/'oracle.raw'}
    for name,mode in [('bank','semantic-redistribute'),('adjacent','semantic-adjacent')]:
        dst=a.out/(name+'.raw');run(mode,a.out/'clean.ev',a.out/'observed.ev',dst,PROFILE);arms[name]=dst
    res={k:analyze(a.out,v) for k,v in arms.items()}
    atomic(a.out/'response-audit.json',dict(panel=digest(a.out/'cases.json'),diagnostic_only=True,arms=res))
    print({k:dict(monotonicity_violations=len(v['monotonicity_violations']),direction=v['direction'],zero_pairs=v['exact_zero_pairs']) for k,v in res.items()})
