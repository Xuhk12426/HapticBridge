"""Bounded CUDA POC continuation with mandatory unchanged cloud-CPU validation handoff.

No production training. Original CPU metric pipeline is used without PESQ omission.
This file is independent of the reviewed disposable benchmark code pins.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, math, time
from pathlib import Path
from gpu_migration import *
from train_cuda import verify_parity_receipt, load_gpu_config
from train import atomic_pt, atomic_json, validate
import torch
from torch.utils.data import DataLoader, Subset
from model import waveform_loss

BACKEND='cloud_cpu_exact_checkpoint_v1'

def remote_pin():return sha(Path(__file__))

def state_digest(tree):
    """Deterministic type/shape/content hash, independent of checkpoint container bytes."""
    h=hashlib.sha256()
    def add(raw):h.update(len(raw).to_bytes(8,'little'));h.update(raw)
    def rec(x):
        if isinstance(x,torch.Tensor):
            y=x.detach().cpu().contiguous();add(b'tensor');add(str(y.dtype).encode());add(json.dumps(list(y.shape)).encode());add(y.numpy().tobytes())
        elif isinstance(x,dict):
            add(b'dict');add(str(len(x)).encode())
            for k in sorted(x,key=lambda k:(type(k).__name__,str(k))):rec(k);rec(x[k])
        elif isinstance(x,(tuple,list)):
            add(type(x).__name__.encode());add(str(len(x)).encode())
            for y in x:rec(y)
        elif x is None or type(x) in (bool,int,float,str):add(type(x).__name__.encode());add(json.dumps(x,allow_nan=False,sort_keys=True).encode())
        else:raise TypeError(f'unsupported checkpoint state type: {type(x).__name__}')
    rec(tree);return h.hexdigest()


def protected_state_digests(old):
    return {k:state_digest(old[k]) for k in ('model','optimizer','torch_rng','cuda_rng','history','cursor','config','migrations','device_migration','remote_validation')}


def check_remote_state(old):
    q=old.get('remote_validation',{})
    if q.get('backend')!=BACKEND or q.get('driver_sha256')!=remote_pin() or old['config'].get('code_pins')!=BASE_CODE_PINS or old['config'].get('gpu_code_pins')!=migration_code_pins():raise ValueError('remote validation backend/code pins differ')
    if type(old.get('cursor')) is not int or len(old['history'])!=old['cursor'] or len(old['optimizer']['state'])!=208 or {int(s['step']) for s in old['optimizer']['state'].values()}!={old['cursor']}:raise ValueError('canonical cursor/optimizer state mismatch')
    if old.get('cuda_rng') is None or not old.get('device_migration'):raise ValueError('canonical CUDA state unavailable')
    records=old['validation'];u=[r['update'] for r in records]
    if u!=sorted(set(u)) or any(k>old['cursor'] for k in u):raise ValueError('validation ledger mismatch')
    if not old['pending_validation'] and validation_due(old['cursor'],math.ceil(old['config']['train_segments_per_epoch']/old['config']['actual_batch']),old['config']['validate_every']) and (not u or u[-1]!=old['cursor']):raise ValueError('due validation cannot be skipped')
    if old['pending_validation'] and u and u[-1]>=old['cursor']:raise ValueError('pending validation already has a record')
    return q


def check_metric_receipt(metrics,cfg):
    """Require the complete original metric payload and configured speech backends."""
    if metrics.get('segments')!=cfg['dev_segments'] or metrics.get('scenes')!=cfg['role_gate']['split_counts']['val']:raise ValueError('validation did not cover exact complete dev split')
    if not isinstance(metrics.get('waveform_loss'),(int,float)) or not math.isfinite(metrics['waveform_loss']):raise ValueError('nonfinite validation waveform loss')
    keys={'sdr','si_sdr','si_sdr_i','ild_absolute_error_db','icc_absolute_error','itd_absolute_error_us'}
    for k in ('role_metrics','scene_macro_role_metrics','role_metric_support'):
        if set(metrics.get(k,{}))!=keys or any(not isinstance(v,list) or len(v)!=3 or any(x is not None and (type(x) not in (int,float) or not math.isfinite(x)) for x in v) for v in metrics[k].values()):raise ValueError('missing/nonfinite original role metrics')
    if type(metrics.get('seconds')) not in (int,float) or not math.isfinite(metrics['seconds']) or metrics['seconds']<0:raise ValueError('validation timing evidence missing')
    if metrics.get('itd_undefined_including_silent')!=[cfg['dev_segments']-v for v in metrics['role_metric_support']['itd_absolute_error_us']]:raise ValueError('ITD undefined support mismatch')
    for k,support in metrics['role_metric_support'].items():
        if any(type(v) not in (int,float) or v<0 or v>cfg['dev_segments'] for v in support):raise ValueError('invalid role metric support')
        if any((n>0 and (metrics['role_metrics'][k][i] is None or metrics['scene_macro_role_metrics'][k][i] is None)) or (n==0 and (metrics['role_metrics'][k][i] is not None or metrics['scene_macro_role_metrics'][k][i] is not None)) for i,n in enumerate(support)):raise ValueError('supported metric omitted or unsupported metric fabricated')
    speech=metrics.get('speech_perceptual',{})
    if cfg['speech_perceptual_metrics']['status']=='enabled':
        if speech.get('status')!='computed' or set(speech.get('score',{}))!={'pesq','stoi'} or set(speech.get('scored_channels',{}))!={'pesq','stoi'}:raise ValueError('required PESQ/STOI missing')
        for k in ('pesq','stoi'):
            n=speech['scored_channels'][k];v=speech['score'][k]
            silent=speech.get('silent_reference_channels');unavailable=speech.get(k+'_unavailable_channels')
            if type(n) is not int or not 0<n<=2*cfg['dev_segments'] or type(v) not in (int,float) or not math.isfinite(v) or type(silent) is not int or type(unavailable) is not int or silent<0 or unavailable<0 or n+silent+unavailable!=2*cfg['dev_segments']:raise ValueError('required PESQ/STOI lacks complete channel support accounting')
    return True


def validation_binding(old,checkpoint_sha):
    q=check_remote_state(old)
    if old['pending_validation'] is not True:raise ValueError('checkpoint has no pending validation')
    return {'backend':BACKEND,'driver_sha256':remote_pin(),'checkpoint_sha256':checkpoint_sha,'cursor':old['cursor'],'config_sha256':config_digest(old['config']),'protected_state_digests':protected_state_digests(old),'prior_validation_sha256':state_digest(old['validation']),'prior_remote_receipts_sha256':state_digest(old.get('remote_validation_receipts',[])),'input_pins':old['config']['input_pins'],'code_pins':old['config']['code_pins'],'gpu_code_pins':old['config']['gpu_code_pins'],'metric_configuration':old['config']['speech_perceptual_metrics'],'source_checkpoint_sha256':old['device_migration']['source_checkpoint_sha256']}


def apply_validation_receipt(old,checkpoint_sha,receipt):
    expected=validation_binding(old,checkpoint_sha)
    if receipt.get('binding')!=expected or receipt.get('scope')!='read-only exact CPU validation, no optimizer or held test' or receipt.get('validation_device')!='cpu' or receipt.get('test_sealed') is not True or receipt.get('optimizer_instantiated') is not False or receipt.get('validated') is not True:
        raise ValueError('cloud validation receipt does not bind to the exact pending checkpoint')
    cfg=old['config'];record=receipt['validation_record'];steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch'])
    if record.get('update')!=old['cursor'] or record.get('epoch')!=old['cursor']/steps:raise ValueError('receipt cursor/epoch mismatch')
    runtime=receipt.get('runtime',{});old_t=cfg['versions']['torch']
    if runtime.get('torch','').split('+',1)[0]!=old_t.split('+',1)[0] or '+cpu' not in runtime.get('torch','') or runtime.get('numpy')!=cfg['versions']['numpy'] or runtime.get('soundfile')!=cfg['versions']['soundfile'] or receipt.get('metric_configuration')!=cfg['speech_perceptual_metrics']:
        raise ValueError('cloud runtime or configured metric versions differ')
    check_metric_receipt(record['metrics'],cfg)
    updated={**old,'validation':[*old['validation'],record],'pending_validation':False,'remote_validation_receipts':[*old.get('remote_validation_receipts',[]),{'cursor':old['cursor'],'pending_checkpoint_sha256':checkpoint_sha,'receipt_content_sha256':config_digest(receipt),'binding_sha256':config_digest(expected)}]}
    if protected_state_digests(updated)!=expected['protected_state_digests']:raise ValueError('receipt application changed protected scientific state')
    return updated


def cli():
    ap=argparse.ArgumentParser(description=__doc__);mode=ap.add_mutually_exclusive_group(required=True);mode.add_argument('--migrate-device',action='store_true');mode.add_argument('--continue-until-validation',action='store_true');mode.add_argument('--evaluate-cloud',action='store_true');mode.add_argument('--apply-validated-receipt',action='store_true')
    for n in ('root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','output','source-checkpoint','parity-receipt','receipt'):
        ap.add_argument('--'+n,type=Path)
    for n in ('source-sha256','parity-receipt-sha256','resume-sha256','receipt-sha256'):ap.add_argument('--'+n)
    ap.add_argument('--max-additional-updates',type=int)
    return ap.parse_args()


def require_data(args):
    if not all(getattr(args,k) for k in ('root_flac','manifest','netflix_metadata','hf_metadata','review_evidence')):raise ValueError('exact input paths required')


def migrate(args):
    require_data(args)
    if not all((args.output,args.source_checkpoint,args.source_sha256,args.parity_receipt,args.parity_receipt_sha256)) or args.max_additional_updates is not None or args.resume_sha256 or args.output.exists():raise ValueError('migration-only requires source/receipt hashes and separate nonexistent destination')
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=validate_cpu_source(old,args.source_sha256)
    if sha(args.parity_receipt)!=args.parity_receipt_sha256:raise ValueError('parity receipt hash differs')
    preview=json.loads(args.parity_receipt.read_text());cache=preview.get('scene_cache_mib');torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);device,dev_cfg=configure_cuda();new=copy.deepcopy(cfg);new['versions']['torch']=str(torch.__version__);new['device_execution']=dev_cfg;new['gpu_code_pins']=migration_code_pins()
    if cache!=cfg['scene_cache_mib']:
        new['scene_cache_mib']=cache;dev_cfg['scene_cache_adjustment']={'old_mib':cfg['scene_cache_mib'],'new_mib':cache,'scope':'operational memory bound; same exact source identities and prospective preprocessing parity verified'}
    validate_migration_config(cfg,new);r=verify_parity_receipt(args.parity_receipt,args.parity_receipt_sha256,args.source_sha256,old,new)
    mem=host_memory()
    if mem['available_bytes']<HostMemoryGuard.START_MIN or mem['load_percent']>=HostMemoryGuard.MAX_LOAD:raise RuntimeError('host memory pressure before migration-only preparation')
    train,dev,_=restore_inputs(new,args,require_speech_metrics=False);identities=[]
    for i,row in enumerate(r['rows']):
        _,_,identity=batch_identity(train,cfg,old['cursor']+i)
        if identity!=row['batch']:raise ValueError(f'benchmark batch {i} differs from exact source data')
        identities.append(identity)
        mem=host_memory()
        if mem['available_bytes']<HostMemoryGuard.DURING_MIN or mem['load_percent']>=HostMemoryGuard.MAX_LOAD:raise RuntimeError('host memory pressure during migration-only preparation')
    del train,dev
    model,opt=restore_model_optimizer(old,device,migration=True);restore_rng(old,args.source_sha256)
    migration={'scope':'CPU to CUDA migration only, no optimizer step','source_checkpoint_sha256':args.source_sha256,'source_config_sha256':config_digest(cfg),'destination_config_sha256':config_digest(new),'source_cursor':old['cursor'],'parity_receipt_sha256':args.parity_receipt_sha256,'torch_cpu_rng_exact':True,'cuda_rng_initialized_from_source_sha256':cuda_seed(args.source_sha256),'optimizer_execution_mode_change':{'foreach':{'old':old['optimizer']['param_groups'][0].get('foreach'),'new':False},'fused':{'old':old['optimizer']['param_groups'][0].get('fused'),'new':False}},'roundtrip_model_and_optimizer_exact':True,'base_commit':BASE_COMMIT,'actual_next_batch':identities[0],'all_parity_batch_identities':identities,'validation_backend':BACKEND}
    state={**old,'config':new,'model':cpu_snapshot(model.state_dict()),'optimizer':cpu_snapshot(opt.state_dict()),'torch_rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state(device),'migrations':[*old.get('migrations',[]),migration],'device_migration':migration,'remote_validation':{'backend':BACKEND,'driver_sha256':remote_pin(),'required_original_metric_configuration':cfg['speech_perceptual_metrics']},'remote_validation_receipts':[]}
    exact_tree_equal(old['model'],state['model']);exact_tree_equal(optimizer_copy_for_device(old['optimizer']),state['optimizer']);exact_tree_equal(old['torch_rng'],state['torch_rng']);exact_tree_equal(old['history'],state['history']);exact_tree_equal(old['validation'],state['validation']);check_remote_state(state)
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False);cp=args.output/'current.pt';atomic_pt(cp,state);exact_tree_equal(state,read_checkpoint(cp,sha(cp)));atomic_json(args.output/'device-migration.json',{**migration,'destination_checkpoint_sha256':sha(cp),'persisted_roundtrip_exact':True,'actual_updates':state['cursor']});print(json.dumps({'migration_only':True,'actual_updates':state['cursor'],'checkpoint_sha256':sha(cp),'validation_backend':BACKEND},indent=2))


def evaluate(args):
    require_data(args)
    if not all((args.source_checkpoint,args.source_sha256,args.receipt)) or args.receipt.exists() or args.output or args.max_additional_updates is not None:raise ValueError('read-only CPU evaluator requires exact pending source and new receipt path')
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);binding=validation_binding(old,args.source_sha256);cfg=old['config']
    if str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0] or '+cpu' not in str(torch.__version__):raise ValueError('exact CPU release build of Torch required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train,dev,speech_backend=restore_inputs(cfg,args,require_speech_metrics=True);del train
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);exact_tree_equal(old['model'],model.state_dict());metrics=validate(model,dev,cfg['actual_batch'],speech_backend);exact_tree_equal(old['model'],model.state_dict());check_metric_receipt(metrics,cfg)
    steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch']);receipt={'scope':'read-only exact CPU validation, no optimizer or held test','binding':binding,'validation_device':'cpu','test_sealed':True,'optimizer_instantiated':False,'validated':True,'runtime':{'torch':str(torch.__version__),'numpy':np.__version__,'soundfile':sf.__version__},'metric_configuration':cfg['speech_perceptual_metrics'],'validation_record':{'update':old['cursor'],'epoch':old['cursor']/steps,'metrics':metrics}}
    with args.receipt.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2,allow_nan=False);f.write('\n')
    args.receipt.chmod(0o600);print(json.dumps({'validated':True,'cursor':old['cursor'],'checkpoint_sha256':args.source_sha256,'receipt_sha256':sha(args.receipt)}))


def apply(args):
    if not all((args.output,args.resume_sha256,args.receipt,args.receipt_sha256)) or args.max_additional_updates is not None or args.source_checkpoint:raise ValueError('receipt import exact current checkpoint and exact cloud receipt only')
    cp=args.output/'current.pt';old=read_checkpoint(cp,args.resume_sha256)
    blob=args.receipt.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=args.receipt_sha256:raise ValueError('cloud receipt checksum mismatch')
    r=json.loads(blob);updated=apply_validation_receipt(old,args.resume_sha256,r);updated['remote_validation_receipts'][-1]['receipt_file_sha256']=args.receipt_sha256
    check_remote_state(updated)
    if sha(cp)!=args.resume_sha256:raise ValueError('pending checkpoint changed before receipt import')
    atomic_pt(cp,updated);reloaded=read_checkpoint(cp,sha(cp));exact_tree_equal(updated,reloaded);assert protected_state_digests(old)==protected_state_digests(reloaded)
    atomic_json(args.output/'receipt.json',{'scope':'remote CPU validation imported, no update','actual_updates':old['cursor'],'checkpoint_sha256':sha(cp),'pending_validation':False,'validation_record':r['validation_record'],'remote_validation_receipts':updated['remote_validation_receipts']});print(json.dumps({'receipt_import_only':True,'actual_updates':old['cursor'],'checkpoint_sha256':sha(cp),'pending_validation':False,'protected_state_unchanged':True}))


def continue_run(args):
    require_data(args)
    if not all((args.output,args.resume_sha256,args.max_additional_updates)) or args.max_additional_updates<1 or args.source_checkpoint or args.receipt:raise ValueError('bounded CUDA continuation requires exact current checkpoint')
    cp=args.output/'current.pt';old=read_checkpoint(cp,args.resume_sha256);check_remote_state(old)
    if old['pending_validation']:raise ValueError('complete exact cloud validation and import its receipt before another optimizer update')
    cfg=old['config'];initial=host_memory()
    if initial['available_bytes']<HostMemoryGuard.START_MIN or initial['load_percent']>=HostMemoryGuard.MAX_LOAD:raise RuntimeError('host memory pressure before canonical device/data setup; no update')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);device,dev_cfg=configure_cuda()
    if 'scene_cache_adjustment' in cfg['device_execution']:dev_cfg['scene_cache_adjustment']=cfg['device_execution']['scene_cache_adjustment']
    load_gpu_config(old,dev_cfg);train,dev,_=restore_inputs(cfg,args,require_speech_metrics=False);del dev
    initial=host_memory()
    if initial['available_bytes']<HostMemoryGuard.START_MIN or initial['load_percent']>=HostMemoryGuard.MAX_LOAD:raise RuntimeError('host memory pressure before canonical continuation; no update')
    model,opt=restore_model_optimizer(old,device,migration=False);restore_rng(old);cursor=old['cursor'];history=list(old['history']);steps=math.ceil(len(train)/cfg['actual_batch']);target=min(cursor+args.max_additional_updates,200*steps);pending=False;pressure=None
    def checkpoint():
        state={**old,'cursor':cursor,'history':history,'pending_validation':pending,'model':cpu_snapshot(model.state_dict()),'optimizer':cpu_snapshot(opt.state_dict()),'torch_rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state(device)};check_remote_state(state);atomic_pt(cp,state)
    def memory_ok():
        nonlocal pressure
        p=host_memory()
        if p['available_bytes']<HostMemoryGuard.DURING_MIN or p['load_percent']>=HostMemoryGuard.MAX_LOAD:pressure=p;return False
        return True
    while cursor<target and not pending:
        epoch=cursor//steps;within=cursor%steps;train.set_epoch(epoch);order=epoch_indices(len(train),cfg['seed'],epoch);remaining=order[within*cfg['actual_batch']:];model.train()
        for mix,stems in DataLoader(Subset(train,remaining),batch_size=cfg['actual_batch'],shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(cfg['seed']+epoch)):
            if not memory_ok():
                if cursor!=old['cursor']:pending=True;checkpoint()
                print(json.dumps({'host_guard_stop':True,'actual_updates':cursor,'pending_validation':pending,'checkpoint_sha256':sha(cp),'memory':pressure}));return
            verify_batch(mix,stems);lr=paper_lr(cursor,steps)
            for g in opt.param_groups:g['lr']=lr
            mix=mix.to(device);stems=stems.to(device);opt.zero_grad(set_to_none=True);est=model(mix);loss,terms=waveform_loss(est,stems)
            if not torch.isfinite(loss):raise RuntimeError('nonfinite loss')
            loss.backward()
            if any(p.grad is None or not torch.isfinite(p.grad).all() for p in model.parameters()):raise RuntimeError('gradient missing/nonfinite')
            opt.step();cursor+=1;history.append({'update':cursor,'logical_epoch':cursor/steps,'batch_examples':len(mix),'learning_rate':lr,'loss':float(loss.detach()),'terms':{k:float(v.detach()) for k,v in terms.items()}})
            pending=validation_due(cursor,steps,cfg['validate_every']) or cursor==target or not memory_ok()
            if cursor%25==0 or pending:checkpoint();print('checkpoint',cursor,'sha',sha(cp),'pending_validation',pending,flush=True)
            if pending:break
    print(json.dumps({'actual_updates':cursor,'logical_epochs':cursor/steps,'checkpoint_sha256':sha(cp),'pending_validation':pending,'validation_backend':BACKEND,'host_guard_stop':pressure is not None,'memory':pressure,'next':'upload exact pending checkpoint for read-only CPU validation then apply its exact receipt'}))


def main():
    args=cli();verify_base_code()
    if args.migrate_device:migrate(args)
    elif args.evaluate_cloud:evaluate(args)
    elif args.apply_validated_receipt:apply(args)
    else:continue_run(args)
if __name__=='__main__':main()
