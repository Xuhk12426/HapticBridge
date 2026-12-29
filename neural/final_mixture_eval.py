"""Independently fixed mixed-source renderer panel and paired strict scorer.
Only held-out original source families. Audio and predictions are private.
Run freeze once before candidate inference; never tune against this panel.
"""
import argparse, json, math, os
from pathlib import Path
from collections import Counter
import numpy as np
from scipy.signal import butter,sosfilt,resample_poly
from local_guard import atomic,digest,read
from semantic_train import corpus,decode,N,HOP,FRAMES,RATE
from semantic_render import run, PROFILE, DLL
from evaluate import envelope

SEED=482190;LEVELS=(.5,.1);SAMPLES=N*3

def crop(x,length,start,rng):
    if len(x)<length:x=np.pad(x,(0,length-len(x)))
    offsets=rng.integers(0,max(1,len(x)-length+1),size=8)
    a=[x[i:i+length] for i in offsets]
    z=max(a,key=lambda y:np.mean(y*y)).copy()
    dst=np.zeros(N,dtype=np.float32);dst[start:start+length]=z
    return dst

def uniform_bands(x):
    return sosfilt(butter(4,[250,2500],btype='bandpass',fs=RATE,output='sos'),x).astype(np.float32)
def pcm(x):
    return np.rint(np.clip(resample_poly(x,3,1,axis=0),-1,32767/32768)*32768).astype('<i2')
def strength(x,rms):
    return x*(rms/max(1e-8,float(np.sqrt(np.mean(x*x)))))
def stereo(x,side):
    a=np.zeros((len(x),2),dtype=np.float32);a[:,side]=x
    return a

def freeze(root,folder):
    if (folder/'cases.json').exists():raise ValueError('evaluation panel already frozen')
    rows=[r for r in corpus(root) if r['split']=='validation']
    by={label:sorted([r for r in rows if r['label']==label],key=lambda r:r['sha256']) for label in ('physical','dialogue','music')}
    if any(not k for k in by.values()):raise ValueError('missing held-out role')
    rng=np.random.default_rng(SEED);folder.mkdir(parents=True,exist_ok=True)
    decoded={r['sha256']:decode(r) for r in rows}
    cases=[];mixed=[];clean=[]
    for i,r in enumerate(by['physical']):
        side=i%2
        # Same-family source not permitted by corpus(); source IDs are logged.
        d=by['dialogue'][i%len(by['dialogue'])]
        m=by['music'][(i*3)%len(by['music'])]
        for level in LEVELS:
            for band in ('common','varied'):
                fx=crop(decoded[r['sha256']],3200,3200,rng)
                # Both backgrounds are already active before onset.
                dx=crop(decoded[d['sha256']],9600,1600,rng);mx=crop(decoded[m['sha256']],11200,800,rng)
                if band=='common':fx,dx,mx=map(uniform_bands,(fx,dx,mx))
                if min(np.std(fx),np.std(dx),np.std(mx))<1e-6:continue
                fx=strength(fx,.08*level);dx=strength(dx,.045);mx=strength(mx,.045)
                f=stereo(fx,side);b=stereo(dx+mx,side)
                # Fixed linear gain for clean/mix/control. No independent
                # normalization after mixing; true relative amplitude preserved.
                gain=min(1.,.94/max(1e-8,float(np.abs(f+b).max()),float(np.abs(b).max()),float(np.abs(f).max())))
                a,ref,bg=map(pcm,((f+b)*gain,f*gain,b*gain))
                mixed.extend([a,bg]);clean.extend([ref,np.zeros_like(ref)])
                cases.append(dict(side=side,level=level,band=band,effect=r['sha256'],speech=d['sha256'],music=m['sha256']))
    if not cases:raise ValueError('empty evaluation panel')
    np.stack(mixed).tofile(folder/'mixed.pcm');np.stack(clean).tofile(folder/'clean.pcm')
    report=dict(seed=SEED,cases=cases,manifest=digest(root/'manifest.jsonl'),mixed=digest(folder/'mixed.pcm'),clean=digest(folder/'clean.pcm'))
    atomic(folder/'cases.json',report)
    render_frozen_panel(folder,oracle=False,score=False)
    print('fixed cases',len(cases),flush=True)

PINNED_RENDER_FILES=('clean-reference.raw','v2.raw','clean.ev','observed.ev')

def render_identity(folder):
    return dict(schema=1,cases=digest(folder/'cases.json'),profile=digest(PROFILE),
                core=digest(DLL.parent/'HapticBridge.Core.dll'),
                renderer=digest(DLL),files={k:digest(folder/k) for k in PINNED_RENDER_FILES})


def verify_render_identity(folder,required=False):
    saved=read(folder/'render-identity.json')
    if saved is None:
        if required:raise ValueError('unbound legacy renderer evidence')
        return None
    if saved!=render_identity(folder):
        raise ValueError('frozen renderer evidence changed')
    return digest(folder/'render-identity.json')


def render_frozen_panel(folder,oracle=True,score=True):
    """One shared actual-renderer path for new panels: bind the clean
    reference, baseline, evidence fields and profile before candidate scoring.
    Never silently regenerate an existing freeze. Historical panels remain
    replayable without retroactively pretending they were pinned.
    """
    folder=Path(folder)
    if any((folder/k).exists() for k in (*PINNED_RENDER_FILES,'render-identity.json','oracle.raw','oracle.json','v2.json')):
        raise ValueError('frozen renderer outputs already exist; use fresh folder')
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:
        run('semantic-reference',folder/(src+'.pcm'),folder/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:
        run('semantic-observe',folder/(src+'.pcm'),folder/(dst+'.ev'),PROFILE)
    atomic(folder/'render-identity.json',render_identity(folder))
    if oracle:run('semantic-render',folder/'clean.ev',folder/'observed.ev',folder/'oracle.raw',PROFILE)
    if score:
        for tag in (('oracle','v2') if oracle else ('v2',)):
            atomic(folder/(tag+'.json'),assess(folder,folder/(tag+'.raw')))


def directional_metrics(reference,output,control):
    """Paired diagnostic, not source separation: contrast is nonlinear.
    Resolve only clean-active frames with >5% lateral dominance. A muted
    prediction is incorrect, not an unmeasurable success. Preserve the
    established dominant-side strict metric; report lateral failure separately.
    """
    contrast=np.maximum(0,output-control)
    peak=np.max(reference,axis=1)
    active=peak>=max(1.,.2*float(peak.max()))
    resolvable=active & (np.min(reference,axis=1)<.95*peak)
    expected=np.argmax(reference,axis=1)
    estimated=np.argmax(contrast,axis=1)
    dominant=np.max(contrast,axis=1)>np.min(contrast,axis=1)*1.05
    hits=resolvable & (estimated==expected) & dominant & (np.max(contrast,axis=1)>=1.)
    n=int(resolvable.sum())
    return dict(direction_frames=n,direction_correct=int(hits.sum()),
                opposite_grip_error_relative=float(np.linalg.norm(contrast[:,1-int(np.argmax(reference.sum(0)))]-reference[:,1-int(np.argmax(reference.sum(0)))])/max(1e-12,np.linalg.norm(reference))))

def observable_direction(reference,output,control):
    """Count amplitude-observable direction separately from historical
    direction-only scoring. A correctly panned one-count vibration must not
    earn detection credit for a large resolvable reference.
    """
    r,o,c=map(np.asarray,(reference,output,control))
    if r.ndim!=2 or r.shape[1]!=2 or r.shape!=o.shape or r.shape!=c.shape or not np.isfinite([r,o,c]).all():
        raise ValueError('invalid directional evidence')
    p=np.maximum(0,o-c);peak=r.max(1)
    active=peak>=max(1.,.2*float(peak.max()));resolved=active&(r.min(1)<.95*peak)
    dominance=p.max(1)>1.05*p.min(1)
    detectable=p.max(1)>=np.maximum(1.,.2*peak)
    correct=resolved&dominance&detectable&(r.argmax(1)==p.argmax(1))
    side=1-r.argmax(1);idx=np.arange(len(r))
    off=p[idx,side]-r[idx,side]
    n=int(resolved.sum())
    return dict(resolvable=n,correct=int(correct.sum()),accuracy=float(correct.sum()/n) if n else None,
        opposite_error_relative=float(np.linalg.norm(off[resolved])/max(1e-12,np.linalg.norm(r[resolved]))) if n else None)


def assess(folder,raw):
    r=read(folder/'cases.json');cases=r['cases'];n=2*len(cases)
    if r['mixed']!=digest(folder/'mixed.pcm') or r['clean']!=digest(folder/'clean.pcm'):raise ValueError('fixture changed')
    pinned=verify_render_identity(folder)
    expected=n*FRAMES*HOP*3*2*2
    if raw.stat().st_size!=expected:raise ValueError(f'invalid output size: {raw.stat().st_size} != {expected}')
    ref=envelope(folder/'clean-reference.raw',n*FRAMES).reshape(n,FRAMES,2)
    v=envelope(raw,n*FRAMES).reshape(n,FRAMES,2);v2=envelope(folder/'v2.raw',n*FRAMES).reshape(n,FRAMES,2)
    results=[]
    for i,c in enumerate(cases):
        side=c['side']; t=ref[2*i,:,side];signal=np.maximum(0,v[2*i,:,side]-v[2*i+1,:,side])
        threshold=max(1,.2*t.max());active=t>=threshold
        if not active.any():continue
        # Same strict clip metrics as direct tactile foundation, with paired
        # nuisance-only render subtracted and off-target contrast checked.
        amp=float(np.linalg.norm(signal[active])/max(1e-12,np.linalg.norm(t[active])))
        cosine=float(np.dot(signal,t)/max(1e-12,np.linalg.norm(signal)*np.linalg.norm(t)))
        hits=np.flatnonzero(signal>=threshold); onset=np.flatnonzero(active)[0]
        lag=None if not len(hits) else int(hits[0]-onset)*5
        leak=float(np.linalg.norm(np.maximum(0,signal[~active]-t[~active]))/max(1e-12,np.linalg.norm(t)))
        kept=.9<=amp<=1.1 and cosine>=.8 and lag is not None and abs(lag)<=5 and leak<=.5
        bg=float(np.sum(v[2*i+1]**2));bgv2=float(np.sum(v2[2*i+1]**2))
        direction=directional_metrics(ref[2*i],v[2*i],v[2*i+1])
        observable=observable_direction(ref[2*i],v[2*i],v[2*i+1])
        baseline_observable=observable_direction(ref[2*i],v2[2*i],v2[2*i+1])
        direction.update(observable_direction_frames=observable['resolvable'],
                         observable_direction_correct=observable['correct'],
                         baseline_observable_direction_correct=baseline_observable['correct'],
                         opposite_frame_error_relative=observable['opposite_error_relative'])
        results.append(dict(c,amp=amp,cosine=cosine,lag_ms=lag,off_ratio=leak,kept=bool(kept),background_energy=bg,baseline_background_energy=bgv2,**direction))
    summary={}
    for level in LEVELS:
        for band in ('common','varied'):
            q=[x for x in results if x['level']==level and x['band']==band]
            expected_count=sum(c['level']==level and c['band']==band for c in cases)
            summary[str(level)+'/'+band]=dict(total=expected_count,measurable=len(q),excluded=expected_count-len(q),retained=sum(x['kept'] for x in q),
                mean_amplitude=float(np.mean([x['amp'] for x in q])) if q else None,
                attenuation_db=float(10*math.log10(max(1e-18,sum(x['baseline_background_energy'] for x in q))/max(1e-18,sum(x['background_energy'] for x in q)))))
    result=dict(cases=digest(folder/'cases.json'),output=digest(raw),summary=summary,rows=results,production_qualified=False)
    if pinned:result['render_identity']=pinned
    return result
def semantic_baseline(folder,checkpoint,tag):
    """Reproduce the prior hard gate from mixture alone on each grip.
    This is a comparison, not a source-conditioned network."""
    import torch
    from semantic_train import Semantic,select_features
    torch.set_num_threads(1)
    state=torch.load(checkpoint,weights_only=True,map_location='cpu')
    model=Semantic();model.load_state_dict(state['model']);model.eval()
    fn=select_features(state['feature_mode'])
    x=np.fromfile(folder/'mixed.pcm','<i2').reshape(-1,SAMPLES,2).astype(np.float32)/32768
    x=resample_poly(x,1,3,axis=1)
    features=np.stack([fn(c[:,ch]) for c in x for ch in (0,1)])
    with torch.no_grad():
        p=torch.cat([model(v) for v in torch.from_numpy(features).split(64)]).sigmoid().numpy()[:,:,0]
    g=(p.reshape(len(x),2,FRAMES).transpose(0,2,1)>=.5).astype(np.float64)
    e=np.fromfile(folder/'observed.ev','<f8').reshape(len(x),FRAMES,128)
    b=e[...,:126].reshape(len(x),FRAMES,18,7)
    old=np.sqrt(np.sum(b[...,:2]**2,axis=-1))
    b[...,:2]*=g[:,:,None,:];b[...,2:4]*=g[:,:,None,:]
    new=np.sqrt(np.sum(b[...,:2]**2,axis=-1))
    b[...,6]*=np.divide(new,old,out=np.zeros_like(new),where=old>0)
    ev=folder/(tag+'.ev');raw=folder/(tag+'.raw')
    e.tofile(ev)
    run('semantic-render',ev,folder/'observed.ev',raw,PROFILE)
    result=assess(folder,raw);result['checkpoint']=digest(checkpoint)
    atomic(folder/(tag+'.json'),result);print(result['summary'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('freeze','score','semantic'));p.add_argument('folder',type=Path);p.add_argument('--root',type=Path);p.add_argument('--raw',type=Path);p.add_argument('--report',type=Path);p.add_argument('--checkpoint',type=Path);p.add_argument('--tag',default='prior-semantic');a=p.parse_args()
    if a.action=='freeze':freeze(a.root.resolve(),a.folder.resolve())
    elif a.action=='semantic':semantic_baseline(a.folder.resolve(),a.checkpoint.resolve(),a.tag)
    else:
        result=assess(a.folder.resolve(),a.raw.resolve());atomic(a.report.resolve(),result);print(result['summary'])
