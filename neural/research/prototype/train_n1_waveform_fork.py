"""Exact-parent bounded N1 objective comparison (not product or POC GO).
No new gain, architecture, N2, test audio, clipping or production activation.
Calibration is train-only with zero optimizer updates.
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
from torch.nn import functional as F
from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from subband import Head
from train_dnr_prototype import exact_bytes, unique_json
from train_n1_gain_diversity import (
    CONTEXT,SCORE,SPAN,ROLES,analysis,bank_from_selection,build_plan,canonical,
    crop_case,digest,evaluate,exact_source_hash,level_boundaries,model_hash,
    restore_checkpoint,reviewed_selection,scored_objective,select_crop,training_gain_plan)

SCHEMA='HB-N1-WAVEFORM-PCM-FORK-1'
CALIBRATION_SCHEMA='HB-N1-WAVEFORM-PCM-CALIBRATION-1'
PARENT_STEPS=400
FORK_STEPS=160
EVALUATED_LOCAL=(80,160)
WAVEFORM_DEFAULT=1.
PCM_DEFAULT=20.
PCM_TOP_K=16
PCM_MIN=-1.
PCM_MAX=32767/32768


def fork_source_sha256():
    root=Path(__file__).resolve().parent
    names=('train_n1_waveform_fork.py','train_n1_gain_diversity.py','subband.py',
           'causal_separator.py','n1_n2_poc.py','train_preliminary.py','train_dnr_prototype.py')
    h=hashlib.sha256()
    for name in names:
        h.update(name.encode()+b'\0'+(root/name).read_bytes())
    return h.hexdigest()


def extend_exact_plan(selected,old,seed,parent_steps,local_steps):
    if len(old['updates'])!=parent_steps:
        raise ValueError('Parent plan update count mismatch')
    full=build_plan(selected,parent_steps+local_steps,seed)
    if canonical({**full,'updates':full['updates'][:parent_steps]})!=canonical(old):
        raise ValueError('Continuation does not reproduce exact parent plan')
    return {**full,'updates':[{**row,'global_step':row['step'],'step':row['step']-parent_steps}
            for row in full['updates'][parent_steps:]]}


def parent_artifacts(a):
    parent=a.parent_folder
    run=unique_json(exact_bytes(parent/'run.json'))
    if (run.get('schema')!='HB-N1-GAIN-DIAGNOSTIC-1' or run.get('arm')!='native'
            or run.get('updates')!=PARENT_STEPS or run.get('batch')!=4
            or run.get('microbatch')!=2 or run.get('lr')!=.001
            or run.get('source_sha256')!=exact_source_hash()
            or run.get('threads')!=a.threads):
        raise ValueError('Expected exact completed native400 parent and matching runtime settings')
    runtime={'python':sys.version.split()[0],'torch':str(torch.__version__),
             'numpy':np.__version__,'ffmpeg':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]}
    if runtime!=run['runtime']:
        raise ValueError('Parent training runtime version mismatch')
    manifest=exact_bytes(a.manifest,expected_sha=run['manifest_sha256'])
    selection=exact_bytes(a.selection,expected_sha=run['selection_sha256'])
    rows,receipt=reviewed_selection(manifest,selection)
    if unique_json(exact_bytes(parent/'selection_receipt.json'))!=receipt:
        raise ValueError('Parent approved selection receipt changed')
    old=unique_json(exact_bytes(parent/'plan.json',expected_sha=run['plan_sha256']))
    plan=extend_exact_plan(rows,old,run['seed'],PARENT_STEPS,FORK_STEPS)
    decoded=unique_json(exact_bytes(parent/'decoded_receipts.json',expected_sha=run['selected_decode_sha256']))
    result=unique_json(exact_bytes(parent/'result.json'))
    if result['config']!=run or result['checkpoint_sha256']!=a.parent_checkpoint_sha256:
        raise ValueError('Parent completed result checkpoint/config mismatch')
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    opt=torch.optim.Adam(head.parameters(),lr=.001)
    cp=restore_checkpoint(parent/'current.pt',head,opt,run,a.parent_checkpoint_sha256)
    if cp['cursor']!=PARENT_STEPS:
        raise ValueError('Parent checkpoint cursor not 400')
    check_optimizer(head,opt,PARENT_STEPS)
    return run,rows,receipt,decoded,result,plan,head,opt


def parent_binding(a,run,plan,model):
    return {'parent_checkpoint_sha256':a.parent_checkpoint_sha256,
            'parent_config_sha256':digest(canonical(run)),
            'parent_global_step':PARENT_STEPS,'updates':FORK_STEPS,
            'manifest_sha256':run['manifest_sha256'],'selection_sha256':run['selection_sha256'],
            'parent_plan_sha256':run['plan_sha256'],'plan_sha256':digest(canonical(plan)),
            'selected_decode_sha256':run['selected_decode_sha256'],
            'parent_model_sha256':model_hash(model),'source_sha256':run['source_sha256'],
            'fork_source_sha256':fork_source_sha256(),'threads':a.threads,'seed':run['seed']}


def prepare_batch(bank,item):
    # Same base crop, analysis, headroom, native gain and metadata functions.
    # Waveforms stay outside serialized metadata.
    spectra=[];waves=[]
    for case in item['batch']:
        row,samples=bank[case['id']]
        wave,meta=select_crop(row,samples,case['crop_seed'])
        spectra.append({'z':analysis(wave),**case,**meta})
        waves.append(wave)
    z,labels,applied=training_gain_plan(spectra,False)
    pcm=torch.cat([torch.from_numpy(w[None])*r['applied_gain'] for w,r in zip(waves,applied)],0)
    return z,pcm,labels,applied


def class_mean(values,labels):
    flags=torch.as_tensor(labels,device=values.device,dtype=torch.bool)
    if values.shape!=flags.shape or not bool(flags.any()) or not bool((~flags).any()):
        raise ValueError('Class-balanced objective requires both classes')
    return .5*values[flags].mean()+.5*values[~flags].mean()


def waveform_pcm_terms(residual,wave,labels):
    """True central input-energy normalization; explicit zero-input branch.
    Absolute signed PCM excursions across the actual routed 14,400 samples
    are squared and aggregate peak + top16 mean + full mean, without clipping.
    """
    if residual.shape!=wave.shape or wave.ndim!=3 or wave.shape[1:]!=(2,SPAN):
        raise ValueError('Expected aligned actual stereo WOLA residual and input')
    flags=torch.as_tensor(labels,device=wave.device,dtype=torch.bool)
    clean=wave*(~flags)[:,None,None]
    score=slice(CONTEXT,CONTEXT+SCORE)
    energy=wave[...,score].square().sum((1,2))
    error=(residual[...,score]-clean[...,score]).square().sum((1,2))
    # Positive quiet inputs use true energy with no arbitrary floor.
    den=torch.where(energy>0,energy,torch.ones_like(energy))
    waveform=class_mean(error/den,labels)
    routed=residual[...,:CONTEXT+SCORE]
    excess=(F.relu(routed-PCM_MAX)+F.relu(PCM_MIN-routed)).square().flatten(1)
    safety=class_mean(excess.amax(1)+excess.topk(PCM_TOP_K,dim=1).values.mean(1)+excess.mean(1),labels)
    return waveform,safety


def loss_terms(head,z,pcm,labels):
    spectral=scored_objective(head,z,labels)
    residual=full_sequence(SoloStage(head,'n1'),pcm)[:,1]
    waveform,safety=waveform_pcm_terms(residual,pcm,labels)
    return spectral,waveform,safety


def grad_norm(term,params,retain_graph):
    grads=torch.autograd.grad(term,params,retain_graph=retain_graph)
    return float(torch.sqrt(sum(g.detach().double().square().sum() for g in grads)))


def probe(head,bank,plan):
    py=random.getstate();tr=torch.get_rng_state().clone()
    mode=head.training;before=model_hash(head);records=[]
    try:
        head.train();params=tuple(head.parameters())
        for item in plan['updates'][:2]:
            z,pcm,labels,applied=prepare_batch(bank,item)
            for i in (0,2):
                values=loss_terms(head,z[i:i+2],pcm[i:i+2],labels[i:i+2])
                rec={'local_step':item['step'],'global_step':item['global_step'],
                     'case_ids':[r['id'] for r in applied[i:i+2]],'terms':{}}
                for j,(name,value) in enumerate(zip(('spectral','waveform','pcm'),values)):
                    norm=grad_norm(value,params,j<2)
                    if not math.isfinite(norm) or not bool(torch.isfinite(value)):
                        raise ValueError('Nonfinite train-only calibration term/gradient')
                    rec['terms'][name]={'loss':float(value.detach()),'gradient_l2':norm}
                records.append(rec)
    finally:
        random.setstate(py);torch.set_rng_state(tr);head.train(mode)
    if model_hash(head)!=before or any(p.grad is not None for p in head.parameters()):
        raise RuntimeError('Probe unexpectedly mutated model or gradient buffers')
    return records


def calibration_summary(records):
    mean={name:float(np.mean([v['terms'][name]['gradient_l2'] for v in records]))
          for name in ('spectral','waveform','pcm')}
    losses={name:float(np.mean([v['terms'][name]['loss'] for v in records])) for name in mean}
    weights={'waveform':WAVEFORM_DEFAULT,'pcm':PCM_DEFAULT}
    if mean['spectral']<=0:raise ValueError('No spectral gradient in train-only probe')
    ratios={name:weights[name]*mean[name]/mean['spectral'] for name in weights}
    maxima={name:max((weights[name]*r['terms'][name]['gradient_l2']/r['terms']['spectral']['gradient_l2']
            for r in records if r['terms']['spectral']['gradient_l2']>0),default=None) for name in weights}
    flags={name:('over10x' if value>10 or (maxima[name] is not None and maxima[name]>10)
                 else 'effectively_zero' if value<1e-6 else 'within_probe_bounds')
           for name,value in ratios.items()}
    return {'mean_microbatch_gradient_l2':mean,'mean_microbatch_loss':losses,
            'default_weights':weights,'weighted_mean_gradient_ratio_to_spectral':ratios,
            'max_nonzero_spectral_microbatch_ratio':maxima,'flags':flags,
            'note':'Raw per-microbatch norms, not pooled full-batch gradient vectors'}


def approved_weights(calibration,a):
    if (not math.isfinite(a.waveform_weight) or not 0<a.waveform_weight<=100
            or not math.isfinite(a.pcm_weight) or not 0<a.pcm_weight<=1000
            or not isinstance(a.weight_decision,str) or not a.weight_decision.strip()):
        raise ValueError('Explicit fixed train-only weight decision required')
    mean=calibration['summary']['mean_microbatch_gradient_l2']
    weights={'waveform':a.waveform_weight,'pcm':a.pcm_weight}
    ratios={k:v*mean[k]/mean['spectral'] for k,v in weights.items()}
    maxima={name:max((weights[name]*r['terms'][name]['gradient_l2']/r['terms']['spectral']['gradient_l2']
            for r in calibration['records'] if r['terms']['spectral']['gradient_l2']>0),default=None) for name in weights}
    if any(value>10 for value in ratios.values()) or any(v is not None and v>10 for v in maxima.values()):
        raise ValueError('Adjusted added gradient remains over 10x train-only spectral probe')
    return {'weights':weights,'weight_decision':a.weight_decision,'weighted_probe_ratios':ratios,
            'max_nonzero_spectral_microbatch_ratio':maxima}


def update_fork(head,opt,z,pcm,labels,arm,weights):
    if tuple(bool(v) for v in labels)!=(True,False,True,False):
        raise ValueError('Expected exact two balanced microbatches')
    head.train();opt.zero_grad(set_to_none=True)
    sums={'spectral':0.,'waveform':0. if arm=='waveform-pcm' else None,
          'pcm':0. if arm=='waveform-pcm' else None,'total':0.}
    for i in (0,2):
        zz,xx,ll=z[i:i+2],pcm[i:i+2],labels[i:i+2]
        if arm=='control':
            spectral=scored_objective(head,zz,ll);total=spectral
        elif arm=='waveform-pcm':
            spectral,waveform,safety=loss_terms(head,zz,xx,ll)
            total=spectral+weights['waveform']*waveform+weights['pcm']*safety
            sums['waveform']+=.5*float(waveform.detach());sums['pcm']+=.5*float(safety.detach())
        else:raise ValueError('Unknown fork arm')
        if not bool(torch.isfinite(total)):raise ValueError('Nonfinite fork loss')
        (.5*total).backward()
        sums['spectral']+=.5*float(spectral.detach());sums['total']+=.5*float(total.detach())
    norm=torch.nn.utils.clip_grad_norm_(head.parameters(),5,error_if_nonfinite=True)
    opt.step()
    return sums,float(norm)


def check_optimizer(head,opt,global_step):
    if len(opt.state)!=len(list(head.parameters())):raise ValueError('Incomplete fork Adam state')
    for param,moments in opt.state.items():
        step=moments['step']
        if (not bool(torch.isfinite(step)) or float(step)!=global_step
                or any(moments[k].shape!=param.shape or moments[k].dtype!=param.dtype
                        or not torch.isfinite(moments[k]).all() for k in ('exp_avg','exp_avg_sq'))):
            raise ValueError('Invalid fork global Adam step or moments')


def fork_payload(head,opt,config,cursor,history,evaluations,elapsed):
    global_step=config['parent_global_step']+cursor
    check_optimizer(head,opt,global_step)
    return {'config':config,'cursor':cursor,'global_step':global_step,
            'model':head.state_dict(),'optimizer':opt.state_dict(),'history':history,
            'evaluations':evaluations,'elapsed_training_seconds':elapsed,
            'python_rng_state':random.getstate(),'torch_rng_state':torch.get_rng_state()}


def restore_fork(path,expected_hash,head,opt,config):
    state=torch.load(io.BytesIO(exact_bytes(path,expected_sha=expected_hash,cap=128*1024**2)),
                     map_location='cpu',weights_only=True)
    cursor=state.get('cursor')
    if (state.get('config')!=config or type(cursor) is not int or not 0<=cursor<=config['updates']
            or state.get('global_step')!=config['parent_global_step']+cursor
            or [v['step'] for v in state['history']]!=list(range(1,cursor+1))
            or [v['global_step'] for v in state['history']]!=list(range(config['parent_global_step']+1,
                                                            config['parent_global_step']+cursor+1))
            or [v['step'] for v in state['evaluations']]!=[i for i in config['evaluated_local_steps'] if i<=cursor]):
        raise ValueError('Fork history, evaluation or config lineage mismatch')
    expected=head.state_dict();observed=state['model']
    if (set(expected)!=set(observed) or any(observed[k].shape!=expected[k].shape
            or observed[k].dtype!=expected[k].dtype or not torch.isfinite(observed[k]).all() for k in expected)):
        raise ValueError('Invalid fork model tensors')
    head.load_state_dict(observed,strict=True);opt.load_state_dict(state['optimizer'])
    check_optimizer(head,opt,state['global_step'])
    random.setstate(state['python_rng_state']);torch.set_rng_state(state['torch_rng_state'])
    return state


def snapshot_path(out,step):
    return out/f'evaluated-local{step:03d}-global{PARENT_STEPS+step:03d}.pt'


def snapshot_receipts(out):
    path=out/'evaluated_receipts.json'
    return unique_json(exact_bytes(path)) if path.exists() else {}


def preserve_evaluated(out,step,current_sha):
    # A crash after current.pt replacement but before snapshot publication can
    # recover the exact milestone from the trusted current SHA, never recreate
    # an earlier missing milestone from a later state.
    current=out/'current.pt';dest=snapshot_path(out,step)
    receipts=snapshot_receipts(out)
    if str(step) in receipts and receipts[str(step)]!=current_sha:
        raise ValueError('Evaluated snapshot receipt differs')
    if not dest.exists():
        partial=dest.with_suffix('.partial');shutil.copyfile(current,partial)
        if digest(partial.read_bytes())!=current_sha:
            raise ValueError('Evaluated snapshot copy hash mismatch')
        partial.replace(dest)
    if digest(dest.read_bytes())!=current_sha:
        raise ValueError('Existing evaluated snapshot hash mismatch')
    receipts[str(step)]=current_sha
    tmp=out/'evaluated_receipts.json.partial';tmp.write_bytes(canonical(receipts))
    tmp.replace(out/'evaluated_receipts.json')


def verify_evaluated(out,cursor,current_sha):
    if cursor in EVALUATED_LOCAL:
        preserve_evaluated(out,cursor,current_sha)
    receipts=snapshot_receipts(out)
    expected={str(step) for step in EVALUATED_LOCAL if step<=cursor}
    if set(receipts)!=expected:
        raise ValueError('Evaluated checkpoint receipt sequence mismatch')
    for step,sha in receipts.items():
        if digest(snapshot_path(out,int(step)).read_bytes())!=sha:
            raise ValueError('Earlier evaluated checkpoint hash mismatch')
    return receipts


def save_fork(out,payload):
    current=out/'current.pt';tmp=out/'current.pt.partial'
    torch.save(payload,tmp);tmp.replace(current);sha=digest(current.read_bytes())
    if payload['cursor'] in EVALUATED_LOCAL:preserve_evaluated(out,payload['cursor'],sha)
    return sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('calibrate','train'),required=True)
    for key in ('root','manifest','selection','parent-folder','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--parent-checkpoint-sha256',required=True)
    p.add_argument('--threads',type=int,default=4)
    p.add_argument('--arm',choices=('control','waveform-pcm'))
    p.add_argument('--calibration',type=Path)
    p.add_argument('--calibration-sha256')
    p.add_argument('--waveform-weight',type=float,default=WAVEFORM_DEFAULT)
    p.add_argument('--pcm-weight',type=float,default=PCM_DEFAULT)
    p.add_argument('--weight-decision')
    p.add_argument('--resume',action='store_true')
    p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args()
    if not 1<=a.threads<=16:raise ValueError('Bounded positive thread count required')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    run,selected,receipt,parent_decoded,parent_result,plan,head,opt=parent_artifacts(a)
    binding=parent_binding(a,run,plan,head)
    if a.mode=='calibrate':
        if a.output.exists() or a.resume or a.arm or a.calibration:raise ValueError('Fresh calibration receipt only')
        ids={r['id'] for item in plan['updates'][:2] for r in item['batch']}
        chosen={key:[r for r in group if r['id'] in ids]
                for key,group in selected.items() if key[0]=='train'}
        bank,dec=bank_from_selection(a.root,chosen)
        if set(bank)!=ids or dec!={id_:parent_decoded[id_] for id_ in ids}:
            raise ValueError('Train-only calibration decode mismatch')
        records=probe(head,bank,plan);check_optimizer(head,opt,PARENT_STEPS)
        out={'schema':CALIBRATION_SCHEMA,'binding':binding,
             'scope':'train-only probe; no optimizer step or val/test decode',
             'train_source_count':len(bank),'records':records,'summary':calibration_summary(records)}
        with a.output.open('xb') as f:f.write(canonical(out))
        print(json.dumps(out,allow_nan=False),flush=True)
        return
    if (not a.arm or not a.calibration or not a.calibration_sha256
            or a.resume!=bool(a.resume_checkpoint_sha256)):
        raise ValueError('Training requires frozen calibration/weight decision and exact resume hash')
    calibration=unique_json(exact_bytes(a.calibration,expected_sha=a.calibration_sha256))
    if (calibration.get('schema')!=CALIBRATION_SCHEMA or calibration.get('binding')!=binding
            or calibration_summary(calibration['records'])!=calibration['summary']):
        raise ValueError('Calibration lineage or arithmetic mismatch')
    decision=approved_weights(calibration,a)
    bank,decoded=bank_from_selection(a.root,selected)
    if decoded!=parent_decoded:raise ValueError('Fork train/development media differs from exact parent')
    bounds=level_boundaries(bank,plan)
    if bounds!=run['train_level_boundaries']:raise ValueError('Original train level boundaries changed')
    metrics_cases={split:[crop_case(bank,r) for role in ROLES for r in plan['diagnostics'][f'{split}/{role}']]
                   for split in ('train','val')}
    config={'schema':SCHEMA,**binding,'arm':a.arm,'calibration_sha256':a.calibration_sha256,
            'weight_decision':decision,'evaluated_local_steps':list(EVALUATED_LOCAL),
            'train_level_boundaries':bounds,'score_stft_frames':run['score_stft_frames'],
            'parameters':run['parameters'],'lr':run['lr'],'batch':4,'microbatch':2,
            'gain_db':run['gain_db'],'runtime':run['runtime'],
            'loss':'original central complex STFT' if a.arm=='control' else
                   'original central complex STFT plus aligned WOLA residual MSE/absolute PCM excursions'}
    out=a.output
    artifacts=(('run',config),('plan',plan),('selection_receipt',receipt),
               ('decoded_receipts',decoded),('calibration',calibration))
    if a.resume:
        if (out/'result.json').exists() or any(exact_bytes(out/(name+'.json'))!=canonical(value) for name,value in artifacts):
            raise ValueError('Existing fork run artifact mismatch or already complete')
        state=restore_fork(out/'current.pt',a.resume_checkpoint_sha256,head,opt,config)
        cursor,history,evaluations,elapsed=state['cursor'],state['history'],state['evaluations'],state['elapsed_training_seconds']
        verify_evaluated(out,cursor,a.resume_checkpoint_sha256)
    else:
        if out.exists():raise ValueError('Fresh fork needs new private output directory')
        out.mkdir(parents=True)
        for name,value in artifacts:(out/(name+'.json')).write_bytes(canonical(value))
        cursor,history,evaluations,elapsed=0,[],[],0.
        save_fork(out,fork_payload(head,opt,config,0,history,evaluations,0.))
    start=time.perf_counter()
    for item in plan['updates'][cursor:]:
        z,pcm,labels,applied=prepare_batch(bank,item)
        loss,norm=update_fork(head,opt,z,pcm,labels,a.arm,decision['weights'])
        step=item['step']
        history.append({'step':step,'global_step':item['global_step'],'loss':loss,'gradient_norm':norm,'cases':applied})
        if step in EVALUATED_LOCAL:
            estart=time.perf_counter()
            metrics={split:evaluate(head,cases,bounds) for split,cases in metrics_cases.items()}
            evaluations.append({'step':step,'global_step':item['global_step'],'evaluations':metrics,
                                'evaluation_seconds':time.perf_counter()-estart})
        if step%25==0 or step in EVALUATED_LOCAL:
            sha=save_fork(out,fork_payload(head,opt,config,step,history,evaluations,elapsed+time.perf_counter()-start))
            print(json.dumps({'arm':a.arm,'local_step':step,'global_step':item['global_step'],
                              'loss':loss,'checkpoint_sha256':sha}),flush=True)
    snapshots=verify_evaluated(out,FORK_STEPS,digest((out/'current.pt').read_bytes()))
    result={'scope':'matched isolated N1 continuation objective fork, no representative or production GO',
            'config':config,'checkpoint_sha256':digest((out/'current.pt').read_bytes()),
            'evaluated_checkpoint_sha256':snapshots,'elapsed_training_seconds':elapsed+time.perf_counter()-start,
            'initial':parent_result['final'],'interim':evaluations[:-1],'final':evaluations[-1]['evaluations'],
            'evaluation_seconds':sum(v['evaluation_seconds'] for v in evaluations),
            'training_draw_counts':{role:sum(c['role']==role for row in history for c in row['cases']) for role in ROLES},
            'training_unique_components':{role:len({c['component'] for row in history for c in row['cases'] if c['role']==role}) for role in ROLES},
            'test_files_accessed':0}
    with (out/'result.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
