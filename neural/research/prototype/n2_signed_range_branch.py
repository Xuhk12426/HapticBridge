"""Research-only warm-started finite signed correction range comparison.

The q99 radius is the independently measured N2 FX-energy quantile of the frozen
true music+FX train-only analytic feasibility study, not an audio gain. Both arms use the
same zero-initialized 196-parameter output extension, unchanged temporal
state, DC/Nyquist and mixture complement.
"""
import math
import torch
from torch import nn
from torch.nn import functional as F
from subband import Head,pack_frequency_features

LEGACY=.5/math.sqrt(2)
Q99=1.0589635582702326


def corrected(raw,extra,radius):
    old=LEGACY*raw.tanh()
    if radius==LEGACY:
        base=raw
    elif radius==Q99:
        base=torch.atanh((LEGACY/radius)*raw.tanh())
    else:raise ValueError('Only exact reviewed radius comparison')
    # At zero extra, difference is bit-exact zero. Match the initial
    # unsaturated slope by old/new radius scaling, not direct expansion
    # of the old mask. Saturation-conditioning differences are intrinsic.
    shift=extra*(LEGACY/radius)
    result=old+radius*((base+shift).tanh()-base.tanh())
    return result.clamp(-radius,radius)


class RangeHead(Head):
    def __init__(self,radius):
        if radius not in (LEGACY,Q99):raise ValueError('Reviewed exact radius required')
        super().__init__(48,1,phase=True,signed=True,frequency_layout='ordered')
        self.correction_branch=nn.Conv2d(48,4,1)
        with torch.no_grad():
            self.correction_branch.weight.zero_();self.correction_branch.bias.zero_()
        self.radius=radius

    def forward(self,z,state=None,return_mask=False):
        b,t,_,bins=z.shape;scaled=z[...,:-1]*(128/(bins-1))
        planes=torch.cat([scaled.real.asinh(),scaled.imag.asinh(),scaled.abs().log1p()],2)
        x=self.entry(pack_frequency_features(planes,self.frequency_layout));skips=[]
        for layer in self.down:
            skips.append(x);x=F.silu(layer(x))
        if state is None:state=x.new_zeros(b,x.size(1),4,x.size(3))
        if state.shape!=(b,x.size(1),4,x.size(3)):raise ValueError('Invalid temporal cache')
        joined=torch.cat([state,x],2);x=x+F.silu(self.temporal(joined));cache=joined[:,:,-4:].clone()
        for layer,skip in zip(self.up,reversed(skips)):
            x=F.interpolate(x,scale_factor=(1,2),mode='nearest')
            x=F.silu(layer(torch.cat([x,skip],1)))
        raw=self.out(x).transpose(1,2).reshape(b,t,3,1,2,bins-1)
        extra=self.correction_branch(x).transpose(1,2).reshape(b,t,2,1,2,bins-1)
        mask=raw[:,:,0].sigmoid()+corrected(raw[:,:,1],extra[:,:,0],self.radius)
        imag=corrected(raw[:,:,2],extra[:,:,1],self.radius)
        edge=torch.ones(bins-1,device=z.device,dtype=z.real.dtype);edge[0]=0
        mask=torch.complex(mask,imag*edge);mask=torch.cat([mask,mask[...,-1:].real],-1)
        out=z.unsqueeze(2)*mask
        if return_mask:return out,cache,mask
        return out,cache


def inherit(parent,radius):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(19275);m=RangeHead(radius)
    old=parent.state_dict();new=m.state_dict()
    if set(old)!={k for k in new if not k.startswith('correction_branch.')}:
        raise ValueError('Shared parent architecture changed')
    for k,v in old.items():
        if v.shape!=new[k].shape or v.dtype!=new[k].dtype or not torch.isfinite(v).all():
            raise ValueError('Shared parent tensor mismatch')
    m.load_state_dict({**new,**old},strict=True)
    return m
