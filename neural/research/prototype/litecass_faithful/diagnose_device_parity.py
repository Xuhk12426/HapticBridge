"""Prospective one-batch diagnostic of the failed RTX2080 device parity gate.

Uses exact cp660/B2 and the original objective/Adam on disposable clones only.
The common-cotangent backward is a diagnostic, never an alternative training loss.
No training authorization, no held test decode, no canonical state update.
"""
from __future__ import annotations
import argparse,copy,gc,json,math,time
from pathlib import Path
from gpu_migration import *
from gpu_parity import capture_update,comparison,compare_steps,gpu_monitor
from model import LiteCASSK8
import torch
import numpy as np

ROLES=('speech','music','sfx','non_speech');WEIGHTS={'speech':.3,'music':1.,'sfx':1.,'non_speech':1.}
ABS_UPDATE_DIAGNOSTIC_THRESHOLD=5e-6
COORD_ABS_ROUNDING_FLOOR=1e-7
COORD_ULPS=2
PRIOR_FAILED_SHA='40d1b7f6223ab838518622101531609bd99fc41e117d2266421cab3e7bffc38a'
SOURCE_SHA='9eb6ea23080afc439e232a668ed30dd5042e6595b0e33af93211ca0ae2139018'


def parse():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','source-checkpoint','prior-failed-receipt','cloud-batch-receipt','cloud-batch-npz','output-receipt'):
        p.add_argument('--'+n,type=Path,required=True)
    for n in ('source-sha256','prior-failed-receipt-sha256','cloud-batch-receipt-sha256','cloud-batch-npz-sha256'):p.add_argument('--'+n,required=True)
    return p.parse_args()


def targets(stems):
    return {'speech':stems[:,0], 'music':stems[:,1], 'sfx':stems[:,2], 'non_speech':stems[:,1]+stems[:,2]}


def l1_cotangents(cpu_outputs,stems):
    """Constant detached CPU cotangents of exact published weighted waveform L1."""
    refs=targets(stems);out={}
    for k in ROLES:
        r=cpu_outputs[k].detach()-refs[k]
        # L1 derivative at a zero residual is zero; same mean reduction and role weight.
        out[k]=(torch.sign(r)*(WEIGHTS[k]/r.numel())).detach().contiguous()
    return out


def quantiles(a):
    x=np.asarray(a,dtype=np.float64).reshape(-1)
    if not len(x):return {'count':0,'p50':None,'p95':None,'p99_9':None,'max':None}
    return {'count':int(len(x)),'p50':float(np.quantile(x,.5)),'p95':float(np.quantile(x,.95)),'p99_9':float(np.quantile(x,.999)),'max':float(x.max())}


def sign_disagreement(cpu_outputs,gpu_outputs,stems):
    refs=targets(stems);rows={}
    for k in ROLES:
        a=cpu_outputs[k].detach().cpu().double();b=gpu_outputs[k].detach().cpu().double();target=refs[k].detach().cpu().double()
        ec=a-target;eg=b-target;d=(a-b).abs();sc=torch.sign(ec);sg=torch.sign(eg);changed=sc!=sg;n=int(changed.sum())
        crossed=changed & (sc*sg<0);zero=changed & ((sc==0)|(sg==0));outside_c=changed & (ec.abs()>d);outside_g=changed & (eg.abs()>d)
        cot_cpu=sc*(WEIGHTS[k]/ec.numel());cot_gpu=sg*(WEIGHTS[k]/ec.numel())
        rows[k]={'samples':ec.numel(),'sign_disagreements':n,'fraction':n/ec.numel(),'strict_sign_reversals':int(crossed.sum()),'one_zero_disagreements':int(zero.sum()),'cpu_residual_outside_actual_forward_discrepancy_count':int(outside_c.sum()),'gpu_residual_outside_actual_forward_discrepancy_count':int(outside_g.sum()),'cpu_changed_residual_abs':quantiles(ec[changed].numpy().__abs__()),'gpu_changed_residual_abs':quantiles(eg[changed].numpy().__abs__()),'forward_discrepancy_at_changes':quantiles(d[changed].numpy()),'forward_discrepancy_all_max':float(d.max()),'weighted_cotangent_difference_l2':float(torch.linalg.vector_norm((cot_cpu-cot_gpu).reshape(-1)))}
    return rows


def common_backward(old,mix,cotangents,device,source_sha=None):
    """Fresh source-state train-mode forward; no optimizer constructed or updated."""
    model=LiteCASSK8().to(device=device,dtype=torch.float32);model.load_state_dict(old['model'],strict=True);exact_tree_equal(old['model'],model.state_dict());before={k:p.detach().cpu().clone() for k,p in model.named_parameters()}
    if device.type=='cuda':restore_rng(old,source_sha);torch.cuda.synchronize()
    else:torch.set_rng_state(old['torch_rng'])
    model.train();started=time.monotonic();est=model(mix.to(device));outs=[getattr(est,k) for k in ROLES];torch.autograd.backward(outs,[cotangents[k].to(device) for k in ROLES])
    if device.type=='cuda':torch.cuda.synchronize()
    if any(p.grad is None or not torch.isfinite(p.grad).all() for p in model.parameters()):raise RuntimeError('common cotangent nonfinite/missing gradient')
    grads={k:p.grad.detach().cpu().clone() for k,p in model.named_parameters()};after={k:p.detach().cpu() for k,p in model.named_parameters()};exact_tree_equal(before,after,'common cotangent immutable parameters')
    forward={k:getattr(est,k).detach().cpu() for k in ROLES}
    elapsed=time.monotonic()-started;del est,outs,model;gc.collect()
    return {'grads':grads,'outputs':forward,'seconds':elapsed,'parameter_unchanged':True}


def gradient_summary(a,b):
    if a.keys()!=b.keys():raise ValueError('gradient key mismatch')
    stage={s:comparison([v for k,v in a.items() if s=='all' or k.startswith(s+'.')],[v for k,v in b.items() if s=='all' or k.startswith(s+'.')]) for s in ('all','stage1','stage2')}
    layer=[]
    for k,v in a.items():
        d=v.double()-b[k].double();layer.append({'layer':k,'difference_l2':float(torch.linalg.vector_norm(d.reshape(-1))),'absmax':float(d.abs().max()),'cpu_l2':float(torch.linalg.vector_norm(v.double().reshape(-1)))})
    layer.sort(key=lambda x:x['difference_l2'],reverse=True)
    return {'stages':stage,'strict_gradient_limits_pass':all(v['rel_l2']<=PARITY_LIMITS['gradient_rel_l2'] and v['cosine']>=PARITY_LIMITS['gradient_cosine_min'] for v in stage.values()),'largest_layer_differences':layer[:20]}


def fp64_adam_coordinate(theta,m,v,g,step,lr,beta1,beta2,eps,actual_theta,actual_m,actual_v):
    """Ideal scalar Adam in FP64, rounding resulting parameter to actual FP32.

    Also reconstruct using actual post-step moments to distinguish moment arithmetic
    from final parameter-application rounding. No inferred alternative optimizer.
    """
    m1=beta1*m+(1-beta1)*g;v1=beta2*v+(1-beta2)*g*g;bc1=1-beta1**step;bc2=1-beta2**step
    if v1<0 or actual_v<0:raise ValueError('negative second moment')
    raw=theta-lr*(m1/bc1)/(math.sqrt(v1/bc2)+eps);rounded=float(np.float32(raw));raw_actual_mom=theta-lr*(actual_m/bc1)/(math.sqrt(actual_v/bc2)+eps);rounded_actual_mom=float(np.float32(raw_actual_mom))
    ulp=max(abs(float(np.spacing(np.float32(theta)))),abs(float(np.spacing(np.float32(actual_theta)))),abs(float(np.spacing(np.float32(rounded)))))
    allowed=max(COORD_ULPS*ulp,COORD_ABS_ROUNDING_FLOOR)
    return {'ideal_m1_fp64':m1,'ideal_v1_fp64':v1,'actual_m1':actual_m,'actual_v1':actual_v,'ideal_theta1_fp64':raw,'ideal_theta1_rounded_fp32':rounded,'theta1_using_actual_moments_rounded_fp32':rounded_actual_mom,'actual_theta1':actual_theta,'actual_delta_fp64':actual_theta-theta,'reconstruction_abs_error':abs(actual_theta-rounded),'actual_moments_reconstruction_abs_error':abs(actual_theta-rounded_actual_mom),'allowed_abs_error':allowed,'rounding_explained':abs(actual_theta-rounded)<=allowed}


def adam_discrepancy(old,cpu,gpu,lr):
    names=list(cpu['grads']);ids=old['optimizer']['param_groups'][0]['params'];assert len(names)==len(ids);g0=old['optimizer']['param_groups'][0];beta1,beta2=g0['betas'];eps=g0['eps'];step=old['cursor']+1
    if cpu['step']!=gpu['step'] or cpu['step']!=step:raise ValueError('Adam diagnostic steps differ')
    layer_count=[];all_d=[];flagged=[]
    for name,pid in zip(names,ids):
        a=cpu['deltas'][name].double();b=gpu['deltas'][name].double();d=(a-b).abs().reshape(-1).numpy();all_d.append(d);indices=np.flatnonzero(d>ABS_UPDATE_DIAGNOSTIC_THRESHOLD)
        if len(indices):
            layer_count.append({'layer':name,'coordinates':len(indices),'parameters':len(d),'fraction':len(indices)/len(d),'absolute_update_difference':quantiles(d[indices])})
            shape=tuple(a.shape);theta=old['model'][name].reshape(-1);state=old['optimizer']['state'][pid];m0=state['exp_avg'].reshape(-1);v0=state['exp_avg_sq'].reshape(-1)
            for j0 in indices:
                j=int(j0);t=float(theta[j]);m=float(m0[j]);v=float(v0[j]);row={'layer':name,'flat_index':j,'coordinate':[int(x) for x in np.unravel_index(j,shape)],'abs_update_difference':float(d[j]),'theta0':t,'m0':m,'v0':v}
                for k,arm in (('cpu',cpu),('cuda',gpu)):
                    grad=float(arm['grads'][name].reshape(-1)[j]);after=float(arm['model'][name].reshape(-1)[j]);ma=float(arm['moments']['exp_avg'][name].reshape(-1)[j]);va=float(arm['moments']['exp_avg_sq'][name].reshape(-1)[j]);row[k]={'gradient':grad,'actual_fp32_delta':float(arm['deltas'][name].reshape(-1)[j]),**fp64_adam_coordinate(t,m,v,grad,step,lr,beta1,beta2,eps,after,ma,va)}
                flagged.append(row)
    all_d=np.concatenate(all_d);flagged.sort(key=lambda x:x['abs_update_difference'],reverse=True);layer_count.sort(key=lambda x:x['coordinates'],reverse=True)
    unexplained=[x for x in flagged if not x['cpu']['rounding_explained'] or not x['cuda']['rounding_explained']]
    return {'threshold':ABS_UPDATE_DIAGNOSTIC_THRESHOLD,'parameters':len(all_d),'flagged_coordinates':len(flagged),'fraction':len(flagged)/len(all_d),'all_absolute_update_differences':quantiles(all_d),'flagged_absolute_update_differences':quantiles([x['abs_update_difference'] for x in flagged]),'flagged_layer_counts':layer_count,'top_coordinates':flagged[:20],'all_flagged_coordinate_details':flagged,'unexplained_coordinates':len(unexplained),'unexplained_top':unexplained[:20],'fp64_reconstruction_limit':'max(2 ULPs of FP32 parameter, 1e-7), final parameter rounding accounted','prospective_reconstruction_pass':not unexplained}


def main():
    args=parse();guard=HostMemoryGuard();start=time.monotonic()
    if args.source_sha256!=SOURCE_SHA or args.prior_failed_receipt_sha256!=PRIOR_FAILED_SHA or sha(args.prior_failed_receipt)!=PRIOR_FAILED_SHA:raise ValueError('exact preregistered failed benchmark/source required')
    prior=json.loads(args.prior_failed_receipt.read_text());old=read_checkpoint(args.source_checkpoint,SOURCE_SHA);cfg=validate_cpu_source(old,SOURCE_SHA)
    if prior['pass'] is not False or prior['source_checkpoint_sha256']!=SOURCE_SHA or prior['source_cursor']!=660 or prior['code_pins']!=migration_code_pins() or prior['limits']!=PARITY_LIMITS:raise ValueError('wrong prior failure/code')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);device,dev_cfg=configure_cuda();cache=prior['scene_cache_mib'];new=copy.deepcopy(cfg);new['versions']['torch']=str(torch.__version__);new['device_execution']=dev_cfg;new['gpu_code_pins']=migration_code_pins()
    if cache!=cfg['scene_cache_mib']:
        new['scene_cache_mib']=cache;dev_cfg['scene_cache_adjustment']={'old_mib':cfg['scene_cache_mib'],'new_mib':cache,'scope':'operational memory bound; same exact source identities and prospective preprocessing parity verified'}
    validate_migration_config(cfg,new)
    if prior['candidate_config_sha256']!=config_digest(new):raise ValueError('diagnostic host/device configuration differs from prior benchmark')
    train,dev,_=restore_inputs(cfg,args,require_speech_metrics=False,cache_override=cache);mix,stems,identity=batch_identity(train,cfg,old['cursor']);del train,dev;gc.collect();guard.check()
    if identity!=prior['rows'][0]['batch']:raise ValueError('diagnostic first batch differs from prior benchmark')
    prep=compare_cloud_batch(args.cloud_batch_receipt,args.cloud_batch_receipt_sha256,args.cloud_batch_npz,args.cloud_batch_npz_sha256,SOURCE_SHA,old,mix,stems,identity)
    source_model=cpu_snapshot(old['model']);source_opt=cpu_snapshot(old['optimizer']);lr=identity['next_lr'];cdev=torch.device('cpu')
    def check_source():exact_tree_equal(source_model,old['model'],'immutable source model');exact_tree_equal(source_opt,old['optimizer'],'immutable source optimizer')
    # Actual original disposable Adam update on CPU, then common-cotangent CPU backward from fresh source. No simultaneous graphs.
    cpu,co=restore_model_optimizer(old,cdev,migration=True);torch.set_rng_state(old['torch_rng']);c=capture_update(cpu,co,mix,stems,lr,cdev);check_source();del cpu,co;gc.collect();guard.check()
    cot=l1_cotangents(c['outputs'],stems);cc=common_backward(old,mix,cot,cdev);check_source();guard.check()
    # Same raw current source and true original objective on GPU, then independent common-cotangent backward.
    torch.cuda.empty_cache();torch.cuda.reset_peak_memory_stats();before=gpu_monitor();gpu,go=restore_model_optimizer(old,device,migration=True);restore_rng(old,SOURCE_SHA);g=capture_update(gpu,go,mix,stems,lr,device);check_source();del gpu,go;torch.cuda.empty_cache();gc.collect();guard.check()
    gg=common_backward(old,mix,cot,device,SOURCE_SHA);check_source();guard.check();after=gpu_monitor()
    original=compare_steps(c,g,lr,old['cursor']+1);original['batch']=identity
    actual=gradient_summary(c['grads'],g['grads']);common=gradient_summary(cc['grads'],gg['grads']);cpu_self=gradient_summary(c['grads'],cc['grads']);cpu_forward={k:comparison([c['outputs'][k]],[cc['outputs'][k]]) for k in ROLES};gpu_forward={k:comparison([g['outputs'][k]],[gg['outputs'][k]]) for k in ROLES}
    sign=sign_disagreement(c['outputs'],g['outputs'],stems);adam=adam_discrepancy(old,c,g,lr)
    # Recipe evidence, not a revised acceptance gate.
    priorrow=prior['rows'][0];reproduction={'same_first_batch':True,'prior_original_checks':priorrow['checks'],'diagnostic_original_checks':original['checks'],'original_checks_match':priorrow['checks']==original['checks'],'prior_grad_all_rel_l2':priorrow['gradients']['all']['rel_l2'],'diagnostic_grad_all_rel_l2':actual['stages']['all']['rel_l2'],'prior_update_absmax':priorrow['parameter_updates']['all']['absmax'],'diagnostic_update_absmax':original['parameter_updates']['all']['absmax']}
    guard_info=guard.finish();mem={'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'peak_reserved_bytes':torch.cuda.max_memory_reserved(),'system_before':before,'system_after':after}
    receipt={'scope':'one preregistered exact real train batch; true loss/Adam only disposable clones; common-cotangent no parameter updates; no held test decode or canonical training; original strict gate remains failed','prior_failed_receipt_sha256':PRIOR_FAILED_SHA,'source_checkpoint_sha256':SOURCE_SHA,'code_pins':migration_code_pins(),'diagnostic_code_sha256':sha(Path(__file__)),'source_cursor':old['cursor'],'input_preprocessing':prep,'identity':identity,'device_execution':dev_cfg,'prior_failure_reproduction':reproduction,'original_true_step':original,'original_limits':PARITY_LIMITS,'l1_sign_disagreement':sign,'true_gradients':actual,'common_cotangent_gradients':common,'cpu_true_vs_common_gradient_control':cpu_self,'cpu_true_vs_common_forward_control':cpu_forward,'gpu_true_vs_common_forward_control':gpu_forward,'common_cotangent_parameters_unchanged':cc['parameter_unchanged'] and gg['parameter_unchanged'],'adam_coordinate_diagnostic':adam,'source_model_optimizer_immutable':True,'host_memory_guard':guard_info,'cuda_memory':mem,'timing':{'cpu_common_seconds':cc['seconds'],'gpu_common_seconds':gg['seconds'],'wall_seconds':time.monotonic()-start},'test_sealed':True,'canonical_migration_authorized':False}
    with args.output_receipt.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({'receipt_sha256':sha(args.output_receipt),'original_strict_pass':original['pass'],'common_cotangent_strict_gradient_pass':common['strict_gradient_limits_pass'],'sign_disagreements':{k:v['sign_disagreements'] for k,v in sign.items()},'adam_flagged':adam['flagged_coordinates'],'unexplained':adam['unexplained_coordinates'],'canonical_migration_authorized':False},indent=2))
if __name__=='__main__':main()
