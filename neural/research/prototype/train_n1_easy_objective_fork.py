"""Matched 96-update N1 easy-stage learning fork; no external/test access.

Eight fixed train-only independent family pairs, each real crop at two moderate
ratios, repeated equally. Half of updates are isolated class-balanced replay.
Only objective scaling differs: historical per-role or clean-mean energy.
"""
import argparse
import hashlib
import math
from pathlib import Path
import shutil
import time

import numpy as np
import torch
from torch.nn import functional as F

from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from subband import Head
from train_dnr_prototype import exact_bytes, unique_json
from train_n1_gain_diversity import ROLES,canonical,crop_case,digest,evaluate,model_hash
from train_n1_waveform_fork import fork_payload,restore_fork,snapshot_receipts
from train_n1_mixture_fork import (SCHEMA as PARENT_SCHEMA,CONTEXT,SCORE,SCORE_START,SCORE_STOP,
    PCM_MIN,PCM_MAX,PCM_TOP_K,PARENT_STEPS,parent_artifacts,real_crop,aligned_pair,recover_target,
    stft,normalized_role_errors,direct_terms,source_hash,load_exact_bank)
from n1_mixture_objective_audit import clean_mean_role_errors,measure_terms

SCHEMA='HB-N1-EASY-OBJECTIVE-FORK-2'
UPDATES=96
MILESTONES=(48,96)
RATIOS=(0,-6)
PAIR_COUNT=8
MIN_SHARED_BLOCKS=10
MAX_FULL_SCORE_RATIO_DEVIATION_DB=3.


def easy_source_hash():
    folder=Path(__file__).resolve().parent
    return digest(canonical({'script':digest(Path(__file__).read_bytes()),
        'objective_audit':digest((folder/'n1_mixture_objective_audit.py').read_bytes()),
        'prior_mixture_source':source_hash()}))


def ratio_db(e):
    if min(e)<=0 or not all(math.isfinite(x) for x in e):return None
    return 10*math.log10(e[1]/e[0])


def support(target):
    with torch.inference_mode():
        t=torch.from_numpy(target[None])
        wav=t[...,CONTEXT:CONTEXT+SCORE].double().square().sum((2,3))[0].tolist()
        spec=[float(stft(t[:,i])[:,SCORE_START:SCORE_STOP].abs().double().square().sum()) for i in (0,1)]
    return {'waveform_role_energy':wav,'spectral_role_energy':spec,
            'waveform_fx_dx_db':ratio_db(wav),'spectral_fx_dx_db':ratio_db(spec)}


def remixture(bank,case,requested):
    p,pm=real_crop(bank,case['primary'],forced_start=case['primary_pcm']['start'])
    q,qm=real_crop(bank,case['donor'],case['primary']['requested_shift_samples'],
                   forced_start=case['donor_pcm']['start'])
    if pm!=case['primary_pcm'] or qm!=case['donor_pcm']:raise ValueError('Old frozen geometry changed')
    d,f,dm,fm=(p,q,pm,qm) if case['primary']['role']=='dx' else (q,p,qm,pm)
    t,info=aligned_pair(d,f,requested,dm,fm)
    checks=support(t)
    return {**case,'pair':info,'target_sha256':digest(t.tobytes()),'easy_score_support':checks},t


def build_easy(bank,pf):
    # Source-only acceptance, no model scores. Use deterministic existing draw
    # order and only distinct DX/FX components; require genuine shared 50ms
    # (a quarter of the score) and moderate full-window energies in BOTH domains.
    excluded={c[k]['component'] for c in pf['realized']['diagnostic_pairs'] for k in ('primary','donor')}
    excluded_ids={c[k]['id'] for c in pf['realized']['diagnostic_pairs'] for k in ('primary','donor')}
    if len(excluded)!=12 or len(excluded_ids)!=12:raise ValueError('Historic corrective holdout changed')
    mixed=[];used=set();rejections=0
    for row in pf['realized']['updates']:
        if len(mixed)==PAIR_COUNT*2:break
        for c in row['batch']:
            if not c['mixed'] or c['pair']['shared_active_blocks']<MIN_SHARED_BLOCKS:continue
            families={c[k]['component'] for k in ('primary','donor')}
            ids={c[k]['id'] for k in ('primary','donor')}
            if families&excluded or ids&excluded_ids:raise ValueError('Historic corrective holdout leaked into optimizer draws')
            if families&used or len(families)!=2:continue
            cases=[]
            for ratio in RATIOS:
                case,t=remixture(bank,c,ratio);s=case['easy_score_support']
                if any(s[k] is None or abs(s[k]-ratio)>MAX_FULL_SCORE_RATIO_DEVIATION_DB
                       for k in ('waveform_fx_dx_db','spectral_fx_dx_db')):break
                cases.append({**case,'easy_pair':len(mixed)//2,'previous_step':row['step']})
            if len(cases)!=len(RATIOS):rejections+=1;continue
            mixed.extend(cases);used|=families
            if len(mixed)==PAIR_COUNT*2:break
    if len(mixed)!=PAIR_COUNT*2:raise ValueError('No eight input-feasible moderate pair families')
    # Prefer actual native quiet replay and distinct families; fixed order,
    # no output-based ranking. Replay role balance is DX vs residual, with
    # one music residual role slot every fourth isolated update.
    raw=[c for r in pf['realized']['updates'] if not r['mixed'] for c in r['batch']]
    pools={role:[] for role in ROLES}
    for role in ROLES:
        options=[c for c in raw if c['primary']['role']==role]
        if role=='fx':
            options.sort(key=lambda c:(0 if 'natural' in c['primary'] else 1,
                                       c['primary']['gain_db'],c['primary']['component']))
        seen=set()
        for c in options:
            family=c['primary']['component']
            if family in excluded or c['primary']['id'] in excluded_ids:raise ValueError('Historic corrective holdout leaked into replay')
            if family in seen:continue
            pools[role].append(c);seen.add(family)
            if len(pools[role])==(1 if role=='mx' else 8):break
        if len(pools[role])!=(1 if role=='mx' else 8):raise ValueError('Insufficient isolated replay roles')
    updates=[];cursor={r:0 for r in ROLES}
    for step in range(1,UPDATES+1):
        mix=step%2==0;i=(step-1)//2
        if mix:
            # Each two-ratio pair stays together; two independent family pairs
            # per update. Exactly twelve visits for every case across 48 updates.
            first=(i*2)%PAIR_COUNT;second=(first+1)%PAIR_COUNT
            batch=mixed[first*2:first*2+2]+mixed[second*2:second*2+2]
        else:
            roles=('dx','fx','dx','mx' if i%4==0 else 'fx');batch=[]
            for role in roles:
                batch.append(pools[role][cursor[role]%len(pools[role])]);cursor[role]+=1
        updates.append({'step':step,'global_step':PARENT_STEPS+step,'mixed':mix,'batch':batch})
    visit={c['target_sha256']:0 for c in mixed}
    for row in updates:
        if row['mixed']:
            for c in row['batch']:visit[c['target_sha256']]+=1
    if len(visit)!=16 or set(visit.values())!={12}:raise ValueError('Unequal or duplicate fixed pair exposures')
    return {'scope':'eight fixed train family pairs / matched mono, no unseen claim',
        'pair_candidates_rejected_support':rejections,'fixed_pairs':mixed,'isolated_pools':pools,
        'updates':updates,'isolated_replay_role_counts':cursor,'mixed_case_visits':visit}


def terms(head,x,t,objective):
    # Replay is exactly the established objective code path in both arms.
    # Overlap-only normalization cannot affect singleton replay arithmetic.
    if (objective=='per-role' or bool((t.square().sum((2,3))>0).sum(1).eq(1).all())):
        return direct_terms(head,x,t)
    z=stft(x);y=torch.stack([stft(t[:,i]) for i in (0,1)],2)
    est,_=head(z);dx=est[:,:,0];pred=torch.stack((dx,z-dx),2)
    cut=slice(SCORE_START,SCORE_STOP)
    spec=clean_mean_role_errors(pred[:,cut].transpose(1,2),y[:,cut].transpose(1,2),
                               z[:,cut].abs().square().sum((1,2,3)),(2,3,4)).mean()
    w=full_sequence(SoloStage(head,'n1'),x)[:,:2]
    score=slice(CONTEXT,CONTEXT+SCORE)
    waveform=clean_mean_role_errors(w[...,score],t[...,score],x[...,score].square().sum((1,2)),(2,3)).mean()
    residual=w[:,1,:,:CONTEXT+SCORE]
    over=(F.relu(residual-PCM_MAX)+F.relu(PCM_MIN-residual)).square().flatten(1)
    safety=(over.amax(1)+over.topk(PCM_TOP_K,dim=1).values.mean(1)+over.mean(1)).mean()
    return spec,waveform,safety


def update(head,opt,target,objective):
    head.train();opt.zero_grad(set_to_none=True);total={k:0. for k in ('spectral','waveform','pcm','total')}
    for start in (0,2):
        t=target[start:start+2];v=terms(head,t.sum(1),t,objective)
        loss=v[0]+v[1]+20*v[2]
        if not bool(torch.isfinite(loss)):raise ValueError('Nonfinite easy objective')
        (.5*loss).backward()
        for k,z in zip(('spectral','waveform','pcm','total'),(*v,loss)):total[k]+=.5*float(z.detach())
    norm=torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True);opt.step()
    return total,float(norm)


def fixed_metrics(head,bank,plan):
    rows=[]
    with torch.inference_mode():
        head.eval()
        for case in plan['fixed_pairs']:
            t=torch.from_numpy(recover_target(bank,case)[None]);x=t.sum(1)
            w=full_sequence(SoloStage(head,'n1'),x)[:,:2];s=slice(CONTEXT,CONTEXT+SCORE)
            q=t[...,s];pred=w[...,s]
            energy=q.square().sum((2,3))[0]
            errors=(pred-q).square().sum((2,3))[0]/energy
            output=pred.square().sum((2,3))[0]/energy
            # For residual-complement architecture, all-DX/all-FX predictors
            # have one normalized error exactly one; report counterpart too.
            rows.append({'pair':case['easy_pair'],'requested_ratio_db':case['pair']['requested_ratio_db'],
                'target_sha256':case['target_sha256'],'waveform_error_power_ratio':errors.tolist(),
                'waveform_output_power_ratio':output.tolist(),
                'all_dx_error_power_ratio':[float(energy[1]/energy[0]),1.],
                'all_fx_error_power_ratio':[1.,float(energy[0]/energy[1])],
                'routed_over_pcm16':int(((w[:,1,:,:CONTEXT+SCORE]<PCM_MIN)|
                                         (w[:,1,:,:CONTEXT+SCORE]>PCM_MAX)).sum())})
    return rows


def snapshot(out,step):return out/f'evaluated-local{step:03d}-global{PARENT_STEPS+step:04d}.pt'


def preserve(out,step,sha):
    current=out/'current.pt';dest=snapshot(out,step);rc=snapshot_receipts(out)
    if str(step) in rc and rc[str(step)]!=sha:raise ValueError('Snapshot drift')
    if not dest.exists():
        partial=dest.with_suffix('.partial');shutil.copyfile(current,partial)
        exact_bytes(partial,expected_sha=sha,cap=128*1024**2);partial.replace(dest)
    exact_bytes(dest,expected_sha=sha,cap=128*1024**2)
    rc[str(step)]=sha;tmp=out/'evaluated_receipts.json.partial';tmp.write_bytes(canonical(rc));tmp.replace(out/'evaluated_receipts.json')


def save(out,payload):
    tmp=out/'current.pt.partial';current=out/'current.pt';torch.save(payload,tmp);tmp.replace(current)
    sha=digest(current.read_bytes());step=payload['cursor']
    if step in MILESTONES:preserve(out,step,sha)
    return sha


def verify_easy_lineage(folder,sha,ready):
    """Require a completed final model; no best-snapshot selection."""
    run=unique_json(exact_bytes(folder/'run.json'));result=unique_json(exact_bytes(folder/'result.json'))
    if (run.get('schema')!=SCHEMA or run.get('objective') not in ('per-role','clean-mean')
        or any(run.get(k)!=v for k,v in ready['binding'].items()) or run.get('easy_source_sha256')!=easy_source_hash()
        or run.get('updates')!=UPDATES or run.get('evaluated_local_steps')!=list(MILESTONES)
        or run.get('weights')!={'spectral':1.,'waveform':1.,'pcm':20.} or run.get('clip_norm')!=5.
        or result.get('config')!=run or result.get('checkpoint_sha256')!=sha):
        raise ValueError('Completed easy candidate provenance mismatch')
    plan=unique_json(exact_bytes(folder/'plan.json',expected_sha=run['easy_plan_sha256']))
    if plan!=ready['plan']:raise ValueError('Frozen easy plan changed')
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    opt=torch.optim.Adam(head.parameters(),lr=run['lr'])
    cp=restore_fork(folder/'current.pt',sha,head,opt,run);rc=snapshot_receipts(folder)
    if (cp['cursor']!=UPDATES or cp['global_step']!=PARENT_STEPS+UPDATES
        or set(rc)!={str(s) for s in MILESTONES} or rc[str(UPDATES)]!=sha
        or rc!=result.get('evaluated_checkpoint_sha256')
        or result.get('final')!=cp['evaluations'][-1]['evaluations'] or result.get('interim')!=cp['evaluations'][:-1]
        or any(h['case_sha256']!=digest(canonical(r)) or h['mixed_input']!=r['mixed']
               for h,r in zip(cp['history'],plan['updates']))):
        raise ValueError('Completed easy checkpoint history mismatch')
    for s,h in rc.items():exact_bytes(snapshot(folder,int(s)),expected_sha=h,cap=128*1024**2)
    return run,plan,head.eval()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('preflight','train'),required=True)
    for k in ('root','manifest','selection','parent-folder','census','preflight','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','preflight-sha256'):p.add_argument('--'+k,required=True)
    p.add_argument('--easy-preflight',type=Path);p.add_argument('--easy-preflight-sha256')
    p.add_argument('--objective',choices=('per-role','clean-mean'));p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args();a.threads=4
    torch.set_num_threads(4);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.resolve().is_relative_to(a.parent_folder.resolve()):raise ValueError('Fresh output outside parent')
    run,selected,receipt,prior,parent_result,old_plan,head,opt,binding=parent_artifacts(a)
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if (pf.get('schema')!=PARENT_SCHEMA or pf.get('binding')!=binding or pf.get('optimizer_updates')!=0
        or digest(canonical(pf['realized']))!=pf['realized_sha256']):raise ValueError('Exact prior preflight mismatch')
    bank,decoded=load_exact_bank(a,selected,prior,train_only=True)
    plan=build_easy(bank,pf);plan_hash=digest(canonical(plan));bindings={**binding,'updates':UPDATES,
        'prior_mixture_preflight_sha256':a.preflight_sha256,'easy_source_sha256':easy_source_hash(),'easy_plan_sha256':plan_hash}
    if a.mode=='preflight':
        if a.output.exists() or a.objective or a.resume_checkpoint_sha256:raise ValueError('Fresh preflight only')
        before=model_hash(head)
        probes=[]
        for c in plan['updates'][0]['batch']+plan['updates'][1]['batch']:
            t=torch.from_numpy(recover_target(bank,c)[None]);m=measure_terms(head,t)
            probes.append({'target_sha256':c['target_sha256'],'mixed':c['mixed'],'metrics':m})
        if model_hash(head)!=before or any(v.grad is not None for v in head.parameters()):raise ValueError('Mutated parent preflight')
        result={'schema':SCHEMA,'binding':bindings,'plan':plan,'probes':probes,
                'initial_fixed_train_metrics':fixed_metrics(head,bank,plan),
                'optimizer_updates':0,'validation_audio_accessed':0,'test_audio_accessed':0}
        with a.output.open('xb') as f:f.write(canonical(result))
        return
    if not a.objective or not a.easy_preflight or not a.easy_preflight_sha256:raise ValueError('Reviewed easy preflight required')
    ready=unique_json(exact_bytes(a.easy_preflight,expected_sha=a.easy_preflight_sha256))
    if (ready.get('binding')!=bindings or ready.get('plan')!=plan or ready.get('optimizer_updates')!=0):
        raise ValueError('Easy preflight plan drift')
    config={'schema':SCHEMA,**bindings,'objective':a.objective,'easy_preflight_sha256':a.easy_preflight_sha256,
        'evaluated_local_steps':list(MILESTONES),'weights':{'spectral':1.,'waveform':1.,'pcm':20.},
        'clip_norm':5.,'batch':4,'microbatch':2,'lr':run['lr'],'runtime':run['runtime']}
    artifacts=(('run',config),('plan',plan),('selection_receipt',receipt),('decoded_train_receipts',decoded))
    out=a.output
    if a.resume_checkpoint_sha256:
        if (out/'result.json').exists() or any(exact_bytes(out/(n+'.json'))!=canonical(o) for n,o in artifacts):
            raise ValueError('Resume artifacts drift or completed trial')
        cp=restore_fork(out/'current.pt',a.resume_checkpoint_sha256,head,opt,config)
        cursor,history,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
        if any(h['case_sha256']!=digest(canonical(r)) for h,r in zip(history,plan['updates'])):raise ValueError('Resume case drift')
        if cursor in MILESTONES:
            preserve(out,cursor,a.resume_checkpoint_sha256)
        rc=snapshot_receipts(out)
        if set(rc)!={str(s) for s in MILESTONES if s<=cursor}:raise ValueError('Snapshot set mismatch')
        for s,h in rc.items():exact_bytes(snapshot(out,int(s)),expected_sha=h,cap=128*1024**2)
    else:
        if out.exists():raise ValueError('Fresh candidate output required')
        out.mkdir(parents=True)
        for n,o in artifacts:(out/(n+'.json')).write_bytes(canonical(o))
        cursor,history,ev,elapsed=0,[],[],0.
        save(out,fork_payload(head,opt,config,0,history,ev,0.))
    start=time.perf_counter()
    for row in plan['updates'][cursor:]:
        t=torch.from_numpy(np.stack([recover_target(bank,c) for c in row['batch']]))
        losses,norm=update(head,opt,t,a.objective);step=row['step']
        history.append({'step':step,'global_step':row['global_step'],'case_sha256':digest(canonical(row)),
                        'mixed_input':row['mixed'],'loss':losses,'gradient_norm':norm})
        if step in MILESTONES:
            metrics={'fixed_train_pairs':fixed_metrics(head,bank,plan)}
            if step==UPDATES:
                # Only final original disclosed dev regression. Never decode or
                # optimize against independently frozen external comparison.
                val_selected={k:v for k,v in selected.items() if k[0]=='val'}
                from train_n1_gain_diversity import bank_from_selection
                vb,vr=bank_from_selection(a.root,val_selected)
                if vr!={i:prior[i] for i in vb}:raise ValueError('Regression source changed')
                cases=[crop_case(vb,r) for role in ROLES for r in old_plan['isolated_regression']['val/'+role]]
                metrics['val']=evaluate(head,cases,run['train_level_boundaries'])
            ev.append({'step':step,'global_step':row['global_step'],'evaluations':metrics})
        if step%24==0:
            sha=save(out,fork_payload(head,opt,config,step,history,ev,elapsed+time.perf_counter()-start))
            print({'objective':a.objective,'step':step,'checkpoint_sha256':sha},flush=True)
    sha=digest((out/'current.pt').read_bytes())
    result={'scope':'easy fixed-set train learnability; disclosed isolated dev regression only; not independent mixed qualification',
        'config':config,'checkpoint_sha256':sha,'evaluated_checkpoint_sha256':snapshot_receipts(out),
        'initial_fixed_train_metrics':ready['initial_fixed_train_metrics'],'interim':ev[:-1],'final':ev[-1]['evaluations'],
        'elapsed_training_seconds':elapsed+time.perf_counter()-start,'test_audio_accessed':0,'external_audio_accessed':0}
    with (out/'result.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
