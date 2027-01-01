"""Causal residual TCN POC for 128-field tactile evidence sequences.

This is a research architecture only. It scales existing per-band amplitude
and rise fields with a bounded residual gain, preserving pan, correlation and
interchannel timing fields for the deterministic renderer.
"""
import torch
from torch import nn


class GatedCausalBlock(nn.Module):
    def __init__(self, width, dilation):
        super().__init__()
        self.dilation = dilation
        self.depthwise = nn.Conv1d(width, width, kernel_size=3, dilation=dilation,
                                   groups=width, padding=0)
        self.gate = nn.Conv1d(width, 2 * width, kernel_size=1)

    def forward(self, x, cache=None):
        history = 2 * self.dilation
        if cache is None:
            cache = x.new_zeros(x.shape[0], x.shape[1], history)
        if cache.shape != (x.shape[0], x.shape[1], history):
            raise ValueError('Invalid N3 temporal cache')
        joined = torch.cat((cache, x), dim=-1)
        value, gate = self.gate(self.depthwise(joined)).chunk(2, dim=1)
        output = x + torch.tanh(value) * torch.sigmoid(gate)
        return output, joined[..., -history:].clone()


class N3CausalTCN(nn.Module):
    """Six-scale 5 ms TCN over [batch, frames, TactileEvidence.Length].

    The model emits one bounded multiplicative residual gain per each of the
    18 bands. It applies that gain equally to both side levels, both side rises
    and aggregate rise. Pan, correlation, signed lag and confidence pass
    through unchanged. `max_log_gain` must come from an explicit development
    bound; the model does not invent a default amplification allowance.
    """
    BANDS = 18
    FIELDS = 7
    INPUT_DIM = BANDS * FIELDS + 2
    DILATIONS = (1, 2, 4, 8, 16, 32)

    def __init__(self, width=20, max_log_gain=None):
        super().__init__()
        if width < 1:
            raise ValueError('N3 width must be positive')
        if max_log_gain is None:
            raise ValueError('N3 requires explicit per-band development gain bounds')
        bounds = torch.as_tensor(max_log_gain, dtype=torch.float32)
        if bounds.shape != (self.BANDS,) or not bool(torch.isfinite(bounds).all()) or bool((bounds < 0).any()):
            raise ValueError('Expected 18 finite nonnegative log-gain bounds')
        self.width = width
        self.input = nn.Linear(self.INPUT_DIM, width)
        self.blocks = nn.ModuleList(GatedCausalBlock(width, dilation)
                                    for dilation in self.DILATIONS)
        self.fuse = nn.Conv1d(3 * width, 2 * width, kernel_size=1)
        self.output = nn.Linear(width, self.BANDS)
        nn.init.zeros_(self.output.weight)
        nn.init.zeros_(self.output.bias)
        self.register_buffer('max_log_gain', bounds)

    @property
    def past_context_frames(self):
        return sum(2 * dilation for dilation in self.DILATIONS)

    def _check(self, features):
        if features.ndim != 3 or features.shape[-1] != self.INPUT_DIM:
            raise ValueError('Expected [batch,frames,128] tactile evidence')
        if not features.is_floating_point() or not bool(torch.isfinite(features).all()):
            raise ValueError('N3 features must be finite floating point values')
        bands=features[...,:self.BANDS*self.FIELDS].reshape(*features.shape[:2],self.BANDS,self.FIELDS)
        if bool(((bands[...,:4]<0)|(bands[...,:4]>2)).any()):
            raise ValueError('N3 side levels/rises must be inside [0,2]')
        if bool(((bands[...,4:6]<-1)|(bands[...,4:6]>1)).any()) or bool(((bands[...,6]<0)|(bands[...,6]>3)).any()):
            raise ValueError('N3 pan/correlation/aggregate rise is out of range')
        lag,confidence=features[...,-2],features[...,-1]
        if bool(((lag < -32)|(lag > 32)|(lag != torch.round(lag))).any()) or bool(((confidence<0)|(confidence>1)).any()):
            raise ValueError('N3 timing evidence is invalid')

    @staticmethod
    def _safe_gain(gain, features):
        limits=[]
        for band in range(N3CausalTCN.BANDS):
            base=features[...,band*N3CausalTCN.FIELDS:band*N3CausalTCN.FIELDS+7]
            # The same gain is applied to per-side RMS/rise and aggregate rise.
            upper=base.new_tensor((2.,2.,2.,2.,3.))
            values=torch.stack((base[...,0],base[...,1],base[...,2],base[...,3],base[...,6]),-1)
            allowable=(upper/values.clamp_min(1e-12)).amin(-1)
            limits.append(allowable)
        return torch.minimum(gain, torch.stack(limits,-1))

    def forward(self, features, state=None, return_details=False):
        self._check(features)
        if features.shape[1] == 0:
            next_state=state if state is not None else (None,)*len(self.blocks)
            if return_details:
                return features,next_state,{'gain':features.new_empty(features.shape[0],0,self.BANDS),
                                            'log_gain':features.new_empty(features.shape[0],0,self.BANDS)}
            return features,next_state
        if state is None:
            state=(None,)*len(self.blocks)
        if len(state)!=len(self.blocks):
            raise ValueError('N3 state must have six causal caches')
        x=torch.nn.functional.silu(self.input(features)).transpose(1,2)
        scales=[];next_state=[]
        for index,block in enumerate(self.blocks):
            x,cache=block(x,state[index]);next_state.append(cache)
            if index in (1,3,5):scales.append(x)
        value,gate=self.fuse(torch.cat(scales,dim=1)).chunk(2,dim=1)
        x=x+torch.tanh(value)*torch.sigmoid(gate)
        raw=self.output(x.transpose(1,2))
        log_gain=torch.tanh(raw)*self.max_log_gain.to(dtype=features.dtype,device=features.device)
        gain=self._safe_gain(torch.exp(log_gain),features)
        output=features.clone()
        for band in range(self.BANDS):
            start=band*self.FIELDS
            g=gain[...,band,None]
            output[...,start:start+4]=features[...,start:start+4]*g
            output[...,start+6]=features[...,start+6]*gain[...,band]
        details={'gain':gain,'log_gain':torch.log(gain.clamp_min(1e-30))}
        if return_details:
            return output,tuple(next_state),details
        return output,tuple(next_state)
