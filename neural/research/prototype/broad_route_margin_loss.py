"""Source/time-aware differentiable ordinary-broad-route margin diagnostics.

Retains existing exact finite causal Band.Step and Flux semantics. Extends the
previous RMS/flux observation companion with exact smoothed covariance,
directness-weighted low/body levels, and threshold-specific *auxiliary*
undercross / excess-cross terms. Not a renderer, waveform loss replacement,
global pan constraint, or production gate. Clean branch eligibility comes from
the independently obtained actual clean renderer observer. Treat fine splits,
local hard-side routing and high-detail output separately; do not claim a
binary active-output prediction from this proxy.
"""
from __future__ import annotations

import math
import numpy as np
import torch
from torch import nn
from n1_renderer_observation_loss import BLOCK, impulse, flux_levels

THRESHOLD = .008


class BroadRouteObservation(nn.Module):
    """[B,2,L], finite actual context from reset, -> [B,hops,4,7] observer
    fields plus direct-weighted levels. No PCM requantization in predictions;
    quantize only a known clean evaluation input to compare actual observer.
    """
    def __init__(self, length, dtype=torch.float64):
        super().__init__()
        if length <= 0 or length % BLOCK:
            raise ValueError("Complete 5ms blocks required")
        self.length = length
        self.nfft = 1 << (2*length-2).bit_length()
        self.register_buffer("response", torch.fft.rfft(impulse(length)[:4].to(dtype),n=self.nfft),persistent=False)

    def forward(self,value):
        if value.ndim != 3 or value.shape[1:] != (2,self.length) or not value.is_floating_point():
            raise ValueError("Expected floating stereo full-context input")
        v=value.to(self.response.real.dtype)
        x=torch.fft.rfft(v,n=self.nfft)
        filtered=torch.fft.irfft(x[:,None,:,:]*self.response[None,:,None,:],n=self.nfft)[...,:self.length]
        blocks=filtered.reshape(value.shape[0],4,2,self.length//BLOCK,BLOCK).permute(0,3,1,2,4)
        side=torch.linalg.vector_norm(blocks,dim=-1)/math.sqrt(480)
        energy=torch.linalg.vector_norm(blocks.flatten(-2),dim=-1)/math.sqrt(480)
        flux=flux_levels(torch.cat((side,energy[...,None]),dim=-1))
        power=blocks.square().sum(-1)
        cross=(blocks[:,:,:,0]*blocks[:,:,:,1]).sum(-1)
        covariance=torch.cat((power,cross[...,None]),dim=-1)
        state=torch.zeros_like(covariance[:,0])
        smooth=[]
        for h in covariance.unbind(1):
            state=.6*state+.4*h
            smooth.append(state)
        ll,rr,lr=torch.stack(smooth,1).unbind(-1)
        pan=(rr-ll)/(rr+ll+1e-12)
        corr=(lr/(ll*rr+1e-18).sqrt()).clamp(-1,1)
        d2=pan.square()+(1-pan.square())*corr.relu().square()
        direct=torch.where(d2>0,d2.clamp_min(1e-30).sqrt(),torch.zeros_like(d2))
        fields=torch.cat((side,flux[...,:2],pan[...,None],corr[...,None],flux[...,2:]),dim=-1)
        return fields, energy*direct


def clean_ordinary_labels(actual_clean):
    """Actual clean observer [B,H,18,7] -> positive/negative broad masks.

    Universal no-event, no learned signatures. Detach the clean routing
    decisions; no attempt to differentiate hard branch selection. Exclude
    fine split and global opposing-source local paths. The negative mask
    only denotes an ordinary-route-eligible *level below threshold* or a
    completely silent clean analyzed target. Not all digital silence.
    """
    f=np.asarray(actual_clean,dtype=np.float64)
    if f.ndim != 4 or f.shape[2:] != (18,7):
        raise ValueError("Expected actual full clean 18-band observer")
    side=f[...,:2]
    e=np.linalg.norm(side,axis=-1)
    pan, corr, rise=f[...,4],f[...,5],f[...,6]
    d=np.sqrt(np.maximum(0,pan**2+(1-pan**2)*np.maximum(corr,0)**2))
    level=e*d
    has_left=np.any((side[:,:,4:,0]>.008)&(side[:,:,4:,0]>2*side[:,:,4:,1]),axis=-1)
    has_right=np.any((side[:,:,4:,1]>.008)&(side[:,:,4:,1]>2*side[:,:,4:,0]),axis=-1)
    tonal_counter=np.zeros(f.shape[0],dtype=np.int32)
    tonal=[]
    for b in e.transpose(1,0,2):
        tonal_counter=np.where((b[:,1]>.008)&(b[:,2]>.008)&(b[:,0]<b[:,2]*3),
                               np.minimum(32,tonal_counter+1),np.maximum(0,tonal_counter-3))
        tonal.append(tonal_counter>=12)
    tonal=np.stack(tonal,1)
    eligible=[]
    for b,start in ((0,4),(1,7)):
        # Exact TrySplit preliminary predicates, independently of matching
        # route: successful split consumes the route even if gain is zero.
        fine=slice(start,start+3)
        valid=(e[...,fine]>=e[...,b,None]*.15)&(d[...,fine]>=.4)
        power=np.where(valid,e[...,fine]**2,0)
        total=power.sum(-1)
        split=(e[...,b]>=THRESHOLD)&(total>0)&((power*(pan[...,fine]<-.4)).sum(-1)>=total*.12)&((power*(pan[...,fine]>.4)).sum(-1)>=total*.12)
        local=has_left&has_right&((abs(corr[...,b])<.7)|(abs(pan[...,b])>.6))
        impact=rise[...,b]>.012
        route=((d[...,b]>=.32)&(impact|(~tonal))) if b==0 else ((d[...,b]>=.45)&impact)
        eligible.append(route&~split&~local)
    ordinary=np.stack(eligible,-1)
    positive=ordinary&(level[...,:2]>=THRESHOLD)
    silent=(e==0).all(-1,keepdims=True)
    negative=(ordinary&(level[...,:2]<THRESHOLD))|silent
    return positive,negative,level[...,:2],ordinary


def threshold_components(predicted_levels, positive, negative, score_start_hop=0):
    """Two dimensionless auxiliary losses with scale fixed to actual 0.008.
    Separately average positive and negative route cohorts. Empty cohorts
    produce graph-connected zero. At exact input silence, first-order RMS
    losses have no directional gradient; retain scale-sensitive waveform loss.
    """
    p=predicted_levels[:,score_start_hop:,:2]
    pos=torch.as_tensor(positive[:,score_start_hop:],device=p.device,dtype=torch.bool)
    neg=torch.as_tensor(negative[:,score_start_hop:],device=p.device,dtype=torch.bool)
    if p.shape != pos.shape or p.shape != neg.shape:
        raise ValueError("Exactly aligned target masks required")
    def masked_mean(x,mask):
        return (x*mask).sum()/mask.sum().clamp_min(1)
    return {"missed_cross":masked_mean((THRESHOLD-p).relu()/THRESHOLD,pos),
            "false_cross":masked_mean((p-THRESHOLD).relu()/THRESHOLD,neg)}
