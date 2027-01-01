"""Exact corrected560 descendant: natural FX exposure, class-projection comparison.
Research-only, not deployment or representative POC. Both arms share all draws,
loss weights, actual waveform, frozen evaluation, Adam state and update budget.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

import numpy as np
import torch
from subband import Head
from train_dnr_prototype import exact_bytes, unique_json
from train_n1_gain_diversity import (
    CONTEXT,SCORE,ROLES,analysis,bank_from_selection,build_plan,canonical,crop_case,
    digest,evaluate,exact_source_hash,level_boundaries,model_hash,reviewed_selection,
    select_crop,training_gain_plan)
from train_n1_waveform_fork import (
    fork_source_sha256,check_optimizer,restore_fork,fork_payload,update_fork,
    snapshot_receipts)
from n1_gain_renderer_diagnostic import verify_completed_lineage
from n1_mask_attribution import audit_census,source_census,PARENT_SHA as BASE_SHA
from n1_gradient_competition import per_example
from train_preliminary import rms

SCHEMA='HB-N1-NATURAL-PROJECTION-FORK-1'
PARENT_SHA='cabf300034b9a5ad8a4b0ecf0835e7d8c23b2213618c81e76f8ed3763c0cffe1'
CENSUS_SHA='cd84b9bb77ac635ddc456f1dfbae5bbf47b19d7b702936ec95fcb97307d4a143'
PARENT_STEPS=560
FORK_STEPS=160
EVALUATED_LOCAL=(80,160)
WEIGHTS={'waveform':1.,'pcm':20.}
TELEMETRY_CADENCE={'first_local_steps':[1,2],'period_local_steps':20,'every_natural_override_step':True}


def projection_source_sha256():
    root=Path(__file__).resolve().parent
    h=hashlib.sha256()
    for name in ('train_n1_projection_fork.py','n1_mask_attribution.py','n1_gradient_competition.py',
                 'n1_gain_renderer_diagnostic.py','train_n1_waveform_fork.py','train_n1_gain_diversity.py','subband.py',
                 'causal_separator.py','n1_n2_poc.py','train_preliminary.py','train_dnr_prototype.py'):
        h.update(name.encode()+b'\0'+(root/name).read_bytes())
    return h.hexdigest()


def new_plan(selected,base,prior,seed,census):
    full=build_plan(selected,PARENT_STEPS+FORK_STEPS,seed)
    if canonical({**full,'updates':full['updates'][:400]})!=canonical(base):
        raise ValueError('Original native400 plan prefix mismatch')
    def localize(row,start):
        return {**row,'global_step':row['step'],'step':row['step']-start}
    if canonical({**full,'updates':[localize(r,400) for r in full['updates'][400:560]]})!=canonical(prior):
        raise ValueError('Original corrected560 continuation plan mismatch')
    natural={}
    for row in census['census']:
        if row['role']!='fx' or not row['selected_is_near']:continue
        if row['component'] in natural:raise ValueError('Duplicate natural FX family in reviewed census')
        natural[row['component']]=row
    if len(natural)!=34:raise ValueError('Expected exact 34 natural FX near-rail families')
    touched=set(); rows=[]; draws={r:0 for r in ROLES}
    for r in full['updates'][560:]:
        row=localize(r,560);batch=[]
        for case in row['batch']:
            draws[case['role']]+=1; group=case['component']
            if case['role']=='fx' and group in natural and group not in touched:
                n=natural[group];touched.add(group)
                if case['id']!=n['id']:raise ValueError('Natural override would change family source identity')
                case={**case,'gain_db':0,'natural_override':{
                    'start':n['start'],'cap':n['cap'],'score_peak':n['score_peak'],
                    'score_rms':n['score_rms'],'crest_db':n['crest_db'],
                    'original_gain_db':case['gain_db']}}
            batch.append(case)
        rows.append({**row,'batch':batch})
    if touched!=set(natural) or draws!={'dx':320,'mx':20,'fx':300}:
        raise ValueError('Exact matched exposure role/family budget mismatch')
    return {**full,'updates':rows}


def parent_artifacts(a):
    if a.parent_checkpoint_sha256!=PARENT_SHA or a.census_sha256!=CENSUS_SHA:
        raise ValueError('Only independently reviewed exact corrected560 and train census')
    folder=a.parent_folder;base_folder=a.base_folder
    run=unique_json(exact_bytes(folder/'run.json'))
    base=unique_json(exact_bytes(base_folder/'run.json'))
    if (run.get('schema')!='HB-N1-WAVEFORM-PCM-FORK-1' or run.get('arm')!='waveform-pcm'
            or run.get('fork_source_sha256')!=fork_source_sha256()
            or run.get('parent_checkpoint_sha256')!=BASE_SHA
            or run.get('parent_plan_sha256')!=base['plan_sha256']
            or run.get('parent_config_sha256')!=digest(canonical(base))
            or run.get('weight_decision',{}).get('weights')!=WEIGHTS
            or run.get('source_sha256')!=exact_source_hash()
            or run.get('runtime')!=base.get('runtime')
            or run.get('threads')!=a.threads
            or run.get('lr')!=.001 or run.get('batch')!=4 or run.get('microbatch')!=2
            or base.get('arm')!='native' or base.get('updates')!=400):
        raise ValueError('Exact corrected parent source, runtime or objective mismatch')
    actual={'python':sys.version.split()[0],'torch':str(torch.__version__),
            'numpy':np.__version__,'ffmpeg':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]}
    if actual!=run['runtime']:raise ValueError('Parent runtime version mismatch')
    manifest=exact_bytes(a.manifest,expected_sha=run['manifest_sha256'])
    selection=exact_bytes(a.selection,expected_sha=run['selection_sha256'])
    selected,receipt=reviewed_selection(manifest,selection)
    for f in (folder,base_folder):
        if unique_json(exact_bytes(f/'selection_receipt.json'))!=receipt:
            raise ValueError('Historical approved selection changed')
    if run['selected_decode_sha256']!=base['selected_decode_sha256']:
        raise ValueError('Historical decoded provenance changed')
    decoded=unique_json(exact_bytes(folder/'decoded_receipts.json',expected_sha=run['selected_decode_sha256']))
    old_base=unique_json(exact_bytes(base_folder/'plan.json',expected_sha=base['plan_sha256']))
    old_prior=unique_json(exact_bytes(folder/'plan.json',expected_sha=run['plan_sha256']))
    census=unique_json(exact_bytes(a.census,expected_sha=a.census_sha256))
    audit_census(census,base,{k:v for k,v in selected.items() if k[0]=='train'})
    plan=new_plan(selected,old_base,old_prior,run['seed'],census)
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    opt=torch.optim.Adam(head.parameters(),lr=.001)
    state=restore_fork(folder/'current.pt',PARENT_SHA,head,opt,run)
    result=unique_json(exact_bytes(folder/'result.json'))
    if not verify_completed_lineage(run,result,state,PARENT_SHA):
        raise ValueError('Expected exact completed corrected560 parent')
    prior_snapshots=unique_json(exact_bytes(folder/'evaluated_receipts.json'))
    if prior_snapshots!=result['evaluated_checkpoint_sha256']:raise ValueError('Parent evaluated receipt mismatch')
    for local,sha in prior_snapshots.items():
        exact_bytes(folder/f'evaluated-local{int(local):03d}-global{400+int(local):03d}.pt',
                    expected_sha=sha,cap=128*1024**2)
    check_optimizer(head,opt,PARENT_STEPS)
    binding={'parent_checkpoint_sha256':PARENT_SHA,'parent_config_sha256':digest(canonical(run)),
        'parent_global_step':PARENT_STEPS,'updates':FORK_STEPS,'manifest_sha256':run['manifest_sha256'],
        'selection_sha256':run['selection_sha256'],'parent_plan_sha256':run['plan_sha256'],
        'native400_plan_sha256':base['plan_sha256'],'plan_sha256':digest(canonical(plan)),
        'selected_decode_sha256':run['selected_decode_sha256'],'parent_model_sha256':model_hash(head),
        'source_sha256':run['source_sha256'],'projection_source_sha256':projection_source_sha256(),
        'parent_fork_source_sha256':run['fork_source_sha256'],'census_sha256':CENSUS_SHA,
        'threads':a.threads,'seed':run['seed']}
    return run,selected,receipt,decoded,result,plan,head,opt,census,binding


def validate_natural(bank,plan,census):
    by_id={r['id']:r for r in census['census']}; natural_waves={}
    for row in plan['updates']:
        for case in row['batch']:
            if 'natural_override' not in case:continue
            expected=by_id[case['id']]; actual,wave=source_census(*bank[case['id']])
            if any(expected[k]!=v for k,v in actual.items()):
                raise ValueError('Natural selected crop drift')
            override=case['natural_override']
            if any(override[k]!=expected[k] for k in ('start','cap','score_peak','score_rms','crest_db')):
                raise ValueError('Frozen natural exposure override drift')
            if case['gain_db']!=0 or np.abs(wave).max()>.950001:
                raise ValueError('Natural exposure cannot amplify')
            natural_waves[case['id']]=wave
    if len(natural_waves)!=34:raise ValueError('Incomplete checked natural exposure')
    return natural_waves


def prepare_batch(bank,item,natural_waves):
    spectra=[];waves=[]
    for c in item['batch']:
        if 'natural_override' in c:
            n=c['natural_override'];wave=natural_waves[c['id']]
            meta={'crop_start':n['start'],'native_rms':rms(wave[:,CONTEXT:CONTEXT+SCORE]),'headroom_gain':n['cap']}
        else:wave,meta=select_crop(*bank[c['id']],c['crop_seed'])
        spectra.append({'z':analysis(wave),**c,**meta});waves.append(wave)
    z,labels,applied=training_gain_plan(spectra,False)
    pcm=torch.cat([torch.from_numpy(w[None])*r['applied_gain'] for w,r in zip(waves,applied)],0)
    return z,pcm,labels,applied


def global_dot(a,b):
    if len(a)!=len(b) or any(x.shape!=y.shape for x,y in zip(a,b)):
        raise ValueError('Mismatched class gradient vectors')
    v=sum(float((x.detach().double()*y.detach().double()).sum()) for x,y in zip(a,b))
    if not math.isfinite(v):raise ValueError('Nonfinite global dot')
    return v


def projected_gradients(dx,neg,project=True):
    d=global_dot(dx,neg);aa=global_dot(dx,dx);bb=global_dot(neg,neg)
    conflict=d<0
    if project and conflict:
        if aa<=0 or bb<=0:raise ValueError('Nonzero conflict with zero norm')
        # Simultaneous: both corrections use the original vectors. Compute
        # coefficients and additions in float64, cast only the final average.
        da=[x.double()-(d/bb)*y.double() for x,y in zip(dx,neg)]
        nb=[y.double()-(d/aa)*x.double() for x,y in zip(dx,neg)]
    else:
        da=[x.double() for x in dx];nb=[y.double() for y in neg]
    mean=tuple(.5*(a+b) for a,b in zip(dx,neg))
    combined=tuple((.5*(a+b)).to(x.dtype) for a,b,x in zip(da,nb,dx)) if project and conflict else mean
    m2=global_dot(mean,mean);g2=global_dot(combined,combined)
    stats={'conflict':conflict,'projection_applied':project and conflict,'raw_dot':d,
        'raw_norm_dx':math.sqrt(aa),'raw_norm_neg':math.sqrt(bb),
        'raw_cosine':d/math.sqrt(aa*bb) if aa and bb else None,
        'exact_zero_dx':aa==0,'exact_zero_neg':bb==0,
        'raw_average_norm':math.sqrt(m2),'projected_average_norm':math.sqrt(g2),
        'projected_pair_dot':global_dot(da,nb),
        'raw_dx_derivative_along_negative_average':-global_dot(dx,mean),
        'raw_neg_derivative_along_negative_average':-global_dot(neg,mean),
        'raw_dx_derivative_along_negative_projected':-global_dot(dx,combined),
        'raw_neg_derivative_along_negative_projected':-global_dot(neg,combined),
        'projected_cancellation':g2<=1e-24*max(aa+bb,1e-30)}
    return combined,stats


def class_gradients(head,z,pcm,labels):
    if tuple(bool(v) for v in labels)!=(True,False,True,False):
        raise ValueError('Expected exact paired two-class batch')
    head.train();params=tuple(head.parameters())
    classes=[None,None];losses={t:0. for t in ('spectral','waveform','pcm','total')}
    for i in (0,2):
        vals,_=per_example(head,z[i:i+2],pcm[i:i+2],labels[i:i+2])
        combined=vals[0]+vals[1]+20*vals[2]
        if not bool(torch.isfinite(combined).all()):raise ValueError('Nonfinite class objective')
        for j,name in enumerate(('spectral','waveform','pcm')):losses[name]+=.5*float(vals[j].mean().detach())
        losses['total']+=.5*float(combined.mean().detach())
        for k in (0,1):
            g=tuple(.5*x.detach() for x in torch.autograd.grad(combined[k],params,retain_graph=k==0))
            classes[k]=g if classes[k] is None else tuple(x+y for x,y in zip(classes[k],g))
    return losses,classes


def adam_direction(metrics,classes,params,before):
    delta=tuple(p.detach()-q for p,q in zip(params,before))
    metrics['raw_dx_dot_actual_adam_delta']=global_dot(classes[0],delta)
    metrics['raw_neg_dot_actual_adam_delta']=global_dot(classes[1],delta)
    metrics['actual_adam_delta_norm']=math.sqrt(global_dot(delta,delta))
    return metrics


def update_projected(head,opt,z,pcm,labels):
    opt.zero_grad(set_to_none=True)
    losses,classes=class_gradients(head,z,pcm,labels)
    params=tuple(head.parameters())
    gradient,metrics=projected_gradients(*classes)
    for p,g in zip(params,gradient):p.grad=g
    norm=torch.nn.utils.clip_grad_norm_(params,5,error_if_nonfinite=True)
    before=tuple(p.detach().clone() for p in params);opt.step()
    return losses,float(norm),adam_direction(metrics,classes,params,before)


def telemetry_step(item):
    step=item['step']
    return (step in TELEMETRY_CADENCE['first_local_steps'] or step%TELEMETRY_CADENCE['period_local_steps']==0
            or any('natural_override' in c for c in item['batch']))


def update(head,opt,z,pcm,labels,arm,telemetry=False):
    if arm=='ordinary':
        metrics=None
        if telemetry:
            started=time.perf_counter()
            params=tuple(head.parameters());before=tuple(p.detach().clone() for p in params)
            snapshot=model_hash(head);mode=head.training
            py=random.getstate();rng=torch.get_rng_state().clone()
            # autograd.grad observes unweighted class contributions without
            # populating existing .grad buffers or updating Adam. Restore mode
            # and RNG even on failure, then run the original A update exactly.
            try:
                _,classes=class_gradients(head,z,pcm,labels)
                _,metrics=projected_gradients(*classes,project=False)
                if model_hash(head)!=snapshot or random.getstate()!=py or not torch.equal(torch.get_rng_state(),rng):
                    raise RuntimeError('Read-only A telemetry mutated model/RNG')
            finally:
                head.train(mode);random.setstate(py);torch.set_rng_state(rng)
            measured=time.perf_counter()-started
        losses,norm=update_fork(head,opt,z,pcm,labels,'waveform-pcm',WEIGHTS)
        if telemetry:
            started=time.perf_counter()
            metrics=adam_direction(metrics,classes,params,before)
            metrics['extra_read_only_telemetry_seconds']=measured+time.perf_counter()-started
        return losses,norm,metrics
    if arm=='projected':return update_projected(head,opt,z,pcm,labels)
    raise ValueError('Unknown optimization arm')


def snapshot_path(out,step):return out/f'evaluated-local{step:03d}-global{PARENT_STEPS+step:03d}.pt'


def preserve(out,step,sha):
    current=out/'current.pt';dest=snapshot_path(out,step);receipts=snapshot_receipts(out)
    if str(step) in receipts and receipts[str(step)]!=sha:raise ValueError('Immutable snapshot receipt mismatch')
    if not dest.exists():
        tmp=dest.with_suffix('.partial');shutil.copyfile(current,tmp)
        exact_bytes(tmp,expected_sha=sha,cap=128*1024**2);tmp.replace(dest)
    exact_bytes(dest,expected_sha=sha,cap=128*1024**2)
    receipts[str(step)]=sha
    tmp=out/'evaluated_receipts.json.partial';tmp.write_bytes(canonical(receipts));tmp.replace(out/'evaluated_receipts.json')


def verify_snapshots(out,cursor,sha):
    if cursor in EVALUATED_LOCAL:preserve(out,cursor,sha)
    prior=snapshot_receipts(out)
    if set(prior)!={str(s) for s in EVALUATED_LOCAL if s<=cursor}:raise ValueError('Missing immutable evaluated snapshots')
    for step,h in prior.items():exact_bytes(snapshot_path(out,int(step)),expected_sha=h,cap=128*1024**2)
    return prior


def save(out,payload):
    tmp=out/'current.pt.partial';current=out/'current.pt'
    torch.save(payload,tmp);tmp.replace(current);sha=digest(current.read_bytes())
    if payload['cursor'] in EVALUATED_LOCAL:preserve(out,payload['cursor'],sha)
    return sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('plan','train'),required=True)
    for k in ('root','manifest','selection','base-folder','parent-folder','census','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--parent-checkpoint-sha256',required=True);p.add_argument('--census-sha256',required=True)
    p.add_argument('--threads',type=int,default=4);p.add_argument('--arm',choices=('ordinary','projected'))
    p.add_argument('--resume',action='store_true');p.add_argument('--resume-checkpoint-sha256')
    p.add_argument('--expected-plan-sha256')
    a=p.parse_args()
    if not 1<=a.threads<=16 or a.resume!=bool(a.resume_checkpoint_sha256):
        raise ValueError('Bounded thread count and exact resume SHA required')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    run,selected,receipt,parent_decoded,parent_result,plan,head,opt,census,binding=parent_artifacts(a)
    if any(a.output.resolve().is_relative_to(f.resolve()) for f in (a.parent_folder,a.base_folder)):
        raise ValueError('New output must not be inside historical checkpoints')
    if a.mode=='plan':
        if a.output.exists() or a.arm or a.resume:raise ValueError('Fresh source-only plan receipt')
        out={'schema':SCHEMA,'scope':'source-only plan verification; no audio or optimizer update',
             'binding':binding,'plan':plan,'telemetry_cadence':TELEMETRY_CADENCE,'natural_overrides':34,'draws':{'dx':320,'fx':300,'mx':20},
             'validation_files_accessed':0,'test_files_accessed':0}
        with a.output.open('xb') as f:f.write(canonical(out))
        return
    if not a.arm or a.expected_plan_sha256!=binding['plan_sha256']:
        raise ValueError('Explicit arm and independently reviewed exact plan SHA required')
    bank,decoded=bank_from_selection(a.root,selected)
    if decoded!=parent_decoded:raise ValueError('Exact selected media drift')
    natural_waves=validate_natural(bank,plan,census)
    bounds=level_boundaries(bank,plan)
    if bounds!=run['train_level_boundaries']:raise ValueError('Original train boundaries drift')
    metrics_cases={split:[crop_case(bank,r) for role in ROLES for r in plan['diagnostics'][f'{split}/{role}']]
                   for split in ('train','val')}
    config={'schema':SCHEMA,**binding,'arm':a.arm,'evaluated_local_steps':list(EVALUATED_LOCAL),
            'weight_decision':run['weight_decision'],'train_level_boundaries':bounds,
            'score_stft_frames':run['score_stft_frames'],'parameters':run['parameters'],'lr':run['lr'],
            'batch':4,'microbatch':2,'gain_db':run['gain_db'],'runtime':run['runtime'],
            'loss':run['loss'],'natural_fx_overrides':34,'telemetry_cadence':TELEMETRY_CADENCE,
            'optimization':'ordinary exact parent update' if a.arm=='ordinary' else 'symmetric simultaneous class projection'}
    out=a.output
    artifacts=(('run',config),('plan',plan),('selection_receipt',receipt),('decoded_receipts',decoded),
               ('census_binding',{'sha256':CENSUS_SHA,'producer_sha256':census['script_sha256']}))
    if a.resume:
        if (out/'result.json').exists() or any(exact_bytes(out/(name+'.json'))!=canonical(value) for name,value in artifacts):
            raise ValueError('Existing run artifact mismatch or already complete')
        state=restore_fork(out/'current.pt',a.resume_checkpoint_sha256,head,opt,config)
        cursor,history,evaluations,elapsed=state['cursor'],state['history'],state['evaluations'],state['elapsed_training_seconds']
        for prior,item in zip(history,plan['updates']):
            if (len(prior['cases'])!=len(item['batch']) or any(
                any(actual.get(k)!=v for k,v in expected.items())
                for actual,expected in zip(prior['cases'],item['batch']))
                or (prior.get('projection') is not None)!=(a.arm=='projected' or telemetry_step(item))):
                raise ValueError('Resumed matched draw or telemetry history mismatch')
        verify_snapshots(out,cursor,a.resume_checkpoint_sha256)
    else:
        if out.exists():raise ValueError('Fresh private output required')
        out.mkdir(parents=True)
        for name,value in artifacts:(out/(name+'.json')).write_bytes(canonical(value))
        cursor,history,evaluations,elapsed=0,[],[],0.
        save(out,fork_payload(head,opt,config,0,history,evaluations,0.))
    start=time.perf_counter()
    for item in plan['updates'][cursor:]:
        z,pcm,labels,applied=prepare_batch(bank,item,natural_waves)
        losses,norm,projection=update(head,opt,z,pcm,labels,a.arm,telemetry=telemetry_step(item))
        step=item['step'];history.append({'step':step,'global_step':item['global_step'],'loss':losses,
            'gradient_norm':norm,'projection':projection,'cases':applied})
        if step in EVALUATED_LOCAL:
            t=time.perf_counter();metrics={s:evaluate(head,cases,bounds) for s,cases in metrics_cases.items()}
            evaluations.append({'step':step,'global_step':item['global_step'],'evaluations':metrics,
                'evaluation_seconds':time.perf_counter()-t})
        if step%25==0 or step in EVALUATED_LOCAL:
            sha=save(out,fork_payload(head,opt,config,step,history,evaluations,elapsed+time.perf_counter()-start))
            print(json.dumps({'arm':a.arm,'local_step':step,'global_step':item['global_step'],'loss':losses,
              'projection':projection,'checkpoint_sha256':sha}),flush=True)
    sha=digest((out/'current.pt').read_bytes());snapshots=verify_snapshots(out,FORK_STEPS,sha)
    result={'scope':'matched natural FX exposure, isolated N1 optimization fork, no representative GO',
            'config':config,'checkpoint_sha256':sha,'evaluated_checkpoint_sha256':snapshots,
            'elapsed_training_seconds':elapsed+time.perf_counter()-start,'initial':parent_result['final'],
            'interim':evaluations[:-1],'final':evaluations[-1]['evaluations'],
            'evaluation_seconds':sum(v['evaluation_seconds'] for v in evaluations),
            'training_draw_counts':{r:sum(c['role']==r for row in history for c in row['cases']) for r in ROLES},
            'training_unique_components':{r:len({c['component'] for row in history for c in row['cases'] if c['role']==r}) for r in ROLES},
            'natural_override_count':sum('natural_override' in c for row in history for c in row['cases']),
            'matched_telemetry_local_steps':[r['step'] for r in plan['updates'] if telemetry_step(r)],
            'ordinary_extra_telemetry_seconds':sum((r.get('projection') or {}).get('extra_read_only_telemetry_seconds',0.) for r in history),
            'test_files_accessed':0}
    with (out/'result.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
