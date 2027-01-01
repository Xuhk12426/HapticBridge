"""Explicitly staged N1/N2 causal cascade used by the architecture POC."""
import torch
from torch import nn
from subband import Head


class TwoStageCascade(nn.Module):
    """N1 dialogue mask, then N2 music mask on N1's actual residual."""

    def __init__(self, width=48, multiscale=False, frequency_layout='ordered'):
        super().__init__()
        self.n1=Head(width,1,phase=True,signed=True,multiscale=multiscale,
                     frequency_layout=frequency_layout)
        self.n2=Head(width,1,phase=True,signed=True,multiscale=multiscale,
                     frequency_layout=frequency_layout)

    def forward_detailed(self,z,states=None):
        s1,s2=(None,None) if states is None else states
        first,s1,mask1=self.n1(z,s1,return_mask=True)
        dx=first[:,:,0]
        residual=z-dx
        second,s2,mask2=self.n2(residual,s2,return_mask=True)
        mx=second[:,:,0]
        fx=residual-mx
        output=torch.stack((dx,mx,fx),dim=2)
        return output,(s1,s2),dict(dx=dx,n1_residual=residual,mx=mx,fx=fx,
                                  n1_mask=mask1[:,:,0],n2_mask=mask2[:,:,0])

    def forward(self,z,states=None):
        output,states,_=self.forward_detailed(z,states)
        return output,states


class SoloStage(nn.Module):
    """Three-output view for isolated N1 or N2 training and scoring."""

    def __init__(self,head,stage):
        super().__init__()
        if stage not in ('n1','n2'):
            raise ValueError('stage must be n1 or n2')
        self.head=head
        self.stage=stage

    def forward(self,z,state=None):
        estimate,state=self.head(z,state)
        estimate=estimate[:,:,0]
        zero=torch.zeros_like(estimate)
        if self.stage=='n1':
            return torch.stack((estimate,z-estimate,zero),dim=2),state
        return torch.stack((zero,estimate,z-estimate),dim=2),state
