"""Train-only privileged per-example mask-space comparison.

No learned model, no inference qualification. Spectral projection is a
starting feasible point; optimize *only* a per-case bounded complex mask.
Baseline: exact existing normalized spectral+waveform+PCM objective.
Companion: baseline plus independently calibrated differentiable actual
renderer-observation loss, frozen gradient-scale coefficient before any
optimization. Actual output is scored only after both final endpoints.
"""
import argparse
from pathlib import Path
import math
import statistics
import subprocess
import tempfile
import time

import numpy as np
import torch
from torch import nn
from torch.nn.functional import pad,relu

from causal_separator import PREFIX,HOP
from mask_panel import spectrum,synth,project
from n1_easy_mask_ceiling import R,measure
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed
from n1_moderate_mask_ceiling import (EXPECTED_PREFLIGHT,EXPECTED_MANIFEST,observe,pcm,pipe_render,rms,HOPS)
from n1_renderer_observation_loss import RendererObservation,calibrated_scales,components,FIELD_INDICES,GROUPS
from train_n1_gain_diversity import canonical,digest
from train_n1_mixture_fork import recover_target,stft,CONTEXT,SCORE,SCORE_START,SCORE_STOP,PCM_MIN,PCM_MAX,PCM_TOP_K
from n1_mixture_objective_audit import clean_mean_role_errors
from train_preliminary import decode,families,renderer_identity
from train_n1_moderate_diversity import source_manifest,source_hash,SCHEMA
from train_dnr_prototype import exact_bytes,unique_json

BUDGET=24
# Fixed diagnostic budget, not production training. A single Adam step
# covers at most .02 of an unconstrained mask coordinate initially,
# below 3% of the narrowest .707-wide interval; projection prevents drift.
LR=.02
SCHEMA_HYP='HB-N1-PRIVILEGED-OBSERVATION-1'


class FreeMask(nn.Module):
    def __init__(self,m):
        super().__init__()
        self.real=nn.Parameter(m.real[...,:-1].double().clone())
        self.imag=nn.Parameter(m.imag[...,1:-1].double().clone())
    def forward(self):
        re=torch.cat((self.real,self.real[...,-1:]),dim=-1)
        im=pad(self.imag,(1,1))
        return torch.complex(re,im)
    def project_(self):
        with torch.no_grad():
            self.real.clamp_(-R,1+R);self.imag.clamp_(-R,R)
    def validate(self):
        m=self().detach()
        if (not bool(torch.isfinite(m).all()) or float(m.real.min())<-R-1e-12 or float(m.real.max())>1+R+1e-12 or
            float(m.imag.abs().max())>R+1e-12 or not torch.equal(m.real[...,-2],m.real[...,-1]) or
            bool((m.imag[...,0]!=0).any()) or bool((m.imag[...,-1]!=0).any())):raise ValueError('Mask closure violation')


class PrivilegedCase:
    def __init__(self,target,actual_clean,obs,scales):
        # Preserve exact real float32 sum before double analysis, as real N1
        # input is the sum routed by existing float32 trainer/replay.
        raw=torch.from_numpy(target)[None]
        x=raw.sum(1)
        self.init=project(spectrum(x),spectrum(raw[:,0]),imag=R,extra=R)
        self.x=x.double();self.target=raw.double()
        self.z=spectrum(self.x);self.d=spectrum(self.target[:,0]);self.f=spectrum(self.target[:,1])
        self.targets=torch.stack((self.d,self.f),dim=2)
        # The padded prefix occupies three complete original STFT hops.
        # Exact central spectral score must match existing trainer indexing.
        ref=stft(self.x);off=PREFIX//HOP
        if PREFIX%HOP or not torch.allclose(ref,self.z[:,off:off+ref.shape[1]],rtol=0,atol=1e-12):raise ValueError('Padded/nonpadded spectral indexing drift')
        self.frame_slice=slice(SCORE_START+off,SCORE_STOP+off)
        self.wave_slice=slice(CONTEXT,CONTEXT+SCORE)
        self.actual_clean=actual_clean
        self.obs=obs;self.scales=scales
    def loss(self,mask,with_obs=True):
        dc=self.z*mask();fc=self.z-dc
        p=torch.stack((dc,fc),dim=2);s=self.frame_slice
        spectral=clean_mean_role_errors(p[:,s].transpose(1,2),self.targets[:,s].transpose(1,2),
                self.z[:,s].abs().square().sum((1,2,3)),(2,3,4)).mean()
        # Exact original WOLA; no trainable PCM and no per-hop state reset.
        dh=synth(dc,self.x.shape[-1]);fh=synth(fc,self.x.shape[-1]);w=torch.stack((dh,fh),dim=1)
        sl=self.wave_slice
        wave=clean_mean_role_errors(w[...,sl],self.target[...,sl],self.x[...,sl].square().sum((1,2)),(2,3)).mean()
        over=(relu(fh[...,:CONTEXT+SCORE]-PCM_MAX)+relu(PCM_MIN-fh[...,:CONTEXT+SCORE])).square().flatten(1)
        safety=(over.amax(1)+over.topk(PCM_TOP_K,dim=1).values.mean(1)+over.mean(1)).mean()
        vals={'spectral':spectral,'waveform':wave,'pcm':safety,'acoustic':spectral+wave+20*safety}
        if with_obs:
            detail=components(self.obs(fh[...,:CONTEXT+SCORE]),self.actual_clean,CONTEXT//240,self.scales)
            vals.update(detail);vals['observation']=torch.stack(tuple(detail.values())).mean()
        return vals,dh,fh


def tangent_norm(g,p):
    total=g[0].new_zeros(())
    for dx,v,(lo,hi) in zip(g,p,((-R,1+R),(-R,R))):
        dx=torch.where(((v.detach()<=lo+1e-12)&(dx>0))|((v.detach()>=hi-1e-12)&(dx<0)),0.,dx)
        total=total+dx.square().sum()
    return float(total.sqrt())


def scalar(v):return {k:float(t.detach()) for k,t in v.items()}


def load(a):
    pf=unique_json(exact_bytes(a.preflight,expected_sha=EXPECTED_PREFLIGHT));cfg=pf['config']
    if cfg['schema']!=SCHEMA or cfg['new_manifest_sha256']!=EXPECTED_MANIFEST or cfg['source_sha256']!=source_hash() or cfg['plan_sha256']!=digest(canonical(pf['plan'])) or any(pf[k]!=0 for k in ('optimizer_updates','dev_audio_accessed','test_audio_accessed')):raise ValueError('Training provenance drift')
    cases=pf['plan']['novel_fixed_cases'];ids={c[k]['id'] for c in cases for k in ('primary','donor')}
    if len(cases)!=32 or len(ids)!=16:raise ValueError('Frozen train scope drift')
    rows=source_manifest(exact_bytes(a.new_manifest,expected_sha=EXPECTED_MANIFEST));bank={};receipts={}
    for r in rows:
        if r['id'] not in ids:continue
        if r['split']!='train' or r['reserve']:raise ValueError('Train-only required')
        v,rc=decode(a.new_root,r)
        if rc!=pf['decoded_train_receipts'][r['id']] or rc['decoded_sha256']!=r['expected_decoded_sha256']:raise ValueError('Source receipt drift')
        bank[r['id']]=(r,v);receipts[r['id']]=rc
    if set(bank)!=ids:raise ValueError('Source completeness mismatch')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if renderer_identity(renderer)!=cfg['renderer_identity']:raise ValueError('Reference renderer drift')
    targets=[recover_target(bank,c) for c in cases]
    if not all(valid_pcm(t[1]) and valid_pcm(t[0]) and valid_pcm(t.sum(0)) for t in targets):raise ValueError('Frozen target PCM invalid')
    with tempfile.TemporaryDirectory(prefix='hb-mask-obs-target-',dir=a.output.parent) as temp:
        tmp=Path(temp);clean_pcms=[pcm(t[1]) for t in targets]
        actual=observe(clean_pcms,renderer,tmp,True)
        if not np.array_equal(actual[0],observe(clean_pcms[:1],renderer,tmp,False)[0]):raise ValueError('Actual observation reset parity changed')
    actual=torch.from_numpy(actual[:,:,:18*7].reshape(32,HOPS,18,7)[...,list(FIELD_INDICES)]).double()
    scales=calibrated_scales(actual,CONTEXT//240)
    return pf,cases,bank,receipts,renderer,targets,actual,scales


def gradient_preflight(cases,targets,actual,scales):
    obs=RendererObservation(CONTEXT+SCORE)
    rows=[]
    for i,t in enumerate(targets):
        problem=PrivilegedCase(t,actual[i:i+1],obs,scales)
        m=FreeMask(problem.init);m.project_();m.validate()
        v,_,_=problem.loss(m)
        params=tuple(m.parameters());names=('acoustic','observation',*GROUPS) if i%4==0 else ('acoustic','observation')
        g={}
        for k in names:
            grad=torch.autograd.grad(v[k],params,retain_graph=k!=names[-1])
            if not all(bool(torch.isfinite(q).all()) for q in grad):raise ValueError('Nonfinite mask-space gradient')
            g[k]={'l2':float(torch.sqrt(sum(q.square().sum() for q in grad))),'tangent_l2':tangent_norm(grad,params)}
        rows.append({'index':i,'pair':i//4,'target_sha256':cases[i]['target_sha256'],'ratio_db':cases[i]['pair']['requested_ratio_db'],
                     'initial':scalar(v),'gradient_norms':g})
    base=statistics.median(z['gradient_norms']['acoustic']['tangent_l2'] for z in rows)
    companion=statistics.median(z['gradient_norms']['observation']['tangent_l2'] for z in rows)
    if min(base,companion)<=0 or not all(math.isfinite(x) for x in (base,companion)):raise ValueError('Degenerate proposed weight')
    return rows,base,companion,base/companion


def optimize(problem,arm,weight):
    m=FreeMask(problem.init);m.project_();m.validate()
    opt=torch.optim.Adam(m.parameters(),lr=LR)
    hist=[];start=time.perf_counter()
    for step in range(1,BUDGET+1):
        opt.zero_grad(set_to_none=True)
        v,_,_=problem.loss(m,with_obs=arm=='observation')
        obj=v['acoustic']+(weight*v['observation'] if arm=='observation' else 0.)
        if not bool(torch.isfinite(obj)):raise ValueError('Nonfinite privileged objective')
        obj.backward()
        if not all(p.grad is not None and bool(torch.isfinite(p.grad).all()) for p in m.parameters()):raise ValueError('Nonfinite mask gradient')
        opt.step();m.project_();m.validate()
        if step in (1,BUDGET//2,BUDGET):hist.append({'step':step,'preupdate_loss':float(obj.detach())})
    with torch.no_grad():
        end,dh,fh=problem.loss(m)
        m.validate();comp=float((dh+fh-problem.x).abs().max())
        if comp>3e-6:raise ValueError('WOLA complement changed')
    return fh[0].float().numpy(),dh[0].float().numpy(),scalar(end),hist,comp,time.perf_counter()-start


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('preflight','optimize'),required=True)
    for k in ('new-root','new-manifest','preflight','renderer-dll','renderer-profile','output','observation-parity-receipt'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--observation-parity-sha256',required=True)
    p.add_argument('--gradient-preflight',type=Path);p.add_argument('--gradient-preflight-sha256')
    a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or a.output.resolve().is_relative_to(a.new_root.resolve()):raise ValueError('Fresh output outside input')
    verified=unique_json(exact_bytes(a.observation_parity_receipt,expected_sha=a.observation_parity_sha256))
    observation_source=digest((Path(__file__).parent/'n1_renderer_observation_loss.py').read_bytes())
    if verified['source_sha256']!=observation_source or verified['preflight_sha256']!=EXPECTED_PREFLIGHT or verified['manifest_sha256']!=EXPECTED_MANIFEST or any(verified[k]!=0 for k in ('optimizer_updates','dev_audio_accessed','test_audio_accessed')):raise ValueError('Observation parity preflight drift')
    if any(v['double_vs_actual_max_abs']>2e-9 for v in verified['continuous_pcm_parity'].values()):raise ValueError('Actual observation parity not qualified')
    pf,cases,bank,receipts,renderer,targets,actual,scales=load(a)
    if verified['renderer_identity']!=renderer_identity(renderer) or verified['calibrated_scales']!=scales:raise ValueError('Actual clean loss calibration drift')
    config={'schema':SCHEMA_HYP,'source_sha256':digest(Path(__file__).read_bytes()),'obs_source_sha256':observation_source,'preflight_sha256':EXPECTED_PREFLIGHT,'manifest_sha256':EXPECTED_MANIFEST,
            'observation_parity_sha256':a.observation_parity_sha256,'renderer_identity':renderer_identity(renderer),'budget':BUDGET,'lr':LR,
            'weight_rule':'ratio of medians of initial feasible tangent acoustic and mean four calibrated observation gradient norms across all32 train cases',
            'scales':scales}
    if a.mode=='preflight':
        rows,base,obs,weight=gradient_preflight(cases,targets,actual,scales)
        out={'config':config,'source_receipts':receipts,'rows':rows,'median_acoustic_tangent_l2':base,'median_observation_tangent_l2':obs,
             'proposed_weight':weight,'mask_optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,'learned_model_updates':0}
        with a.output.open('xb') as f:f.write(canonical(out))
        return
    # This digest is furnished after *independent review* of actual group
    # scales/gradients, before any candidate optimization or renderer score.
    if not a.gradient_preflight or not a.gradient_preflight_sha256:raise ValueError('Independent weight preflight required')
    grad=unique_json(exact_bytes(a.gradient_preflight,expected_sha=a.gradient_preflight_sha256))
    if grad['config']!=config or grad['source_receipts']!=receipts or grad['mask_optimizer_updates']!=0:raise ValueError('Frozen gradient plan mismatch')
    weight=grad['proposed_weight'];med_a=statistics.median(r['gradient_norms']['acoustic']['tangent_l2'] for r in grad['rows']);med_b=statistics.median(r['gradient_norms']['observation']['tangent_l2'] for r in grad['rows'])
    if not math.isfinite(weight) or weight<=0 or weight!=med_a/med_b:raise ValueError('Weight drift')
    if [r['target_sha256'] for r in grad['rows']]!=[c['target_sha256'] for c in cases]:raise ValueError('Frozen gradient case identities changed')
    obs=RendererObservation(CONTEXT+SCORE);rr={arm:[] for arm in ('initial','acoustic','observation')}
    dll,profile,dotnet=renderer
    with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for i,(c,target) in enumerate(zip(cases,targets)):
            problem=PrivilegedCase(target,actual[i:i+1],obs,scales)
            with torch.no_grad():
                init=FreeMask(problem.init);init.project_();init.validate();vals,dh,fh=problem.loss(init)
                a0=fh[0].float().numpy();d0=dh[0].float().numpy();v0=scalar(vals);comp0=float((dh+fh-problem.x).abs().max())
            original=measure(target)[1];start_diff=float(np.max(np.abs(original-a0)))
            if start_diff>3e-6:raise ValueError('Optimizing from different signed projection')
            aa=optimize(problem,'acoustic',weight);bb=optimize(problem,'observation',weight)
            d,f=target;cx=rms(pipe_render(pipe,pcm(f)));bx=rms(pipe_render(pipe,pcm(d+f)))
            if int((cx.max(1)>=max(1.,float(cx.max())*.05)).sum())!=c['clean_digital']['active']:raise ValueError('Clean renderer reference drift')
            for arm,res in [('initial',(a0,d0,v0,[],comp0,0.)),('acoustic',aa),('observation',bb)]:
                candidate,est_dx,loss,history,comp,elapsed=res
                good=valid_pcm(candidate);outputs={'clean':cx,'baseline':bx}
                if good:outputs['candidate']=rms(pipe_render(pipe,pcm(candidate)))
                digital=score_outputs(outputs,d,f)
                if digital['quiet_clean_active_blocks']!=c['clean_digital']['quiet'] or digital['clean_energy']!=c['clean_digital']['energy']:raise ValueError('Exact clean scoring mismatch')
                score=slice(CONTEXT,CONTEXT+SCORE)
                wave_error=lambda pred,ref:float(np.sum((pred[...,score].astype(np.float64)-ref[...,score])**2)/np.sum(ref[...,score].astype(np.float64)**2))
                rr[arm].append({'index':i,'pair':i//4,'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256'],
                    'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')],
                    'candidate_valid':good,'dx_valid_pcm':valid_pcm(est_dx),'renderer':digital,
                    'fx_waveform_error':wave_error(candidate,f),'dx_waveform_error':wave_error(est_dx,d),
                    'loss_final':loss,'history':history,'wola_complement_max_abs':comp,'optimizer_seconds':elapsed,'initializer_f32_vs_f64_maxabs':start_diff})
            print({'index':i,'mask_updates_per_arm':BUDGET,'acoustic_valid':rr['acoustic'][-1]['candidate_valid'],'observation_valid':rr['observation'][-1]['candidate_valid']},flush=True)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual reference pipe failed')
    if renderer_identity(renderer)!=config['renderer_identity']:raise ValueError('Renderer changed')
    out={'config':config,'gradient_preflight_sha256':a.gradient_preflight_sha256,'observation_coefficient':weight,'source_receipts':receipts,
         'mask_optimizer_updates_per_arm':32*BUDGET,'learned_model_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,
         'scope':'Privileged fixed-example mask optimization, same update count and original bound, no learnability or generalization claim',
         'summary':{name:summarize_mixed(rows) for name,rows in rr.items()},'rows':rr}
    with a.output.open('xb') as f:f.write(canonical(out))


if __name__=='__main__':main()
