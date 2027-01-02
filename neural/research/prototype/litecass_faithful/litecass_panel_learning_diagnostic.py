"""Read-only same-panel learning trends: amplitude, separation, spatial and actual renderer.

No model updates, optimization, gain/threshold changes, held-test decode or adoption.
"""
from __future__ import annotations
import argparse,hashlib,json,math,tempfile,time
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
from gpu_migration import *
import train
from train import atomic_json
import train_cuda_remote as remote
import train_cuda_learner as learner
import litecass_dev_renderer as original
from litecass_cpu_renderer_comparator import check_reference_row,RENDERER_PIN,GPU_RECEIPT_SHA,CPU_SHA

CPU={660:'9eb6ea23080afc439e232a668ed30dd5042e6595b0e33af93211ca0ae2139018',**CPU_SHA}
GPU={1650:'a46c625963955761fc3c065196e949efcb46753cd5859b377257ac7608f5c0c2',1700:'34196002cfe25e8099c83b0e5bb3707b21774b255caeb7a40953cc038130ace2',1800:'f30926d8e515c323951a4e9762d58ce8e3b430a8fa6d5a09b690a460d8ec1a70'}
ORIGINAL_SHA='e6f0c7035510a08a640db8ae9f0dca84c2819ebf4eaff44cfe821f17f6234d5c'
EPS=1e-12
BASE_METRICS=train.metrics


def authorize_arm(kind,cursor,digest):
    if kind=='initialization':
        if cursor!=0 or digest!=CPU[660]:raise ValueError('reconstruct only original CPU seed anchored to exact CPU660 history')
    elif kind=='cpu':
        if CPU.get(cursor)!=digest:raise ValueError('wrong exact canonical CPU learning checkpoint')
    elif kind=='gpu':
        if cursor in GPU:
            if GPU[cursor]!=digest:raise ValueError('wrong exact verified GPU checkpoint')
        elif cursor not in (1980,2310) or not __import__('re').fullmatch('[a-f0-9]{64}',digest or ''):raise ValueError('only approved whole-epoch learner endpoints permitted')
    else:raise ValueError('unknown diagnostic checkpoint kind')


def amplitude(estimate,clean):
    """Scale-sensitive signed projection. Raw energy survives undefined ratios."""
    e=np.asarray(estimate,dtype=np.float64);f=np.asarray(clean,dtype=np.float64)
    if e.shape!=f.shape or e.ndim!=2 or e.shape[0]!=2:raise ValueError('aligned stereo required')
    if not np.isfinite(e).all() or not np.isfinite(f).all():return None
    def stats(a,b):
        en=float(np.sum(a*a));fn=float(np.sum(b*b));err=float(np.sum((a-b)**2));n=a.size
        gain=float(np.sum(a*b))/fn if fn>1e-10 else None
        residual=float(np.sum((a-gain*b)**2)) if gain is not None else None
        return {'samples':n,'estimate_energy':en,'clean_energy':fn,'error_energy':err,'estimate_rms':math.sqrt(en/n) if n else None,'clean_rms':math.sqrt(fn/n) if n else None,'energy_ratio':en/fn if gain is not None else None,'rms_ratio':math.sqrt(en/fn) if gain is not None else None,'signed_projection_gain':gain,'orthogonal_residual_energy':residual,'orthogonal_residual_ratio':residual/fn if residual is not None else None,'scale_dependent_sdr_db':10*math.log10((fn+EPS)/(err+EPS)) if gain is not None else None}
    return {'joint':stats(e,f),'left':stats(e[0],f[0]),'right':stats(e[1],f[1])}


def spatial_acoustic(estimate,clean,mix):
    e=torch.from_numpy(np.ascontiguousarray(estimate))[None,None];f=torch.from_numpy(np.ascontiguousarray(clean))[None,None];x=torch.from_numpy(np.ascontiguousarray(mix))[None]
    if not torch.isfinite(e).all():return None
    # Exact original acoustic metric convention, now applied to center score.
    vals,masks=BASE_METRICS(e,f,x)
    out={k:float(vals[k][0,0]) if bool(masks[k][0,0]) else None for k in vals}
    def signed(v):
        v=v.double();power=(v*v).sum(-1);center=v-v.mean(-1,keepdim=True)
        informative=bool((center*center).sum(-1).min()>EPS)
        return {'ild_db':float(10*torch.log10((power[0]+EPS)/(power[1]+EPS))) if bool(power.sum()>1e-10) else None,'icc':float((v[0]*v[1]).sum()/(power[0]*power[1]).clamp_min(1e-24).sqrt()) if bool(power.min()>EPS) else None,'itd_us':float(train.itd_us(v)) if informative else None}
    out['clean_spatial']=signed(f[0,0]);out['estimated_spatial']=signed(e[0,0])
    return out


def score_acoustic(x,t,f):
    masks=original.acoustic_masks(t);sl=slice(original.CONTEXT,original.CONTEXT+original.SCORE)
    e=f[:,sl];clean=t[2,:,sl];mixed=x[:,sl]
    def subset(v,mask):return v.reshape(2,40,240)[:,mask,:].reshape(2,-1)
    return {'score':amplitude(e,clean),'scale_and_spatial':spatial_acoustic(e,clean,mixed),'strata':{k:{'blocks':int(mask.sum()),'amplitude':amplitude(subset(e,mask),subset(clean,mask))} for k,mask in masks.items()}}


def clean_support(t,clean_rms,metric):
    if clean_rms is None:return None
    v=np.asarray(clean_rms,dtype=np.float64)
    if v.shape!=(40,2) or not np.isfinite(v).all() or (v<0).any():raise ValueError('invalid actual clean renderer block amplitudes')
    active=v.max(1)>=max(1.,float(v.max())*.05)
    if int(active.sum())!=metric['clean_threshold_active_blocks'] or not math.isclose(float(np.sum(v*v)),metric['clean_energy'],rel_tol=1e-12,abs_tol=1e-9):raise ValueError('actual clean renderer control differs from original metrics')
    masks=original.acoustic_masks(t);quiet=active&masks['quiet']
    if int(quiet.sum())!=metric['quiet_clean_active_blocks']:raise ValueError('actual quiet clean support differs')
    return {'clean_active_blocks':int(active.sum()),'clean_inactive_blocks':int((~active).sum()),'clean_nonzero_blocks':int((v.max(1)>0).sum()),'physical_acoustic_blocks':int(masks['physical'].sum()),'physical_acoustic_never_activates_clean':int((masks['physical']&~active).sum()),'physical_acoustic_clean_digital_zero':int((masks['physical']&(v.max(1)==0)).sum()),'quiet_acoustic_blocks':int(masks['quiet'].sum()),'quiet_acoustic_never_activates_clean':int((masks['quiet']&~active).sum()),'quiet_acoustic_clean_digital_zero':int((masks['quiet']&(v.max(1)==0)).sum()),'physical_clean_identity_retained_blocks':int(active.sum()),'quiet_clean_identity_retained_blocks':int(quiet.sum()),'clean_identity_note':'actual rendered clean output compared with itself; no inferred physical controller response'}


def candidate_support(t,clean_rms,candidate_rms,row):
    if clean_rms is None:return None
    v=np.asarray(clean_rms,dtype=np.float64);active=v.max(1)>=max(1.,float(v.max())*.05)
    masks=original.acoustic_masks(t)
    if not row['candidate_valid']:retained=np.zeros(40,dtype=bool)
    elif candidate_rms is None:return None # prior actual scalar evidence only
    else:
        y=np.asarray(candidate_rms,dtype=np.float64)
        if y.shape!=(40,2) or not np.isfinite(y).all():raise ValueError('invalid actually observed candidate block amplitudes')
        retained=active&(np.linalg.norm(y-v,axis=1)/np.maximum(np.linalg.norm(v,axis=1),1e-9)<=.1)
        if int(retained.sum())!=row['renderer']['candidate_strict_retained_active_blocks'] or int((retained&masks['quiet']).sum())!=row['renderer']['candidate_strict_retained_quiet_blocks']:raise ValueError('actual candidate block retention differs from original metrics')
    return {'acoustic_physical_clean_active_blocks':int((active&masks['physical']).sum()),'acoustic_physical_clean_active_missed':int((active&masks['physical']&~retained).sum()),'acoustic_quiet_clean_active_blocks':int((active&masks['quiet']).sum()),'acoustic_quiet_clean_active_missed':int((active&masks['quiet']&~retained).sum())}


def observed_renderer(mix,targets,estimate,renderer,folder,index):
    """Observe actual output of unchanged renderer calls without adding a render."""
    import subprocess
    run=subprocess.run;seen=[]
    def wrapped(cmd,*a,**kw):
        result=run(cmd,*a,**kw)
        if isinstance(cmd,(list,tuple)) and len(cmd)>=6 and cmd[2]=='reference':
            raw=Path(cmd[4]).read_bytes()
            if len(raw)!=(original.CONTEXT+original.SCORE)*4:raise ValueError('unexpected exact renderer stream length')
            rms=np.sqrt(np.mean(np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)[original.CONTEXT:].reshape(40,240,2)**2,axis=1))
            seen.append(rms)
        return result
    with patch.object(subprocess,'run',side_effect=wrapped):
        row=original.measure_case(mix,targets,estimate,renderer,folder,index)
    if row['reference_valid']:
        if len(seen)<3:raise ValueError('actual clean renderer control observation missing')
        # Original fixed order is candidate/oracle-placeholder, baseline, clean.
        clean=seen[2];candidate=seen[0] if row['candidate_valid'] else None
    else:
        if seen:raise ValueError('invalid original reference should not render')
        clean=candidate=None
    return row,clean,candidate


def compare_original_acoustic(actual,saved):
    # Reconstructed initialization verification uses original full DEV metrics,
    # not the center windows or a convenient alternate metric/threshold.
    def equal(a,b):
        if isinstance(a,dict):return isinstance(b,dict) and a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
        if isinstance(a,list):return isinstance(b,list) and len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
        if a is None or b is None:return a is b
        if isinstance(a,(float,int)) and isinstance(b,(float,int)):return math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-9)
        return a==b
    keys=('segments','scenes','waveform_loss','role_metrics','scene_macro_role_metrics','role_metric_support','itd_undefined_including_silent')
    checks={k:equal(actual[k],saved[k]) for k in keys}
    speech=actual['speech_perceptual'];prior=saved['speech_perceptual']
    support_keys=('status','scored_channels','silent_reference_channels','pesq_unavailable_channels','stoi_unavailable_channels')
    checks['speech_support']=all(speech.get(k)==prior.get(k) for k in support_keys)
    return {'original_acoustic_and_support_verified':all(checks.values()),'checks':checks,'original_speech_scores_match':equal(speech.get('score'),prior.get('score')),'actual_speech_scores':speech.get('score'),'saved_speech_scores':prior.get('score'),'note':'PESQ/STOI repeatability differences separately recorded; never silently substitute original metrics'}


def summarize(rows):
    summary=original.summarize_cases(rows);clean=[r for r in rows if r.get('actual_clean_control') is not None]
    keys=('physical_acoustic_blocks','physical_acoustic_never_activates_clean','physical_acoustic_clean_digital_zero','quiet_acoustic_blocks','quiet_acoustic_never_activates_clean','quiet_acoustic_clean_digital_zero','clean_active_blocks','clean_inactive_blocks','clean_nonzero_blocks','physical_clean_identity_retained_blocks','quiet_clean_identity_retained_blocks')
    summary['actual_clean_controls']={k:sum(r['actual_clean_control'][k] for r in clean) for k in keys}
    summary['actual_clean_controls']['valid_reference_windows']=len(clean)
    summary['actual_clean_controls']['candidate_missed_clean_active_blocks']=sum(r['renderer']['clean_threshold_active_blocks']-(r['renderer']['candidate_strict_retained_active_blocks'] if r['candidate_valid'] else 0) for r in clean)
    summary['actual_clean_controls']['candidate_missed_quiet_clean_active_blocks']=sum(r['renderer']['quiet_clean_active_blocks']-(r['renderer']['candidate_strict_retained_quiet_blocks'] if r['candidate_valid'] else 0) for r in clean)
    observed=[r['actual_candidate_control'] for r in clean if r.get('actual_candidate_control') is not None]
    summary['observed_candidate_block_support']={'windows':len(observed),'unobserved_prior_candidate_windows':len(clean)-len(observed),**{k:sum(v[k] for v in observed) for k in ('acoustic_physical_clean_active_blocks','acoustic_physical_clean_active_missed','acoustic_quiet_clean_active_blocks','acoustic_quiet_clean_active_missed')}}
    # Pooled energy/projection are aggregate observations, not IID samples.
    for stratum in ('score','physical','quiet','nuisance_potential'):
        vals=[]
        for r in rows:
            a=r['window_acoustic']['score'] if stratum=='score' else r['window_acoustic']['strata'][stratum]['amplitude']
            if a is not None:vals.append(a['joint'])
        en=sum(v['estimate_energy'] for v in vals);fn=sum(v['clean_energy'] for v in vals);proj=[v for v in vals if v['signed_projection_gain'] is not None]
        den=sum(v['clean_energy'] for v in proj)
        summary.setdefault('amplitude_strata',{})[stratum]={'windows':len(vals),'estimate_energy':en,'clean_energy':fn,'pooled_rms_ratio':math.sqrt(en/fn) if fn>1e-10 else None,'pooled_signed_projection_gain':sum(v['signed_projection_gain']*v['clean_energy'] for v in proj)/den if den>0 else None,'pooled_within_window_projection_residual_ratio':sum(v['orthogonal_residual_energy'] for v in proj)/den if den>0 else None}
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--arm',choices=('initialization','cpu','gpu'),required=True);p.add_argument('--expected-cursor',type=int,required=True)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','renderer-dll','renderer-profile','gpu-renderer-receipt','output','reuse-renderer-receipt','clean-control-receipt'):p.add_argument('--'+k,type=Path,required=k not in ('reuse-renderer-receipt','clean-control-receipt'))
    for k in ('authorization-sha256','source-sha256','dotnet','reuse-renderer-sha256','clean-control-sha256'):p.add_argument('--'+k,required=k not in ('reuse-renderer-sha256','clean-control-sha256'))
    args=p.parse_args()
    if args.output.exists() or sha(Path(original.__file__))!=ORIGINAL_SHA:raise ValueError('new private output and unchanged original evaluator required')
    authorize_arm(args.arm,args.expected_cursor,args.source_sha256);verify_base_code();original.pin_renderer_code();a=learner.authorization(args)
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=old['config'];learner.previous.require_finite_state(old)
    if args.arm=='gpu':learner.check_learner(old,a,args.authorization_sha256)
    else:validate_cpu_source(old,args.source_sha256)
    if old['cursor']!=(660 if args.arm=='initialization' else args.expected_cursor) or old['pending_validation'] or old['validation'][-1]['update']!=old['cursor'] or str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0] or torch.version.cuda is not None:raise ValueError('exact validated source or original CPU runtime differs')
    saved=next(v for v in old['validation'] if v['update']==args.expected_cursor);remote.check_metric_receipt(saved['metrics'],cfg)
    gpu=learner.previous.exact_json(args.gpu_renderer_receipt,GPU_RECEIPT_SHA)
    fixed={'score_start':original.SCORE_START,'context':original.CONTEXT,'score':original.SCORE,'right_suffix':original.RIGHT,'hop':original.HOP}
    if gpu.get('evaluator_sha256')!=ORIGINAL_SHA or gpu.get('renderer_identity')!=RENDERER_PIN or gpu.get('fixed_window')!=fixed or gpu.get('source_input_pins')!=cfg['input_pins'] or gpu.get('source_code_pins')!=cfg['code_pins'] or gpu.get('authorization_sha256')!=args.authorization_sha256 or len(gpu['rows'])!=132:raise ValueError('same exact prior GPU renderer reference required')
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    if original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('same exact actual renderer assemblies/profile required')
    reuse=None;controls=None
    if args.reuse_renderer_receipt:
        if args.arm=='initialization':raise ValueError('unverified reconstruction cannot reuse trained renderer receipt')
        reuse=learner.previous.exact_json(args.reuse_renderer_receipt,args.reuse_renderer_sha256)
        if reuse.get('checkpoint_sha256')!=args.source_sha256 or reuse.get('cursor')!=args.expected_cursor or reuse.get('evaluator_sha256')!=ORIGINAL_SHA or reuse.get('renderer_identity')!=RENDERER_PIN or reuse.get('fixed_window')!=fixed or reuse.get('source_input_pins')!=cfg['input_pins'] or len(reuse['rows'])!=132:raise ValueError('prior actual candidate renderer receipt differs')
    if args.clean_control_receipt:
        controls=learner.previous.exact_json(args.clean_control_receipt,args.clean_control_sha256)
        if controls.get('renderer_identity')!=RENDERER_PIN or controls.get('fixed_window')!=fixed or controls.get('source_input_pins')!=cfg['input_pins'] or controls.get('gpu1650_renderer_receipt_sha256')!=GPU_RECEIPT_SHA or len(controls['rows'])!=132:raise ValueError('actual prior clean control receipt differs')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train_ds,dev,backend=restore_inputs(cfg,args,require_speech_metrics=True);del train_ds
    if dev.split!='val' or len(dev.scenes)!=12 or len(dev)!=132:raise ValueError('exact full DEV required')
    if args.arm=='initialization':train.seed_all(cfg['seed'])
    model=LiteCASSK8()
    if args.arm!='initialization':model.load_state_dict(old['model'],strict=True);exact_tree_equal(old['model'],model.state_dict())
    model.eval();model_digest=remote.state_digest(model.state_dict());rows=[];begin=time.monotonic()
    original_metrics=train.metrics
    with tempfile.TemporaryDirectory(prefix='hb-panel-learning-private-') as folder:
        def hook(es,targets,mix):
            result=original_metrics(es,targets,mix)
            for j in range(len(mix)):
                ix=len(rows);si,k=divmod(ix,11);scene=dev.scenes[si];start=original.data.segment_starts('val',scene['scene'],0,cfg['seed'])[k]
                x=mix[j].numpy();t=targets[j].numpy();f=es[j,2].numpy();wx,wt,wf=original.fixed_window(x,t,f)
                rowid={'stage':'original LiteCASS frozen DEV fixed center','index':ix,'scene':scene['scene'],'segment':k,'segment_start_sample':start,'source_role_files':{r:scene['files'][r] for r in ('speech','music','sfx')},'segment_hashes':{'mix':original.tensor_hash(x),'targets':original.tensor_hash(t),'actual_sfx':original.tensor_hash(f)},'sources':[{'families':original.scene_families(scene)}]}
                if reuse is not None:
                    r=reuse['rows'][ix]
                    if any(rowid[k]!=r[k] for k in rowid if k!='stage') or r['window_hashes']!={'mix':original.tensor_hash(wx),'targets':original.tensor_hash(wt),'actual_candidate_sfx':original.tensor_hash(wf)}:raise ValueError('existing actual renderer candidate waveform bytes differ; do not reuse')
                    row=dict(r);candidate_rms=None
                    if r['reference_valid'] and controls is None:clean_rms=original.render_rms(wt[2],renderer,Path(folder))
                    else:clean_rms=None
                else:
                    measured,clean_rms,candidate_rms=observed_renderer(x,t,f,renderer,Path(folder),ix);row={**rowid,**measured}
                check_reference_row(row,gpu['rows'][ix])
                if controls is not None:
                    oldrow=controls['rows'][ix];check_reference_row(oldrow,gpu['rows'][ix])
                    prior=oldrow.get('actual_clean_rms_blocks')
                    if clean_rms is not None and not np.array_equal(clean_rms,np.asarray(prior)):raise ValueError('actual clean block control differs')
                    clean_rms=None if prior is None else np.asarray(prior,dtype=np.float64)
                if row['reference_valid'] and clean_rms is None:raise ValueError('actual clean block reference missing')
                row.update(window_acoustic=score_acoustic(wx,wt,wf),actual_clean_rms_blocks=None if clean_rms is None else clean_rms.tolist(),actual_clean_control=clean_support(wt,clean_rms,row['renderer']) if row['reference_valid'] else None,actual_candidate_rms_blocks=None if candidate_rms is None else candidate_rms.tolist(),actual_candidate_control=candidate_support(wt,clean_rms,candidate_rms,row),renderer_reused_exact_candidate_bytes=reuse is not None)
                rows.append(row)
            if len(rows)%22==0:print(f'{args.arm}:{args.expected_cursor} diagnostic {len(rows)}/132',flush=True)
            return result
        train.metrics=hook
        try:full=train.validate(model,dev,cfg['actual_batch'],backend)
        finally:train.metrics=original_metrics
    if len(rows)!=132 or model_digest!=remote.state_digest(model.state_dict()) or sha(args.source_checkpoint)!=args.source_sha256 or original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('incomplete or changed diagnostic inputs')
    verification=compare_original_acoustic(full,saved['metrics'])
    # Preserve actual discrepancy evidence even if historical acoustic parity
    # fails; a reconstructed initialization then cannot be treated as history.
    verified=verification['original_acoustic_and_support_verified']
    report={'scope':'read-only fixed DEV learning trend; no product qualification','arm':args.arm,'cursor':args.expected_cursor,'checkpoint_sha256':None if args.arm=='initialization' else args.source_sha256,'source_history_checkpoint_sha256':args.source_sha256,'reconstructed_initialization':args.arm=='initialization','model_state_sha256':model_digest,'initialization_model_hash_verified':False if args.arm=='initialization' else None,'historical_acoustic_comparison_verified':verified,'authorization_sha256':args.authorization_sha256,'gpu1650_renderer_receipt_sha256':GPU_RECEIPT_SHA,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'renderer_identity':RENDERER_PIN,'evaluator_sha256':ORIGINAL_SHA,'diagnostic_code_sha256':sha(Path(__file__)),'fixed_window':fixed,'original_full_dev_metrics':full,'original_saved_validation_verification':verification,'reused_actual_renderer_receipt_sha256':args.reuse_renderer_sha256,'reused_clean_control_receipt_sha256':args.clean_control_sha256,'summary':summarize(rows),'scene_summaries':{s['scene']:summarize([r for r in rows if r['scene']==s['scene']]) for s in dev.scenes},'rows':rows,'test_sealed':True,'optimizer_instantiated':False,'canonical_adoption_authorized':False,'limitations':'one fixed center window per original DEV segment; actual rendered clean identity is self-comparison, not controller response; synthetic stereo and known correlated scenes; reconstructed init verified only by acoustic/support, no historical exact model hash; no per-stratum lag on concatenated samples; invalid PCM unscored as original','seconds':time.monotonic()-begin}
    atomic_json(args.output,report);print(json.dumps({'receipt_sha256':sha(args.output),'arm':args.arm,'cursor':args.expected_cursor,'original_acoustic_verified':verified,'summary':report['summary'],'canonical_adoption_authorized':False},indent=2))
    return 0 if verified else 2
if __name__=='__main__':raise SystemExit(main())
