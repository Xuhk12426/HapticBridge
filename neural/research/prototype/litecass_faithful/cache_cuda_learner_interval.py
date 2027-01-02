"""Opt-in exact epoch mmap plus existing observational timing for a reviewed interval."""
from __future__ import annotations
import argparse,math,sys
import numpy as np
import soundfile as sf
from pathlib import Path
import train_cuda_learner as learner
import train_cuda_remote as remote
import time_cuda_learner_interval as timing
from epoch_disk_cache import EpochCacheSession,ExactEpochTrain,SCHEMA,DATA_SHA
from gpu_migration import sha,read_checkpoint,verify_base_code
from train import config_digest
from train_cuda_provisional import exact_json

TIMING_SHA='fcc93b0940cdd129fadefc7734cad111454df8873afd48477f88d5dbef1893c4'
LEARNER_SHA='80e0491f710a1b64e6895ebe681042b9fe46d63d5fa94102fe5045fed4c49652'
REMOTE_SHA='50b0a80b99abe1d51868560e479b9c494ca6ea53b43a7bbb612baf2d74c3aca8'


def main():
    p=argparse.ArgumentParser(add_help=False);p.add_argument('--epoch-cache-root',type=Path,required=True);p.add_argument('--timing-output',type=Path,required=True);p.add_argument('--cache-audit-receipt',type=Path,required=True);p.add_argument('--cache-audit-receipt-sha256',required=True)
    opt,rest=p.parse_known_args()
    if sha(Path(timing.__file__))!=TIMING_SHA or sha(Path(learner.__file__))!=LEARNER_SHA or sha(Path(remote.__file__))!=REMOTE_SHA:raise ValueError('pinned original learner/timing/remote code changed')
    verify_base_code();saved=sys.argv
    try:
        sys.argv=[saved[0],*rest];args=learner.cli()
        if not args.continue_until_validation:raise ValueError('already reviewed continuation only')
        a=learner.authorization(args);old=read_checkpoint(args.output/'current.pt',args.resume_sha256);learner.check_learner(old,a,args.authorization_sha256)
        if old['pending_validation']:raise ValueError('pending validation; cache runner cannot advance')
        audit=exact_json(opt.cache_audit_receipt,opt.cache_audit_receipt_sha256)
        audited=audit.get('epochs',[]);count=audit.get('scenes_per_epoch')
        if (audit.get('scope')!='disposable native TRAIN-only data equivalence/throughput; no optimizer updates, model inference or held test' or audit.get('authorization_sha256')!=args.authorization_sha256 or audit.get('cache_code_sha256')!=sha(Path(__file__).with_name('epoch_disk_cache.py')) or audit.get('audit_code_sha256')!=sha(Path(__file__).with_name('audit_epoch_disk_cache.py')) or audit.get('runtime')!={'numpy':np.__version__,'soundfile':sf.__version__,'libsndfile':sf.__libsndfile_version__} or audit.get('all_exact') is not True or audit.get('temporary_decoded_cache_removed') is not True or audit.get('test_sealed') is not True or audit.get('canonical_adoption_authorized') is not False or audit.get('host_memory_guard',{}).get('aborted') is not False or type(count) is not int or not 2<=count<=60 or len(audited)!=2 or audited[1].get('epoch')!=audited[0].get('epoch',-2)+1 or any(x.get('bitwise_exact_samples')!=count*11 or len(x.get('original_order',[]))!=count*11 or len(x.get('tensor_hashes',[]))!=count*11 or len(x.get('scene_crops',[]))!=count for x in audited)):
            raise ValueError('exact native TRAIN cache audit missing or differs')
        # First production-of-research cache use must start at actual audited
        # validated checkpoint; existing owned cache binds the exact audit SHA.
        if not opt.epoch_cache_root.exists() and audit.get('source_checkpoint_sha256')!=args.resume_sha256:
            raise ValueError('initial cache use must start from exact audited learner checkpoint')
        cfg=old['config'];steps=math.ceil(cfg['train_segments_per_epoch']/cfg['actual_batch']);epoch=old['cursor']//steps
        if learner.next_boundary(old['validation'][-1]['update'],cfg)>(epoch+1)*steps:raise ValueError('interval crosses epoch cache boundary')
        allow_prune=any(v['update']==epoch*steps for v in old['validation'])
        owner={'schema':SCHEMA,'authorization_sha256':args.authorization_sha256,'source_checkpoint_sha256':learner.SOURCE_SHA,'source_role_gate_sha256':config_digest(cfg['role_gate']),'data_sha256':DATA_SHA,'cache_code_sha256':sha(Path(__file__).with_name('epoch_disk_cache.py')),'cache_audit_receipt_sha256':opt.cache_audit_receipt_sha256}
        restored=remote.restore_inputs
        with EpochCacheSession(opt.epoch_cache_root,owner) as session:
            def cached_restore(*a,**kw):
                # Original remote/learner review and exact gate run first.
                if kw.get('require_speech_metrics') is not False:raise ValueError('cache wrapper only supports original TRAIN continuation')
                train,dev,backend=restored(*a,**kw)
                return ExactEpochTrain(train,session,epoch,allow_prune),dev,backend
            remote.restore_inputs=cached_restore
            try:
                sys.argv=[saved[0],'--timing-output',str(opt.timing_output),*rest]
                return timing.main()
            finally:remote.restore_inputs=restored
    finally:sys.argv=saved

if __name__=='__main__':raise SystemExit(main())
