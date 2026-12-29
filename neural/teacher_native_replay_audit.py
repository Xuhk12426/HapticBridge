"""Reproduce frozen native-stereo estimates on exact saved source pairs."""
import argparse
from pathlib import Path
import numpy as np,torch
from teacher_source_conditioned import load_mvsep,separate_mvsep_stereo,CONTEXT,CLIP,CENTER
from local_guard import read,digest,atomic
from root_cause_audit import estimator_error

def audit(panel,cache,weights,out,threads):
    torch.set_num_threads(threads);torch.manual_seed(772202)
    m=load_mvsep(weights)
    info=read(cache/'inference.json');meta=read(panel/'cases.json')
    if (info['stems']!=digest(cache/'stems.npy') or info['panel']!=digest(panel/'cases.json')
        or info['weights']!=digest(weights) or not info.get('native_stereo') or info['context_seconds']!=2.4
        or info.get('isolated') or meta['context']!=digest(panel/'context.pcm')
        or meta['clean']!=digest(panel/'clean.pcm')):
        raise ValueError('incompatible original native-stereo replay')
    st=np.load(cache/'stems.npy',mmap_mode='r',allow_pickle=False)
    x=np.fromfile(panel/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    ref=np.fromfile(panel/'clean.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    rows=[]
    for i,r in enumerate(meta['cases']):
        if r['role']!='dialogue':continue
        j=2*i;y=separate_mvsep_stereo(m,x[j:j+2])[:,:,CENTER:CENTER+CLIP]
        old=st[j:j+2];delta=y-old
        ne=y[:,1]+y[:,2];oe=old[:,1]+old[:,2]
        z=dict(case=i,quiet=r['level']==.1,actual_vs_saved_max=float(abs(delta).max()),
            actual_vs_saved_norm=float(np.linalg.norm(delta)/max(1e-9,np.linalg.norm(old))),
            old=estimator_error(oe[0],oe[1],ref[j],x[j+1,CENTER:CENTER+CLIP]),
            new=estimator_error(ne[0],ne[1],ref[j],x[j+1,CENTER:CENTER+CLIP]))
        rows.append(z);atomic(out,dict(panel=info['panel'],stems=info['stems'],weights=info['weights'],rows=rows))
        print(i,z['actual_vs_saved_norm'],z['old']['contamination_projection'],z['new']['contamination_projection'],flush=True)
    if not rows:raise ValueError('no dialogue cases')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel',type=Path);p.add_argument('cache',type=Path);p.add_argument('weights',type=Path);p.add_argument('out',type=Path);p.add_argument('--threads',type=int,default=4);a=p.parse_args()
    if a.out.exists():raise ValueError('output exists')
    audit(a.panel,a.cache,a.weights,a.out,a.threads)
