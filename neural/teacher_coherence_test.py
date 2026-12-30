import unittest
import torch

from teacher_coherence import Separator, HOP, objective, infer, CLIP, batch


class CoherenceTest(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(2)
        torch.manual_seed(9)
        self.model = Separator().eval()

    @torch.no_grad()
    def test_no_fabricated_bins_and_sign_invariance(self):
        x = torch.randn(1,HOP*40)*.02
        z = self.model.analyse(x)
        q = self.model(z)
        self.assertTrue((q.abs()<=z.abs()+1e-6).all())
        self.assertTrue(((z-q).abs()<=z.abs()+1e-6).all())
        torch.testing.assert_close(self.model(-z),-q)
        self.assertEqual(self.model.bands.numel(),481)
        self.assertTrue(torch.all(self.model.size>0))
        self.assertEqual(self.model(torch.zeros_like(z)).abs().max().item(),0.)

    def test_companion_cannot_affect_estimate(self):
        x = torch.zeros((2,CLIP,2))
        x[:,:,0] = torch.randn(2,CLIP)*.01
        joined = infer(self.model,x)
        single = infer(self.model,x[:1])
        self.assertEqual(joined[:,:,1].count_nonzero().item(),0)
        torch.testing.assert_close(joined[:1],single,atol=2e-7,rtol=2e-5)

    def test_signed_source_intervention(self):
        pool = torch.randn(2,4,CLIP)*.03
        x,effect = batch(pool,1)
        torch.testing.assert_close(x[:1]-x[1:],effect)
        loss = objective(self.model,x,effect)
        loss.backward()
        self.assertTrue(torch.isfinite(loss))
        for p in self.model.parameters():
            self.assertTrue(torch.isfinite(p.grad).all())

    def test_local_targets_and_correction(self):
        from teacher_coherence import feasible, intervention
        x = torch.randn(2,HOP*40)*.02
        z = self.model.analyse(x)
        torch.testing.assert_close(feasible(self.model,z,z),torch.ones_like(self.model.pool(z)))
        torch.testing.assert_close(feasible(self.model,z,z*0),torch.zeros_like(self.model.pool(z)))
        loss = intervention(self.model,x,x[:1]-x[1:])
        loss.backward()
        self.assertTrue(torch.isfinite(loss))
        self.assertTrue(all(torch.isfinite(p.grad).all() for p in self.model.parameters()))
