"""Reviewed exact per-case gradient balance of frozen privileged masks.

This wrapper preserves the previously executed source/gradient preflight
and its original code hash unchanged. New frozen per-case weights are
allowed only for *privileged per-example representation feasibility*, not
proposed as shared learned-model training weights. Both arms retain exact
mask geometry, initialization, optimizer, LR and 24-update budget.
"""
import argparse
from pathlib import Path
import math
import statistics
import subprocess

import numpy as np
import torch

from n1_privileged_observation_opt import (
    load,PrivilegedCase,FreeMask,optimize,scalar,BUDGET,LR,SCHEMA_HYP,
    EXPECTED_PREFLIGHT,EXPECTED_MANIFEST,
)
from n1_renderer_observation_loss import RendererObservation
from n1_easy_mask_ceiling import measure
from n1_moderate_mask_ceiling import pcm,pipe_render,rms
from digital_replay import Renderer
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed
from train_n1_gain_diversity import canonical,digest
from train_n1_mixture_fork import CONTEXT,SCORE
from train_preliminary import families,renderer_identity
from train_dnr_prototype import exact_bytes,unique_json

GRADIENT_SHA='614d8e5e782684fe7e83438508685b17c1ea13c3cf8e7df278228d7910316646'
PARITY_SHA='89a3368fe683550ee9c86bec3a54a8897bb29decbf689f8e162cc0bf93bbafa2'
PROPOSAL_SOURCE_SHA='ab90026c72fbe7de40f6d847008b16490bce6d1b1bdfb69967ad2fc172fa9df4'


def freeze(a):
    root=Path(__file__).resolve().parent
    if digest((root/'n1_privileged_observation_opt.py').read_bytes())!=PROPOSAL_SOURCE_SHA:raise ValueError('Executed preflight source changed')
    g=unique_json(exact_bytes(a.gradient_preflight,expected_sha=GRADIENT_SHA))
    p=unique_json(exact_bytes(a.observation_parity_receipt,expected_sha=PARITY_SHA))
    c=g['config']
    if (c['source_sha256']!=PROPOSAL_SOURCE_SHA or c['schema']!=SCHEMA_HYP or c['preflight_sha256']!=EXPECTED_PREFLIGHT or c['manifest_sha256']!=EXPECTED_MANIFEST or c['observation_parity_sha256']!=PARITY_SHA
        or c['budget']!=BUDGET or c['lr']!=LR or c['scales']!=p['calibrated_scales'] or c['obs_source_sha256']!=digest((root/'n1_renderer_observation_loss.py').read_bytes())
        or any(g[k]!=0 for k in ('mask_optimizer_updates','learned_model_updates','dev_audio_accessed','test_audio_accessed'))
        or any(p[k]!=0 for k in ('optimizer_updates','dev_audio_accessed','test_audio_accessed'))):raise ValueError('Exact actual preflight context changed')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=EXPECTED_PREFLIGHT));cases=pf['plan']['novel_fixed_cases']
    if len(cases)!=32 or len(g['rows'])!=32:raise ValueError('Frozen count mismatch')
    weights=[]
    for i,(r,z) in enumerate(zip(g['rows'],cases)):
        if r['index']!=i or r['target_sha256']!=z['target_sha256']:raise ValueError('Frozen case identity drift')
        aa=r['gradient_norms']['acoustic']['tangent_l2'];bb=r['gradient_norms']['observation']['tangent_l2']
        if min(aa,bb)<=0 or not all(math.isfinite(v) for v in (aa,bb)):raise ValueError('Degenerate frozen gradient')
        weights.append({'ordinal':i,'target_sha256':r['target_sha256'],'acoustic_tangent_l2':aa,'observation_tangent_l2':bb,'coefficient':aa/bb})
    return {'schema':'HB-N1-PRIVILEGED-OBSERVATION-PERCASE-1','wrapper_source_sha256':digest(Path(__file__).read_bytes()),
            'proposal_config':c,'gradient_preflight_sha256':GRADIENT_SHA,'observation_parity_sha256':PARITY_SHA,
            'weight_rule':'one frozen initial feasible tangent gradient norm ratio per actual train case, acoustic over mean four calibrated observation groups; no subsequent adjustment',
            'case_weights_sha256':digest(canonical(weights)),'case_weights':weights,
            'mask_optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,
            'scope':'independently reviewed privileged mask-space representation diagnostic; not shared learned-model objective'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('freeze','run'),required=True)
    for k in ('preflight','gradient-preflight','observation-parity-receipt','output'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('new-root','new-manifest','renderer-dll','renderer-profile','weight-plan'):
        p.add_argument('--'+k,type=Path)
    p.add_argument('--dotnet');p.add_argument('--weight-plan-sha256')
    a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh output')
    design=freeze(a)
    if a.mode=='freeze':
        with a.output.open('xb') as f:f.write(canonical(design))
        return
    if any(v is None for v in (a.new_root,a.new_manifest,a.renderer_dll,a.renderer_profile,a.dotnet,a.weight_plan,a.weight_plan_sha256)):raise ValueError('Complete actual run provenance required')
    if a.output.resolve().is_relative_to(a.new_root.resolve()):raise ValueError('Fresh output outside input data')
    frozen=unique_json(exact_bytes(a.weight_plan,expected_sha=a.weight_plan_sha256))
    if frozen!=design:raise ValueError('Frozen per-case weight plan changed')
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    pf,cases,bank,receipts,renderer,targets,actual,scales=load(a)
    grad=unique_json(exact_bytes(a.gradient_preflight,expected_sha=GRADIENT_SHA));config=frozen['proposal_config']
    if grad['source_receipts']!=receipts or scales!=config['scales'] or renderer_identity(renderer)!=config['renderer_identity']:raise ValueError('Actual source/calibration mismatch')
    obs=RendererObservation(CONTEXT+SCORE);rr={name:[] for name in ('initial','acoustic','observation')}
    dll,profile,dotnet=renderer
    with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for i,(c,target,weight) in enumerate(zip(cases,targets,frozen['case_weights'])):
            if c['target_sha256']!=weight['target_sha256']:raise ValueError('Frozen target weight mismatch')
            coefficient=weight['coefficient']
            problem=PrivilegedCase(target,actual[i:i+1],obs,scales)
            with torch.no_grad():
                init=FreeMask(problem.init);init.project_();init.validate()
                vals,dh,fh=problem.loss(init)
                a0=fh[0].float().numpy();d0=dh[0].float().numpy();v0=scalar(vals)
                comp0=float((dh+fh-problem.x).abs().max())
            start_diff=float(np.max(np.abs(measure(target)[1]-a0)))
            if start_diff>3e-6:raise ValueError('Unexpected signed-mask initialization')
            aa=optimize(problem,'acoustic',coefficient);bb=optimize(problem,'observation',coefficient)
            d,f=target
            cx=rms(pipe_render(pipe,pcm(f)));bx=rms(pipe_render(pipe,pcm(d+f)))
            for arm,res in [('initial',(a0,d0,v0,[],comp0,0.)),('acoustic',aa),('observation',bb)]:
                candidate,est_dx,loss,hist,comp,elapsed=res
                good=valid_pcm(candidate);outputs={'clean':cx,'baseline':bx}
                if good:outputs['candidate']=rms(pipe_render(pipe,pcm(candidate)))
                digital=score_outputs(outputs,d,f)
                if (digital['clean_threshold_active_blocks']!=c['clean_digital']['active'] or digital['quiet_clean_active_blocks']!=c['clean_digital']['quiet'] or digital['clean_energy']!=c['clean_digital']['energy']):raise ValueError('Exact clean scorer mismatch')
                s=slice(CONTEXT,CONTEXT+SCORE)
                def error(v,t):
                    return float(np.sum((v[...,s].astype(np.float64)-t[...,s])**2)/np.sum(t[...,s].astype(np.float64)**2))
                objective=loss['acoustic']+(coefficient*loss['observation'] if arm=='observation' else 0.)
                rr[arm].append({'index':i,'pair':i//4,'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256'],
                    'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')],
                    'candidate_valid':good,'dx_valid_pcm':valid_pcm(est_dx),'renderer':digital,
                    'fx_waveform_error':error(candidate,f),'dx_waveform_error':error(est_dx,d),'observation_coefficient':coefficient,
                    'loss_final':loss,'objective_final':objective,'objective_initial_for_arm':v0['acoustic']+(coefficient*v0['observation'] if arm=='observation' else 0.),
                    'history':hist,'wola_complement_max_abs':comp,'optimizer_seconds':elapsed,'initializer_f32_vs_f64_maxabs':start_diff})
            print({'index':i,'updates_per_arm':BUDGET,'acoustic_valid':rr['acoustic'][-1]['candidate_valid'],'observation_valid':rr['observation'][-1]['candidate_valid']},flush=True)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual reference pipe failed')
    if renderer_identity(renderer)!=config['renderer_identity']:raise ValueError('Renderer identity changed')
    out={'weight_plan_sha256':a.weight_plan_sha256,'frozen_weight_plan':frozen,'source_receipts':receipts,
         'mask_optimizer_updates_per_arm':32*BUDGET,'learned_model_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,
         'scope':'Actual privileged fixed-example bounded representation feasibility, no model or generalization claim',
         'summary':{k:summarize_mixed(v) for k,v in rr.items()},'rows':rr}
    with a.output.open('xb') as f:f.write(canonical(out))


if __name__=='__main__':main()
