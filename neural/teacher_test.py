"""Targeted teacher diagnostics; not production qualification."""
import unittest,torch,numpy as np
from teacher_tactile import Decoder
from teacher_learning_gate import summarize,compare
class TeacherTests(unittest.TestCase):
    def test_direct_output_bound_and_no_labels_in_inference(self):
        torch.set_num_threads(1);torch.manual_seed(5)
        m=Decoder().eval();z=torch.randn(1,57,132,69);o=torch.rand(1,160,36)
        with torch.inference_mode():r,p=m(z,o)
        self.assertEqual(tuple(r.shape),(1,3));self.assertEqual(tuple(p.shape),(1,160,36))
        self.assertTrue(torch.isfinite(p).all());self.assertTrue((p>=0).all());self.assertTrue((p<=o).all())
        with torch.inference_mode():_,q=m(z,torch.zeros_like(o))
        self.assertEqual(q.count_nonzero().item(),0)
    def test_offline_teacher_is_not_claimed_causal(self):
        torch.set_num_threads(1);torch.manual_seed(2)
        m=Decoder().eval();z=torch.randn(1,57,132,69);u=z.clone();u[...,35:]*=10;o=torch.rand(1,160,36)
        with torch.inference_mode():_,a=m(z,o);_,b=m(u,o)
        # Future-conditioned clip semantics and symmetric convolution change
        # earlier predictions. Expected in this offline research model only.
        self.assertGreater(float((a[:,:60]-b[:,:60]).abs().max()),1e-7)
    def test_relaxed_gate_rejects_energy_only(self):
        def record(kept=False):
            return dict(level=.1,amp=1.,cosine=.2,lag_ms=0,off_ratio=0.,kept=kept,background_energy=1.,baseline_background_energy=10.)
        r=dict(cases='x',rows=[record() for _ in range(10)])
        self.assertEqual(summarize(r)['all']['relaxed'],0)
        self.assertFalse(compare(r,r)['credible_learnability'])
        with self.assertRaises(ValueError):compare(r,dict(r,cases='y'))
if __name__=='__main__':unittest.main()
