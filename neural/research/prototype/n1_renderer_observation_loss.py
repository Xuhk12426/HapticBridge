"""Experimental differentiable observation companion to exact Spatial.Core.

This is not a renderer replacement. Reproduce the finite causal Band.Step
filter and exported per-grip RMS/flux/aggregate flux, while leaving discrete
routing, threshold, tonal gates, pan and physical renderer output unchanged.
Continuous prediction values are intentionally not quantized; comparison
targets may be the actual PCM16 clean renderer observation. Never clamp/gain
input. No model optimization is performed by this module's preflight.
"""
import hashlib
import math
from pathlib import Path

import torch
from torch import nn

RATE=48000
BLOCK=240
CENTERS=(82,310,1300,4800,32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000)
Q=(1.,)*4+(2.4,)*14
FIELD_INDICES=(0,1,2,3,6) # exact TactileEvidence.Export fields
GROUPS={'broad_rms':(slice(0,4),slice(0,2)),
        'fine_rms':(slice(4,18),slice(0,2)),
        'broad_flux':(slice(0,4),slice(2,5)),
        'fine_flux':(slice(4,18),slice(2,5))}


def impulse(length):
    """Generate the exact finite response from reset with Core's recurrence.
    In mathematical exact arithmetic linear convolution is identical to the
    recurrence. Float64 FFT roundoff is independently measured at preflight.
    """
    if type(length)!=int or length<1:raise ValueError('Positive sequence length required')
    result=[]
    for hz,q in zip(CENTERS,Q):
        alpha=math.sin(math.tau*hz/RATE)/(2*q)
        beta=2*math.cos(math.tau*hz/RATE)
        a=b=0.;h=[]
        for i in range(length):
            x=1. if i==0 else 0.
            y=(alpha*x+a)/(1+alpha)
            a=beta*y+b
            b=-alpha*x-(1-alpha)*y
            h.append(y)
        result.append(h)
    return torch.tensor(result,dtype=torch.float64)


def flux_levels(level):
    """Core Flux(energy, ref average) per hop, exact rise-before-update.
    level: [B, T, bands, channel-plus-aggregate].
    """
    if level.ndim!=4 or level.shape[-1]!=3:raise ValueError('Expected levels for stereo and aggregate')
    avg=torch.zeros_like(level[:,0]);out=[]
    for level_t in level.unbind(1):
        delta=level_t-avg
        out.append(delta.relu())
        avg=avg+torch.where(delta>0,delta*.6,delta*.08)
    return torch.stack(out,1)


class RendererObservation(nn.Module):
    """Fixed length finite causal filter bank; FFT is linear, no lookahead.
    Input [B,2,L] float32/64 at 48 kHz, L multiple 240, starting with real
    context from reset. Output [B,hops,18,5] exact exported field ordering
    [L,R,LFlux,RFlux,aggregateFlux]. Differentiable for continuous PCM.
    """
    def __init__(self,length,dtype=torch.float64):
        super().__init__()
        if type(length)!=int or length<1 or length%BLOCK:raise ValueError('Complete 5ms blocks required')
        if dtype not in (torch.float32,torch.float64):raise ValueError('Use float32 or float64')
        self.length=length
        self.nfft=1<<(2*length-2).bit_length()
        self.register_buffer('response',torch.fft.rfft(impulse(length).to(dtype),n=self.nfft),persistent=False)

    def forward(self,value):
        if value.ndim!=3 or value.shape[1:]!=(2,self.length) or not value.is_floating_point():raise ValueError('Expected full floating stereo span')
        v=value.to(dtype=self.response.real.dtype)
        x=torch.fft.rfft(v,n=self.nfft)
        filtered=torch.fft.irfft(x[:,None,:,:]*self.response[None,:,None,:],n=self.nfft)[...,:self.length]
        # [B,bands,grip,hops,240] with exact Core convention sqrt(sum/480)
        # vector_norm's defined zero-input gradient avoids sqrt(0) NaNs.
        blocks=filtered.reshape(value.shape[0],18,2,self.length//BLOCK,BLOCK)
        sides=torch.linalg.vector_norm(blocks,dim=-1)/math.sqrt(480)
        both=torch.linalg.vector_norm(blocks.permute(0,1,3,2,4).reshape(value.shape[0],18,self.length//BLOCK,2*BLOCK),dim=-1)/math.sqrt(480)
        levels=torch.cat((sides.permute(0,3,1,2),both.permute(0,2,1).unsqueeze(-1)),dim=-1)
        flux=flux_levels(levels)
        return torch.cat((levels[...,:2],flux),dim=-1)


def calibrated_scales(actual_clean,score_start_hop):
    """Fixed train-only pooled clean mean-square per group. Never divide by
    individual weak/silent source power (old gradient pathology). Four
    overlapping observation groups remain separate: this is not energy
    conservation or an implicit final weighted objective. Caller selects
    weights only after measured component values/gradients and review.
    """
    if actual_clean.ndim!=4 or actual_clean.shape[2:]!=(18,5):raise ValueError('Expected actual clean observations')
    r=actual_clean[:,score_start_hop:]
    if r.shape[1]==0 or not bool(torch.isfinite(r).all()):raise ValueError('Incomplete clean score')
    scales={k:float(r[:,:,b,f].double().square().mean()) for k,(b,f) in GROUPS.items()}
    if any(not math.isfinite(v) or v<=0 for v in scales.values()):raise ValueError('Degenerate calibration; no fabricated floor')
    return scales


def components(pred,actual_clean,score_start_hop,scales):
    if pred.shape!=actual_clean.shape or pred.ndim!=4 or pred.shape[2:]!=(18,5) or set(scales)!=set(GROUPS):raise ValueError('Observation target mismatch')
    d=pred[:,score_start_hop:]-actual_clean[:,score_start_hop:].to(pred)
    return {k:d[:,:,b,f].square().mean()/scales[k] for k,(b,f) in GROUPS.items()}


def main():
    # Scoped real train-only parity/gradient probe, no optimizer or model.
    import argparse
    import json
    import tempfile
    import numpy as np
    from n1_moderate_mask_ceiling import (EXPECTED_PREFLIGHT,EXPECTED_MANIFEST,observe,pcm,HOPS)
    from n1_easy_mask_ceiling import measure
    from n1_mixture_renderer import valid_pcm
    from train_n1_mixture_fork import recover_target
    from train_n1_gain_diversity import canonical,digest
    from train_preliminary import CONTEXT,SCORE,renderer_identity,decode
    from train_n1_moderate_diversity import source_hash,source_manifest,SCHEMA
    from train_dnr_prototype import exact_bytes,unique_json
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('new-root','new-manifest','preflight','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True)
    a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or a.output.resolve().is_relative_to(a.new_root.resolve()):raise ValueError('Fresh output outside inputs')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=EXPECTED_PREFLIGHT));cfg=pf['config']
    if cfg['schema']!=SCHEMA or cfg['new_manifest_sha256']!=EXPECTED_MANIFEST or cfg['source_sha256']!=source_hash() or cfg['plan_sha256']!=digest(canonical(pf['plan'])) or any(pf[k]!=0 for k in ('optimizer_updates','dev_audio_accessed','test_audio_accessed')):raise ValueError('Exact frozen train preflight drift')
    plan=pf['plan']['novel_fixed_cases'];ids={c[k]['id'] for c in plan for k in ('primary','donor')}
    if len(plan)!=32 or len(ids)!=16:raise ValueError('Frozen train case count drift')
    rows=source_manifest(exact_bytes(a.new_manifest,expected_sha=EXPECTED_MANIFEST))
    bank={};receipts={}
    for r in rows:
        if r['id'] not in ids:continue
        if r['split']!='train' or r['reserve']:raise ValueError('Train-only source required')
        v,rc=decode(a.new_root,r)
        if rc!=pf['decoded_train_receipts'][r['id']] or rc['decoded_sha256']!=r['expected_decoded_sha256']:raise ValueError('Exact source receipt mismatch')
        bank[r['id']]=(r,v);receipts[r['id']]=rc
    if set(bank)!=ids:raise ValueError('Source coverage mismatch')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if renderer_identity(renderer)!=cfg['renderer_identity']:raise ValueError('Renderer drift')
    clean=[];projected=[];clean_pcm=[];proj_pcm=[]
    for c in plan:
        target=recover_target(bank,c);f=target[1];_,v=measure(target)
        if not valid_pcm(v) or not valid_pcm(f):raise ValueError('Preflight requires PCM legal exact targets')
        clean.append(f[:,:CONTEXT+SCORE]);projected.append(v[:,:CONTEXT+SCORE]);clean_pcm.append(pcm(f));proj_pcm.append(pcm(v))
    clean=torch.tensor(np.stack(clean),dtype=torch.float64);projected=torch.tensor(np.stack(projected),dtype=torch.float64)
    length=CONTEXT+SCORE;cut=CONTEXT//BLOCK
    with tempfile.TemporaryDirectory(prefix='hb-render-observation-',dir=a.output.parent) as temp:
        tmp=Path(temp)
        # exact real renderer batched observations and recheck reset parity
        xc=observe(clean_pcm,renderer,tmp,True);xp=observe(proj_pcm,renderer,tmp,True)
        if not np.array_equal(xc[0],observe(clean_pcm[:1],renderer,tmp,False)[0]) or not np.array_equal(xp[-1],observe(proj_pcm[-1:],renderer,tmp,False)[0]):raise ValueError('Actual observation reset parity changed')
    if renderer_identity(renderer)!=cfg['renderer_identity']:raise ValueError('Renderer changed during parity')
    get=lambda x:torch.from_numpy(x[:,:,:18*7].reshape(32,HOPS,18,7)[...,list(FIELD_INDICES)]).double()
    actual_c,actual_p=get(xc),get(xp)
    cq,pq=(torch.round(x*32768)/32768 for x in (clean,projected))
    obs=RendererObservation(length);obs32=RendererObservation(length,dtype=torch.float32)
    # Bounded memory: only one clip at a time for numerical verification.
    with torch.inference_mode():
        actuals=[actual_c,actual_p];quant=[cq,pq];continuous=[clean,projected]
        parity={}
        for name,x,q,ref in zip(('clean','projected'),continuous,quant,actuals):
            v=torch.cat([obs(z[None]) for z in q])
            f=torch.cat([obs(z[None]) for z in x])
            low=torch.cat([obs32(z[None]).double() for z in q])
            err=(v-ref).abs()
            # Double recursion/convolution numerical discrepancy should remain
            # many orders smaller than one PCM input LSB. No tolerance changes.
            if float(err.max())>2e-9:raise ValueError('Analytic vs actual observation exceeds 2e-9 absolute')
            parity[name]={'double_vs_actual_max_abs':float(err.max()),
                'double_vs_actual_max_abs_per_field':err.reshape(-1,5).amax(0).tolist(),
                'continuous_vs_actual_max_abs':float((f-ref).abs().max()),
                'continuous_vs_actual_rms':float((f-ref).square().mean().sqrt()),
                'float32_vs_actual_max_abs':float((low-ref).abs().max()),
                'float32_vs_actual_rms':float((low-ref).square().mean().sqrt())}
        scales=calibrated_scales(actual_c,cut)
    gradients={}
    # Frozen predetermined cases cover four independent train pairs and
    # both ratios. This is backpropagation verification, not model fitting.
    for i in (0,9,18,31):
        x=projected[i:i+1].clone().requires_grad_(True)
        target=actual_c[i:i+1]
        y=obs(x);terms=components(y,target,cut,scales)
        direction=(clean[i:i+1]-x.detach())
        direction=direction/torch.linalg.vector_norm(direction).clamp_min(1e-30)
        eps=1e-6
        with torch.no_grad():
            plus=components(obs(x.detach()+eps*direction),target,cut,scales)
            minus=components(obs(x.detach()-eps*direction),target,cut,scales)
        row={}
        for k,t in terms.items():
            g=torch.autograd.grad(t,x,retain_graph=True)[0]
            if not bool(torch.isfinite(g).all()):raise ValueError('Nonfinite observation gradient')
            autod=float((g*direction).sum());fd=float((plus[k]-minus[k])/(2*eps))
            row[k]={'value':float(t.detach()),'gradient_l2':float(torch.linalg.vector_norm(g)),
                    'directional_autodiff':autod,'directional_finite_difference':fd,'directional_abs_disagreement':abs(autod-fd)}
        # Scale comparison only: common pooled clean FX waveform power,
        # not proposed final composite weights.
        w=(x[...,CONTEXT:]-clean[i:i+1,...,CONTEXT:]).square().mean()/clean[...,CONTEXT:].square().mean()
        g=torch.autograd.grad(w,x)[0]
        row['pooled_waveform_comparator']={'value':float(w.detach()),'gradient_l2':float(torch.linalg.vector_norm(g))}
        gradients[str(i)]=row
    z=torch.zeros_like(projected[:1]).requires_grad_(True)
    zz=components(obs(z),actual_c[:1],cut,scales)
    zg=torch.autograd.grad(sum(zz.values()),z)[0]
    if not bool(torch.isfinite(zg).all()):raise ValueError('Nonfinite exact silence gradient')
    report={'scope':'actual train-only finite causal filter parity and gradient probe; no model/optimizer, no threshold or app change',
            'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'preflight_sha256':EXPECTED_PREFLIGHT,
            'manifest_sha256':EXPECTED_MANIFEST,'renderer_identity':cfg['renderer_identity'],'source_receipts':receipts,
            'cases':len(plan),'actual_observation_batch_parity':2,'continuous_pcm_parity':parity,'calibrated_scales':scales,
            'gradient_rows':gradients,'zero_input_gradient_l2':float(torch.linalg.vector_norm(zg)),
            'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,
            'note':'Likelihood of first-order dead gradient at exact zero RMS is inherent; preserve waveform and spectral objective. Gradient component scales are evidence, not selected weights.'}
    with a.output.open('xb') as f:f.write(canonical(report))


if __name__=='__main__':main()
