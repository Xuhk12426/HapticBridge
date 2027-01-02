"""Disposable real train-batch CPU/CUDA parity & benchmark; no canonical updates or held test decode."""
from __future__ import annotations
import argparse, gc, json, math, os, statistics, subprocess, time
from pathlib import Path
from gpu_migration import *
import torch
from model import waveform_loss


def arguments():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','source-checkpoint','output-receipt','cloud-batch-receipt','cloud-batch-npz'):
        p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--source-sha256',required=True);p.add_argument('--updates',type=int,choices=range(3,6),default=3);p.add_argument('--cloud-batch-receipt-sha256',required=True);p.add_argument('--cloud-batch-npz-sha256',required=True);p.add_argument('--scene-cache-mib',type=int)
    return p.parse_args()


def flat(tensors):return torch.cat([x.detach().cpu().reshape(-1).double() for x in tensors])

def comparison(a,b):
    a,b=flat(a),flat(b)
    if not torch.isfinite(a).all() or not torch.isfinite(b).all():raise ValueError('nonfinite comparison')
    an=float(torch.linalg.vector_norm(a));bn=float(torch.linalg.vector_norm(b));d=a-b;dn=float(torch.linalg.vector_norm(d));floor=PARITY_LIMITS['relative_norm_floor'];cs=float(torch.dot(a,b)/(an*bn)) if an>floor and bn>floor else (1.0 if max(an,bn)<=floor else 0.0)
    return {'rel_l2':dn/max(an,floor),'absmax':float(d.abs().max()),'cosine':cs,'cpu_norm':an,'gpu_norm':bn}


def capture_update(model,opt,mix,stems,lr,device):
    model.train();before={k:p.detach().cpu().clone() for k,p in model.named_parameters()}
    if device.type=='cuda':torch.cuda.synchronize()
    started=time.monotonic();mix=mix.to(device);stems=stems.to(device)
    for g in opt.param_groups:g['lr']=lr
    opt.zero_grad(set_to_none=True);est=model(mix);loss,terms=waveform_loss(est,stems)
    if not torch.isfinite(loss):raise RuntimeError('nonfinite loss')
    loss.backward()
    if any(p.grad is None or not torch.isfinite(p.grad).all() for p in model.parameters()):raise RuntimeError('gradient missing/nonfinite')
    opt.step()
    if device.type=='cuda':torch.cuda.synchronize()
    seconds=time.monotonic()-started
    out={k:getattr(est,k).detach().cpu() for k in ('speech','music','sfx','non_speech')};grad={k:p.grad.detach().cpu().clone() for k,p in model.named_parameters()};delta={k:p.detach().cpu()-before[k] for k,p in model.named_parameters()};state=cpu_snapshot(opt.state_dict());params=cpu_snapshot(model.state_dict());
    if any(not t.isfinite().all() for t in list(out.values())+list(delta.values())+list(params.values()) if t.is_floating_point()):raise RuntimeError('nonfinite updated outputs or model')
    if any(not t.isfinite().all() for st in state['state'].values() for t in st.values() if isinstance(t,torch.Tensor) and t.is_floating_point()):raise RuntimeError('nonfinite Adam state')
    moments={kind:{k:state['state'][i][kind] for k,i in zip(before,state['param_groups'][0]['params'])} for kind in ('exp_avg','exp_avg_sq')}
    bn={k:v for k,v in params.items() if k.endswith(('running_mean','running_var','num_batches_tracked'))}
    steps={int(s['step']) for s in state['state'].values()}
    if len(steps)!=1:raise RuntimeError('Adam steps differ')
    return {'outputs':out,'loss':float(loss),'terms':{k:float(v) for k,v in terms.items()},'grads':grad,'deltas':delta,'moments':moments,'bn':bn,'step':next(iter(steps)),'model':params,'optimizer':state,'seconds':seconds}


def compare_steps(cpu,gpu,lr,expected_step):
    lim=PARITY_LIMITS;out={k:comparison([v],[gpu['outputs'][k]]) for k,v in cpu['outputs'].items()}
    losses={k:{'cpu':v,'gpu':gpu['terms'][k],'absolute_error':abs(v-gpu['terms'][k]),'limit':max(lim['loss_abs_floor'],lim['loss_relative']*abs(v))} for k,v in cpu['terms'].items()};losses['joint']={'cpu':cpu['loss'],'gpu':gpu['loss'],'absolute_error':abs(cpu['loss']-gpu['loss']),'limit':max(lim['loss_abs_floor'],lim['loss_relative']*abs(cpu['loss']))}
    def stages(name):
        return {s:comparison([v for k,v in cpu[name].items() if s=='all' or k.startswith(s+'.')],[v for k,v in gpu[name].items() if s=='all' or k.startswith(s+'.')]) for s in ('all','stage1','stage2')}
    grads=stages('grads');deltas=stages('deltas');moments={k:comparison(v.values(),gpu['moments'][k].values()) for k,v in cpu['moments'].items()}
    nbt=all(torch.equal(v,gpu['bn'][k]) for k,v in cpu['bn'].items() if k.endswith('num_batches_tracked'))
    bn= comparison([v for k,v in cpu['bn'].items() if not k.endswith('num_batches_tracked')],[v for k,v in gpu['bn'].items() if not k.endswith('num_batches_tracked')])
    # Relative update error bounded only above numerical floor; absolute bound always required.
    pass_flags={'outputs':all(v['rel_l2']<=lim['output_rel_l2'] and v['absmax']<=lim['output_absmax'] for v in out.values()),'losses':all(v['absolute_error']<=v['limit'] for v in losses.values()),'gradients':all(v['rel_l2']<=lim['gradient_rel_l2'] and v['cosine']>=lim['gradient_cosine_min'] for v in grads.values()),'updates':all(v['rel_l2']<=lim['update_rel_l2'] and v['absmax']<=max(lim['update_abs_floor'],lim['update_lr_fraction']*lr) for v in deltas.values()),'moments':all(v['rel_l2']<=lim['moment_rel_l2'] for v in moments.values()),'bn_counters_and_adam_step':nbt and cpu['step']==gpu['step']==expected_step,'bn_running_buffers':bn['rel_l2']<=lim['output_rel_l2'] and bn['absmax']<=lim['output_absmax']}
    return {'pass':all(pass_flags.values()),'checks':pass_flags,'outputs':out,'losses':losses,'gradients':grads,'parameter_updates':deltas,'moments':moments,'batchnorm_running_buffers':bn,'step':gpu['step'],'lr':lr,'cpu_seconds':cpu['seconds'],'gpu_seconds':gpu['seconds']}


def gpu_monitor():
    try:
        q=subprocess.run(['nvidia-smi','--query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=10)
        return {'status':'available' if q.returncode==0 else 'unavailable','output':q.stdout.strip(),'error':q.stderr.strip()}
    except (OSError,subprocess.TimeoutExpired) as e:return {'status':'unavailable','error':str(e)}


def main():
    args=arguments();guard=HostMemoryGuard();start=time.monotonic();old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=validate_cpu_source(old,args.source_sha256)
    immutable_model=cpu_snapshot(old['model']);immutable_optimizer=cpu_snapshot(old['optimizer'])
    def check_source():
        exact_tree_equal(immutable_model,old['model'],'immutable source model');exact_tree_equal(immutable_optimizer,old['optimizer'],'immutable source optimizer')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1)
    device,dev_cfg=configure_cuda();new=copy.deepcopy(cfg);new['versions']['torch']=str(torch.__version__);new['device_execution']=dev_cfg;new['gpu_code_pins']=migration_code_pins();cache=cfg['scene_cache_mib'] if args.scene_cache_mib is None else args.scene_cache_mib
    if cache!=cfg['scene_cache_mib']:
        new['scene_cache_mib']=cache;dev_cfg['scene_cache_adjustment']={'old_mib':cfg['scene_cache_mib'],'new_mib':cache,'scope':'operational memory bound; same exact source identities and prospective preprocessing parity verified'}
    validate_migration_config(cfg,new);guard.check()
    train,dev,_=restore_inputs(cfg,args,require_speech_metrics=False,cache_override=cache);input_seconds=time.monotonic()-start;guard.check()
    # Load common CPU-authenticated batches once, exact deterministic indices and waveform hashes.
    batches=[];started=time.monotonic()
    for i in range(args.updates):
        guard.check();batches.append(batch_identity(train,cfg,old['cursor']+i));guard.check()
    prep=compare_cloud_batch(args.cloud_batch_receipt,args.cloud_batch_receipt_sha256,args.cloud_batch_npz,args.cloud_batch_npz_sha256,args.source_sha256,old,*batches[0]);del train,dev;gc.collect();guard.check()
    decode_seconds=time.monotonic()-started
    # Explicitly verify default-auto CPU optimizer agrees exactly with scalar nonforeach/nonfused execution.
    cdev=torch.device('cpu');auto=LiteCASSK8();auto.load_state_dict(old['model']);auto_opt=torch.optim.Adam(auto.parameters(),lr=1e-4,betas=(.9,.999),eps=1e-8,weight_decay=0.);load_isolated_optimizer_state(auto_opt,old['optimizer'])
    torch.set_rng_state(old['torch_rng']);m,s,identity=batches[0];a=capture_update(auto,auto_opt,m,s,identity['next_lr'],cdev);check_source();del auto,auto_opt;gc.collect();guard.check()
    cpu,co=restore_model_optimizer(old,cdev,migration=True);torch.set_rng_state(old['torch_rng']);b=capture_update(cpu,co,m,s,identity['next_lr'],cdev);check_source()
    exact_tree_equal(a['model'],b['model'],'CPU default vs explicit scalar model');exact_tree_equal(optimizer_copy_for_device(a['optimizer']),b['optimizer'],'CPU default vs explicit scalar optimizer');exact_tree_equal(a['grads'],b['grads'],'CPU gradients');del a
    # Retain only comparison tensors, not duplicate full states.
    b.pop('model');b.pop('optimizer');cpu_rows=[b]
    for m,s,identity in batches[1:]:
        guard.check();row=capture_update(cpu,co,m,s,identity['next_lr'],cdev);check_source();row.pop('model');row.pop('optimizer');cpu_rows.append(row);guard.check()
    del cpu,co;gc.collect();guard.check()
    torch.cuda.empty_cache();torch.cuda.reset_peak_memory_stats();gpu_before=gpu_monitor();loaded=time.monotonic();gpu,go=restore_model_optimizer(old,device,migration=True);restore_rng(old,args.source_sha256);torch.cuda.synchronize();cuda_load_seconds=time.monotonic()-loaded
    rows=[];first_gpu=None
    for i,(m,s,identity) in enumerate(batches):
        guard.check();g=capture_update(gpu,go,m,s,identity['next_lr'],device);check_source();guard.check()
        row=compare_steps(cpu_rows[i],g,identity['next_lr'],old['cursor']+i+1);row['batch']=identity;rows.append(row)
        if i==0:first_gpu=g
    gpu_after=gpu_monitor();mem={'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'peak_reserved_bytes':torch.cuda.max_memory_reserved(),'total_bytes':dev_cfg['total_memory_bytes'],'system_before':gpu_before,'system_after':gpu_after};del gpu,go
    # Repeat the first CUDA update from exactly the same state and RNG to challenge deterministic kernels.
    gpu,go=restore_model_optimizer(old,device,migration=True);restore_rng(old,args.source_sha256);m,s,identity=batches[0];r=capture_update(gpu,go,m,s,identity['next_lr'],device);check_source();exact_tree_equal(first_gpu['model'],r['model'],'CUDA repeat model');exact_tree_equal(first_gpu['optimizer'],r['optimizer'],'CUDA repeat optimizer');exact_tree_equal(first_gpu['grads'],r['grads'],'CUDA repeat gradients');exact_tree_equal(first_gpu['outputs'],r['outputs'],'CUDA repeat outputs');del gpu,go
    guard_summary=guard.finish()
    def time_summary(x):
        ordered=sorted(x);return {'samples':len(x),'p50_seconds':statistics.median(x),'p95_seconds_observed_nearest_rank':ordered[math.ceil(.95*len(x))-1],'mean_seconds':statistics.mean(x),'updates_per_second':len(x)/sum(x)}
    receipt={'scope':'disposable identical real training batches; no canonical optimizer/cursor updates, no held test decode, no product qualification','base_commit':BASE_COMMIT,'source_checkpoint_sha256':args.source_sha256,'source_cursor':old['cursor'],'source_config_sha256':config_digest(cfg),'candidate_config_sha256':config_digest(new),'code_pins':new['gpu_code_pins'],'device_execution':dev_cfg,'limits':PARITY_LIMITS,'cpu_default_vs_scalar_exact':True,'cuda_repeat_exact':True,'state_roundtrip_exact':True,'immutable_source_model_optimizer_after_updates':True,'pass':all(r['pass'] for r in rows),'rows':rows,'times':{'input_and_gate_seconds':input_seconds,'decode_and_batch_seconds':decode_seconds,'cuda_load_seconds':cuda_load_seconds,'cpu':time_summary([r['cpu_seconds'] for r in rows]),'cuda':time_summary([r['gpu_seconds'] for r in rows]),'total_wall_seconds':time.monotonic()-start},'cuda_memory':mem,'test_sealed':True,'cloud_batch_reference_sha256':args.cloud_batch_receipt_sha256,'cross_host_first_batch_exact':prep['exact'],'cross_host_preprocessing':prep,'host_memory_guard':guard_summary,'scene_cache_mib':cache,'speech_metrics_not_run':'disposable objective parity only; canonical validation unchanged and required'}
    with args.output_receipt.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({'pass':receipt['pass'],'receipt_sha256':sha(args.output_receipt),'times':receipt['times'],'cuda_memory':mem},indent=2));return 0 if receipt['pass'] else 2

if __name__=='__main__':raise SystemExit(main())
