"""Research-only small shared local-frequency feature branch into existing
DX/complex preactivations. No new temporal lookahead, waveform gain or
renderer; zero-initialized local output exactly preserves complex parent.
The initial diagnostic trains local parameters only, parent and N2 frozen.
"""
import torch
from torch import nn
from torch.nn import functional as F
from causal_separator import FREQ,FRAME,_features
from preliminary_conditioning import SCALE
from preliminary_complex_n1 import ComplexDialogue,ComplexConditionedCascade,BOX


class LocalComplexDialogue(ComplexDialogue):
    def __init__(self,h=16,local_hidden=8):
        super().__init__(h)
        # 5 adjacent bins x joint stereo (signed real, imag, magnitude) =30,
        # one frequency coordinate, existing causal hidden vector.
        self.local_project=nn.Linear(31+h,local_hidden)
        self.local_output=nn.Linear(local_hidden,6)
        nn.init.zeros_(self.local_output.weight);nn.init.zeros_(self.local_output.bias)

    def separate(self,spectrum,state=None):
        features=torch.cat((torch.asinh(SCALE*_features(spectrum)),
            torch.log1p(SCALE*spectrum.abs()/FRAME).flatten(2)),dim=-1)
        h=torch.tanh(self.project(features));h,state=self.rnn(h,state)
        shape=(*h.shape[:2],2)
        logits=self.logits(h).reshape(*shape,FREQ)
        raw_real=self.correction_real(h).reshape(*shape,FREQ)
        raw_imag=self.correction_imag(h).reshape(*shape,FREQ-2)
        scaled=spectrum/FRAME
        per_band=torch.cat((torch.asinh(SCALE*torch.view_as_real(scaled)),
            torch.log1p(SCALE*scaled.abs()).unsqueeze(-1)),dim=-1)
        per_band=per_band.transpose(2,3).flatten(3)
        neighborhood=F.pad(per_band,(0,0,2,2)).unfold(2,5,1).reshape(*h.shape[:2],FREQ,30)
        freq=torch.linspace(0,1,FREQ,device=h.device,dtype=h.dtype).view(1,1,FREQ,1).expand(*h.shape[:2],-1,-1)
        context=h.detach().unsqueeze(2).expand(-1,-1,FREQ,-1)
        local=self.local_output(torch.tanh(self.local_project(torch.cat((neighborhood,freq,context),dim=-1))))
        local=local.reshape(*h.shape[:2],FREQ,2,3).permute(0,1,3,2,4)
        logits=logits+local[...,0]
        real=(raw_real+local[...,1]).tanh()*BOX
        imag=F.pad((raw_imag+local[...,1:-1,2]).tanh()*BOX,(1,1))
        correction=torch.complex(real,imag)
        dx=spectrum*(torch.sigmoid(logits)+correction)
        return dx,state,logits,correction


def make_local_only(parent,local_hidden=8):
    h=parent.dialogue.rnn.hidden_size
    model=ComplexConditionedCascade(h,parent.music.rnn.hidden_size)
    model.dialogue=LocalComplexDialogue(h,local_hidden)
    status=model.load_state_dict(parent.state_dict(),strict=False)
    expected={f'dialogue.local_{layer}.{k}' for layer in ('project','output') for k in ('weight','bias')}
    if set(status.missing_keys)!=expected or status.unexpected_keys:raise ValueError('Unexpected local parent mismatch')
    for name,param in model.named_parameters():param.requires_grad_(name in expected)
    return model
