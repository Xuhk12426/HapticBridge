"""Bounded same-checkpoint TRAIN vs exact existing DEV renderer diagnostic.

12 preselected TRAIN scenes, fixed segments 2/8, actual seen epoch5 augmentation.
No optimizer, training, PESQ rerun, held-test decode, thresholds or product claim.
"""
from __future__ import annotations
import argparse,hashlib,json,tempfile,time
from pathlib import Path
import torch
from gpu_migration import *
from train import atomic_json
import train
import train_cuda_learner as learner
import litecass_dev_renderer as original
import litecass_panel_learning_diagnostic as panel
import litecass_epoch6_fast_diagnostic as fast
from litecass_cpu_renderer_comparator import RENDERER_PIN

FAST_CODE_SHA='cbe27f87dd200f50159f7cb18f06439c810147ee8dde651ecc8efa737ca00242'
TRAIN_EPOCH=5
SCENE_SALT='hb-train-smoke-v1:'
SEGMENTS=(2,8)
COUNT=12


def selection(scenes,n,seed):
    if len(scenes)!=60 or n!=60*11:raise ValueError('exact original 60 TRAIN scenes required')
    # Metadata-only deterministic selection, no prediction/label reachability.
    chosen=sorted(range(len(scenes)),key=lambda i:hashlib.sha256((SCENE_SALT+scenes[i]['scene']).encode()).hexdigest())[:COUNT]
    allowed={i*11+j for i in chosen for j in SEGMENTS}
    order=[i for i in epoch_indices(n,seed,TRAIN_EPOCH) if i in allowed]
    if len(order)!=COUNT*len(SEGMENTS) or set(order)!=allowed:raise ValueError('fixed TRAIN selection incomplete')
    return chosen,order


def dev_subset(receipt,source_sha,cfg,auth_sha):
    if receipt.get('source_checkpoint_sha256')!=source_sha or receipt.get('cursor')!=1980 or receipt.get('fast_diagnostic_sha256')!=FAST_CODE_SHA or receipt.get('authorization_sha256')!=auth_sha or receipt.get('source_input_pins')!=cfg['input_pins'] or receipt.get('source_code_pins')!=cfg['code_pins'] or receipt.get('renderer_identity')!=RENDERER_PIN or receipt.get('prior_gpu1800_panel_sha256')!=fast.PANEL_SHA or receipt.get('test_sealed') is not True or receipt.get('canonical_adoption_authorized') is not False:
        raise ValueError('exact same-checkpoint fast DEV evidence differs')
    fixed={'score_start':original.SCORE_START,'context':original.CONTEXT,'score':original.SCORE,'right_suffix':original.RIGHT,'hop':original.HOP}
    if receipt.get('fixed_window')!=fixed:raise ValueError('fixed original DEV windows differ')
    all_rows=receipt['rows']['learned_gpu1980']
    if len(all_rows)!=132 or [r['index'] for r in all_rows]!=list(range(132)):raise ValueError('complete original DEV order required')
    selected=[r for r in all_rows if r['segment'] in SEGMENTS]
    if len(selected)!=24 or len({r['scene'] for r in selected})!=12 or any({r['segment'] for r in selected if r['scene']==s}!=set(SEGMENTS) for s in {r['scene'] for r in selected}):
        raise ValueError('matched 12-scene DEV subset incomplete')
    return selected


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','renderer-dll','renderer-profile','same-epoch-dev-receipt','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('authorization-sha256','source-sha256','same-epoch-dev-sha256','dotnet'):p.add_argument('--'+k,required=True)
    args=p.parse_args()
    if args.output.exists() or sha(Path(fast.__file__))!=FAST_CODE_SHA or sha(Path(panel.__file__))!=fast.PANEL_CODE_SHA or sha(Path(original.__file__))!=fast.ORIGINAL_SHA:raise ValueError('new private output and exact reviewed helpers required')
    verify_base_code();original.pin_renderer_code();a=learner.authorization(args)
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);learner.check_learner(old,a,args.authorization_sha256);fast.require_epoch6(old,args.source_sha256);learner.previous.require_finite_state(old)
    cfg=old['config']
    if torch.version.cuda is not None or str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0]:raise ValueError('same original CPU runtime required')
    prior=learner.previous.exact_json(args.same_epoch_dev_receipt,args.same_epoch_dev_sha256)
    matched=dev_subset(prior,args.source_sha256,cfg,args.authorization_sha256)
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    if original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('same exact actual renderer/profile required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train_ds,dev,_=restore_inputs(cfg,args,require_speech_metrics=False);del dev
    if train_ds.split!='train':raise ValueError('original TRAIN dataset required')
    train_ds.set_epoch(TRAIN_EPOCH);chosen,order=selection(train_ds.scenes,len(train_ds),cfg['seed'])
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);model.eval();exact_tree_equal(old['model'],model.state_dict())
    rows=[];began=time.monotonic()
    ds=torch.utils.data.Subset(train_ds,order)
    with tempfile.TemporaryDirectory(prefix='hb-train-dev-smoke-private-') as folder,torch.inference_mode():
        for mix,stems in torch.utils.data.DataLoader(ds,batch_size=cfg['actual_batch'],shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(cfg['seed']+TRAIN_EPOCH)):
            train.verify_batch(mix,stems);est=model(mix)
            for j in range(len(mix)):
                ix=order[len(rows)];si,k=divmod(ix,11);scene=train_ds.scenes[si]
                start=original.data.segment_starts('train',scene['scene'],TRAIN_EPOCH,cfg['seed'])[k]
                x=mix[j].numpy();t=stems[j].numpy();f=est.sfx[j].numpy();wx,wt,wf=original.fixed_window(x,t,f)
                measured,clean,candidate=panel.observed_renderer(x,t,f,renderer,Path(folder),ix)
                families=[v.replace('dnr-val-scene:','dnr-train-scene:',1) if v.startswith('dnr-val-scene:') else v for v in original.scene_families(scene)]
                rows.append({'stage':'seen TRAIN epoch5 fixed center','index':ix,'scene':scene['scene'],'segment':k,'segment_start_sample':start,'source_role_files':{r:scene['files'][r] for r in ('speech','music','sfx')},'segment_hashes':{'mix':original.tensor_hash(x),'targets':original.tensor_hash(t),'actual_sfx':original.tensor_hash(f)},'sources':[{'families':families}],**measured,'window_acoustic':panel.score_acoustic(wx,wt,wf),'actual_clean_rms_blocks':None if clean is None else clean.tolist(),'actual_candidate_rms_blocks':None if candidate is None else candidate.tolist(),'actual_clean_control':panel.clean_support(wt,clean,measured['renderer']) if measured['reference_valid'] else None,'actual_candidate_control':panel.candidate_support(wt,clean,candidate,measured)})
    if len(rows)!=24 or sha(args.source_checkpoint)!=args.source_sha256 or sha(args.same_epoch_dev_receipt)!=args.same_epoch_dev_sha256 or original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('incomplete or changed source/control evidence')
    exact_tree_equal(old['model'],model.state_dict())
    report={'scope':'bounded same-checkpoint seen TRAIN epoch5 vs matched existing DEV subset diagnostic; no POC qualification','checkpoint_sha256':args.source_sha256,'cursor':1980,'authorization_sha256':args.authorization_sha256,'same_epoch_dev_receipt_sha256':args.same_epoch_dev_sha256,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'renderer_identity':RENDERER_PIN,'evaluator_sha256':fast.ORIGINAL_SHA,'fast_evaluator_sha256':FAST_CODE_SHA,'smoke_evaluator_sha256':sha(Path(__file__)),'selection':{'scene_salt':SCENE_SALT,'selected_train_scenes':[train_ds.scenes[i]['scene'] for i in chosen],'train_epoch':TRAIN_EPOCH,'dev_epoch':0,'segment_indices':SEGMENTS,'train_order':order,'train_spatial_params':[{'scene':train_ds.scenes[i]['scene'],'params':[vars(x) for x in original.data.spatial_params('train',train_ds.scenes[i]['scene'],TRAIN_EPOCH,cfg['seed'])]} for i in chosen]},'train_summary':panel.summarize(rows),'dev_summary':panel.summarize(matched),'train_rows':rows,'matched_dev_rows':matched,'test_sealed':True,'optimizer_instantiated':False,'canonical_adoption_authorized':False,'limitations':'24 seen TRAIN crops vs 24 matching segment-index DEV crops at same checkpoint; different scenes/augmentation context (actual seen epoch5 vs frozen DEV0), correlated small panel not causal or statistical generalization proof; no isolated source/held-test/controller qualification; no arbitrary threshold','seconds':time.monotonic()-began}
    atomic_json(args.output,report);print(json.dumps({'receipt_sha256':sha(args.output),'train_summary':report['train_summary'],'dev_summary':report['dev_summary'],'canonical_adoption_authorized':False},indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
