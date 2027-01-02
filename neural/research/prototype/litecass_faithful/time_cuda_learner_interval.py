"""Observational wall timing for one already-authorized learner interval.

Wraps exact remote DataLoader and checkpoint calls, not data, learning or CUDA
execution. No extra iterator reads, batch hashes or CUDA synchronizations.
"""
from __future__ import annotations
import argparse,json,sys,time
from pathlib import Path
import train_cuda_learner as learner
import train_cuda_remote as remote
from gpu_migration import sha,read_checkpoint
from train import atomic_json

LEARNER_SHA='80e0491f710a1b64e6895ebe681042b9fe46d63d5fa94102fe5045fed4c49652'
REMOTE_SHA='50b0a80b99abe1d51868560e479b9c494ca6ea53b43a7bbb612baf2d74c3aca8'


class Timing:
    def __init__(self,clock=time.perf_counter):
        self.clock=clock;self.start=clock();self.rows=[];self.errors=[];self.active=None;self.first_next=None;self.exhausted_seconds=0.;self.loaders=0

    def finish_row(self,t):
        if self.active is not None:
            self.active['update_and_bookkeeping_wall_seconds']=max(0.,t-self.active.pop('_yield_time'))
            self.active=None

    def stats(self,dataset):
        try:
            s=dataset.dataset.scene_cache_stats
            return {k:s[k] for k in ('hits','misses','evictions','current_bytes','peak_bytes','capacity_bytes')}
        except Exception:
            # Timing-only failure must not change an otherwise valid batch.
            self.errors.append('cache counters unavailable')
            return None

    def loader(self,factory,*args,**kwargs):
        # Verify current immutable remote call contract before any batch can
        # advance; factory itself remains exactly the original DataLoader.
        if not args or kwargs.get('batch_size')!=2 or kwargs.get('shuffle') is not False or kwargs.get('num_workers')!=0 or not hasattr(args[0],'indices') or not hasattr(args[0],'dataset'):
            raise ValueError('observational wrapper expected exact original serial B2 DataLoader')
        base=factory(*args,**kwargs);dataset=args[0];self.loaders+=1
        timing=self
        class Wrapped:
            def __iter__(self):return TimedIterator(iter(base),dataset,timing)
        return Wrapped()

    def measured_call(self,label,func):
        def wrapped(*args,**kwargs):
            begin=self.clock()
            try:return func(*args,**kwargs)
            finally:
                elapsed=self.clock()-begin
                if self.active is not None:
                    self.active[label]+=elapsed
                else:self.errors.append('checkpoint timing outside active batch: '+label)
        return wrapped

    def finish(self):
        end=self.clock();self.finish_row(end)
        return end-self.start


class TimedIterator:
    def __init__(self,base,dataset,timing):
        self.base=base;self.dataset=dataset;self.timing=timing;self.batch=0
    def __iter__(self):return self
    def __next__(self):
        t=self.timing;t.finish_row(t.clock())
        before=t.stats(self.dataset);start=t.clock()
        if t.first_next is None:t.first_next=start
        try:batch=next(self.base)
        except StopIteration:
            t.exhausted_seconds+=t.clock()-start
            raise
        end=t.clock();after=t.stats(self.dataset)
        delta=None
        if before is not None and after is not None:
            delta={k:after[k]-before[k] for k in ('hits','misses','evictions')}
        row={'batch_number':len(t.rows)+1,'indices':[int(x) for x in self.dataset.indices[2*self.batch:2*(self.batch+1)]],'next_batch_wall_seconds':end-start,'cache_delta':delta,'cache_after':after,'checkpoint_snapshot_wall_seconds':0.,'checkpoint_persist_wall_seconds':0.,'_yield_time':t.clock()}
        self.batch+=1;t.rows.append(row);t.active=row
        return batch # Original objects, no copy, transfer, extra fetch or mutation.


def summarize(t,wall,start_cursor,final_cursor):
    completed=final_cursor-start_cursor
    if completed<0 or completed>len(t.rows) or len(t.rows)-completed>1:
        t.errors.append('observed batch delivery count inconsistent with persisted optimizer cursor')
    for i,row in enumerate(t.rows):
        row['completed_optimizer_update']=i<completed
        row['update_without_measured_snapshot_persist_seconds']=max(0.,row['update_and_bookkeeping_wall_seconds']-row['checkpoint_snapshot_wall_seconds']-row['checkpoint_persist_wall_seconds'])
    return {'timing_complete':not t.errors and t.loaders>0 and bool(t.rows),'timing_errors':t.errors,'observed_batch_deliveries':len(t.rows),'persisted_optimizer_updates':completed,'original_loader_instances':t.loaders,'whole_invocation_wall_seconds':wall,'startup_before_first_next_seconds':None if t.first_next is None else t.first_next-t.start,'next_batch_total_seconds':sum(r['next_batch_wall_seconds'] for r in t.rows),'update_and_bookkeeping_total_seconds':sum(r['update_and_bookkeeping_wall_seconds'] for r in t.rows),'checkpoint_snapshot_total_seconds':sum(r['checkpoint_snapshot_wall_seconds'] for r in t.rows),'checkpoint_persist_total_seconds':sum(r['checkpoint_persist_wall_seconds'] for r in t.rows),'iterator_exhaustion_seconds':t.exhausted_seconds,'cache_delta':{k:sum((r['cache_delta'] or {}).get(k,0) for r in t.rows) for k in ('hits','misses','evictions')},'rows':t.rows,'scope':'wall intervals: CPU next() includes data preparation and collation; remainder includes transfers, training, checks, host bookkeeping, checkpoint validation and persistence. Not isolated GPU kernel timings. Final remainder includes return/log overhead.'}


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument('--timing-output',type=Path,required=True)
    opt,rest=p.parse_known_args()
    if opt.timing_output.exists():raise ValueError('use new private timing receipt path')
    if sha(Path(learner.__file__))!=LEARNER_SHA or sha(Path(remote.__file__))!=REMOTE_SHA:
        raise ValueError('exact reviewed learner/remote driver required')
    if '--continue-until-validation' not in rest:
        raise ValueError('timing wrapper only applies to already-reviewed continuation')
    prev_argv=sys.argv
    sys.argv=[prev_argv[0],*rest]
    try:
        args=learner.cli()
        if not args.continue_until_validation:raise ValueError('continuation only')
        # Original learner independently performs authorization, review and exact
        # resume validation on unchanged arguments before entering optimizer loop.
        review=learner.previous.exact_json(args.review,args.review_sha256)
        start_cursor=review['next_cursor']-args.max_additional_updates
        if remote.DataLoader is not remote.torch.utils.data.DataLoader:
            raise ValueError('unexpected original DataLoader binding')
        timing=Timing()
        original_loader=remote.DataLoader;original_snapshot=remote.cpu_snapshot;original_atomic=remote.atomic_pt
        remote.DataLoader=lambda *a,**kw:timing.loader(original_loader,*a,**kw)
        remote.cpu_snapshot=timing.measured_call('checkpoint_snapshot_wall_seconds',original_snapshot)
        remote.atomic_pt=timing.measured_call('checkpoint_persist_wall_seconds',original_atomic)
        try:learner.main()
        finally:
            wall=timing.finish()
            remote.DataLoader=original_loader;remote.cpu_snapshot=original_snapshot;remote.atomic_pt=original_atomic
        # After invocation wall is captured, check exact persisted cursor.
        # No optimizer or additional dataset reads occur here.
        cp=args.output/'current.pt';digest=sha(cp);old=read_checkpoint(cp,digest)
        receipt={**summarize(timing,wall,start_cursor,old['cursor']),'learner_code_sha256':LEARNER_SHA,'remote_code_sha256':REMOTE_SHA,'timing_code_sha256':sha(Path(__file__)),'authorization_sha256':args.authorization_sha256,'review_sha256':args.review_sha256,'source_checkpoint_sha256':args.resume_sha256,'final_checkpoint_sha256':digest,'start_cursor':start_cursor,'final_cursor':old['cursor'],'pending_validation':old['pending_validation'],'observational_only':True,'canonical_adoption_authorized':False}
        atomic_json(opt.timing_output,receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k!='rows'},indent=2))
        return 0 if receipt['timing_complete'] else 2
    finally:sys.argv=prev_argv

if __name__=='__main__':raise SystemExit(main())
