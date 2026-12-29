import unittest
import torch
import numpy as np
from teacher_basic_fit import bounds, distance, features, FR, CLIP, SCALE, side_state
from teacher_phase_source import PhaseTeacher, observe_levels, observe_rise, filter_response, CENTERS

class BasicLearnabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2)

    def test_bounded_rise_not_mixture_flux(self):
        t=torch.zeros(1,FR,36);o=t.clone()
        t[...,0]=.03;t[...,18]=.02;o[...,0]=.015;o[...,18]=.0001
        p=bounds(t,o)
        self.assertAlmostEqual(float(p[0,0,0]),.015)
        self.assertAlmostEqual(float(p[0,0,18]),.01)
        self.assertTrue(torch.all(p[...,18:]<=p[...,:18]))

    def test_waveform_retains_information_magnitude_loses(self):
        v=torch.randn(1,CLIP)*.02;o=torch.zeros(1,FR,36)
        # Polarity is intentionally not a tactile target; this verifies the
        # representation distinction, not a need for absolute polarity.
        self.assertTrue(torch.allclose(features(v,o,'magnitude'),features(-v,o,'magnitude')))
        for mode in ('complex','waveform'):
            self.assertGreater(float((features(v,o,mode)-features(-v,o,mode)).abs().mean()),.1)

    def test_kernel_distance_symmetry(self):
        x=torch.randn(8,5,dtype=torch.float64)
        d=distance(x,x)
        self.assertTrue(torch.allclose(d,d.T))
        self.assertLess(float(d.diag().abs().max()),1e-12)

    def test_source_identity_and_finite_gradients(self):
        model=PhaseTeacher(64)
        x=torch.randn(1,CLIP)*.02
        y=model(x)
        self.assertLess(float((y-x).abs().max()),2e-7)
        y.square().mean().backward()
        self.assertTrue(all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters()))

    def test_observer_matches_causal_recurrence(self):
        # Independent direct recurrence identical to C# Band.Step, no FFT.
        x=np.random.default_rng(12).normal(0,.03,CLIP)
        rr=[]
        import math
        for i,hz in enumerate(CENTERS):
            alpha=math.sin(math.tau*hz/48000)/(2*(1 if i<4 else 2.4))
            beta=2*math.cos(math.tau*hz/48000);a=b=0.;z=[]
            for v in x:
                y=(alpha*v+a)/(1+alpha);a=beta*y+b;b=-alpha*v-(1-alpha)*y;z.append(y)
            rr.append(np.sqrt(np.square(np.reshape(z,(FR,240))).sum(-1)/480))
        expected=np.stack(rr,axis=-1)
        level=observe_levels(torch.tensor(x[None]),filter_response(torch.float64))
        self.assertLess(float(np.abs(level.numpy()[0]-expected).max()),1e-10)
        self.assertTrue(torch.all(observe_rise(level)>=0))

if __name__=='__main__':unittest.main()
