"""One prospective 25-update disposable CPU/CUDA trajectory; not canonical migration.

Original strict one-step failure remains failed. All previous passing criteria are
retained, plus cumulative parameter-relative update check and full cloud DEV gate.
"""
from __future__ import annotations
import argparse,copy,gc,json,math,time
from pathlib import Path
from gpu_migration import *
from gpu_parity import capture_update,comparison,compare_steps,gpu_monitor
from train import atomic_json,atomic_pt
import torch

UPDATES=25; SOURCE_CURSOR=1100
PRIOR_FAILED_SHA='40d1b7f6223ab838518622101531609bd99fc41e117d2266421cab3e7bffc38a'
DIAGNOSTIC_SHA='0a503f627dd6135b82d316e7064c31541a4bfd1791e9849c2b097bfc0ba3377f'
DEV_LIMITS={'waveform_loss_relative':.005,'waveform_loss_abs_floor':1e-5,'sdr':.1,'si_sdr':.1,'si_sdr_i':.1,'pesq':.01,'stoi':.002,'ild_absolute_error_db':.1,'itd_absolute_error_us':20.8,'icc_absolute_error':.005}


def parse():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','source-checkpoint','prior-failed-receipt','diagnostic-receipt','cloud-batch-receipt','cloud-batch-npz','output'):
        p.add_argument('--'+n,type=Path,required=True)
    for n in ('source-sha256','prior-failed-receipt-sha256','diagnostic-receipt-sha256','cloud-batch-receipt-sha256','cloud-batch-npz-sha256'):p.add_argument('--'+n,required=True)
    return p.parse_args()


def trajectory_code_pins():
    here=Path(__file__).resolve().parent
    return {n:sha(here/n) for n in ('device_trajectory.py','device_trajectory_dev.py','diagnose_device_parity.py')}


def verify_prior(failed,diagnostic):
    if failed.get('pass') is not False or diagnostic.get('canonical_migration_authorized') is not False or diagnostic.get('prior_failed_receipt_sha256')!=PRIOR_FAILED_SHA or diagnostic.get('source_checkpoint_sha256')!=failed.get('source_checkpoint_sha256') or diagnostic.get('code_pins')!=migration_code_pins() or failed.get('code_pins')!=migration_code_pins() or failed.get('limits')!=PARITY_LIMITS or diagnostic.get('original_limits')!=PARITY_LIMITS or diagnostic.get('diagnostic_code_sha256')!=trajectory_code_pins()['diagnose_device_parity.py']:
        raise ValueError('prior failed/diagnostic evidence does not bind exact reviewed code')
    if diagnostic['common_cotangent_gradients']['strict_gradient_limits_pass'] is not False or diagnostic['adam_coordinate_diagnostic']['unexplained_coordinates']!=0 or diagnostic['adam_coordinate_diagnostic']['flagged_coordinates']!=70 or diagnostic['source_model_optimizer_immutable'] is not True:
        raise ValueError('prior causal diagnostic evidence differs')


def trajectory_step_checks(original):
    """New prospective gate: retain previous passing criteria, document old failures.

    This does not reinterpret the prior strict gradient amplitude/abs delta gate.
    """
    lim=PARITY_LIMITS;roles={'speech','music','sfx','non_speech'};stages={'all','stage1','stage2'}
    if set(original['outputs'])!=roles or set(original['losses'])!=roles|{'joint'} or set(original['gradients'])!=stages or set(original['parameter_updates'])!=stages or set(original['moments'])!={'exp_avg','exp_avg_sq'}:raise ValueError('missing prospective numeric evidence')
    def finite(v):return type(v) in (int,float) and math.isfinite(v)
    def cmp(v):return all(finite(v.get(k)) and v[k]>=0 for k in ('rel_l2','absmax','cpu_norm','gpu_norm')) and finite(v.get('cosine')) and -1.000001<=v['cosine']<=1.000001
    groups=[original['outputs'],original['gradients'],original['parameter_updates'],original['moments']]
    if not all(cmp(v) for d in groups for v in d.values()) or not cmp(original['batchnorm_running_buffers']):raise ValueError('nonfinite prospective numeric evidence')
    for v in original['losses'].values():
        if not all(finite(v.get(k)) for k in ('cpu','gpu','absolute_error','limit')) or not math.isclose(v['absolute_error'],abs(v['cpu']-v['gpu']),rel_tol=1e-12,abs_tol=1e-15) or not math.isclose(v['limit'],max(lim['loss_abs_floor'],lim['loss_relative']*abs(v['cpu'])),rel_tol=1e-12,abs_tol=1e-15):raise ValueError('loss proof differs from prospective bound')
    bn=original['batchnorm_running_buffers'];checks={'outputs':all(v['rel_l2']<=lim['output_rel_l2'] and v['absmax']<=lim['output_absmax'] for v in original['outputs'].values()),'losses':all(v['absolute_error']<=v['limit'] for v in original['losses'].values()),'moments':all(v['rel_l2']<=lim['moment_rel_l2'] for v in original['moments'].values()),'bn_counters_and_adam_step':original['checks']['bn_counters_and_adam_step'] is True,'bn_running_buffers':bn['rel_l2']<=lim['output_rel_l2'] and bn['absmax']<=lim['output_absmax']}
    if any(original['checks'][k]!=v for k,v in checks.items()):raise ValueError('original passing check evidence inconsistent')
    checks['gradient_cosine_all_and_stages']=all(v['cosine']>=lim['gradient_cosine_min'] for v in original['gradients'].values())
    checks['relative_parameter_update_all_and_stages']=all(v['rel_l2']<=lim['update_rel_l2'] for v in original['parameter_updates'].values())
    return checks


def cumulative_comparison(old_model,cpu_model,gpu_model,names):
    dc={k:cpu_model[k]-old_model[k] for k in names};dg={k:gpu_model[k]-old_model[k] for k in names}
    stages={s:comparison([v for k,v in dc.items() if s=='all' or k.startswith(s+'.')],[v for k,v in dg.items() if s=='all' or k.startswith(s+'.')]) for s in ('all','stage1','stage2')}
    return {'stages':stages,'relative_limit':PARITY_LIMITS['update_rel_l2'],'pass':all(x['rel_l2']<=PARITY_LIMITS['update_rel_l2'] for x in stages.values())}


def main():
    args=parse();guard=HostMemoryGuard();started=time.monotonic()
    if args.output.exists():raise ValueError('use separate nonexistent output folder')
    if args.prior_failed_receipt_sha256!=PRIOR_FAILED_SHA or sha(args.prior_failed_receipt)!=PRIOR_FAILED_SHA or args.diagnostic_receipt_sha256!=DIAGNOSTIC_SHA or sha(args.diagnostic_receipt)!=DIAGNOSTIC_SHA:raise ValueError('exact prior causal evidence required')
    failed=json.loads(args.prior_failed_receipt.read_text());diag=json.loads(args.diagnostic_receipt.read_text());verify_prior(failed,diag)
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=validate_cpu_source(old,args.source_sha256)
    if old['cursor']!=SOURCE_CURSOR:raise ValueError('authorized 25-update diagnostic requires latest validated checkpoint at cursor1100')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);device,dev_cfg=configure_cuda();cache=failed['scene_cache_mib'];new=copy.deepcopy(cfg);new['versions']['torch']=str(torch.__version__);new['device_execution']=dev_cfg;new['gpu_code_pins']=migration_code_pins()
    if cache!=cfg['scene_cache_mib']:
        new['scene_cache_mib']=cache;dev_cfg['scene_cache_adjustment']={'old_mib':cfg['scene_cache_mib'],'new_mib':cache,'scope':'operational memory bound; same exact source identities and prospective preprocessing parity verified'}
    validate_migration_config(cfg,new)
    if dev_cfg!=failed['device_execution']:raise ValueError('native device/runtime differs from prior diagnosis')
    train,dev,_=restore_inputs(cfg,args,require_speech_metrics=False,cache_override=cache);del dev;guard.check();first=batch_identity(train,cfg,old['cursor']);prep=compare_cloud_batch(args.cloud_batch_receipt,args.cloud_batch_receipt_sha256,args.cloud_batch_npz,args.cloud_batch_npz_sha256,args.source_sha256,old,*first);guard.check()
    source_model=cpu_snapshot(old['model']);source_opt=cpu_snapshot(old['optimizer']);cdev=torch.device('cpu')
    def source_check():exact_tree_equal(source_model,old['model'],'source model');exact_tree_equal(source_opt,old['optimizer'],'source optimizer')
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False)
    # Actual first CPU source default-auto Adam update, compare to explicit scalar arm exactly.
    m,s,identity=first;lr=identity['next_lr'];auto=LiteCASSK8();auto.load_state_dict(old['model']);auto_opt=torch.optim.Adam(auto.parameters(),lr=1e-4,betas=(.9,.999),eps=1e-8,weight_decay=0.);load_isolated_optimizer_state(auto_opt,old['optimizer']);torch.set_rng_state(old['torch_rng']);a=capture_update(auto,auto_opt,m,s,lr,cdev);source_check();del auto,auto_opt;gc.collect();guard.check()
    cpu,co=restore_model_optimizer(old,cdev,migration=True);torch.set_rng_state(old['torch_rng']);c=capture_update(cpu,co,m,s,lr,cdev);cpu_rng=torch.get_rng_state();source_check();exact_tree_equal(a['model'],c['model'],'CPU auto/scalar model');exact_tree_equal(optimizer_copy_for_device(a['optimizer']),c['optimizer'],'CPU auto/scalar Adam');exact_tree_equal(a['grads'],c['grads'],'CPU auto/scalar grads');del a;gc.collect();guard.check()
    # GPU first and independent identical restart/repeat. Keep repeated arm for trajectory.
    torch.cuda.empty_cache();torch.cuda.reset_peak_memory_stats();before=gpu_monitor();gpu,go=restore_model_optimizer(old,device,migration=True);restore_rng(old,args.source_sha256);g1=capture_update(gpu,go,m,s,lr,device);source_check();del gpu,go;torch.cuda.empty_cache();gc.collect();guard.check()
    gpu,go=restore_model_optimizer(old,device,migration=True);restore_rng(old,args.source_sha256);g=capture_update(gpu,go,m,s,lr,device);gpu_cpu_rng=torch.get_rng_state();gpu_rng=torch.cuda.get_rng_state(device);source_check();exact_tree_equal(g1['model'],g['model'],'CUDA repeat model');exact_tree_equal(g1['optimizer'],g['optimizer'],'CUDA repeat Adam');exact_tree_equal(g1['grads'],g['grads'],'CUDA repeat grads');exact_tree_equal(g1['outputs'],g['outputs'],'CUDA repeat outputs');del g1;gc.collect();guard.check()
    rows=[]
    def capture_row(c,g,identity,i):
        original=compare_steps(c,g,identity['next_lr'],old['cursor']+i+1);checks=trajectory_step_checks(original);row={'batch':identity,'original_strict_result':original,'original_strict_pass':original['pass'],'prospective_checks':checks,'prospective_step_pass':all(checks.values())};rows.append(row);atomic_json(args.output/'progress.json',{'scope':'disposable only; partial result not migration evidence','source_checkpoint_sha256':args.source_sha256,'completed_updates':len(rows),'planned_updates':UPDATES,'rows':rows});print(json.dumps({'disposable_step':old['cursor']+i+1,'strict_original_pass':original['pass'],'prospective_step_pass':row['prospective_step_pass'],'cpu_seconds':original['cpu_seconds'],'gpu_seconds':original['gpu_seconds'] }),flush=True)
    capture_row(c,g,identity,0);del c,g,first,m,s;gc.collect()
    for i in range(1,UPDATES):
        guard.check();m,s,identity=batch_identity(train,cfg,old['cursor']+i);guard.check();lr=identity['next_lr']
        # Never two live forward/backward graphs; one model/Adam on host and one on GPU.
        torch.set_rng_state(cpu_rng);c=capture_update(cpu,co,m,s,lr,cdev);cpu_rng=torch.get_rng_state();source_check();guard.check()
        torch.set_rng_state(gpu_cpu_rng);torch.cuda.set_rng_state(gpu_rng,device=0);g=capture_update(gpu,go,m,s,lr,device);gpu_cpu_rng=torch.get_rng_state();gpu_rng=torch.cuda.get_rng_state(device);source_check();guard.check();capture_row(c,g,identity,i);del c,g,m,s;gc.collect()
    names=[k for k,_ in cpu.named_parameters()];cm=cpu_snapshot(cpu.state_dict());gm=cpu_snapshot(gpu.state_dict());copt=cpu_snapshot(co.state_dict());gopt=cpu_snapshot(go.state_dict());source_check();cumulative=cumulative_comparison(old['model'],cm,gm,names)
    mem={'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'peak_reserved_bytes':torch.cuda.max_memory_reserved(),'system_before':before,'system_after':gpu_monitor()};guard_info=guard.finish();del cpu,co,gpu,go,train;torch.cuda.empty_cache();gc.collect()
    sequence=[x['batch'] for x in rows];sequence_sha=config_digest(sequence);source_check()
    shared={'schema':'litecass_disposable_device_trajectory_v1','disposable_only':True,'not_canonical':True,'source_checkpoint_sha256':args.source_sha256,'source_config_sha256':config_digest(cfg),'source_cursor':old['cursor'],'cursor':old['cursor']+UPDATES,'updates':UPDATES,'batch_sequence_sha256':sequence_sha,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'gpu_code_pins':migration_code_pins(),'trajectory_code_pins':trajectory_code_pins(),'prior_failed_receipt_sha256':PRIOR_FAILED_SHA,'diagnostic_receipt_sha256':DIAGNOSTIC_SHA,'model_optimizer_source_immutable':True,'native_runtime':{'torch':str(torch.__version__),'numpy':np.__version__,'soundfile':sf.__version__,'device_execution':dev_cfg,'cpu_execution':'same installed Torch CUDA build, CPU tensors and original scalar Adam; source scientific configuration retained'}}
    files={}
    for arm,model,opt,rng,cu,conf in [('cpu',cm,copt,cpu_rng,None,cfg),('cuda',gm,gopt,gpu_cpu_rng,gpu_rng,new)]:
        state={**shared,'arm':arm,'config':conf,'model':model,'optimizer':opt,'torch_rng':rng,'cuda_rng':cu};p=args.output/(arm+'-disposable-final.private.pt');atomic_pt(p,state);digest=sha(p);exact_tree_equal(state,read_checkpoint(p,digest));files[arm]={'filename':p.name,'sha256':digest,'bytes':p.stat().st_size}
    if sha(args.source_checkpoint)!=args.source_sha256:raise ValueError('canonical source checkpoint changed on disk')
    receipt={'scope':'one prospective 25-update matched disposable CPU/CUDA trajectory; original strict parity failure not reclassified; not migration/production authorization; no held test decoded','shared':shared,'candidate_config_sha256':config_digest(new),'device_execution':dev_cfg,'input_preprocessing':prep,'cpu_default_vs_scalar_exact':True,'cuda_first_repeat_exact':True,'all_rows':rows,'all_step_prospective_pass':all(x['prospective_step_pass'] for x in rows),'all_original_strict_pass':all(x['original_strict_pass'] for x in rows),'cumulative_parameters':cumulative,'trajectory_prospective_pass':all(x['prospective_step_pass'] for x in rows) and cumulative['pass'],'dev_equivalence_limits':DEV_LIMITS,'final_checkpoints':files,'host_memory_guard':guard_info,'cuda_memory':mem,'total_wall_seconds':time.monotonic()-started,'test_sealed':True,'canonical_migration_authorized':False}
    p=args.output/'trajectory-receipt.private.json';atomic_json(p,receipt);print(json.dumps({'source_cursor':old['cursor'],'final_disposable_cursor':old['cursor']+UPDATES,'receipt_sha256':sha(p),'trajectory_prospective_pass':receipt['trajectory_prospective_pass'],'all_original_strict_pass':receipt['all_original_strict_pass'],'final_checkpoints':files,'canonical_migration_authorized':False},indent=2))
    return 0 if receipt['trajectory_prospective_pass'] else 2
if __name__=='__main__':raise SystemExit(main())
