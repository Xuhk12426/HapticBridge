"""Held-out N1 residual and N2 clean-vs-actual input diagnostic.

Uses only a frozen model and held-out development rows. It does not train or
advance the curriculum; the official DnR test remains unopened.
"""
import argparse
import json
import hashlib
from pathlib import Path
import numpy as np
import torch
from train_preliminary import (CONTEXT, SCORE, decode, full_sequence, load_bank,
                               make_model, mixture, rms)


class FirstStage(torch.nn.Module):
    def __init__(self, head):
        super().__init__(); self.head=head
    def forward(self, z, state=None):
        out,state=self.head(z,state)
        dx=out[:,:,0]
        residual=z-dx
        return torch.stack((dx,residual,torch.zeros_like(dx)),dim=2),state


class SecondStage(torch.nn.Module):
    def __init__(self, head):
        super().__init__(); self.head=head
    def forward(self, z, state=None):
        out,state=self.head(z,state)
        mx=out[:,:,0]
        return torch.stack((torch.zeros_like(mx),mx,z-mx),dim=2),state


def rel(pred,target,scale=None):
    if torch.is_tensor(pred): pred=pred.detach().cpu().numpy()
    if torch.is_tensor(target): target=target.detach().cpu().numpy()
    p=pred[...,CONTEXT:CONTEXT+SCORE]
    y=target[...,CONTEXT:CONTEXT+SCORE]
    a=rms(p-y)
    b=rms(target[...,CONTEXT:CONTEXT+SCORE]) if scale is None else scale
    if b < 10**(-65/20):
        return None
    return a/max(b,1e-12)


def ratio_rms(a,b):
    if torch.is_tensor(a): a=a.detach().cpu().numpy()
    if torch.is_tensor(b): b=b.detach().cpu().numpy()
    den=rms(b[...,CONTEXT:CONTEXT+SCORE])
    if den < 10**(-65/20): return None
    return rms(a[...,CONTEXT:CONTEXT+SCORE])/den


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--weights',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--hidden',type=int,default=96)
    p.add_argument('--count',type=int,default=12)
    p.add_argument('--seed',type=int,required=True)
    a=p.parse_args()
    raw=a.manifest.read_bytes(); manifest=json.loads(raw)
    bank,receipts=load_bank(a.root,raw,decode_splits=('val',))
    torch.set_num_threads(2); torch.use_deterministic_algorithms(True)
    model=make_model('subband_signed',a.hidden)
    state=torch.load(a.weights,map_location='cpu',weights_only=True)
    model.load_state_dict(state); model.eval()
    n1=FirstStage(model.dialogue).eval(); n2=SecondStage(model.music).eval()
    rows=[]
    with torch.no_grad():
        for i in range(a.count):
            x,target,meta=mixture(bank,'val','full',i,a.seed,replay=True,channel_mode='matched_mono')
            xt=torch.from_numpy(x[None]); yt=torch.from_numpy(target[None])
            n1out=full_sequence(n1,xt)[0]
            dx,actual_residual=n1out[0],n1out[1]
            clean_residual=yt[0,1]+yt[0,2]
            clean_out=full_sequence(n2,clean_residual[None])[0]
            actual_out=full_sequence(n2,actual_residual[None])[0]
            d=yt[0,0]; m=yt[0,1]; f=yt[0,2]
            clean_m=rel(clean_out[1],m); actual_m=rel(actual_out[1],m)
            clean_f=rel(clean_out[2],f); actual_f=rel(actual_out[2],f)
            rows.append({
                'index':i,'active':meta['active'],'sources':meta['sources'],
                'n1_dialogue_relative_error':rel(dx,d),
                'n1_non_dialogue_residual_relative_error':rel(actual_residual,m+f),
                'n1_residual_rms_ratio':ratio_rms(actual_residual,m+f),
                'n2_clean_residual_music_relative_error':clean_m,
                'n2_clean_residual_fx_relative_error':clean_f,
                'n2_actual_n1_residual_music_relative_error':actual_m,
                'n2_actual_n1_residual_fx_relative_error':actual_f,
                'n2_music_error_increase':actual_m-clean_m if actual_m is not None and clean_m is not None else None,
                'n2_fx_error_increase':actual_f-clean_f if actual_f is not None and clean_f is not None else None,
            })
    fields=[k for k in rows[0] if k.endswith('error') or k.endswith('error_increase') or k=='n1_residual_rms_ratio']
    summary={}
    for k in fields:
        vals=[r[k] for r in rows if r[k] is not None]
        summary[k]={'n_active':len(vals),'mean':float(np.mean(vals)),'median':float(np.median(vals))} if vals else {'n_active':0,'mean':None,'median':None}
    out={'scope':'frozen validation-only residual diagnostic; no model updates, no official test access, not a qualification result',
         'weights_sha256':hashlib.sha256(a.weights.read_bytes()).hexdigest(),
         'manifest_sha256':hashlib.sha256(raw).hexdigest(),'decoded_validation_sources':len(receipts),
         'hidden':a.hidden,'parameters':sum(x.numel() for x in model.parameters()),
         'examples':a.count,'summary':summary,'rows':rows}
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'output':str(a.output),'manifest_sha256':out['manifest_sha256'],'summary':summary},indent=2))

if __name__=='__main__':main()
