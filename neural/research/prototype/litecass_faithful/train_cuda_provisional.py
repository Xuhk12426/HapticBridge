"""Explicit noncanonical RTX2080 POC, cp1200 -> 1320, with matched CPU DEV control.

Never authorizes canonical adoption. Original strict and 25-step gates remain failed.
Existing remote trainer/receipt functions and original numerical method are unchanged.
"""
from __future__ import annotations
import argparse,copy,gc,json,math,re,time
from pathlib import Path
from gpu_migration import *
from train import atomic_pt,atomic_json
import train_cuda_remote as remote
from train_cuda import load_gpu_config
from device_trajectory import DEV_LIMITS
from device_trajectory_dev import validate_with_scene_capture,compare_dev
from data import SEGMENTS_PER_SCENE

START=1200;STOP=1320;SCHEMA='litecass_provisional_rtx2080_poc_1200_1320_v1'
EVIDENCE={'strict_failed_sha256':'40d1b7f6223ab838518622101531609bd99fc41e117d2266421cab3e7bffc38a','trajectory_failed_sha256':'3c49ce6bd4427444d99b3536e52245991aeba69c0427cba1d30769111f4ae2ca','trajectory_dev_diagnostic_sha256':'de81a124f18848fea1e82ecbb93fe9a8d7728b4b6efd92a84777281605b17566'}
REMOTE_SHA='50b0a80b99abe1d51868560e479b9c494ca6ea53b43a7bbb612baf2d74c3aca8'
PROTOCOL={'scope':SCHEMA,'source_cursor':START,'stop_cursor':STOP,'actual_optimizer_updates':STOP-START,'matched_cpu_control_required':True,'original_strict_gate_reclassified':False,'prospective_25_gate_reclassified':False,'canonical_adoption_authorized':False,'production_authorized':False,'test_sealed':True,'one_sided_dev_limits':DEV_LIMITS,'prior_failed_evidence':EVIDENCE}
LOWER_IS_BETTER={'waveform_loss','ild_absolute_error_db','itd_absolute_error_us','icc_absolute_error'}
HIGHER_IS_BETTER={'sdr','si_sdr','si_sdr_i','pesq','stoi'}


def exact_json(path,digest):
    if not re.fullmatch('[a-f0-9]{64}',digest or '') or sha(path)!=digest:raise ValueError('exact private receipt/authorization hash required')
    return json.loads(Path(path).read_text())


def authorization(args):
    a=exact_json(args.authorization,args.authorization_sha256)
    expected={**PROTOCOL,'source_checkpoint_sha256':a.get('source_checkpoint_sha256'),'cloud_first_batch_receipt_sha256':a.get('cloud_first_batch_receipt_sha256'),'cloud_first_batch_npz_sha256':a.get('cloud_first_batch_npz_sha256'),'user_approved_provisional_only':True}
    if a!=expected or any(not re.fullmatch('[a-f0-9]{64}',a.get(k,'') or '') for k in ('source_checkpoint_sha256','cloud_first_batch_receipt_sha256','cloud_first_batch_npz_sha256')):raise ValueError('authorization does not match exact approved provisional protocol')
    return a


def require_finite_state(state):
    # Check model parameters AND floating BN buffers, all actual Adam moments,
    # and scalar update counters. This is a durability guard, not training loss.
    for name,t in state['model'].items():
        if not isinstance(t,torch.Tensor) or (t.is_floating_point() and not torch.isfinite(t).all()):
            raise ValueError(f'nonfinite model/BN state: {name}')
    if not state['optimizer']['state']:raise ValueError('missing Adam state')
    for ident,o in state['optimizer']['state'].items():
        for key in ('step','exp_avg','exp_avg_sq'):
            t=o.get(key)
            if not isinstance(t,torch.Tensor) or not torch.isfinite(t).all():
                raise ValueError(f'nonfinite or missing Adam state: {ident}/{key}')
    return True


def read_original(path,digest,a):
    if digest!=a['source_checkpoint_sha256']:raise ValueError('original CPU rollback SHA differs')
    old=read_checkpoint(path,digest);cfg=validate_cpu_source(old,digest)
    if old['cursor']!=START:raise ValueError('source must be exact validated CPU cursor1200')
    steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch'])
    if not validation_due(START,steps,cfg['validate_every']) or not validation_due(STOP,steps,cfg['validate_every']) or any(validation_due(i,steps,cfg['validate_every']) for i in range(START+1,STOP)):
        raise ValueError('unexpected original validation schedule')
    remote.check_metric_receipt(old['validation'][-1]['metrics'],cfg);require_finite_state(old)
    return old


def check_provisional(old,a,authorization_sha):
    remote.check_remote_state(old)
    m=old['device_migration']
    if (m.get('scope')!='CPU to CUDA provisional experiment only, no canonical adoption' or m.get('protocol')!=PROTOCOL or m.get('authorization_sha256')!=authorization_sha or m.get('source_checkpoint_sha256')!=a['source_checkpoint_sha256'] or m.get('source_cursor')!=START or m.get('destination_config_sha256')!=config_digest(old['config']) or m.get('provisional_driver_sha256')!=sha(Path(__file__)) or m.get('cloud_first_batch_receipt_sha256')!=a['cloud_first_batch_receipt_sha256'] or m.get('cloud_first_batch_npz_sha256')!=a['cloud_first_batch_npz_sha256'] or not START<=old['cursor']<=STOP or old.get('migrations',[])[-1]!=m):
        raise ValueError('provisional provenance/configuration or bound differs')
    return m


def check_prior_evidence(args):
    failed=exact_json(args.prior_strict_receipt,EVIDENCE['strict_failed_sha256'])
    trajectory=exact_json(args.prior_trajectory_receipt,EVIDENCE['trajectory_failed_sha256'])
    dev=exact_json(args.prior_dev_receipt,EVIDENCE['trajectory_dev_diagnostic_sha256'])
    if failed.get('pass') is not False or trajectory.get('trajectory_prospective_pass') is not False or trajectory.get('canonical_migration_authorized') is not False or dev.get('diagnostic_only') is not True or dev.get('prospective_trajectory_and_dev_pass') is not False or dev.get('canonical_migration_authorized') is not False or dev.get('original_strict_gate_reclassified') is not False or dev.get('trajectory_receipt_sha256')!=EVIDENCE['trajectory_failed_sha256']:
        raise ValueError('the actual prior failed evidence is not preserved')
    return trajectory


def start(args,a):
    if args.output.exists() or args.source_sha256!=a['source_checkpoint_sha256'] or args.max_additional_updates is not None:raise ValueError('new provisional directory and migration-only exact source required')
    if not all(getattr(args,k) for k in ('prior_strict_receipt','prior_trajectory_receipt','prior_dev_receipt','cloud_batch_receipt','cloud_batch_npz')):raise ValueError('exact previous failures and new first-batch references required')
    prior=check_prior_evidence(args)
    guard=HostMemoryGuard();old=read_original(args.source_checkpoint,args.source_sha256,a);cfg=old['config'];guard.check()
    before={k:remote.state_digest(old[k]) for k in ('model','optimizer','torch_rng','history','validation','config','cursor','migrations','pending_validation')}
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);device,dev_cfg=configure_cuda()
    new=copy.deepcopy(cfg);new['versions']['torch']=str(torch.__version__);new['device_execution']=dev_cfg;new['gpu_code_pins']=migration_code_pins()
    adjustment=prior['device_execution'].get('scene_cache_adjustment')
    if adjustment is not None:new['scene_cache_mib']=adjustment['new_mib'];dev_cfg['scene_cache_adjustment']=adjustment
    validate_migration_config(cfg,new)
    if dev_cfg!=prior['device_execution']:raise ValueError('native device/environment differs from actual prior RTX2080 execution')
    train,dev,_=restore_inputs(new,args,require_speech_metrics=False);del dev
    mix,stems,identity=batch_identity(train,cfg,START)
    proof=compare_cloud_batch(args.cloud_batch_receipt,a['cloud_first_batch_receipt_sha256'],args.cloud_batch_npz,a['cloud_first_batch_npz_sha256'],args.source_sha256,old,mix,stems,identity)
    del train,mix,stems;gc.collect();guard.check()
    model,opt=restore_model_optimizer(old,device,migration=True);restore_rng(old,args.source_sha256)
    migration={'scope':'CPU to CUDA provisional experiment only, no canonical adoption','protocol':PROTOCOL,'authorization_sha256':args.authorization_sha256,'source_checkpoint_sha256':args.source_sha256,'source_config_sha256':config_digest(cfg),'destination_config_sha256':config_digest(new),'source_cursor':START,'provisional_driver_sha256':sha(Path(__file__)),'cloud_first_batch_receipt_sha256':a['cloud_first_batch_receipt_sha256'],'cloud_first_batch_npz_sha256':a['cloud_first_batch_npz_sha256'],'first_batch_preprocessing':proof,'actual_next_batch':identity,'torch_cpu_rng_exact':True,'cuda_rng_initialized_from_source_sha256':cuda_seed(args.source_sha256),'optimizer_execution_mode_change':{'foreach':{'old':old['optimizer']['param_groups'][0].get('foreach'),'new':False},'fused':{'old':old['optimizer']['param_groups'][0].get('fused'),'new':False}},'roundtrip_model_optimizer_exact':True,'validation_backend':remote.BACKEND}
    state={**old,'config':new,'model':cpu_snapshot(model.state_dict()),'optimizer':cpu_snapshot(opt.state_dict()),'torch_rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state(device),'migrations':[*old['migrations'],migration],'device_migration':migration,'remote_validation':{'backend':remote.BACKEND,'driver_sha256':remote.remote_pin(),'required_original_metric_configuration':cfg['speech_perceptual_metrics']},'remote_validation_receipts':[]}
    exact_tree_equal(old['model'],state['model']);exact_tree_equal(optimizer_copy_for_device(old['optimizer']),state['optimizer'])
    for k in ('torch_rng','cursor','history','validation','pending_validation'):exact_tree_equal(old[k],state[k],k)
    require_finite_state(state);check_provisional(state,a,args.authorization_sha256);load_gpu_config(state,dev_cfg)
    del model,opt;torch.cuda.empty_cache();gc.collect();guard_info=guard.finish()
    if {k:remote.state_digest(old[k]) for k in before}!=before or sha(args.source_checkpoint)!=args.source_sha256:raise ValueError('original protected CPU checkpoint changed')
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False);cp=args.output/'current.pt';atomic_pt(cp,state);digest=sha(cp);exact_tree_equal(state,read_checkpoint(cp,digest))
    atomic_json(args.output/'provisional-start.json',{**migration,'checkpoint_sha256':digest,'actual_updates':START,'host_memory_guard':guard_info,'canonical_adoption_authorized':False})
    print(json.dumps({'provisional_only':True,'actual_updates':START,'checkpoint_sha256':digest,'canonical_adoption_authorized':False},indent=2))


def continue_provisional(args,a):
    old=read_checkpoint(args.output/'current.pt',args.resume_sha256);check_provisional(old,a,args.authorization_sha256)
    if old['pending_validation'] or old['cursor']>=STOP:raise ValueError('pending validation or provisional endpoint; cannot advance')
    if args.max_additional_updates!=STOP-old['cursor']:raise ValueError('only exact remaining authorized updates to1320 allowed')
    # Existing continuation math, RNG, deterministic sample order, guards and
    # pending-validation behavior are reused without any modification.
    require_finite_state(old)
    # The original remote driver invokes its check_remote_state immediately
    # before every bounded checkpoint write. Narrow process-local durability
    # hook: never change training loop, optimizer or checkpoint format.
    original_check=remote.check_remote_state
    def guarded_check(state):
        require_finite_state(state)
        return original_check(state)
    remote.check_remote_state=guarded_check
    try:remote.continue_run(args)
    finally:remote.check_remote_state=original_check


def verify_matched_exposures(source,cpu,gpu):
    cfg=source['config'];n=cfg['train_segments_per_epoch'];b=cfg['actual_batch'];steps=math.ceil(n/b)
    if cpu['cursor']!=STOP or gpu['cursor']!=STOP or cpu.get('pending_validation') is not False or gpu.get('pending_validation') is not True:
        raise ValueError('requires completed validated CPU control and pending exact provisional GPU endpoint')
    if cpu['config']!=cfg or [r['update'] for r in cpu['validation'] if r['update']<=START]!=[r['update'] for r in source['validation']]:
        raise ValueError('CPU control source configuration or validation lineage differs')
    exact_tree_equal(cpu['validation'][:-1],source['validation'],'CPU prior validation ledger')
    exact_tree_equal(gpu['validation'],source['validation'],'GPU prior validation ledger')
    seq=[]
    for arm in (cpu,gpu):
        exact_tree_equal(arm['history'][:START],source['history'],'original history')
        if len(arm['history'])!=STOP or len(arm['optimizer']['state'])!=208 or {int(x['step']) for x in arm['optimizer']['state'].values()}!={STOP}:raise ValueError('endpoint history/optimizer steps incomplete')
        for update in range(START+1,STOP+1):
            r=arm['history'][update-1];cursor=update-1;epoch,within=divmod(cursor,steps)
            ids=epoch_indices(n,cfg['seed'],epoch)[within*b:(within+1)*b];lr=paper_lr(cursor,steps)
            if r.get('update')!=update or r.get('batch_examples')!=len(ids) or r.get('logical_epoch')!=update/steps or r.get('learning_rate')!=lr or not math.isfinite(r.get('loss',float('nan'))) or not r.get('terms') or any(not math.isfinite(v) for v in r['terms'].values()):
                raise ValueError('matched learning exposure/schedule/cursor evidence differs')
            if arm is cpu:seq.append({'update':update,'epoch':epoch,'indices':ids,'lr':lr})
    return {'scope':'same fixed deterministic train order/schedule rederived from original trainers; not a measured per-batch waveform receipt','updates':len(seq),'sequence_sha256':config_digest(seq),'sequence':seq}


def one_sided_comparison(cpu,gpu,cpu_scenes,gpu_scenes):
    old=compare_dev(cpu,gpu,cpu_scenes,gpu_scenes)
    def check(key,v):
        a=v['cpu'];b=v['cuda']
        if a is None or b is None:return {'adverse_delta':None,'limit':v['limit'],'pass':a is None and b is None}
        if key in LOWER_IS_BETTER:adverse=b-a
        elif key in HIGHER_IS_BETTER:adverse=a-b
        else:raise ValueError('unapproved metric')
        return {'adverse_delta':max(0.,adverse),'signed_adverse_delta':adverse,'limit':v['limit'],'pass':adverse<=v['limit']}
    d=old['aggregate_differences'];checks={k:v for k,v in old['checks'].items() if k.endswith('support_exact')}
    metrics={'waveform_loss':check('waveform_loss',d['waveform_loss'])}
    checks['waveform_loss']=metrics['waveform_loss']['pass']
    for group in ('role_metrics','scene_macro_role_metrics'):
        metrics[group]={k:[check(k,v) for v in vals] for k,vals in d[group].items()}
        checks[group]=all(v['pass'] for vals in metrics[group].values() for v in vals)
    metrics['speech_perceptual']={k:check(k,v) for k,v in d['speech_perceptual'].items()}
    checks['speech_perceptual']=all(v['pass'] for v in metrics['speech_perceptual'].values())
    for key in ('aggregate_support_exact','speech_support_exact','per_scene_support_exact'):
        if key not in checks:raise ValueError('original support comparison missing')
    paired=[]
    for row in old['per_scene_paired_inspection']:
        paired.append({'scene':row['scene'],'supports_identical':row['supports_identical'],'waveform_loss':check('waveform_loss',row['waveform_loss']),'role_metrics':{k:[check(k,v) for v in vals] for k,vals in row['role_metrics'].items()},'speech_perceptual':{k:check(k,v) for k,v in row['speech_perceptual'].items()}})
    return {'one_sided_useful_quality_pass':all(checks.values()),'checks':checks,'metrics':metrics,'per_scene_adverse_inspection':paired,'original_two_sided_comparison':old,'original_equivalence_gates_reclassified':False,'canonical_adoption_authorized':False,'renderer_quiet_qualification':'not established by acoustic DEV; separate evidence required before product qualification'}


def verify_complete_scenes(metrics,scenes,ids,cfg):
    remote.check_metric_receipt(metrics,cfg)
    if [r['scene'] for r in scenes]!=ids or sum(r['segments'] for r in scenes)!=cfg['dev_segments'] or any(r['segments']!=SEGMENTS_PER_SCENE for r in scenes):
        raise ValueError('complete frozen DEV scene coverage differs')
    if any(sum(r['role_metric_support'][k][i] for r in scenes)!=v for k,vals in metrics['role_metric_support'].items() for i,v in enumerate(vals)):
        raise ValueError('per-scene role support does not sum to full DEV')
    speech=metrics['speech_perceptual']
    if any(sum(r['speech_perceptual']['scored_channels'][k] for r in scenes)!=v for k,v in speech['scored_channels'].items()) or any(sum(r['speech_perceptual'][k] for r in scenes)!=speech[k] for k in ('silent_reference_channels','pesq_unavailable_channels','stoi_unavailable_channels')):
        raise ValueError('per-scene speech support does not sum to full DEV')


def evaluate_endpoint(args,a):
    old=read_original(args.source_checkpoint,args.source_sha256,a)
    cpu=read_checkpoint(args.cpu_control,args.cpu_control_sha256);validate_cpu_source(cpu,args.cpu_control_sha256)
    gpu=read_checkpoint(args.gpu_endpoint,args.gpu_endpoint_sha256);check_provisional(gpu,a,args.authorization_sha256)
    require_finite_state(cpu);require_finite_state(gpu)
    exposure=verify_matched_exposures(old,cpu,gpu);cfg=old['config']
    if str(torch.__version__)!=cfg['versions']['torch']:raise ValueError('exact original CPU runtime required')
    binding=remote.validation_binding(gpu,args.gpu_endpoint_sha256)
    if args.receipt.exists() or args.comparison_receipt.exists():raise ValueError('use new private output receipts')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train,dev,backend=restore_inputs(cfg,args,require_speech_metrics=True);del train
    ids=[s['scene'] for s in dev.scenes]
    model=LiteCASSK8();results={}
    for name,state in [('cpu',cpu),('gpu',gpu)]:
        model.load_state_dict(state['model'],strict=True);exact_tree_equal(state['model'],model.state_dict())
        full,per=validate_with_scene_capture(model,dev,cfg['actual_batch'],backend);exact_tree_equal(state['model'],model.state_dict());verify_complete_scenes(full,per,ids,cfg)
        results[name]={'metrics':full,'scenes':per}
    c=results['cpu'];g=results['gpu'];comparison=one_sided_comparison(c['metrics'],g['metrics'],c['scenes'],g['scenes'])
    steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch'])
    receipt={'scope':'read-only exact CPU validation, no optimizer or held test','binding':binding,'validation_device':'cpu','test_sealed':True,'optimizer_instantiated':False,'validated':True,'runtime':{'torch':str(torch.__version__),'numpy':np.__version__,'soundfile':sf.__version__},'metric_configuration':cfg['speech_perceptual_metrics'],'validation_record':{'update':STOP,'epoch':STOP/steps,'metrics':g['metrics']}}
    for p,d in ((args.source_checkpoint,args.source_sha256),(args.cpu_control,args.cpu_control_sha256),(args.gpu_endpoint,args.gpu_endpoint_sha256)):
        if sha(p)!=d:raise ValueError('original or endpoint checkpoint changed')
    atomic_json(args.receipt,receipt)
    report={'scope':SCHEMA,'authorization_sha256':args.authorization_sha256,'source_checkpoint_sha256':args.source_sha256,'cpu_control_sha256':args.cpu_control_sha256,'gpu_endpoint_sha256':args.gpu_endpoint_sha256,'gpu_validation_receipt_sha256':sha(args.receipt),'source_cursor':START,'endpoint_cursor':STOP,'matched_exposures':exposure,'source_cpu_validation_record':old['validation'][-1],'source_validation_scope':'original complete validated CPU cp1200; endpoint before/after metrics not device-equivalence controls','metrics':results,'one_sided_comparison':comparison,'independent_per_scene_review_required':True,'independent_per_scene_review_pending':True,'further_updates_authorized':False,'canonical_adoption_authorized':False,'production_authorized':False,'test_sealed':True}
    atomic_json(args.comparison_receipt,report)
    print(json.dumps({'gpu_validation_receipt_sha256':sha(args.receipt),'comparison_receipt_sha256':sha(args.comparison_receipt),'one_sided_useful_quality_pass':comparison['one_sided_useful_quality_pass'],'checks':comparison['checks'],'canonical_adoption_authorized':False},indent=2))


def apply_endpoint(args,a):
    old=read_checkpoint(args.output/'current.pt',args.resume_sha256);check_provisional(old,a,args.authorization_sha256)
    require_finite_state(old)
    if old['cursor']!=STOP or not old['pending_validation']:raise ValueError('only exact pending provisional endpoint can import comparison')
    r=exact_json(args.comparison_receipt,args.comparison_receipt_sha256)
    if r.get('scope')!=SCHEMA or r.get('authorization_sha256')!=args.authorization_sha256 or r.get('source_checkpoint_sha256')!=a['source_checkpoint_sha256'] or r.get('gpu_endpoint_sha256')!=args.resume_sha256 or r.get('gpu_validation_receipt_sha256')!=args.receipt_sha256 or r.get('endpoint_cursor')!=STOP or r.get('canonical_adoption_authorized') is not False or r.get('test_sealed') is not True or r.get('independent_per_scene_review_required') is not True or r.get('independent_per_scene_review_pending') is not True or r.get('further_updates_authorized') is not False:
        raise ValueError('comparison receipt binding differs')
    c=r['metrics']['cpu'];g=r['metrics']['gpu'];comparison=one_sided_comparison(c['metrics'],g['metrics'],c['scenes'],g['scenes'])
    if comparison!=r['one_sided_comparison']:raise ValueError('comparison arithmetic differs from original limits')
    validation=exact_json(args.receipt,args.receipt_sha256)
    if validation['validation_record']['metrics']!=g['metrics']:raise ValueError('remote validation and comparison metrics differ')
    # Keep failed evidence and rollback recommendation; never advance this
    # experiment beyond STOP or authorize canonical adoption even on pass.
    remote.apply(args)
    atomic_json(args.output/'provisional-endpoint.json',{'scope':SCHEMA,'checkpoint_sha256':sha(args.output/'current.pt'),'comparison_receipt_sha256':args.comparison_receipt_sha256,'one_sided_useful_quality_pass':comparison['one_sided_useful_quality_pass'],'rollback_recommended':not comparison['one_sided_useful_quality_pass'],'rollback_status':'required_on_failed_numeric_gate' if not comparison['one_sided_useful_quality_pass'] else 'pending_independent_per_scene_and_renderer_review','independent_per_scene_review_required':True,'independent_per_scene_review_pending':True,'canonical_adoption_authorized':False,'production_authorized':False,'further_updates_authorized':False})


def cli():
    p=argparse.ArgumentParser(description=__doc__);m=p.add_mutually_exclusive_group(required=True)
    for mode in ('start-provisional','continue-until-validation','evaluate-endpoint','apply-validated-receipt'):m.add_argument('--'+mode,action='store_true')
    for key in ('authorization','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','output','source-checkpoint','prior-strict-receipt','prior-trajectory-receipt','prior-dev-receipt','cloud-batch-receipt','cloud-batch-npz','cpu-control','gpu-endpoint','receipt','comparison-receipt'):p.add_argument('--'+key,type=Path)
    for key in ('authorization-sha256','source-sha256','resume-sha256','cpu-control-sha256','gpu-endpoint-sha256','receipt-sha256','comparison-receipt-sha256'):p.add_argument('--'+key)
    p.add_argument('--max-additional-updates',type=int)
    return p.parse_args()


def main():
    args=cli();verify_base_code()
    if remote.remote_pin()!=REMOTE_SHA:raise ValueError('original reviewed remote driver changed')
    a=authorization(args)
    if args.start_provisional:start(args,a)
    elif args.continue_until_validation:continue_provisional(args,a)
    elif args.evaluate_endpoint:evaluate_endpoint(args,a)
    else:apply_endpoint(args,a)

if __name__=='__main__':main()
