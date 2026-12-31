"""Research-only bounded signed complex N1 correction, zero-initialized to
exact conditioned Cascade parent. Existing WOLA/GRU/N2 and bounded_complex
rho convention preserved. No inference labels or deployment.
"""
import math
import torch
from torch import nn
from torch.nn import functional as F
from causal_separator import FREQ,FRAME,_features
from preliminary_conditioning import ConditionedHead,SCALE

RHO=.5
BOX=RHO/math.sqrt(2.)


class ComplexDialogue(ConditionedHead):
    def __init__(self,h):
        super().__init__(h,1,True)
        self.correction_real=nn.Linear(h,2*FREQ)
        self.correction_imag=nn.Linear(h,2*(FREQ-2))
        nn.init.zeros_(self.correction_real.weight);nn.init.zeros_(self.correction_real.bias)
        nn.init.zeros_(self.correction_imag.weight);nn.init.zeros_(self.correction_imag.bias)

    def separate(self,spectrum,state=None):
        features=torch.cat((torch.asinh(SCALE*_features(spectrum)),
            torch.log1p(SCALE*spectrum.abs()/FRAME).flatten(2)),dim=-1)
        h=torch.tanh(self.project(features));h,state=self.rnn(h,state)
        shape=(*h.shape[:2],2)
        logits=self.logits(h).reshape(*shape,FREQ)
        real=self.correction_real(h).reshape(*shape,FREQ).tanh()*BOX
        imag=F.pad(self.correction_imag(h).reshape(*shape,FREQ-2).tanh()*BOX,(1,1))
        # Same bounded signed square correction as existing rho=.5
        # bounded_complex comparator. DC/Nyquist imaginary exactly zero.
        correction=torch.complex(real,imag)
        dx=spectrum*(torch.sigmoid(logits)+correction)
        return dx,state,logits,correction


class ComplexConditionedCascade(nn.Module):
    def __init__(self,h=16):
        super().__init__();self.dialogue=ComplexDialogue(h);self.music=ConditionedHead(h,1,True)

    def forward(self,spectrum,states=None):
        a,b=(None,None) if states is None else states
        dx,a,_,_=self.dialogue.separate(spectrum,a)
        residual=spectrum-dx;logit,b=self.music(residual,b)
        mx=residual*torch.sigmoid(logit[:,:,0]);fx=residual-mx
        return torch.stack((dx,mx,fx),dim=2),(a,b)


class N1Only(nn.Module):
    """Training/diagnostic N1 residual, never a shipping path."""
    def __init__(self,dialogue):super().__init__();self.dialogue=dialogue
    def forward(self,spectrum,state=None):
        dx,state,_,_=self.dialogue.separate(spectrum,state)
        return torch.stack((dx,torch.zeros_like(dx),spectrum-dx),dim=2),state


def load_exact_parent(model,parent_state):
    status=model.load_state_dict(parent_state,strict=False)
    expected={f'dialogue.correction_{p}.{k}' for p in ('real','imag') for k in ('weight','bias')}
    if set(status.missing_keys)!=expected or status.unexpected_keys:
        raise ValueError('Unexpected conditioned parent mismatch')
    if any(torch.count_nonzero(v) for name,v in model.named_parameters() if name in expected):
        raise ValueError('Complex correction is not zero initialized')
