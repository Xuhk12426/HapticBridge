"""One optional frozen-weight TRAIN-only BN running-buffer diagnostic.

No optimizer, gradients, model saving, DEV adaptation, or held-test decode.
The cumulative per-batch variance estimator is not exact pooled variance.
"""
from __future__ import annotations
import argparse,hashlib,json,tempfile,time
from pathlib import Path
import torch
from gpu_migration import *
import train
import train_cuda_learner as learner
import train_cuda_remote as remote
import litecass_epoch7_fast_diagnostic as fast
import litecass_dev_renderer as original
import litecass_panel_learning_diagnostic as panel
import litecass_privileged_mask_diagnostic as oracle
from litecass_cpu_renderer_comparator import RENDERER_PIN
from train import atomic_json

FAST_SHA='ccc22db1c2072ab9e929e6bc4e570950371bc6aed7f609b515f2be82cbb34ab9'
TRAIN_EPOCH=6
SEG=5
SALT='hb-bn-calibration-v1:'
COUNT=24

def selection(scenes,n,seed):
    if len(scenes)!=60 or n!=660:raise ValueError('original 60 TRAIN scenes required')
    chosen=sorted(range(60),key=lambda i:hashlib.sha256((SALT+scenes[i]['scene']).encode()).hexdigest())[:COUNT]
    allowed={i*11+SEG for i in chosen}
    order=[i for i in epoch_indices(n,seed,TRAIN_EPOCH) if i in allowed]
    if len(order)!=COUNT or set(order)!=allowed:raise ValueError('incomplete fixed TRAIN selection')
    return order

def only_bn_buffers(model):
    model.eval()
    names={}
    for name,m in model.named_modules():
        if isinstance(m,torch.nn.BatchNorm2d):
            if not m.track_running_stats:raise ValueError('expected tracked running buffers')
            names[name]=m
            m.reset_running_stats();m.momentum=None;m.train()
    if not names:raise ValueError('no BN buffers')
    return names

def check_buffers(old,model,names,batches):
    state=model.state_dict(); allowed={name+'.'+k for name in names for k in ('running_mean','running_var','num_batches_tracked')}
    if state.keys()!=old.keys() or not allowed<=state.keys():raise ValueError('model state schema changed')
    shifts={}
    for k,v in state.items():
        if k not in allowed:exact_tree_equal(old[k],v,k)
        else:
            if not torch.isfinite(v).all() or (k.endswith('running_var') and (v<0).any()) or (k.endswith('num_batches_tracked') and int(v)!=batches):raise ValueError('invalid calibrated BN buffer '+k)
            d=v.double()-old[k].double()
            shifts[k]={'l2':float(d.norm()),'max_abs':float(d.abs().max()),'old_l2':float(old[k].double().norm()),'new_l2':float(v.double().norm())}
    return shifts

def matched_rows(receipt,source_sha,cfg,auth):
    fixed={'score_start':original.SCORE_START,'context':original.CONTEXT,'score':original.SCORE,'right_suffix':original.RIGHT,'hop':original.HOP}
    if (receipt.get('cursor')!=2310 or receipt.get('source_checkpoint_sha256')!=source_sha or receipt.get('fast_diagnostic_sha256')!=FAST_SHA or receipt.get('authorization_sha256')!=auth or receipt.get('source_input_pins')!=cfg['input_pins'] or receipt.get('source_code_pins')!=cfg['code_pins'] or receipt.get('renderer_identity')!=RENDERER_PIN or receipt.get('fixed_window')!=fixed or receipt.get('prior_gpu1800_panel_sha256')!=fast.PANEL_SHA or receipt.get('canonical_adoption_authorized') is not False or receipt.get('test_sealed') is not True):raise ValueError('exact original epoch7 control receipt required')
    rows=receipt['rows']['learned_gpu2310']
    if len(rows)!=132 or [r['index'] for r in rows]!=list(range(132)):raise ValueError('incomplete original DEV panel')
    chosen=[r for r in rows if r['segment']==SEG]
    if len(chosen)!=12 or len({r['scene'] for r in chosen})!=12 or [r['index'] for r in chosen]!=[i*11+SEG for i in range(12)]:raise ValueError('fixed DEV segment scope differs')
    return chosen

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','renderer-dll','renderer-profile','same-epoch-dev-receipt','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('authorization-sha256','source-sha256','same-epoch-dev-sha256','dotnet'):p.add_argument('--'+k,required=True)
    args=p.parse_args()
    if args.output.exists() or sha(Path(fast.__file__))!=FAST_SHA or sha(Path(panel.__file__))!=fast.PANEL_CODE_SHA or sha(Path(original.__file__))!=fast.ORIGINAL_SHA or sha(Path(oracle.__file__))!=fast.ORACLE_CODE_SHA:raise ValueError('new private receipt and pinned code required')
    verify_base_code();original.pin_renderer_code();a=learner.authorization(args)
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);learner.check_learner(old,a,args.authorization_sha256);fast.require_epoch7(old,args.source_sha256);learner.previous.require_finite_state(old)
    cfg=old['config'];remote.check_metric_receipt(old['validation'][-1]['metrics'],cfg)
    if cfg['actual_batch']!=2 or torch.version.cuda is not None or str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0]:raise ValueError('original B2 CPU evaluator required')
    prior=learner.previous.exact_json(args.same_epoch_dev_receipt,args.same_epoch_dev_sha256)
    matched=matched_rows(prior,args.source_sha256,cfg,args.authorization_sha256)
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    if original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('exact original renderer required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    tr,dev,_=restore_inputs(cfg,args,require_speech_metrics=False)
    if tr.split!='train' or dev.split!='val' or len(dev)!=132 or len(dev.scenes)!=12:raise ValueError('original TRAIN/DEV only')
    tr.set_epoch(TRAIN_EPOCH);order=selection(tr.scenes,len(tr),cfg['seed'])
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);exact_tree_equal(old['model'],model.state_dict());model.requires_grad_(False)
    bns=only_bn_buffers(model)
    if len(bns)!=42:raise ValueError('unexpected original BN layer count')
    def loader(ds,indices):
        return torch.utils.data.DataLoader(torch.utils.data.Subset(ds,indices),batch_size=2,shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(cfg['seed']))
    calibration=[];rows=[];beg=time.monotonic()
    with torch.no_grad(),tempfile.TemporaryDirectory(prefix='hb-bn-diagnostic-private-') as folder:
        for mix,stems in loader(tr,order):
            train.verify_batch(mix,stems)
            model.spectra(mix)
            for j in range(len(mix)):
                ix=order[len(calibration)];si,k=divmod(ix,11);scene=tr.scenes[si]
                calibration.append({'index':ix,'scene':scene['scene'],'segment':k,'start':original.data.segment_starts('train',scene['scene'],TRAIN_EPOCH,cfg['seed'])[k],'source_role_files':{r:scene['files'][r] for r in ('speech','music','sfx')},'mix_sha256':original.tensor_hash(mix[j].numpy())})
        if len(calibration)!=COUNT:raise ValueError('incomplete calibration')
        model.eval();shifts=check_buffers(old['model'],model,bns,COUNT//2)
        calibrated_buffers={k:model.state_dict()[k].clone() for k in shifts}
        for mix,stems in loader(dev,[r['index'] for r in matched]):
            train.verify_batch(mix,stems);sfx=model(mix).sfx
            for j in range(len(mix)):
                base=matched[len(rows)];ix=base['index'];si,k=divmod(ix,11);scene=dev.scenes[si]
                x=mix[j].numpy();t=stems[j].numpy();f=sfx[j].numpy();wx,wt,wf=original.fixed_window(x,t,f)
                if base['scene']!=scene['scene'] or base['segment']!=k or base['segment_start_sample']!=original.data.segment_starts('val',scene['scene'],0,cfg['seed'])[k] or base['source_role_files']!={r:scene['files'][r] for r in ('speech','music','sfx')} or any(base['segment_hashes'][key]!=original.tensor_hash(v) for key,v in [('mix',x),('targets',t)]) or any(base['window_hashes'][key]!=original.tensor_hash(v) for key,v in [('mix',wx),('targets',wt)]):raise ValueError('exact original DEV reference differs')
                oracle.verify_actual_control(base,wt)
                row=oracle.render_oracle(x,t,f,base,None,renderer,Path(folder),'TRAIN-only BN buffer diagnostic')
                row['stage']='frozen weights, TRAIN-only BN calibration, DEV eval';row.pop('spectral_mask_support',None)
                rows.append(row)
    for k,v in calibrated_buffers.items():exact_tree_equal(v,model.state_dict()[k],k)
    if check_buffers(old['model'],model,bns,COUNT//2)!=shifts or len(rows)!=12 or sha(args.source_checkpoint)!=args.source_sha256 or sha(args.same_epoch_dev_receipt)!=args.same_epoch_dev_sha256 or original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('DEV adaptation or source identity change')
    report={'scope':'optional one-shot frozen-weight TRAIN-only BN running-buffer diagnostic; not qualification','source_checkpoint_sha256':args.source_sha256,'cursor':2310,'authorization_sha256':args.authorization_sha256,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'same_epoch_dev_receipt_sha256':args.same_epoch_dev_sha256,'renderer_identity':RENDERER_PIN,'diagnostic_code_sha256':sha(Path(__file__)),'calibration':{'train_epoch':TRAIN_EPOCH,'scene_salt':SALT,'segment':SEG,'order':order,'batch':2,'batches':COUNT//2,'rows':calibration},'bn_buffer_shifts':shifts,'all_other_state_identical':True,'baseline_summary':panel.summarize(matched),'calibrated_summary':panel.summarize(rows),'baseline_rows':matched,'calibrated_rows':rows,'test_sealed':True,'optimizer_instantiated':False,'canonical_adoption_authorized':False,'limitations':'one standard cumulative BN recalibration on 24 distinct TRAIN scenes and 12 matched DEV fixed center windows; averages unbiased within-batch variances, not exact pooled variance; does not reproduce paper batch64 or qualify any new model; no selection or tuning against DEV','seconds':time.monotonic()-beg}
    atomic_json(args.output,report);print(json.dumps({'receipt_sha256':sha(args.output),'baseline_summary':report['baseline_summary'],'calibrated_summary':report['calibrated_summary'],'canonical_adoption_authorized':False},indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
