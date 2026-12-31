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
    def __init__(self,h=16,n2_hidden=None):
        super().__init__();self.dialogue=ComplexDialogue(h);self.music=ConditionedHead(h if n2_hidden is None else n2_hidden,1,True)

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


def expand_n1_width(parent,new_hidden=32):
    # Function-preserving width expansion: old projection rows and each GRU
    # gate's old recurrent/input blocks copied; all new→old weights zero.
    # New rows retain ordinary finite random initialization to be trainable.
    # Existing logits/correction outputs receive zero new hidden columns.
    # N2 is untouched at original size.
    old=parent.dialogue;h=old.rnn.hidden_size
    if new_hidden<=h:raise ValueError('Expansion requires more N1 units')
    model=ComplexConditionedCascade(new_hidden,parent.music.rnn.hidden_size);new=model.dialogue
    with torch.no_grad():
        new.project.weight[:h].copy_(old.project.weight);new.project.bias[:h].copy_(old.project.bias)
        for gate in range(3):
            old_rows=slice(gate*h,(gate+1)*h);new_rows=slice(gate*new_hidden,gate*new_hidden+h)
            for name in ('weight_ih_l0','weight_hh_l0'):
                target=getattr(new.rnn,name);source=getattr(old.rnn,name)
                target[new_rows].zero_();target[new_rows,:h].copy_(source[old_rows])
            for name in ('bias_ih_l0','bias_hh_l0'):
                getattr(new.rnn,name)[new_rows].copy_(getattr(old.rnn,name)[old_rows])
        for name in ('logits','correction_real','correction_imag'):
            target=getattr(new,name);source=getattr(old,name)
            target.weight.zero_();target.weight[:,:h].copy_(source.weight);target.bias.copy_(source.bias)
    model.music.load_state_dict(parent.music.state_dict())
    return model
