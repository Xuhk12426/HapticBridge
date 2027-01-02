"""Independent provisional RTX2080 learning branch: canonical CPU1320 -> 2310.

No canonical adoption, production, held-test unlock, or old gate reclassification.
Training/validation math and cadence come from the unchanged remote driver.
"""
from __future__ import annotations
import argparse,copy,gc,json,math,re
from pathlib import Path
from gpu_migration import *
from train import atomic_pt,atomic_json
import train_cuda_remote as remote
import train_cuda_provisional as previous
from train_cuda import load_gpu_config
from device_trajectory_dev import validate_with_scene_capture

START=1320;STOP=2310
SOURCE_SHA='0c2e136971d1916e4520145be9c1de51985ebc2dac1a462820f2e85a36f878a6'
SCHEMA='litecass_independent_provisional_rtx2080_learning_1320_2310_v1'
PREVIOUS_CODE_SHA='3dc32c6a4a35a1dc30530ae64dea4f70c9f07deeeba921d018dafe793ea12199'
PREVIOUS_MATCHED_SHA='b8b1557e8d5b3b02e0247abb1b9e091e16670a2ae7cae6f9f2a692017823a1cf'
PROTOCOL={'scope':SCHEMA,'source_checkpoint_sha256':SOURCE_SHA,'source_cursor':START,'stop_cursor':STOP,'actual_optimizer_updates':STOP-START,'whole_epochs':3,'original_validation_cadence':True,'parent_review_before_each_interval':True,'whole_epoch_review':'sustained learning vs source and own prior best; every role and spatial metrics; per-scene concentration where feasible; actual quiet renderer separately','stop_conditions':'technical or host failure; catastrophic or persistent material physical/spatial/quiet regression; two consecutive whole-epoch boundaries flat/worse loss plus broad degradation; parent review and rollback on unresolved concern','prior_failed_evidence':{**previous.EVIDENCE,'matched_120_failed_sha256':PREVIOUS_MATCHED_SHA},'original_strict_gate_reclassified':False,'prospective_25_gate_reclassified':False,'matched_120_gate_reclassified':False,'original_final_product_criteria_unchanged':True,'canonical_adoption_authorized':False,'production_authorized':False,'test_sealed':True}
REVIEW_SCHEMA='litecass_independent_learner_interval_review_v1'


def authorization(args):
    a=previous.exact_json(args.authorization,args.authorization_sha256)
    expected={**PROTOCOL,'cloud_first_batch_receipt_sha256':a.get('cloud_first_batch_receipt_sha256'),'cloud_first_batch_npz_sha256':a.get('cloud_first_batch_npz_sha256'),'user_approved_provisional_only':True}
    if a!=expected or any(not re.fullmatch('[a-f0-9]{64}',a.get(k,'') or '') for k in ('cloud_first_batch_receipt_sha256','cloud_first_batch_npz_sha256')):
        raise ValueError('authorization differs from reviewed independent learning protocol')
    return a


def require_original(path,digest):
    if digest!=SOURCE_SHA:raise ValueError('only exact original validated CPU1320 source authorized')
    old=read_checkpoint(path,digest);cfg=validate_cpu_source(old,digest)
    if old['cursor']!=START or len(old['optimizer']['state'])!=208:raise ValueError('source cursor/state mismatch')
    steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch'])
    if steps!=330 or START%steps or STOP%steps or not validation_due(START,steps,cfg['validate_every']) or not validation_due(STOP,steps,cfg['validate_every']):
        raise ValueError('original approved epoch/cadence mismatch')
    remote.check_metric_receipt(old['validation'][-1]['metrics'],cfg);previous.require_finite_state(old)
    return old


def check_learner(old,a,auth_sha):
    remote.check_remote_state(old);m=old['device_migration']
    if (m.get('scope')!='CPU to CUDA independent provisional learner; no canonical adoption' or m.get('protocol')!=PROTOCOL or m.get('authorization_sha256')!=auth_sha or m.get('source_checkpoint_sha256')!=SOURCE_SHA or m.get('source_cursor')!=START or m.get('destination_config_sha256')!=config_digest(old['config']) or m.get('learner_driver_sha256')!=sha(Path(__file__)) or m.get('cloud_first_batch_receipt_sha256')!=a['cloud_first_batch_receipt_sha256'] or m.get('cloud_first_batch_npz_sha256')!=a['cloud_first_batch_npz_sha256'] or not START<=old['cursor']<=STOP or old.get('migrations',[])[-1]!=m):
        raise ValueError('independent learner provenance or bound differs')
    # Imported original DEV records must form the intact original cadence.
    vals=old['validation'];prior=[v for v in vals if v['update']<=START]
    if remote.state_digest(prior)!=m.get('original_validation_ledger_sha256'):
        raise ValueError('original source validation ledger changed')
    if remote.state_digest(old['history'][:START])!=m.get('original_history_sha256'):
        raise ValueError('original source training history changed')
    cfg=old['config'];steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch'])
    existing={v['update'] for v in vals}
    if any(validation_due(i,steps,cfg['validate_every']) and i not in existing and not (i==old['cursor'] and old['pending_validation']) for i in range(START+1,old['cursor']+1)):
        raise ValueError('an original scheduled DEV validation is missing')
    added=[v['update'] for v in vals if v['update']>START]
    if [r['cursor'] for r in old.get('remote_validation_receipts',[])]!=added:
        raise ValueError('remote validation receipt ledger differs from added DEV records')
    return m


def next_boundary(cursor,cfg):
    if not START<=cursor<STOP:raise ValueError('no interval beyond authorized endpoint')
    steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch'])
    return next(i for i in range(cursor+1,STOP+1) if validation_due(i,steps,cfg['validate_every']) or i==STOP)


def check_prior(args):
    trajectory=previous.check_prior_evidence(args)
    matched=previous.exact_json(args.prior_matched_receipt,PREVIOUS_MATCHED_SHA)
    if matched.get('scope')!=previous.SCHEMA or matched['one_sided_comparison'].get('one_sided_useful_quality_pass') is not False or matched.get('canonical_adoption_authorized') is not False or matched.get('further_updates_authorized') is not False or matched.get('cpu_control_sha256')!=SOURCE_SHA:
        raise ValueError('prior failed provisional matched study differs')
    return trajectory


def start(args,a):
    if args.output.exists() or args.source_sha256!=SOURCE_SHA or args.max_additional_updates is not None:raise ValueError('new learner directory and exact original CPU1320 required')
    prior=check_prior(args);guard=HostMemoryGuard()
    old=require_original(args.source_checkpoint,args.source_sha256);cfg=old['config'];guard.check()
    before={k:remote.state_digest(old[k]) for k in ('model','optimizer','torch_rng','history','validation','config','cursor','migrations','pending_validation')}
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);device,dev_cfg=configure_cuda()
    new=copy.deepcopy(cfg);new['versions']['torch']=str(torch.__version__);new['device_execution']=dev_cfg;new['gpu_code_pins']=migration_code_pins()
    adjustment=prior['device_execution'].get('scene_cache_adjustment')
    if adjustment is not None:new['scene_cache_mib']=adjustment['new_mib'];dev_cfg['scene_cache_adjustment']=adjustment
    validate_migration_config(cfg,new)
    if dev_cfg!=prior['device_execution']:raise ValueError('native device/environment differs from previous verified RTX2080 runs')
    train,dev,_=restore_inputs(new,args,require_speech_metrics=False);del dev
    mix,stems,identity=batch_identity(train,cfg,START)
    proof=compare_cloud_batch(args.cloud_batch_receipt,a['cloud_first_batch_receipt_sha256'],args.cloud_batch_npz,a['cloud_first_batch_npz_sha256'],SOURCE_SHA,old,mix,stems,identity)
    del train,mix,stems;gc.collect();guard.check()
    model,opt=restore_model_optimizer(old,device,migration=True);restore_rng(old,SOURCE_SHA)
    provenance={'scope':'CPU to CUDA independent provisional learner; no canonical adoption','protocol':PROTOCOL,'authorization_sha256':args.authorization_sha256,'source_checkpoint_sha256':SOURCE_SHA,'source_config_sha256':config_digest(cfg),'destination_config_sha256':config_digest(new),'source_cursor':START,'learner_driver_sha256':sha(Path(__file__)),'cloud_first_batch_receipt_sha256':a['cloud_first_batch_receipt_sha256'],'cloud_first_batch_npz_sha256':a['cloud_first_batch_npz_sha256'],'first_batch_preprocessing':proof,'actual_next_batch':identity,'original_history_sha256':before['history'],'original_validation_ledger_sha256':before['validation'],'torch_cpu_rng_exact':True,'cuda_rng_initialized_from_source_sha256':cuda_seed(SOURCE_SHA),'optimizer_execution_mode_change':{'foreach':{'old':old['optimizer']['param_groups'][0].get('foreach'),'new':False},'fused':{'old':old['optimizer']['param_groups'][0].get('fused'),'new':False}},'roundtrip_model_optimizer_exact':True,'validation_backend':remote.BACKEND}
    state={**old,'config':new,'model':cpu_snapshot(model.state_dict()),'optimizer':cpu_snapshot(opt.state_dict()),'torch_rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state(device),'migrations':[*old['migrations'],provenance],'device_migration':provenance,'remote_validation':{'backend':remote.BACKEND,'driver_sha256':remote.remote_pin(),'required_original_metric_configuration':cfg['speech_perceptual_metrics']},'remote_validation_receipts':[]}
    exact_tree_equal(old['model'],state['model']);exact_tree_equal(optimizer_copy_for_device(old['optimizer']),state['optimizer'])
    for k in ('torch_rng','cursor','history','validation','pending_validation'):exact_tree_equal(old[k],state[k],k)
    previous.require_finite_state(state);check_learner(state,a,args.authorization_sha256);load_gpu_config(state,dev_cfg)
    del model,opt;torch.cuda.empty_cache();gc.collect();guard_info=guard.finish()
    if {k:remote.state_digest(old[k]) for k in before}!=before or sha(args.source_checkpoint)!=SOURCE_SHA:raise ValueError('original canonical CPU rollback checkpoint changed')
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False);cp=args.output/'current.pt';atomic_pt(cp,state);digest=sha(cp);exact_tree_equal(state,read_checkpoint(cp,digest))
    atomic_json(args.output/'learner-start.json',{**provenance,'checkpoint_sha256':digest,'actual_updates':START,'host_memory_guard':guard_info,'canonical_adoption_authorized':False})
    print(json.dumps({'provisional_only':True,'actual_updates':START,'checkpoint_sha256':digest,'canonical_adoption_authorized':False},indent=2))


def review_binding(old,digest,auth_sha):
    """Generate binding fields only; not an approval or fabricated assessment."""
    cursor=old['cursor']
    if old['pending_validation'] or not old['validation'] or old['validation'][-1]['update']!=cursor:
        raise ValueError('review must start from complete exact validated checkpoint')
    steps=math.ceil(old['config']['train_segments_per_epoch']/old['config']['actual_batch'])
    if not validation_due(cursor,steps,old['config']['validate_every']):
        raise ValueError('off-schedule validated host/technical stop is evidence only; no continuation')
    return {'schema':REVIEW_SCHEMA,'authorization_sha256':auth_sha,'checkpoint_sha256':digest,'start_cursor':cursor,'next_cursor':next_boundary(cursor,old['config']),'whole_epoch_boundary':cursor%steps==0,'history_sha256':remote.state_digest(old['history']),'validation_ledger_sha256':remote.state_digest(old['validation'])}


def review_interval(args,old):
    r=previous.exact_json(args.review,args.review_sha256)
    if (r.get('schema')!=REVIEW_SCHEMA or r.get('authorization_sha256')!=args.authorization_sha256 or r.get('parent_reviewed') is not True or r.get('decision')!='continue' or r.get('technical_failure') is not False or r.get('catastrophic_or_persistent_regression') is not False or r.get('two_epoch_stop_condition') is not False or not isinstance(r.get('review_notes'),str) or not r['review_notes'].strip() or not isinstance(r.get('quiet_renderer_evidence'),str) or not r['quiet_renderer_evidence'].strip() or not isinstance(r.get('per_scene_inspection_status'),str) or not r['per_scene_inspection_status'].strip() or r.get('canonical_adoption_authorized') is not False):
        raise ValueError('explicit parent review did not authorize next learner interval')
    cursor=old['cursor'];begin=r.get('start_cursor')
    if type(begin) is not int or not START<=begin<=cursor or r.get('next_cursor')!=next_boundary(begin,old['config']) or cursor>=r['next_cursor']:
        raise ValueError('review interval bounds differ')
    steps=math.ceil(old['config']['train_segments_per_epoch']/old['config']['actual_batch'])
    if not validation_due(begin,steps,old['config']['validate_every']):
        raise ValueError('off-schedule validated host/technical stop is evidence only; no continuation')
    if r.get('whole_epoch_boundary') is not (begin%steps==0):
        raise ValueError('whole-epoch review flag differs')
    if old['pending_validation'] or old['validation'][-1]['update']!=begin or remote.state_digest(old['validation'])!=r.get('validation_ledger_sha256') or remote.state_digest(old['history'][:begin])!=r.get('history_sha256'):
        raise ValueError('review does not bind original validated start/history')
    archive=args.output/f'interval-review-{begin}-{args.review_sha256}.json'
    if cursor==begin:
        if r.get('checkpoint_sha256')!=args.resume_sha256 or any(r.get(k)!=v for k,v in review_binding(old,args.resume_sha256,args.authorization_sha256).items()):
            raise ValueError('review does not bind exact validated checkpoint')
        if archive.exists():
            if sha(archive)!=args.review_sha256:raise ValueError('archived review changed')
        else:
            # Preserve exact bytes/hash so an interrupted checkpoint may resume
            # only inside this already reviewed interval.
            with archive.open('xb') as f:f.write(Path(args.review).read_bytes())
            archive.chmod(0o600)
            if sha(archive)!=args.review_sha256:raise ValueError('archived review digest differs')
    elif not archive.is_file() or sha(archive)!=args.review_sha256:
        raise ValueError('interrupted recovery requires original archived interval approval')
    if args.max_additional_updates!=r['next_cursor']-cursor:raise ValueError('only exact remaining original validation interval approved')
    return r


def continue_learner(args,a):
    old=read_checkpoint(args.output/'current.pt',args.resume_sha256);check_learner(old,a,args.authorization_sha256);previous.require_finite_state(old)
    if old['pending_validation'] or old['cursor']>=STOP:raise ValueError('pending DEV or final cap; cannot advance')
    review_interval(args,old)
    original_check=remote.check_remote_state
    def guarded_check(state):
        previous.require_finite_state(state);return original_check(state)
    remote.check_remote_state=guarded_check
    try:remote.continue_run(args)
    finally:remote.check_remote_state=original_check


def evaluate_cloud(args,a):
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);check_learner(old,a,args.authorization_sha256);previous.require_finite_state(old)
    if not old['pending_validation']:raise ValueError('only exact pending provisional DEV checkpoint allowed')
    # Original full CPU DEV/PESQ/STOI evaluation, no optimizer or held test.
    remote.evaluate(args)


def apply_learner(args,a):
    cp=args.output/'current.pt';old=read_checkpoint(cp,args.resume_sha256);check_learner(old,a,args.authorization_sha256);previous.require_finite_state(old)
    if not old['pending_validation']:raise ValueError('no exact pending validation to import')
    record=previous.exact_json(args.receipt,args.receipt_sha256)
    # Preserve exact receipt before import. Existing apply verifies its full
    # scientific-state binding and atomic append without optimizer advancement.
    remote.apply_validation_receipt(old,args.resume_sha256,record)
    saved=args.output/f'full-dev-{old["cursor"]}-{args.receipt_sha256}.private.json'
    if saved.exists():
        if sha(saved)!=args.receipt_sha256:raise ValueError('saved DEV receipt hash differs')
    else:
        with saved.open('xb') as f:f.write(Path(args.receipt).read_bytes())
        saved.chmod(0o600)
        if sha(saved)!=args.receipt_sha256:raise ValueError('saved DEV receipt hash differs')
    remote.apply(args)
    digest=sha(cp);new=read_checkpoint(cp,digest);check_learner(new,a,args.authorization_sha256);previous.require_finite_state(new)
    metrics=new['validation'][-1];source=next(x for x in new['validation'] if x['update']==START)
    prior=[x for x in new['validation'] if START<=x['update']<new['cursor']]
    best=min(prior,key=lambda x:x['metrics']['waveform_loss'])
    steps=math.ceil(new['config']['train_segments_per_epoch']/new['config']['actual_batch'])
    whole=[x for x in new['validation'] if x['update']>=START and x['update']%steps==0]
    report={'scope':SCHEMA,'authorization_sha256':args.authorization_sha256,'checkpoint_sha256':digest,'cursor':new['cursor'],'validation_receipt_sha256':args.receipt_sha256,'source_validation_record':source,'prior_best_loss_validation_record':best,'current_validation_record':metrics,'whole_epoch_validation_records':whole,'whole_epoch_boundary':new['cursor']%steps==0,'next_validation_cursor':next_boundary(new['cursor'],new['config']) if new['cursor']<STOP else None,'independent_learning_review_required':True,'further_updates_authorized':False,'canonical_adoption_authorized':False,'production_authorized':False,'test_sealed':True}
    atomic_json(args.output/f'learner-review-input-{new["cursor"]}.private.json',report)
    print(json.dumps({'learner_provisional_only':True,'cursor':new['cursor'],'checkpoint_sha256':digest,'next_validation_cursor':report['next_validation_cursor'],'independent_learning_review_required':True,'further_updates_authorized':False,'canonical_adoption_authorized':False},indent=2))


def inspect_epoch(args,a):
    # Optional independent per-scene diagnostic, deliberately not substituting
    # the original persisted DEV receipt (PESQ invocation repeatability concern).
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);check_learner(old,a,args.authorization_sha256);previous.require_finite_state(old)
    cfg=old['config'];steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch'])
    if old['pending_validation'] or old['cursor']<=START or old['cursor']%steps or old['validation'][-1]['update']!=old['cursor'] or args.receipt.exists():
        raise ValueError('exact validated whole-epoch learner checkpoint and new diagnostic receipt required')
    if str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0] or torch.version.cuda is not None:
        raise ValueError('same original CPU evaluation runtime required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train,dev,backend=restore_inputs(cfg,args,require_speech_metrics=True);del train
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);exact_tree_equal(old['model'],model.state_dict())
    full,scenes=validate_with_scene_capture(model,dev,cfg['actual_batch'],backend);exact_tree_equal(old['model'],model.state_dict())
    previous.verify_complete_scenes(full,scenes,[x['scene'] for x in dev.scenes],cfg)
    if sha(args.source_checkpoint)!=args.source_sha256:raise ValueError('learner checkpoint altered')
    atomic_json(args.receipt,{'scope':'separate read-only full DEV per-scene diagnostic; does not replace existing original validation','authorization_sha256':args.authorization_sha256,'checkpoint_sha256':args.source_sha256,'cursor':old['cursor'],'original_validation_record':old['validation'][-1],'metrics':full,'scenes':scenes,'test_sealed':True,'canonical_adoption_authorized':False})
    print(json.dumps({'per_scene_diagnostic_sha256':sha(args.receipt),'cursor':old['cursor'],'canonical_adoption_authorized':False}))


def cli():
    p=argparse.ArgumentParser(description=__doc__);m=p.add_mutually_exclusive_group(required=True)
    for mode in ('start-learner','continue-until-validation','evaluate-cloud','apply-validated-receipt','inspect-epoch-dev'):m.add_argument('--'+mode,action='store_true')
    for key in ('authorization','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','output','source-checkpoint','prior-strict-receipt','prior-trajectory-receipt','prior-dev-receipt','prior-matched-receipt','cloud-batch-receipt','cloud-batch-npz','receipt','review'):p.add_argument('--'+key,type=Path)
    for key in ('authorization-sha256','source-sha256','resume-sha256','receipt-sha256','review-sha256'):p.add_argument('--'+key)
    p.add_argument('--max-additional-updates',type=int);return p.parse_args()


def main():
    args=cli();verify_base_code()
    if remote.remote_pin()!=previous.REMOTE_SHA or sha(Path(previous.__file__))!=PREVIOUS_CODE_SHA:raise ValueError('reviewed original remote/provisional driver changed')
    a=authorization(args)
    if args.start_learner:start(args,a)
    elif args.continue_until_validation:continue_learner(args,a)
    elif args.evaluate_cloud:evaluate_cloud(args,a)
    elif args.inspect_epoch_dev:inspect_epoch(args,a)
    else:apply_learner(args,a)

if __name__=='__main__':main()
