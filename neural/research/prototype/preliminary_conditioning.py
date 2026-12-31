"""Isolated diagnostic feature-conditioning hypotheses; no shipping change.

A fixed invertible signed asinh transform preserves amplitude/phase information
while raising input-dependent signal relative to learned bias. A second arm
adds explicit phase-invariant magnitude to the very same signed features, so
tiny linear heads need not learn magnitude from opposite polarity phases.
No per-clip/channel normalization, future context or waveform gain.
"""
import torch
from torch import nn
from causal_separator import Cascade, CausalMaskHead, FREQ, FRAME, _features

SCALE=256.0

class ConditionedHead(CausalMaskHead):
    def __init__(self,h,roles,magnitude):
        super().__init__(h,roles)
        self.magnitude=magnitude
        if magnitude:self.project=nn.Linear(6*FREQ,h)

    def forward(self,spectrum,state=None):
        features=torch.asinh(SCALE*_features(spectrum))
        if self.magnitude:
            normalized=spectrum.abs()/FRAME
            mag=torch.log1p(SCALE*normalized).flatten(2)
            features=torch.cat((features,mag),dim=-1)
        x=torch.tanh(self.project(features))
        x,state=self.rnn(x,state)
        return self.logits(x).reshape(*x.shape[:2],self.roles,2,FREQ),state


class ConditionedCascade(Cascade):
    def __init__(self,h=16,magnitude=False):
        super().__init__(h)
        self.dialogue=ConditionedHead(h,1,magnitude)
        self.music=ConditionedHead(h,1,magnitude)
