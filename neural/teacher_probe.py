"""Offline trained teacher comparison, source bands and original renderer intact.
No training on held-out panels; no deployment; no audible output modifications.
"""
import argparse, hashlib, json, os, resource,time
from pathlib import Path
import numpy as np,torch
from scipy.signal import resample_poly
from local_guard import atomic,digest,read
from final_mixture_eval import assess,render_frozen_panel,verify_render_identity
from semantic_render import run, PROFILE
from semantic_train import FRAMES
DBS_SHA='3d8205743f2a6f5a6704f5d4104d7cf5bf7bf02dab2fd728da31f4c69225cadb'
DBS_CONFIG='c7f7893323e78f9b99747a13090558a13c4f4b77383a38acb9979709fd04d1d8'
TIGER_SHA='dd1c696e72f6adea0085ef1af640882a8260519ad666422835e387a5b4abdd2a'
HOP48=240;CLIP=FRAMES*HOP48

def subset(src,dst,per_panel):
    """Predetermined hash order, no selection based on renderer/model results."""
    r=read(src/'cases.json');n=len(r['cases'])
    if any(digest(src/(k+'.pcm'))!=r[k] for k in ('mixed','clean')):raise ValueError('source fixture changed')
    verify_render_identity(src)
    groups={}
    for i,c in enumerate(r['cases']):groups.setdefault((c['level'],c['band']),[]).append(i)
    ids=sorted(i for ix in groups.values() for i in sorted(ix,key=lambda j:hashlib.sha256((str(r['cases'][j])+':teacher-20261229').encode()).hexdigest())[:per_panel])
    dst.mkdir(exist_ok=False,parents=True)
    ii=np.array([j for i in ids for j in (2*i,2*i+1)])
    for k in ('mixed','clean'):
        v=np.fromfile(src/(k+'.pcm'),'<i2').reshape(2*n,CLIP,2)
        v[ii].tofile(dst/(k+'.pcm'))
    if 'context' in r:
        if r['context']!=digest(src/'context.pcm'):raise ValueError('source context changed')
        context=np.fromfile(src/'context.pcm','<i2').reshape(2*n,-1,2)
        context[ii].tofile(dst/'context.pcm')
        r['context']=digest(dst/'context.pcm')
    r.update(cases=[r['cases'][i] for i in ids],mixed=digest(dst/'mixed.pcm'),clean=digest(dst/'clean.pcm'),parent=digest(src/'cases.json'),selected_ids=ids)
    atomic(dst/'cases.json',r)
    render_frozen_panel(dst,oracle=False,score=False)
    return dst

def load_model(weights,kind):
    key=DBS_SHA if kind=='dbs' else TIGER_SHA
    if digest(weights/'model.safetensors')!=key:raise ValueError('teacher weights changed')
    if kind=='dbs':
        from dbs.models import DBSTIGER
        if digest(weights/'config.json')!=DBS_CONFIG:raise ValueError('teacher config changed')
        model=DBSTIGER.from_pretrained(str(weights)).eval()
        effect=1
    else:
        if digest(weights/'config.json')!='ba9d2f833bf2f3a5855a35d0ccd11c786f6b92f1a482d84404bc4673edb29b54':raise ValueError('teacher config changed')
        from look2hear.models.tiger_dnr import TIGERDNR
        # Direct SFX-head forward, not the costly 12s wrapper; experimental short input.
        model=TIGERDNR.from_pretrained(str(weights)).effect.eval()
        # Author wrapper selects effect output index 1.
        effect=1
    return model,effect

@torch.inference_mode()
def separate(model,effect,x,kind,pad=0):
    """Independent channels (valid for hard-panned fixture); preserve actual level."""
    active=np.max(abs(x),axis=0)>0
    output=np.zeros_like(x,dtype=np.float32)
    for ch in np.flatnonzero(active):
        y=resample_poly(x[:,ch],147,160).astype(np.float32)
        factor=max(1e-8,float(abs(y).max()))
        y=y/factor
        if pad:
            total=max(len(y),int(pad*44100));offset=(total-len(y))//2
            data=np.pad(y,(offset,total-len(y)-offset))
        else:offset=0;data=y
        t=torch.from_numpy(data)[None,:]
        z=model(t)
        if isinstance(z,(tuple,list)):z=torch.stack([a.reshape(len(t),-1) for a in z],dim=1)
        z=z.reshape(1,3,-1)
        if not torch.isfinite(z).all():raise ValueError('nonfinite teacher')
        stem=z[0,effect,offset:offset+len(y)].cpu().numpy()*factor
        output[:,ch]=resample_poly(stem,160,147)[:len(x)]
    return output

def evaluate(folder,weights,kind,threads,pad,tag):
    torch.set_num_threads(threads)
    model,effect=load_model(weights,kind)
    x=np.fromfile(folder/'mixed.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    path=folder/(tag+'-effects.pcm');start=time.monotonic();durations=[]
    with path.open('wb') as f:
        for i,v in enumerate(x):
            t=time.monotonic()
            z=separate(model,effect,v,kind,pad)
            np.rint(np.clip(z,-1,32767/32768)*32768).astype('<i2').tofile(f)
            durations.append(time.monotonic()-t)
            if (i+1)%12==0:print(tag,i+1,'/',len(x),'elapsed',round(time.monotonic()-start,2),flush=True)
    teacher_ev=folder/(tag+'.ev');raw=folder/(tag+'.raw')
    run('semantic-observe',path,teacher_ev,PROFILE)
    run('semantic-render',teacher_ev,folder/'observed.ev',raw,PROFILE)
    result=assess(folder,raw);result.update(teacher=kind,weights=digest(weights/'model.safetensors'),parameters=sum(p.numel() for p in model.parameters()),threads=threads,pad_seconds=pad,
        inference_seconds=sum(durations),p50_p95_p99_ms=np.percentile(durations,[50,95,99]).tolist(),peak_rss_kb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    atomic(folder/(tag+'.json'),result);print(result['summary'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('subset');q.add_argument('src',type=Path);q.add_argument('dst',type=Path);q.add_argument('--per-panel',type=int,default=6)
    q=s.add_parser('evaluate');q.add_argument('folder',type=Path);q.add_argument('weights',type=Path);q.add_argument('--kind',choices=('dbs','tiger'),default='dbs');q.add_argument('--threads',type=int,default=4);q.add_argument('--pad-seconds',type=float,default=0);q.add_argument('--tag',default='teacher')
    a=p.parse_args()
    if a.action=='subset':subset(a.src.resolve(),a.dst.resolve(),a.per_panel)
    else:evaluate(a.folder.resolve(),a.weights.resolve(),a.kind,a.threads,a.pad_seconds,a.tag)
