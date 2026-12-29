import unittest
import torch
from teacher_curriculum import bounds,decode,absolute_decode,absolute_loss,logit_loss,paired_retention,Direct,Absolute,acoustic,LENGTH
class TeacherCurriculumTests(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1)
    def test_clean_transient_survives_mixture_flux_cap(self):
        o=torch.zeros(1,160,36);o[...,:18]=.03;o[...,18:]=.0001
        t=torch.zeros_like(o);t[...,:18]=.006;t[...,18:]=.004
        b=bounds(t,o)
        self.assertTrue(torch.allclose(t,b))
        self.assertGreater(b[...,18:].max().item(),o[...,18:].max().item())
        q=torch.cat((torch.logit(t[...,:18]/o[...,:18]),torch.logit(t[...,18:]/t[...,:18])),-1)
        self.assertTrue(torch.allclose(decode(q,o),t))
    def test_absolute_bounds_and_exact_target(self):
        o=torch.rand(2,160,36)*.01;t=bounds(torch.rand_like(o)*.008,o)
        q=torch.log(t.clamp_min(1e-6))+5
        p=absolute_decode(q,o)
        self.assertTrue(torch.all(p[...,:18]<=o[...,:18]))
        self.assertTrue(torch.all(p[...,18:]<=p[...,:18]))
        self.assertTrue(torch.allclose(p,t,atol=1.1e-6))
    def test_quiet_event_gradient_when_silent(self):
        o=torch.full((1,160,36),.02);t=torch.zeros_like(o);t[:,40:60,:18]=.001;t[:,40:60,18:]=.0004
        q=torch.full_like(o,-7,requires_grad=True);loss=absolute_loss(q,t,o)
        loss.backward()
        self.assertTrue(torch.isfinite(q.grad).all())
        self.assertLess(q.grad[:,40:60,:18].mean().item(),0)
        z=torch.zeros_like(t)
        self.assertGreater(paired_retention(z,z,t,o).item(),0)
        self.assertEqual(paired_retention(t,z,t,o).item(),0)
    def test_full_spectrum_and_future_context(self):
        x=torch.zeros(1,LENGTH);n=torch.arange(4800)/48000
        x[:,LENGTH//2:LENGTH//2+4800]=torch.sin(2*torch.pi*18000*n)
        a=acoustic(x);self.assertEqual(a.shape,(1,320,296));self.assertGreater(a.abs().max().item(),0)
        model=Absolute().eval();o=torch.ones(1,160,36)*.1
        with torch.no_grad():
            p,_=model(a,o);q,_=model(acoustic(torch.zeros_like(x)),o)
        self.assertTrue(torch.isfinite(p).all());self.assertGreater((p[:,:70]-q[:,:70]).abs().max().item(),0)
if __name__=='__main__':unittest.main()
