"""Matched warm-started 96-step N1 causal tap-spacing research diagnostic.

Real left context, identical scored 200ms support/gains, actual family
selection already frozen. No production, external or qualification/test audio.
"""
import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import random
import time
import shutil
from collections import Counter

import numpy as np
import torch
from torch.nn import functional as F
from causal_separator import FRAME,HOP,full_sequence,Stream
from n1_n2_poc import SoloStage
from n1_context_branch import ContextHead,inherit
from train_n1_mixture_fork import (parent_artifacts,recover_target,stft,PCM_MIN,PCM_MAX,PCM_TOP_K,
    SCORE_START,SCORE_STOP,CONTEXT,SCORE,SPAN)
from train_n1_gain_diversity import canonical,digest,model_hash,bank_from_selection
from train_n1_moderate_diversity import source_manifest,new_bank,source_hash as predecessor_source
from n1_moderate_renderer import verify_descendant
from train_dnr_prototype import exact_bytes,unique_json
from n1_mixture_objective_audit import clean_mean_role_errors
from train_n1_waveform_fork import restore_fork
from subband import Head

EXTRA=5760 # shared multiple of 128-sample STFT hop and 240-sample renderer tick
LONG_CONTEXT=CONTEXT+EXTRA
LONG_SPAN=SPAN+EXTRA
UPDATES=96
PARENT=912
CHECKPOINTS=(48,96)
SCHEMA='HB-N1-TAP-SPACING-1'
RESERVE=[('exp-libri-4831','exp-esc-27724'),('exp-dnr-003261','exp-esc-61252'),
         ('exp-libri-4323','exp-esc-30226'),('exp-libri-3915','exp-esc-18766')]


def source_hash():
    return digest(canonical({'self':digest(Path(__file__).read_bytes()),
        'branch':digest(Path(__file__).with_name('n1_context_branch.py').read_bytes()),
        'moderate_renderer':digest(Path(__file__).with_name('n1_moderate_renderer.py').read_bytes()),
        'moderate':predecessor_source()}))


def extended(bank,c):
    t=recover_target(bank,c)
    prefix=np.zeros((2,2,EXTRA),np.float32)
    for key in ('primary','donor'):
        if key not in c:continue
        row,pcm=bank[c[key]['id']]
        meta=c[key+'_pcm'];start=meta['start']
        if start<EXTRA:raise ValueError('Insufficient genuine left history')
        role=0 if c[key]['role']=='dx' else 1
        raw=pcm[:,start-EXTRA:start+SPAN].mean(axis=0,keepdims=True)
        w=np.repeat(raw,2,axis=0)
        w=np.asarray(w*meta['headroom_cap'],dtype=np.float32)
        w=np.asarray(w*meta['native_gain'],dtype=np.float32)
        if c['mixed']:
            factor=c['pair']['dx_ratio_gain' if role==0 else 'fx_ratio_gain']
            w=np.asarray(w*factor,dtype=np.float32)
            w=np.asarray(w*c['pair']['common_cap'],dtype=np.float32)
        if not np.array_equal(w[:,EXTRA:],t[role]):raise ValueError('Historic native scoring samples changed')
        prefix[role]=w[:,:EXTRA]
    v=np.concatenate((prefix,t),axis=-1)
    if v.shape!=(2,2,LONG_SPAN) or not np.isfinite(v).all():raise ValueError('Malformed genuine context')
    if min(float(v.min()),float(v.sum(0).min()))<PCM_MIN or max(float(v.max()),float(v.sum(0).max()))>PCM_MAX:
        raise ValueError('Real added history not PCM-representable; no gain change')
    if not np.array_equal(v[:,:,EXTRA:],t):raise ValueError('Original scored support drift')
    return v


def build_long_plan(oldbank,newbank,moderate):
    targets={};eligible={};rejects={}
    def scope(c,bank_label):
        ident=c['target_sha256']
        if ident not in targets and ident not in rejects:
            b=oldbank if bank_label=='old' else newbank
            try:
                v=extended(b,c)
                targets[ident]=v;eligible[ident]={**c,'bank':bank_label,'long_target_sha256':digest(v.tobytes())}
            except ValueError as exc:
                rejects[ident]={'reason':str(exc),'bank':bank_label,'mixed':c['mixed']}
        return ident in targets
    source=moderate['updates']['diverse']
    # All old mixed and isolated replay input hashes must survive as a group;
    # otherwise fail this exact scoped continuation before optimization.
    for r in source:
        for c in r['batch']:
            if c['bank']=='old' and not scope(c,'old'):raise ValueError('Old matched replay history unavailable: '+str(rejects[c['target_sha256']]))
    # Retain both ratios only for a complete two-ratio window. Every family
    # must retain at least one such genuine scored window; no model scores.
    pools={}
    for i in range(8):
        cs=moderate['novel_fixed_cases'][i*4:i*4+4];pool=[]
        for j in (0,2):
            supported=[scope(c,'new') for c in cs[j:j+2]]
            if all(supported):pool.append([eligible[c['target_sha256']] for c in cs[j:j+2]])
        if not pool:raise ValueError('One previously approved pair has no exact context-supported window')
        pools[i]=pool
    draws=Counter();novel_idx=0;updates=[]
    for r in source:
        if r['batch'][0]['bank']=='old':
            if not all(c['bank']=='old' for c in r['batch']):raise ValueError('Mixed source bank batch')
            batch=[eligible[c['target_sha256']] for c in r['batch']]
        else:
            if not r['mixed']:raise ValueError('Unexpected nonmixed new batch')
            batch=[]
            for pair in (novel_idx%8,(novel_idx+1)%8):
                ii=draws[pair]%len(pools[pair]);batch+=pools[pair][ii];draws[pair]+=1
            novel_idx+=2
        updates.append({'step':r['step'],'global_step':PARENT+r['step'],'mixed':r['mixed'],'batch':batch})
    if set(draws.values())!={6} or novel_idx!=48:raise ValueError('Unequal new family visits')
    all_novel=[c for p in pools.values() for pair in p for c in pair]
    return {'updates':updates,'new_fixed':all_novel,'history_rejections':rejects,'pair_visits':{str(k):v for k,v in draws.items()},
        'old_replay_unchanged':True,'genuine_prefix_extra':EXTRA,'scored_samples':SCORE,
        'scope':'identical ancestry, same old isolated+mixed replay; balanced long-context eligible new family draws'},targets


def attach_optimizer(parent,oldopt,head):
    if len(oldopt.param_groups)!=1:raise ValueError('Expected one historical Adam group')
    opt=torch.optim.Adam(head.parameters(),lr=oldopt.param_groups[0]['lr'])
    for key,value in oldopt.param_groups[0].items():
        if key!='params':opt.param_groups[0][key]=copy.deepcopy(value)
    old=dict(parent.named_parameters())
    for name,param in head.named_parameters():
        if name in old:
            if not torch.equal(param,old[name]):raise ValueError('Warm model state mismatch')
            opt.state[param]=copy.deepcopy(oldopt.state[old[name]])
        elif not name.startswith('context_branch.'):raise ValueError('Unexpected new parameter')
    check_optimizer(head,opt,0)
    return opt


def check_optimizer(head,opt,cursor):
    params=dict(head.named_parameters());expected={p for name,p in params.items() if cursor or not name.startswith('context_branch.')}
    if set(opt.state)!=expected:raise ValueError('Named Adam state partition changed')
    for name,p in params.items():
        if p not in expected:continue
        moments=opt.state[p];step=cursor if name.startswith('context_branch.') else PARENT+cursor
        if float(moments['step'])!=step or any(moments[k].shape!=p.shape or moments[k].dtype!=p.dtype or not torch.isfinite(moments[k]).all()
            for k in ('exp_avg','exp_avg_sq')):raise ValueError('Invalid named Adam moments or step')


def terms(head,t):
    x=t.sum(1);z=stft(x);clean=torch.stack([stft(t[:,i]) for i in (0,1)],2)
    est,_=head(z);dx=est[:,:,0];pred=torch.stack((dx,z-dx),2)
    cut=slice(SCORE_START+EXTRA//HOP,SCORE_STOP+EXTRA//HOP)
    spec=clean_mean_role_errors(pred[:,cut].transpose(1,2),clean[:,cut].transpose(1,2),
        z[:,cut].abs().square().sum((1,2,3)),(2,3,4)).mean()
    w=full_sequence(SoloStage(head,'n1'),x)[:,:2];s=slice(LONG_CONTEXT,LONG_CONTEXT+SCORE)
    wave=clean_mean_role_errors(w[...,s],t[...,s],x[...,s].square().sum((1,2)),(2,3)).mean()
    residual=w[:,1,:,EXTRA:LONG_CONTEXT+SCORE]
    over=(F.relu(residual-PCM_MAX)+F.relu(PCM_MIN-residual)).square().flatten(1)
    safety=(over.amax(1)+over.topk(PCM_TOP_K,dim=1).values.mean(1)+over.mean(1)).mean()
    return spec,wave,safety


def optimize(head,opt,t):
    head.train();opt.zero_grad(set_to_none=True);total=np.zeros(4)
    for i in (0,2):
        v=terms(head,t[i:i+2]);loss=v[0]+v[1]+20*v[2]
        if not torch.isfinite(loss):raise ValueError('Nonfinite context loss')
        (.5*loss).backward()
        total+=.5*np.asarray([float(q.detach()) for q in (*v,loss)])
    g={name:float(p.grad.double().norm()) for name,p in head.named_parameters() if name.startswith('context_branch.') and p.grad is not None}
    if len(g)!=4 or not all(np.isfinite(x) for x in g.values()):raise ValueError('Missing/nonfinite branch gradients')
    norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step()
    return {'loss':total.tolist(),'gradient_norm':norm,'branch_gradient_norms':g}


def metrics(head,cases,targets):
    out=[];s=slice(LONG_CONTEXT,LONG_CONTEXT+SCORE)
    with torch.inference_mode():
        head.eval()
        for c in cases:
            t=torch.from_numpy(targets[c['target_sha256']][None]);x=t.sum(1)
            w=full_sequence(SoloStage(head,'n1'),x)[:,:2];p=w[...,s];q=t[...,s]
            e=q.square().sum((2,3))[0]
            errs=(p-q).square().sum((2,3))[0]/e
            powers=p.square().sum((2,3))[0]/e
            if not torch.isfinite(errs).all():raise ValueError('Fixed mixed role energy missing')
            out.append({'target_sha256':c['target_sha256'],'long_target_sha256':c['long_target_sha256'],
                'ratio_db':c['pair']['requested_ratio_db'],'waveform_error_power_ratio':errs.tolist(),
                'waveform_output_power_ratio':powers.tolist(),'all_dx_error_power_ratio':[float(e[1]/e[0]),1.],
                'all_fx_error_power_ratio':[1.,float(e[0]/e[1])],
                'whole_prefix_over_pcm16':int(((w[:,1,:,:LONG_CONTEXT+SCORE]<PCM_MIN)|(w[:,1,:,:LONG_CONTEXT+SCORE]>PCM_MAX)).sum())})
    return out


def parity(parent,heads,v):
    x=torch.from_numpy(v[None]).sum(1)
    with torch.inference_mode():
        p=full_sequence(SoloStage(parent.eval(),'n1'),x)
        checks={}
        for key,head in heads.items():
            s=SoloStage(head.eval(),'n1')
            w=full_sequence(s,x)
            if not torch.equal(p,w):raise ValueError('Inherited branch not exact identity')
            stream=Stream(s);chunks=[];expected=0
            for offset in range(0,x.shape[-1],240):
                r=stream.push(x[...,offset:offset+240])
                if r.start!=expected:raise ValueError('Stream continuity')
                expected+=r.samples.shape[-1];chunks.append(r.samples)
            r=stream.flush()
            if r.start!=expected:raise ValueError('Stream flush continuity')
            chunks.append(r.samples);actual=torch.cat(chunks,-1)
            err=float((w-actual).abs().max())
            if err>3e-6:raise ValueError('Inherited stream/batch drift')
            checks[key]={'identity_bit_exact':True,'stream_max_abs':err,'params':sum(z.numel() for z in head.parameters())}
    return checks


def save(out,head,opt,config,step,history,ev,elapsed):
    check_optimizer(head,opt,step)
    payload={'config':config,'cursor':step,'global_step':PARENT+step,'model':head.state_dict(),'optimizer':opt.state_dict(),
        'history':history,'evaluations':ev,'elapsed_training_seconds':elapsed,
        'python_rng_state':random.getstate(),'torch_rng_state':torch.get_rng_state()}
    tmp=out/'current.pt.partial';path=out/'current.pt';torch.save(payload,tmp);tmp.replace(path);sha=digest(path.read_bytes())
    if step in CHECKPOINTS:
        dest=out/f'evaluated-{step:03d}.pt';tmp=dest.with_suffix('.partial')
        if not dest.exists():shutil.copyfile(path,tmp);exact_bytes(tmp,expected_sha=sha,cap=128*1024**2);tmp.replace(dest)
        exact_bytes(dest,expected_sha=sha,cap=128*1024**2)
    return sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('mode','parent-checkpoint-sha256','census-sha256','new-manifest-sha256','moderate-preflight-sha256','moderate-parent-sha256'):
        p.add_argument('--'+k,required=True)
    for k in ('root','manifest','selection','parent-folder','census','new-root','new-manifest','moderate-preflight','moderate-parent','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--preflight',type=Path);p.add_argument('--preflight-sha256');p.add_argument('--dilation',type=int,choices=(1,16))
    p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args();a.threads=4
    torch.set_num_threads(4);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if any(a.output.resolve().is_relative_to(x.resolve()) for x in (a.parent_folder,a.moderate_parent,a.root,a.new_root)):
        raise ValueError('Output outside private input roots')
    _,selected,_,prior,_,_,_,_,_=parent_artifacts(a)
    pf=unique_json(exact_bytes(a.moderate_preflight,expected_sha=a.moderate_preflight_sha256))
    parent,pc=verify_descendant(a.moderate_parent,a.moderate_parent_sha256,pf,a.moderate_preflight_sha256,'diverse')
    op=torch.optim.Adam(parent.parameters(),lr=pc['lr'])
    restore_fork(a.moderate_parent/'current.pt',a.moderate_parent_sha256,parent,op,pc)
    ids=set(pf['decoded_old_receipts'])
    chosen={k:[r for r in rr if r['id'] in ids] for k,rr in selected.items() if k[0]=='train'}
    oldbank,oldrc=bank_from_selection(a.root,chosen)
    if oldrc!=pf['decoded_old_receipts']:raise ValueError('Exact admitted old sources changed')
    source=source_manifest(exact_bytes(a.new_manifest,expected_sha=a.new_manifest_sha256))
    reserved={i for r in RESERVE for i in r}
    rf={f for r in source if r['id'] in reserved for f in r['families']}
    novel_ids={r[k]['id'] for r in pf['plan']['novel_fixed_cases'] for k in ('primary','donor')}
    if novel_ids&reserved or any(r['id'] in novel_ids and set(r['families'])&rf for r in source):
        raise ValueError('New reserve family intersects prior training')
    # Do not decode the reserved data here, even though prior preflight
    # decoded these as original candidate sources. Optimizer reads only exact
    # families selected in previous completed training.
    optim_sources=[r for r in source if r['id'] in novel_ids]
    bank,rc=new_bank(a.new_root,optim_sources,prior)
    if rc!={i:pf['decoded_train_receipts'][i] for i in novel_ids}:raise ValueError('Actual novel source changed')
    plan,targets=build_long_plan(oldbank,bank,pf['plan'])
    common={'schema':SCHEMA,'source_sha256':source_hash(),'moderate_parent_sha256':a.moderate_parent_sha256,
        'moderate_preflight_sha256':a.moderate_preflight_sha256,'parent_model_sha256':model_hash(parent),
        'parent_global_step':PARENT,'new_manifest_sha256':a.new_manifest_sha256,'plan_sha256':digest(canonical(plan)),
        'updates':UPDATES,'evaluated_local_steps':list(CHECKPOINTS),'long_context':LONG_CONTEXT,'score':SCORE,
        'branch_seed':19273,'lr':pc['lr'],'threads':4,'dilations':[1,16],'dev_reserve_pairs':list(map(list,RESERVE))}
    if a.mode=='preflight':
        if a.output.exists() or a.dilation or a.resume_checkpoint_sha256:raise ValueError('Fresh source-only preflight')
        heads={d:inherit(parent,d) for d in (1,16)}
        check=parity(parent,heads,targets[plan['new_fixed'][0]['target_sha256']])
        # Verify initial gradients and after-first-step gradients with cloned
        # model/Adam only; the actual checkpoint parent remains untouched.
        probes={}
        t=torch.from_numpy(np.stack([targets[c['target_sha256']] for c in plan['updates'][1]['batch']]))
        for d,head in heads.items():
            opt=attach_optimizer(parent,op,head)
            before=model_hash(head);one=optimize(head,opt,t);check_optimizer(head,opt,1)
            two=optimize(head,opt,t);check_optimizer(head,opt,2)
            if not all(x>0 for x in two['branch_gradient_norms'].values()) or model_hash(head)==before:raise ValueError('Branch gradient dead after first update')
            probes[str(d)]={'optimizer_updates_on_discarded_clone':2,'one':one,'two':two}
        result={'config':common,'plan':plan,'parity':check,'probes':probes,
            'initial_new_fixed':metrics(parent,plan['new_fixed'],targets),'retained_parent_optimizer_updates':0,
            'reserve_audio_accessed':0,'test_audio_accessed':0}
        with a.output.open('xb') as f:f.write(canonical(result))
        return
    if a.mode!='train' or not a.preflight or not a.preflight_sha256 or not a.dilation:raise ValueError('Reviewed preflight required')
    ready=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if ready['config']!=common or ready['plan']!=plan or ready['retained_parent_optimizer_updates']!=0:raise ValueError('Freeze mismatch')
    cfg={**common,'dilation':a.dilation,'preflight_sha256':a.preflight_sha256};h=inherit(parent,a.dilation);opt=attach_optimizer(parent,op,h)
    out=a.output
    if a.resume_checkpoint_sha256:
        if (out/'result.json').exists() or exact_bytes(out/'run.json')!=canonical(cfg) or exact_bytes(out/'plan.json')!=canonical(plan):
            raise ValueError('Resume config/plan mismatch')
        cp=torch.load(io.BytesIO(exact_bytes(out/'current.pt',expected_sha=a.resume_checkpoint_sha256,cap=128*1024**2)),map_location='cpu',weights_only=True)
        cursor,history,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
        if (cp['config']!=cfg or cp['global_step']!=PARENT+cursor or len(history)!=cursor or
            [z['step'] for z in history]!=list(range(1,cursor+1)) or
            any(z['case_sha256']!=digest(canonical(r)) for z,r in zip(history,plan['updates'])) or
            [z['step'] for z in ev]!=[i for i in CHECKPOINTS if i<=cursor]):
            raise ValueError('Resume history mismatch')
        h.load_state_dict(cp['model'],strict=True);opt.load_state_dict(cp['optimizer']);check_optimizer(h,opt,cursor)
        random.setstate(cp['python_rng_state']);torch.set_rng_state(cp['torch_rng_state'])
    else:
        out.mkdir(parents=True,exist_ok=False)
        for n,o in [('run',cfg),('plan',plan)]: (out/(n+'.json')).write_bytes(canonical(o))
        cursor,history,ev,elapsed=0,[],[],0.
        save(out,h,opt,cfg,0,history,ev,0.)
    start=time.perf_counter()
    for r in plan['updates'][cursor:]:
        t=torch.from_numpy(np.stack([targets[c['target_sha256']] for c in r['batch']]))
        z=optimize(h,opt,t);step=r['step']
        history.append({'step':step,'global_step':PARENT+step,'case_sha256':digest(canonical(r)),**z})
        if step in CHECKPOINTS:ev.append({'step':step,'new_fixed':metrics(h,plan['new_fixed'],targets)})
        if step%24==0:
            sha=save(out,h,opt,cfg,step,history,ev,elapsed+time.perf_counter()-start)
            print({'dilation':a.dilation,'step':step,'sha':sha},flush=True)
    result={'config':cfg,'checkpoint_sha256':digest((out/'current.pt').read_bytes()),'evaluations':ev,
        'elapsed_training_seconds':elapsed+time.perf_counter()-start,'reserve_audio_accessed':0,'test_audio_accessed':0}
    with (out/'result.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
