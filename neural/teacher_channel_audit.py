"""Diagnostic controlled comparison of true native stereo vs duplicated mono.
Use identical frozen audio. A zero opposite grip does not imply the model
should receive a duplicated waveform; measure, do not assume.
"""
import argparse
from pathlib import Path
import numpy as np,torch
from local_guard import digest,read,atomic
from teacher_source_conditioned import (load_mvsep,separate_mvsep_stereo,
    separate_mvsep_batch,candidates,score_wave,CLIP,CONTEXT,CENTER)
from teacher_learning_gate import summarize

def audit(panel,weights,out,threads):
    torch.set_num_threads(threads);torch.manual_seed(772202)
    model=load_mvsep(weights);meta=read(panel/'cases.json')
    if meta['context']!=digest(panel/'context.pcm') or meta['mixed']!=digest(panel/'mixed.pcm'):raise ValueError('changed panel')
    x=np.fromfile(panel/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    mix=x[:,CENTER:CENTER+CLIP]
    active=np.abs(x).max(1)>0
    if np.any(active.sum(1)>1):raise ValueError('channel audit requires hard-panned or silent clips')
    out.mkdir(exist_ok=False,parents=True)
    s_native=[];s_dupe=[]
    for k in range(0,len(x),2):
        a=x[k:k+2];nat=separate_mvsep_stereo(model,a)
        dupe=np.zeros_like(nat)
        indices=[(i,j) for i in range(len(a)) for j in (0,1) if np.max(abs(a[i,:,j]))>1e-7]
        if indices:
            waves=[a[i,:,j] for i,j in indices]
            pred=separate_mvsep_batch(model,waves)
            for (i,j),p in zip(indices,pred):dupe[i,:,:,j]=p
        s_native.append(nat[:,:,CENTER:CENTER+CLIP]);s_dupe.append(dupe[:,:,CENTER:CENTER+CLIP])
    arms={'true-stereo':np.concatenate(s_native),'duplicated-active':np.concatenate(s_dupe)}
    reports={}
    for name,stems in arms.items():
        folder=out/name;folder.mkdir()
        results={}
        for kind,v in candidates(mix,stems).items():
            result=score_wave(panel,folder,kind,v)
            r=read(folder/(kind+'.json'))
            results[kind]=dict(summary=result,pcm=r.get('candidate_pcm'),rows=r['rows'])
            print(name,kind,result['all'],flush=True)
        reports[name]=results
    native=arms['true-stereo'];dupe=arms['duplicated-active']
    atomic(out/'audit.json',dict(panel=digest(panel/'cases.json'),weights=digest(weights),diagnostic_only=True,
        v2=summarize(read(panel/'v2.json')),arms=reports,
        relative_stem_difference=float(np.linalg.norm(native-dupe)/max(1e-12,np.linalg.norm(native)))))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel',type=Path);p.add_argument('weights',type=Path);p.add_argument('out',type=Path);p.add_argument('--threads',type=int,default=4);a=p.parse_args();audit(a.panel,a.weights,a.out,a.threads)
