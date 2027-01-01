"""Research-only T=1/T=2 graph for *already available* complete causal hops.

No additional capture or lookahead. Sequential WOLA is unchanged; the
frequency U-Net receives up to two time-ordered frames at once and carries
its original state. Does not change renderer cadence or deployment.
"""
import torch
from torch.nn import functional as F
from causal_separator import FRAME,FREQ,HOP,Stream,_analyse,_synthesise
from traced_hop import _check_state,_zero_state


class TracedAvailableHops(torch.nn.Module):
    @torch.no_grad()
    def __init__(self,model):
        super().__init__()
        model.eval()
        if any(p.device.type!='cpu' or p.dtype!=torch.float32 for p in model.parameters()):
            raise ValueError('Expected CPU float32 model')
        example=torch.zeros(1,1,2,FREQ,dtype=torch.complex64)
        _,state=model(example)
        self.zero=_zero_state(state)
        self.graphs=torch.nn.ModuleDict()
        for count in (1,2):
            example=torch.zeros(1,count,2,FREQ,dtype=torch.complex64)
            trace=torch.jit.trace(model,(example,self.zero))
            self.graphs[str(count)]=torch.jit.freeze(trace.eval())
        self.anchor=torch.nn.Parameter(torch.empty(0),requires_grad=False)

    def forward(self,spectrum,state=None):
        if (spectrum.ndim!=4 or spectrum.size(0)!=1 or spectrum.size(1) not in (1,2)
                or spectrum.shape[2:]!=(2,FREQ) or spectrum.dtype!=torch.complex64
                or spectrum.device.type!='cpu'):
            raise ValueError('Expected one or two complete CPU stereo hops')
        state=self.zero if state is None else state
        _check_state(state,self.zero)
        return self.graphs[str(spectrum.size(1))](spectrum,state)


class AvailableHopStream(Stream):
    """Bounded analysis staging, at most two available hops per graph call.

    Normal 240-sample callbacks have at most 2 complete 128-sample hops.
    Larger caller chunks (including flush) are partitioned without waiting
    for more input. Persistent analysis/audio state remains bounded; returned
    output itself is proportional to input duration, as in eager Stream.
    """
    def reset(self):
        super().reset()
        self.calls={1:0,2:0}
        self.max_analysis_samples=0

    def _accept(self,samples,limit):
        result=[]
        cursor=0
        # Restrict temporary input staging to FRAME+HOP. A slicing view may
        # retain only this bounded staging allocation until the next call.
        while cursor<samples.shape[-1] or self.analysis.shape[-1]>=FRAME:
            take=min(samples.shape[-1]-cursor, FRAME+HOP-self.analysis.shape[-1])
            if take:
                self.analysis=torch.cat((self.analysis,samples[...,cursor:cursor+take]),dim=-1)
                cursor+=take
            self.max_analysis_samples=max(self.max_analysis_samples,self.analysis.shape[-1])
            complete=min(2,max(0,(self.analysis.shape[-1]-FRAME)//HOP+1))
            if not complete:
                if cursor!=samples.shape[-1]:
                    raise AssertionError('Analysis staging stalled')
                break
            # All these frames are strictly from input already captured. The
            # causal model's T=2 output must match two sequential calls.
            frame=self.analysis.unfold(-1,FRAME,HOP).transpose(1,2)
            spectrum,self.states=self.model(_analyse(frame,self.window),self.states)
            weighted=_synthesise(spectrum,self.window)
            self.calls[complete]+=1
            for j in range(complete):
                self.ola=self.ola+weighted[:,j]
                self.den=self.den+self.window.square()
                start=self.frames*HOP-(FRAME-HOP)
                end=start+HOP
                a,b=max(start,0),min(end,limit)
                if a<b:
                    if a!=self.emitted:
                        raise AssertionError('Unexpected output gap or duplication')
                    result.append(self.ola[...,a-start:b-start]/self.den[a-start:b-start])
                    self.emitted+=b-a
                self.frames+=1
                # Same arithmetic order as eager WOLA.
                self.ola=F.pad(self.ola[...,HOP:],(0,HOP))
                self.den=F.pad(self.den[HOP:],(0,HOP))
            self.analysis=self.analysis[...,complete*HOP:]
        self.analysis=self.analysis.clone()
        return result
