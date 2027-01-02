"""Explicit one-time migration and bounded CUDA continuation of the pinned LiteCASS K8 POC.

The existing CPU driver is unchanged and may continue its independently authorized run.
A migration command never trains. Continuing on CUDA requires a second explicit command
with the exact newly migrated checkpoint SHA. No production use or held test decoding.
"""
from __future__ import annotations
import argparse, copy, json, math, time
from pathlib import Path
from gpu_migration import *
import torch
from torch.utils.data import DataLoader, Subset
from model import waveform_loss
from train import atomic_pt, atomic_json, validate


def validate_numeric_parity_row(row,expected_step):
    """Do not trust a pass flag: recalculate thresholds from finite measured values."""
    lim=PARITY_LIMITS;roles={'speech','music','sfx','non_speech'};stages={'all','stage1','stage2'}
    def finite(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
    def cmp(v):return all(finite(v.get(k)) and v[k]>=0 for k in ('rel_l2','absmax','cpu_norm','gpu_norm')) and finite(v.get('cosine')) and -1.000001<=v['cosine']<=1.000001
    if row.get('step')!=expected_step or not finite(row.get('lr')) or row['lr']<=0:return False
    out=row.get('outputs',{});loss=row.get('losses',{});gr=row.get('gradients',{});up=row.get('parameter_updates',{});mo=row.get('moments',{});bn=row.get('batchnorm_running_buffers',{})
    if set(out)!=roles or set(loss)!=roles|{'joint'} or set(gr)!=stages or set(up)!=stages or set(mo)!={'exp_avg','exp_avg_sq'}:return False
    if not all(cmp(v) for v in [*out.values(),*gr.values(),*up.values(),*mo.values(),bn]):return False
    for v in loss.values():
        if not all(finite(v.get(k)) for k in ('cpu','gpu','absolute_error','limit')) or not math.isclose(v['absolute_error'],abs(v['cpu']-v['gpu']),rel_tol=1e-12,abs_tol=1e-15) or not math.isclose(v['limit'],max(lim['loss_abs_floor'],lim['loss_relative']*abs(v['cpu'])),rel_tol=1e-12,abs_tol=1e-15):return False
    checks={'outputs':all(v['rel_l2']<=lim['output_rel_l2'] and v['absmax']<=lim['output_absmax'] for v in out.values()),'losses':all(v['absolute_error']<=v['limit'] for v in loss.values()),'gradients':all(v['rel_l2']<=lim['gradient_rel_l2'] and v['cosine']>=lim['gradient_cosine_min'] for v in gr.values()),'updates':all(v['rel_l2']<=lim['update_rel_l2'] and v['absmax']<=max(lim['update_abs_floor'],lim['update_lr_fraction']*row['lr']) for v in up.values()),'moments':all(v['rel_l2']<=lim['moment_rel_l2'] for v in mo.values()),'bn_counters_and_adam_step':row.get('checks',{}).get('bn_counters_and_adam_step') is True,'bn_running_buffers':bn['rel_l2']<=lim['output_rel_l2'] and bn['absmax']<=lim['output_absmax']}
    return all(checks.values()) and row.get('checks')==checks and row.get('pass') is True


def verify_batch_schedule(row,cfg,cursor):
    """Bind each measured update to the original deterministic epoch/sample/LR schedule."""
    n=cfg['train_segments_per_epoch'];batch=cfg['actual_batch'];steps=math.ceil(n/batch);epoch=cursor//steps;within=cursor%steps
    if epoch>=cfg['paper_epochs']:return False
    expected=epoch_indices(n,cfg['seed'],epoch)[within*batch:(within+1)*batch];ident=row.get('batch',{});lr=paper_lr(cursor,steps)
    return (ident.get('epoch')==epoch and ident.get('within_epoch')==within and ident.get('indices')==expected and ident.get('next_lr')==lr and row.get('lr')==lr and isinstance(ident.get('mix_sha256'),str) and len(ident['mix_sha256'])==64 and isinstance(ident.get('stems_sha256'),str) and len(ident['stems_sha256'])==64 and isinstance(ident.get('source_segments'),list) and [x.get('index') for x in ident['source_segments']]==expected)


def verify_parity_receipt(path,expected_sha,source_sha,old,new):
    path=Path(path)
    if not expected_sha or sha(path)!=expected_sha:raise ValueError('exact parity receipt hash required')
    r=json.loads(path.read_text())
    if (r.get('source_checkpoint_sha256')!=source_sha or r.get('source_cursor')!=old['cursor'] or r.get('source_config_sha256')!=config_digest(old['config']) or r.get('candidate_config_sha256')!=config_digest(new) or r.get('code_pins')!=new['gpu_code_pins'] or r.get('device_execution')!=new['device_execution'] or r.get('limits')!=PARITY_LIMITS or r.get('base_commit')!=BASE_COMMIT):
        raise ValueError('parity receipt differs from exact authorized checkpoint/config/device/code')
    if not (r.get('pass') is True and r.get('cpu_default_vs_scalar_exact') is True and r.get('cuda_repeat_exact') is True and r.get('state_roundtrip_exact') is True and r.get('immutable_source_model_optimizer_after_updates') is True and r.get('test_sealed') is True):raise ValueError('parity acceptance not passed')
    prep=r.get('cross_host_preprocessing',{});errors=prep.get('actual_errors',{});prep_ok=(prep.get('pass') is True and prep.get('limits')==PREPROCESS_LIMITS and prep.get('exact') is r.get('cross_host_first_batch_exact') and (prep.get('exact') is True and errors=={} or prep.get('exact') is False and set(errors)=={'mix','stems'} and all(type(e.get('absmax')) in (int,float) and type(e.get('relative_l2')) in (int,float) and 0<=e['absmax']<=PREPROCESS_LIMITS['absmax'] and 0<=e['relative_l2']<=PREPROCESS_LIMITS['relative_l2'] for e in errors.values())))
    if not prep_ok or not r.get('cloud_batch_reference_sha256') or r.get('host_memory_guard',{}).get('aborted') is not False or r.get('scene_cache_mib')!=new.get('scene_cache_mib'):
        raise ValueError('cross-host batch/memory guard/caching receipt unavailable')
    rows=r.get('rows',[])
    if not 3<=len(rows)<=5 or any(not validate_numeric_parity_row(x,old['cursor']+i+1) or not verify_batch_schedule(x,old['config'],old['cursor']+i) for i,x in enumerate(rows)):
        raise ValueError('parity sequential update proof incomplete')
    return r


def load_gpu_config(old,device_cfg):
    cfg=old['config']
    if cfg.get('code_pins')!=BASE_CODE_PINS or cfg.get('gpu_code_pins')!=migration_code_pins() or cfg.get('device_execution')!=device_cfg or cfg['versions']['torch']!=str(torch.__version__):raise ValueError('migrated device, code, or environment differs')
    if cfg.get('actual_batch')!=2 or old.get('cuda_rng') is None or not old.get('device_migration'):
        raise ValueError('missing exact migrated state')
    if len(old['history'])!=old['cursor'] or (old['cursor'] and {int(s['step']) for s in old['optimizer']['state'].values()}!={old['cursor']}):raise ValueError('migrated cursor/history/optimizer inconsistent')
    records=old['validation'];cursor=old['cursor'];steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch']);pending=old['pending_validation']
    if pending and records and records[-1]['update']>=cursor:raise ValueError('inconsistent pending validation ledger')
    if not pending and (not records or records[-1]['update']>cursor or (validation_due(cursor,steps,cfg['validate_every']) and records[-1]['update']!=cursor)):raise ValueError('required validation receipt missing')
    return cfg


def main():
    p=argparse.ArgumentParser(description=__doc__);mode=p.add_mutually_exclusive_group(required=True);mode.add_argument('--migrate-device',action='store_true');mode.add_argument('--resume-sha256')
    for n in ('root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','output'):
        p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--source-checkpoint',type=Path);p.add_argument('--source-sha256');p.add_argument('--parity-receipt',type=Path);p.add_argument('--parity-receipt-sha256');p.add_argument('--max-additional-updates',type=int)
    args=p.parse_args();cp=args.output/'current.pt'
    verify_base_code()
    if args.migrate_device:
        if not all((args.source_checkpoint,args.source_sha256,args.parity_receipt,args.parity_receipt_sha256)) or args.max_additional_updates is not None:
            raise ValueError('migration requires exact source and parity hashes and never accepts training update count')
        if args.output.exists() or cp.resolve()==args.source_checkpoint.resolve():raise ValueError('use separate nonexistent destination; source cannot be overwritten')
        old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=validate_cpu_source(old,args.source_sha256)
    else:
        if any((args.source_checkpoint,args.source_sha256,args.parity_receipt,args.parity_receipt_sha256)) or not args.max_additional_updates or args.max_additional_updates<1:
            raise ValueError('CUDA continuation requires exact migrated checkpoint SHA and bounded count only')
        old=read_checkpoint(cp,args.resume_sha256);cfg=old['config']
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);device,device_cfg=configure_cuda()
    if args.migrate_device:
        preview=json.loads(args.parity_receipt.read_text());cache=preview.get('scene_cache_mib')
        new=copy.deepcopy(cfg);new['versions']['torch']=str(torch.__version__);new['device_execution']=device_cfg;new['gpu_code_pins']=migration_code_pins()
        if cache!=cfg['scene_cache_mib']:
            new['scene_cache_mib']=cache;device_cfg['scene_cache_adjustment']={'old_mib':cfg['scene_cache_mib'],'new_mib':cache,'scope':'operational memory bound; same exact source identities and prospective preprocessing parity verified'}
        validate_migration_config(cfg,new)
        r=verify_parity_receipt(args.parity_receipt,args.parity_receipt_sha256,args.source_sha256,old,new)
        # Canonical migration currently requires exact matching validation dependencies.
        # A separately reviewed cloud-validation handoff can be added if local PESQ is unavailable.
        train,dev,speech_backend=restore_inputs(new,args)
        # Recompute exact next actual CPU batch identity from the gated sources before migrating.
        identities=[]
        for i,row in enumerate(r['rows']):
            _,_,identity=batch_identity(train,cfg,old['cursor']+i)
            if identity!=row['batch']:raise ValueError(f'benchmark batch {i} differs from exact current source data')
            identities.append(identity)
        model,opt=restore_model_optimizer(old,device,migration=True);restore_rng(old,args.source_sha256)
        migration={'scope':'CPU to CUDA migration only, no optimizer step','source_checkpoint_sha256':args.source_sha256,'source_config_sha256':config_digest(cfg),'destination_config_sha256':config_digest(new),'source_cursor':old['cursor'],'parity_receipt_sha256':args.parity_receipt_sha256,'torch_cpu_rng_exact':True,'cuda_rng_initialized_from_source_sha256':cuda_seed(args.source_sha256),'optimizer_execution_mode_change':{'foreach':{'old':old['optimizer']['param_groups'][0].get('foreach'),'new':False},'fused':{'old':old['optimizer']['param_groups'][0].get('fused'),'new':False}},'roundtrip_model_and_optimizer_exact':True,'base_commit':BASE_COMMIT,'actual_next_batch':identities[0],'all_parity_batch_identities':identities}
        state={**old,'config':new,'model':cpu_snapshot(model.state_dict()),'optimizer':cpu_snapshot(opt.state_dict()),'torch_rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state(device),'migrations':[*old.get('migrations',[]),migration],'device_migration':migration}
        exact_tree_equal(old['model'],state['model']);exact_tree_equal(optimizer_copy_for_device(old['optimizer']),state['optimizer']);exact_tree_equal(old['torch_rng'],state['torch_rng']);exact_tree_equal(old['history'],state['history']);exact_tree_equal(old['validation'],state['validation'])
        args.output.mkdir(mode=0o700,parents=True,exist_ok=False);atomic_pt(cp,state);reloaded=read_checkpoint(cp,sha(cp));exact_tree_equal(state,reloaded)
        atomic_json(args.output/'device-migration.json',{**migration,'destination_checkpoint_sha256':sha(cp),'persisted_roundtrip_exact':True,'actual_updates':state['cursor']});print(json.dumps({'migration_only':True,'actual_updates':state['cursor'],'checkpoint_sha256':sha(cp),'destination_config_sha256':config_digest(new)},indent=2));return 0
    if 'scene_cache_adjustment' in cfg.get('device_execution',{}):device_cfg['scene_cache_adjustment']=cfg['device_execution']['scene_cache_adjustment']
    cfg=load_gpu_config(old,device_cfg);train,dev,speech_backend=restore_inputs(cfg,args);model,opt=restore_model_optimizer(old,device,migration=False);restore_rng(old)
    cursor=old['cursor'];history=list(old['history']);records=list(old['validation']);pending=bool(old['pending_validation']);steps=math.ceil(len(train)/cfg['actual_batch']);migrations=list(old['migrations']);migration=old['device_migration']
    def checkpoint():
        atomic_pt(cp,{'config':cfg,'cursor':cursor,'history':history,'validation':records,'pending_validation':pending,'model':cpu_snapshot(model.state_dict()),'optimizer':cpu_snapshot(opt.state_dict()),'torch_rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state(device),'migrations':migrations,'device_migration':migration})
    def receipt():
        atomic_json(args.output/'receipt.json',{'configuration':cfg,'actual_updates':cursor,'logical_epochs':cursor/steps,'actual_examples':sum(x['batch_examples'] for x in history),'checkpoint_sha256':sha(cp),'pending_validation':pending,'validations':records,'migrations':migrations,'device_migration':migration,'scene_cache_stats':{'train':train.scene_cache_stats,'validation':dev.scene_cache_stats}})
    def finish_validation():
        nonlocal pending
        records.append({'update':cursor,'epoch':cursor/steps,'metrics':validate(CpuOutputAdapter(model,device),dev,cfg['actual_batch'],speech_backend)});pending=False;checkpoint();receipt();model.train()
    if pending:finish_validation()
    else:receipt()
    target=min(cursor+args.max_additional_updates,200*steps);started=time.monotonic()
    while cursor<target:
        epoch=cursor//steps;within=cursor%steps;train.set_epoch(epoch);order=epoch_indices(len(train),cfg['seed'],epoch);remaining=order[within*cfg['actual_batch']:];model.train()
        for mix,stems in DataLoader(Subset(train,remaining),batch_size=cfg['actual_batch'],shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(cfg['seed']+epoch)):
            verify_batch(mix,stems);lr=paper_lr(cursor,steps)
            for g in opt.param_groups:g['lr']=lr
            mix=mix.to(device);stems=stems.to(device);opt.zero_grad(set_to_none=True);est=model(mix);loss,terms=waveform_loss(est,stems)
            if not torch.isfinite(loss):raise RuntimeError('nonfinite loss')
            loss.backward()
            if any(p.grad is None or not torch.isfinite(p.grad).all() for p in model.parameters()):raise RuntimeError('gradient missing/nonfinite')
            opt.step();cursor+=1;history.append({'update':cursor,'logical_epoch':cursor/steps,'batch_examples':len(mix),'learning_rate':lr,'loss':float(loss.detach()),'terms':{k:float(v.detach()) for k,v in terms.items()}})
            pending=validation_due(cursor,steps,cfg['validate_every']) or cursor==target
            if cursor%25==0 or pending:checkpoint();print('checkpoint',cursor,'epoch',cursor/steps,'sha',sha(cp),'seconds',time.monotonic()-started,flush=True)
            if pending:finish_validation()
            if cursor>=target:break
    print(json.dumps({'actual_updates':cursor,'logical_epochs':cursor/steps,'checkpoint_sha256':sha(cp),'scope':'bounded local GPU POC only; no activation/release claim'}));return 0
if __name__=='__main__':raise SystemExit(main())
