"""Closed-form supervised neural readout of source/mixture features.
No gradient-optimizer failure, no target compression, no kernel novelty
silence. A linear readout is trained on random nonlinear hidden features
with exact linear tactile targets. Research teacher, never deploy.
"""
import argparse
from pathlib import Path
import math
import numpy as np
import torch
from teacher_direct_residual import extract
from teacher_basic_fit import bounds,output,SCALE
from teacher_learning_gate import summarize
from local_guard import atomic,digest,read

def hid(x,proj,bias):
    # Multiscale smooth features; two slopes in the same transform.
    h=x@proj+bias
    return torch.cat((torch.tanh(h),torch.sin(h*2)),1)/math.sqrt(proj.shape[1]*2)

def condition(x,root,semantic):
    if not semantic:return x,None
    s=torch.load(semantic,weights_only=True,map_location='cpu')
    if s['panel']!=digest(root/'cases.json') or s['features'].shape[:2]!=x.shape[:2]:
        raise ValueError('semantic cache identity mismatch')
    return torch.cat((x,s['features'].float()),-1),s['teacher']

def fit(root,phase,out,width,threads,ridge,primal=False,paired=True,active_balanced=False,null_weight=.05,semantic=None):
    torch.set_num_threads(threads);torch.manual_seed(342057)
    x,b,o,t=extract(root,phase);x,teacher=condition(x,root,semantic);shape=x.shape
    scale=o.amax((1,2),keepdim=True).clamp_min(.00005)
    base=torch.sinh(b)*SCALE/scale
    target=t/scale-base
    mask=torch.ones(shape[:2],dtype=torch.bool)
    if not paired:mask[1::2]=False
    a=x[mask];y=target[mask]
    mean=a.mean(0);std=a.std(0).clamp_min(.05)
    proj=torch.randn(a.shape[-1],width)/math.sqrt(a.shape[-1])
    bias=torch.rand(width)*2-1
    # In the broad primal solution balance quiet/strong scenes. The fitted
    # raw linear target remains identical to the bounded clean source.
    weight=(scale/t[(torch.arange(len(t))//2)*2].amax((1,2),keepdim=True).clamp_min(.00005)).clamp(1,16).square()
    if active_balanced:
        peak=t[::2].amax((1,2)).clamp_min(.00005)
        activity=t[::2,...,:18].amax(-1)/peak[:,None]
        # A scene's active target and inactive tail do not get equal total
        # weight. Equalize the target-normalized physical contribution across
        # recordings and explicitly stage the nuisance-control contribution.
        aweight=.015+activity.clamp(0,1).sqrt()
        aweight=aweight/aweight.sum(1,keepdim=True)*shape[1]
        fweight=torch.zeros(*shape[:2],1)
        fweight[::2]=aweight[...,None]*weight[::2]
        fweight[1::2]=null_weight*weight[1::2]
        w=fweight[mask].flatten().sqrt()
    else:
        if paired:weight[1::2]=weight[::2]*.5
        w=weight.expand(*shape[:2],1)[mask].flatten().sqrt()
    aa=((a-mean)/std)
    if primal:
        n=width*2
        gram=torch.zeros(n,n,dtype=torch.float64);rhs=torch.zeros(n,36,dtype=torch.float64)
        for v,q,g in zip(aa.split(512),y.split(512),w.split(512)):
            f=hid(v,proj,bias).double()*g[:,None]
            gram+=f.T@f;rhs+=f.T@(q.double()*g[:,None])
        gram.diagonal().add_(ridge)
        beta=torch.cholesky_solve(rhs,torch.linalg.cholesky(gram))
    else:
        f=hid(aa,proj,bias).double()
        gram=f@f.T;gram.diagonal().add_(ridge)
        beta=f.T@torch.cholesky_solve(y.double(),torch.linalg.cholesky(gram))
    out.mkdir(exist_ok=False,parents=True)
    cp=out/'readout.pt';torch.save(dict(mean=mean,std=std,proj=proj,bias=bias,beta=beta.float(),phase=digest(phase),ridge=ridge,paired=paired,primal=primal,active_balanced=active_balanced,null_weight=null_weight,semantic_teacher=teacher),cp)
    p=predict(cp,x,b,o)
    actual=output(root,p,'readout-'+out.name)
    positive=p.clone();positive[1::2]=0
    diag=output(root,positive,'readout-'+out.name+'-zero-control')
    row=dict(training_frames=len(a),hidden_features=width*2,active_balanced=active_balanced,null_weight=null_weight,semantic_teacher=teacher,relative_error=float((p[::2]-t[::2]).norm()/t[::2].norm().clamp_min(1e-8)),
        renderer=actual,positive_diagnostic=diag,checkpoint=digest(cp),panel=digest(root/'cases.json'),qualified=False)
    atomic(out/'train.json',row);print(row,flush=True)

@torch.no_grad()
def predict(cp,x,b,o):
    s=torch.load(cp,weights_only=True,map_location='cpu');z=((x-s['mean'])/s['std']).reshape(-1,x.shape[-1])
    delta=torch.cat([hid(v,s['proj'],s['bias'])@s['beta'] for v in z.split(512)]).reshape(*x.shape[:2],36)
    scale=o.amax((1,2),keepdim=True).clamp_min(.00005)
    p=bounds((torch.sinh(b)*SCALE+delta*scale).clamp_min(0),o)
    # Training-only numerical audit established 1e-9 removes solver residue
    # without changing the physically measurable reference; not a hardware
    # minimum intensity threshold.
    return torch.where(p<1e-9,0,p)

def evaluate(root,phase,cp,tag,threads,semantic=None):
    torch.set_num_threads(threads)
    s=torch.load(cp,weights_only=True,map_location='cpu')
    if s['phase']!=digest(phase):raise ValueError('phase checkpoint changed')
    x,b,o,t=extract(root,phase);x,teacher=condition(x,root,semantic)
    if s.get('semantic_teacher')!=teacher:raise ValueError('semantic teacher differs')
    p=predict(cp,x,b,o)
    print(output(root,p,tag),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel',type=Path);p.add_argument('phase',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--width',type=int,default=3072);p.add_argument('--threads',type=int,default=4);p.add_argument('--ridge',type=float,default=1e-8)
    p.add_argument('--semantic-cache',type=Path);p.add_argument('--primal',action='store_true');p.add_argument('--active-balanced',action='store_true');p.add_argument('--null-weight',type=float,default=.05);p.add_argument('--positive-only',action='store_true');p.add_argument('--evaluate',type=Path);a=p.parse_args()
    if a.evaluate:evaluate(a.panel.resolve(),a.phase.resolve(),a.evaluate.resolve(),a.out.name,a.threads,a.semantic_cache)
    else:fit(a.panel.resolve(),a.phase.resolve(),a.out.resolve(),a.width,a.threads,a.ridge,a.primal,not a.positive_only,a.active_balanced,a.null_weight,a.semantic_cache)
