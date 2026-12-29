"""Long-context native stereo reference separation over actual gameplay.

Short 2.4 s experiments zero-pad most of the pretrained HTDemucs segment.
This diagnostic uses continuous captured acoustic context at the published
model segment duration, without ground-truth identities or role stems as
inference input. Paired nuisance-only streams remain scoring controls, not
an input to prediction of the corresponding mixture.
"""
import argparse,time
from pathlib import Path
import numpy as np
import torch
import soundfile as sf
from scipy.signal import resample_poly
from demucs.apply import apply_model
from local_guard import atomic,digest,read
from teacher_source_conditioned import CONTEXT,CENTER,CLIP,RATE,pcm,load_mvsep,score

@torch.inference_mode()
def main(capture,panel,weights,out,threads):
    torch.set_num_threads(threads)
    info=read(capture/'capture.json');p=read(panel/'cases.json')
    if p['capture']!=info['sha256'] or digest(capture/'stems.flac')!=info['sha256']:raise ValueError('capture identity mismatch')
    a,rate=sf.read(capture/'stems.flac',dtype='float32',always_2d=True);a=a.reshape(-1,4,2)
    if rate!=RATE:raise ValueError('sample rate mismatch')
    # Keep actual mixture recording distinct from nuisance-only controls.
    expected=np.fromfile(panel/'context.pcm','<i2').reshape(-1,CONTEXT,2)
    scales=[]
    for j,c in enumerate(p['cases']):
        k=c['offset'];block=a[k:k+CONTEXT];s=min(1.,.94/max(.001,float(np.abs(block).max())))
        if not np.array_equal(expected[2*j],pcm(block[:,3]*s)) or not np.array_equal(expected[2*j+1],pcm(block[:,1:3].sum(1)*s)):raise ValueError('panel/capture disagrees')
        scales.append(s)
    m=load_mvsep(weights)
    stream=np.stack((a[:,3],a[:,1:3].sum(1)))
    # Never use a discontinuity as genuine context. Segment each valid run,
    # including real short edge runs; no gaps are present in evaluated windows.
    gaps=sorted(info.get('invalid_intervals',[]));regions=[];start=0
    for x,y in gaps:
        if x>start:regions.append((start,x))
        start=max(start,y)
    if start<len(a):regions.append((start,len(a)))
    out.mkdir(exist_ok=False,parents=True);stems=np.zeros((len(expected),3,CLIP,2),'f')
    t=time.monotonic();done=set()
    for begin,end in regions:
        ids=[j for j,c in enumerate(p['cases']) if begin<=c['offset'] and c['offset']+CONTEXT<=end]
        if not ids:continue
        raw=stream[:,begin:end];w=resample_poly(raw,147,160,axis=1).astype('f')
        model_input=torch.from_numpy(w.transpose(0,2,1).copy())
        print('continuous segment',begin,end,'duration',(end-begin)/RATE,'model segment',float(m.segment),flush=True)
        z=apply_model(m,model_input,shifts=0,split=True,overlap=.25,progress=False).numpy()[:,[1,2,0]]
        zz=resample_poly(z,160,147,axis=-1).transpose(0,1,3,2)[:,:,:end-begin]
        for j in ids:
            k=p['cases'][j]['offset']-begin+CENTER
            stems[2*j:2*j+2]=zz[:,:,k:k+CLIP]*scales[j]
            done.add(j)
    if len(done)!=len(p['cases']) or not np.isfinite(stems).all():raise ValueError('uncovered gameplay window')
    np.save(out/'stems.npy',stems)
    atomic(out/'inference.json',dict(kind='mvsep',weights=digest(weights),context_seconds=float(m.segment),native_stereo=True,continuous_capture=True,panel=digest(panel/'cases.json'),isolated=False,stems=digest(out/'stems.npy'),seconds=time.monotonic()-t))
    score(panel,out)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('capture','panel','weights','out'):p.add_argument(k,type=Path)
    p.add_argument('--threads',type=int,default=3);a=p.parse_args()
    main(a.capture.resolve(),a.panel.resolve(),a.weights.resolve(),a.out.resolve(),a.threads)
