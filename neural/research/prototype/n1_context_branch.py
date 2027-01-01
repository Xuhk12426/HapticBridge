"""Research-only matched causal bottleneck tap-spacing diagnostic.

The original ordered width48 signed Head weights and numerical path stay
unchanged at initialization. One gated residual, only its dilation varies.
"""
import torch
from torch import nn
from torch.nn import functional as F
from subband import Head,CausalDilatedResidual,pack_frequency_features


class ContextHead(Head):
    def __init__(self,dilation):
        if dilation not in (1,16):raise ValueError('Explicit matched diagnostic dilation')
        super().__init__(48,1,phase=True,signed=True,frequency_layout='ordered')
        self.context_branch=CausalDilatedResidual(48,dilation)
        # Value projection starts identically zero. Its gradient is not
        # structurally zero; depthwise gradients become observable once it moves.
        with torch.no_grad():
            self.context_branch.gate.weight[:48].zero_()
            self.context_branch.gate.bias[:48].zero_()
        self.dilation=dilation

    def forward(self,z,state=None,return_mask=False):
        b,t,_,bins=z.shape
        scaled=z[...,:-1]*(128/(bins-1))
        planes=torch.cat([scaled.real.asinh(),scaled.imag.asinh(),scaled.abs().log1p()],2)
        x=self.entry(pack_frequency_features(planes,self.frequency_layout))
        skips=[]
        for layer in self.down:
            skips.append(x);x=F.silu(layer(x))
        short,branch=state if state is not None else (None,None)
        if short is None:short=x.new_zeros(b,x.size(1),4,x.size(3))
        if short.shape!=(b,x.size(1),4,x.size(3)):raise ValueError('Invalid short cache')
        joined=torch.cat([short,x],2)
        x=x+F.silu(self.temporal(joined));short=joined[:,:,-4:].clone()
        x,branch=self.context_branch(x,branch)
        for layer,skip in zip(self.up,reversed(skips)):
            x=F.interpolate(x,scale_factor=(1,2),mode='nearest')
            x=F.silu(layer(torch.cat([x,skip],1)))
        raw=self.out(x).transpose(1,2).reshape(b,t,3,1,2,bins-1)
        mask=raw[:,:,0].sigmoid()+raw[:,:,1].tanh()*(.5/(2**.5))
        imag=(.5/(2**.5))*raw[:,:,2].tanh()
        edge=torch.ones(bins-1,device=z.device,dtype=z.real.dtype);edge[0]=0
        mask=torch.complex(mask,imag*edge);mask=torch.cat([mask,mask[...,-1:].real],-1)
        output=z.unsqueeze(2)*mask
        if return_mask:return output,(short,branch),mask
        return output,(short,branch)


def inherit(parent,dilation,seed=19273):
    """Copy all shared model weights exactly with identical branch init."""
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed);head=ContextHead(dilation)
    old=parent.state_dict();new=head.state_dict()
    if set(old)!={k for k in new if not k.startswith('context_branch.')}:
        raise ValueError('Shared parent parameter set mismatch')
    for k,v in old.items():
        if v.shape!=new[k].shape or v.dtype!=new[k].dtype or not torch.isfinite(v).all():
            raise ValueError('Shared parent tensor mismatch')
    head.load_state_dict({**new,**old},strict=True)
    return head
