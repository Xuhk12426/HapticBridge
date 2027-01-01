"""Single prospective N1 auxiliary; same signed full-band WOLA model/targets.

Not a renderer surrogate equivalence claim. No normalization of input audio,
gain, timing shift or per-hop quiet floor. N1 retains clean music+effects,
not FX only. Original full-band terms are copied exactly for shared forward;
unit tests compare original arithmetic and gradients.
"""
from __future__ import annotations
import torch
from torch.nn import functional as F
import train_expanded_curriculum as old
from n1_mixture_objective_audit import clean_mean_role_errors

BLOCK=240
EPS=1e-8
SCHEMA="HB-N1-TACTILE-ENVELOPE-1"

def envelope(samples):
    if samples.ndim!=3 or samples.shape[1]!=2 or samples.shape[-1]%BLOCK:
        raise ValueError("Expected stereo complete 5ms blocks")
    # Stable differentiable zero exactly zero. Matched epsilon for target
    # and prediction, ≪ source activity floor. Never normalize each hop.
    ms=samples.reshape(samples.shape[0],2,-1,BLOCK).square().mean(-1)
    return (ms+EPS**2).sqrt()-EPS

def tactile_terms(y,target,mix):
    if y.shape!=target.shape or y.shape!=mix.shape:
        raise ValueError("Same aligned scored geometry required")
    pe,te=envelope(y),envelope(target)
    # Existing isolated clean_mean arithmetic: positive whole-score role
    # energy; absent target uses mixture energy. Divide by 240 so numerator
    # (sum block mean-square) shares physical units. No -35 dB per-hop floor.
    clean=target.square().sum((1,2))/BLOCK
    fallback=mix.square().sum((1,2))/BLOCK
    present=clean>0
    denom=torch.where(present,clean,fallback)
    if not bool((torch.isfinite(denom)&(denom>0)).all()):
        raise ValueError("Original clean/mix positive score support required")
    rms=(pe-te).square().sum((1,2))/denom
    # Signed adjacent-hop change with true same-scored history. Both arms
    # exclude first transition; no artificial zero or lookahead.
    diff=((pe[...,1:]-pe[...,:-1])-(te[...,1:]-te[...,:-1])).square().sum((1,2))/denom
    # Absent N1 residual (isolated speech) explicit squared envelope leakage;
    # no extra absent-role derivative penalty.
    physical_rms=torch.where(present,rms,torch.zeros_like(rms))
    physical_delta=torch.where(present,diff,torch.zeros_like(diff))
    nuisance=torch.where(present,torch.zeros_like(rms),rms)
    return physical_rms.mean(),physical_delta.mean(),nuisance.mean()

def terms(head,s,stage="n1"):
    if stage!="n1":raise ValueError("N1 only")
    x=torch.from_numpy(s.mixture[None]);t=old.make_targets(s,stage)
    start,stop=s.score_start,s.score_stop
    if start%240 or stop%240 or x.shape[-1]-stop<511 or not start<stop:raise ValueError('Our score geometry requires aligned true scene context and lookahead')
    if not torch.allclose(x,t.sum(1),rtol=0,atol=1e-7):raise ValueError('Targets do not sum')
    z,sp,w=old.predict(head,x)
    tz=torch.stack([old.analyse(t[:,i]) for i in (0,1)],2)
    frame_start=torch.arange(z.shape[1])*old.HOP-old.PREFIX
    overlap=(torch.minimum(frame_start+old.FRAME,torch.tensor(stop))-torch.maximum(frame_start,torch.tensor(start))).clamp(0,old.FRAME)
    use=(overlap>0)&(frame_start>=0)&(frame_start+old.FRAME<=x.shape[-1])
    if not bool(use.any()):raise ValueError('No scored frames with real context')
    weights=(overlap[use].to(z.real.dtype)/old.FRAME).sqrt()
    a=sp[:,use]*weights[None,:,None,None,None];b=tz[:,use]*weights[None,:,None,None,None]
    mz=z[:,use]*weights[None,:,None,None]
    spec=clean_mean_role_errors(a.transpose(1,2),b.transpose(1,2),mz.abs().square().sum((1,2,3)),(2,3,4)).mean()
    wave=clean_mean_role_errors(w[...,start:stop],t[...,start:stop],x[...,start:stop].square().sum((1,2)),(2,3)).mean()
    over=(F.relu(w[:,1,:,:stop]-old.PCM_MAX)+F.relu(old.PCM_MIN-w[:,1,:,:stop])).square().flatten(1)
    pcm=(over.amax(1)+over.topk(min(64,over.shape[1]),dim=1).values.mean(1)+over.mean(1)).mean()
    aux=tactile_terms(w[:,1,:,start:stop],t[:,1,:,start:stop],x[:,:,start:stop])
    return (spec,wave,pcm),aux

def base_loss(v):return v[0]+v[1]+20*v[2]
def auxiliary_loss(v):return sum(v)
