"""Engineering checks; not actual source learning or qualification."""
import unittest
import numpy as np
import torch
from types import SimpleNamespace
from subband import Head
from n1_n2_poc import SoloStage
from causal_separator import full_sequence
from train_expanded_curriculum import predict,terms,metric,valid_pcm

class ExpandedTrainTests(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1)
    def model(self):
        torch.manual_seed(3)
        return Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    def test_exact_wola_variable_boundaries_and_sparse_score_edge(self):
        h=self.model();v=np.zeros((3,2,4800),dtype=np.float32)
        # Only scored support begins very close to score start. The actual
        # variable spectral path must count partial overlapping real frames.
        v[2,:,2400:2420]=.03
        s=SimpleNamespace(targets=v,mixture=v.sum(0),score_start=2400,score_stop=4080)
        x=torch.from_numpy(s.mixture[None])
        _,_,w=predict(h,x)
        torch.testing.assert_close(w,full_sequence(SoloStage(h,'n1'),x)[:,:2],rtol=0,atol=2e-6)
        l=terms(h,s,'n1');loss=l[0]+l[1]+20*l[2]
        self.assertTrue(torch.isfinite(loss).item());loss.backward()
        self.assertTrue(any(p.grad is not None and p.grad.abs().sum()>0 for p in h.parameters()))
    def test_silence_reference_false_activation(self):
        ref=np.zeros((4,2));base=ref.copy();candidate=ref.copy();candidate[1]=2
        wave=np.zeros((2,960))
        r=metric(ref,base,candidate,wave,0,960,'nuisance')
        self.assertEqual(r['active'],0);self.assertEqual(r['unsupported_active_blocks'],1)
        self.assertEqual(r['new_active_blocks'],1);self.assertNotEqual(r['candidate_energy'],0)
    def test_no_clipping_pcm(self):
        x=np.zeros((2,240),np.float32);self.assertTrue(valid_pcm(x));x[0,0]=1;self.assertFalse(valid_pcm(x))
if __name__=='__main__':unittest.main()
