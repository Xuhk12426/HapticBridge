"""Synthetic loader instrumentation tests; no real data/CUDA/training."""
import unittest
import torch
from torch.utils.data import Dataset,Subset,DataLoader
from time_cuda_learner_interval import Timing,summarize

class Tiny(Dataset):
    def __init__(self):self.reads=[]
    def __len__(self):return 6
    def __getitem__(self,i):
        self.reads.append(i)
        return torch.tensor([i,2*i],dtype=torch.float32),torch.tensor([3*i],dtype=torch.float32)
    @property
    def scene_cache_stats(self):
        return {'hits':0,'misses':len(self.reads),'evictions':0,'current_bytes':0,'peak_bytes':0,'capacity_bytes':128}

class TimingTests(unittest.TestCase):
    def test_actual_serial_order_exact_and_no_extra_fetch(self):
        indices=[4,1,0,5,2,3];base=Tiny();wrapped=Tiny()
        kw={'batch_size':2,'shuffle':False,'num_workers':0,'generator':torch.Generator().manual_seed(42)}
        original=iter(DataLoader(Subset(base,indices),**kw));t=Timing()
        instrumented=iter(t.loader(DataLoader,Subset(wrapped,indices),**kw))
        for _ in range(2):
            original_batch=next(original);instrumented_batch=next(instrumented)
            for a,b in zip(original_batch,instrumented_batch):
                self.assertEqual(a.numpy().tobytes(),b.numpy().tobytes())
        wall=t.finish();receipt=summarize(t,wall,1400,1402)
        self.assertEqual(base.reads,wrapped.reads)
        self.assertEqual(wrapped.reads,indices[:4])
        self.assertEqual([r['indices'] for r in receipt['rows']],[indices[:2],indices[2:4]])
        self.assertEqual(receipt['cache_delta']['misses'],4)
        self.assertTrue(receipt['timing_complete']);self.assertEqual(receipt['persisted_optimizer_updates'],2)
    def test_exact_object_identity_and_checkpoint_timing(self):
        data=Subset(Tiny(),[2,3]);batch=(object(),object());calls=[]
        class One:
            def __iter__(self):calls.append('iter');return self
            def __next__(self):calls.append('next');return batch
        t=Timing();it=iter(t.loader(lambda *a,**k:One(),data,batch_size=2,shuffle=False,num_workers=0))
        self.assertIs(next(it),batch)
        self.assertEqual(calls,['iter','next'])
        marker=object()
        self.assertIs(t.measured_call('checkpoint_snapshot_wall_seconds',lambda:marker)(),marker)
        self.assertIs(t.measured_call('checkpoint_persist_wall_seconds',lambda:marker)(),marker)
        receipt=summarize(t,t.finish(),1400,1401)
        self.assertEqual(calls,['iter','next'])
        self.assertGreaterEqual(receipt['checkpoint_snapshot_total_seconds'],0)
        self.assertGreaterEqual(receipt['checkpoint_persist_total_seconds'],0)
    def test_host_guard_unconsumed_batch_marked_and_incompatible_loader_rejected(self):
        t=Timing();data=Subset(Tiny(),[1,2])
        it=iter(t.loader(DataLoader,data,batch_size=2,shuffle=False,num_workers=0));next(it)
        r=summarize(t,t.finish(),1400,1400)
        self.assertTrue(r['timing_complete']);self.assertFalse(r['rows'][0]['completed_optimizer_update'])
        with self.assertRaises(ValueError):t.loader(DataLoader,data,batch_size=4,shuffle=False,num_workers=0)
if __name__=='__main__':unittest.main()
