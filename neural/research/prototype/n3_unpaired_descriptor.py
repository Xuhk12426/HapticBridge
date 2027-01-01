"""Training-only acoustic descriptor learning; no tactile label or runtime decoder."""
from copy import deepcopy
import torch
from torch import nn
from n3_causal_tcn import N3CausalTCN

FIELDS=(0,1,2,3,6);D=18*len(FIELDS);PAST=4;WARMUP=126

def targets(e):
    v=e[...,:126].reshape(*e.shape[:2],18,7)[...,list(FIELDS)]
    if v.shape[1]<=WARMUP:raise ValueError('actual history and scored frames required')
    hist=v[:,:-1].unfold(1,PAST,1) # [B,T-4,18,5,4]
    prior=hist[:,WARMUP-PAST:]
    # Levels mean over strictly prior 20ms, rises use max.
    past=torch.cat((prior[...,:2,:].mean(-1),prior[...,2:,:].amax(-1)),-1)
    return torch.cat((v[:,WARMUP:].flatten(-2),past.flatten(-2)),dim=-1)

def fused(head,e,state=None):
    head._check(e)
    if state is None:state=(None,)*len(head.blocks)
    if len(state)!=len(head.blocks) or not e.shape[1]:raise ValueError('invalid nonempty state geometry')
    x=torch.nn.functional.silu(head.input(e)).transpose(1,2);scales=[];n=[]
    for i,block in enumerate(head.blocks):
        x,c=block(x,state[i]);n.append(c)
        if i in (1,3,5):scales.append(x)
    v,g=head.fuse(torch.cat(scales,dim=1)).chunk(2,dim=1)
    return (x+torch.tanh(v)*torch.sigmoid(g)).transpose(1,2),tuple(n)

class DescriptorProbe(nn.Module):
    def __init__(self):
        super().__init__();self.backbone=N3CausalTCN(width=20,max_log_gain=[0.]*18)
        self.backbone.output.requires_grad_(False)
        self.decoder=nn.Linear(20,2*D)
    def forward(self,e):
        x,_=fused(self.backbone,e);return self.decoder(x[:,WARMUP:])
    def transfer_state(self):
        return {k:v.detach().clone() for k,v in self.backbone.state_dict().items() if k.startswith(('input.','blocks.','fuse.'))}

class CurrentLinear(nn.Module):
    def __init__(self):super().__init__();self.linear=nn.Linear(128,2*D)
    def forward(self,e):return self.linear(e[:,WARMUP:])

def objective(pred,y):
    if pred.shape!=y.shape or not torch.isfinite(pred).all():raise ValueError('invalid descriptor output')
    p=pred.reshape(*pred.shape[:2],2,18,5);q=y.reshape(*y.shape[:2],2,18,5)
    # Fixed legal field scales only, not source, clip, level, or gain normalization.
    scale=p.new_tensor((2.,2.,2.,2.,3.))
    err=((p-q).abs()/scale).mean((0,1,3,4));return err.mean(),err

def verify_trunk_and_identity(probe,e):
    head=probe.backbone;seen=[]
    hook=head.output.register_forward_pre_hook(lambda _,x:seen.append(x[0].detach().clone()))
    try:
        with torch.no_grad():
            output,_,detail=head(e,return_details=True);x,_=fused(head,e)
    finally:hook.remove()
    if not torch.equal(x,seen[0]):raise ValueError('pretraining trunk drift from actual N3 forward')
    if not torch.equal(output,e) or not torch.equal(detail['gain'],torch.ones_like(detail['gain'])):raise ValueError('gain head not exact identity')
    with torch.no_grad():
        state=None;chunks=[]
        for i in range(0,e.shape[1],37):z,state=fused(head,e[:,i:i+37],state);chunks.append(z)
        score=torch.cat(chunks,1);k=e.shape[1]//2;prefix,_=fused(head,e[:,:k])
    return {'stream_max_abs':float((score-x).abs().max()),'prefix_max_abs':float((prefix-x[:,:k]).abs().max()),'identity':True}
