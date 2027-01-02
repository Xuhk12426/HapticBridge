"""Bounded native TRAIN-only exact-cache equivalence and throughput audit.

No model, inference, optimizer, training update, held-test decode, or live cache reuse.
"""
from __future__ import annotations
import argparse,json,time
from pathlib import Path
from dataclasses import asdict
from gpu_migration import *
from train import atomic_json
import train_cuda_learner as learner
import data
from epoch_disk_cache import EpochCacheSession,ExactEpochTrain,array_hash,SCHEMA,DATA_SHA


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','cache-root','output-receipt'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('authorization-sha256','source-sha256'):p.add_argument('--'+k,required=True)
    p.add_argument('--scene-count',type=int,default=4)
    args=p.parse_args()
    if not 2<=args.scene_count<=60 or args.cache_root.exists() or args.output_receipt.exists():raise ValueError('new disposable audit directory, receipt and bounded scene count required')
    verify_base_code();a=learner.authorization(args);old=read_checkpoint(args.source_checkpoint,args.source_sha256);learner.check_learner(old,a,args.authorization_sha256)
    if old['pending_validation'] or old['validation'][-1]['update']!=old['cursor'] or old['cursor']>=learner.STOP:raise ValueError('audit requires exact validated pre-interval learner checkpoint')
    cfg=old['config'];guard=HostMemoryGuard()
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1)
    train,dev,_=restore_inputs(cfg,args,require_speech_metrics=False);del dev;guard.check()
    steps=(len(train)+cfg['actual_batch']-1)//cfg['actual_batch'];first=old['cursor']//steps
    # Metadata-only prospective first unique scenes in the original schedule,
    # not waveform/held-label selection. Test all eleven crops in both epochs.
    selected=[]
    for ix in epoch_indices(len(train),cfg['seed'],first):
        i=ix//data.SEGMENTS_PER_SCENE
        if i not in selected:selected.append(i)
        if len(selected)==args.scene_count:break
    owner={'schema':SCHEMA,'scope':'disposable train-only exact audit','source_checkpoint_sha256':args.source_sha256,'authorization_sha256':args.authorization_sha256,'source_role_gate_sha256':config_digest(cfg['role_gate']),'data_sha256':DATA_SHA,'cache_code_sha256':sha(Path(__file__).with_name('epoch_disk_cache.py'))}
    reports=[]
    with EpochCacheSession(args.cache_root,owner) as session:
        for epoch in (first,first+1):
            train.set_epoch(epoch)
            order=[i for i in epoch_indices(len(train),cfg['seed'],epoch) if i//data.SEGMENTS_PER_SCENE in selected]
            if len(order)!=args.scene_count*data.SEGMENTS_PER_SCENE or len(set(order))!=len(order):raise ValueError('audit subset does not cover all crops')
            reference={};started=time.perf_counter()
            for i in order:
                guard.check();mix,stems=train[i];reference[i]={'mix':array_hash(mix.numpy()),'stems':array_hash(stems.numpy())};del mix,stems
            serial=time.perf_counter()-started
            train._cache.clear();train._cache_bytes=0
            started=time.perf_counter();cached=ExactEpochTrain(train,session,epoch,allow_prune=True)
            for i in order:
                guard.check();mix,stems=cached[i]
                if {'mix':array_hash(mix.numpy()),'stems':array_hash(stems.numpy())}!=reference[i]:raise ValueError(f'cold cache exact tensor mismatch: epoch={epoch}, index={i}')
                del mix,stems
            cold=time.perf_counter()-started;stats=cached.scene_cache_stats;del cached
            started=time.perf_counter();cached=ExactEpochTrain(train,session,epoch,allow_prune=True)
            for i in order:
                guard.check();mix,stems=cached[i]
                if {'mix':array_hash(mix.numpy()),'stems':array_hash(stems.numpy())}!=reference[i]:raise ValueError(f'warm cache exact tensor mismatch: epoch={epoch}, index={i}')
                del mix,stems
            warm=time.perf_counter()-started;warmstats=cached.scene_cache_stats;del cached
            reports.append({'epoch':epoch,'selected_scene_ids':[train.scenes[i]['scene'] for i in selected],'original_order':order,'scene_crops':[{'scene':train.scenes[i]['scene'],'starts':data.segment_starts('train',train.scenes[i]['scene'],epoch,cfg['seed']),'spatial_params':[asdict(x) for x in data.spatial_params('train',train.scenes[i]['scene'],epoch,cfg['seed'])]} for i in selected],'bitwise_exact_samples':len(order),'tensor_hashes':[{ 'index':i,**reference[i]} for i in order],'serial_seconds':serial,'cold_exact_cache_seconds':cold,'warm_exact_cache_seconds':warm,'cold_cache_stats':stats,'warm_cache_stats':warmstats})
        session.clear_owned_epochs()
    guard_info=guard.finish()
    if sha(args.source_checkpoint)!=args.source_sha256:raise ValueError('original checkpoint changed')
    receipt={'scope':'disposable native TRAIN-only data equivalence/throughput; no optimizer updates, model inference or held test','source_checkpoint_sha256':args.source_sha256,'authorization_sha256':args.authorization_sha256,'cache_code_sha256':owner['cache_code_sha256'],'runtime':{'numpy':np.__version__,'soundfile':sf.__version__,'libsndfile':sf.__libsndfile_version__},'audit_code_sha256':sha(Path(__file__)),'all_exact':True,'scenes_per_epoch':len(selected),'epochs':reports,'host_memory_guard':guard_info,'temporary_decoded_cache_removed':True,'test_sealed':True,'canonical_adoption_authorized':False}
    atomic_json(args.output_receipt,receipt)
    print(json.dumps({'receipt_sha256':sha(args.output_receipt),'all_exact':True,'scenes_per_epoch':len(selected),'epochs':[{'epoch':r['epoch'],'samples':r['bitwise_exact_samples'],'serial_seconds':r['serial_seconds'],'cold_cache_seconds':r['cold_exact_cache_seconds'],'warm_cache_seconds':r['warm_exact_cache_seconds']} for r in reports],'temporary_decoded_cache_removed':True},indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
