"""Scoped numerical recurrence/gradient fixtures, not game/renderer qualification."""
import math
import unittest
import torch

from n1_renderer_observation_loss import RendererObservation,CENTERS,Q,BLOCK,calibrated_scales,components
from n1_privileged_observation_opt import FreeMask,R


class ObservationTests(unittest.TestCase):
    def test_exact_finite_causal_recurrence(self):
        n=3*BLOCK; x=torch.zeros((1,2,n),dtype=torch.float64)
        x[0,0,21]=.125; x[0,1,200]=-.0625; x[0,1,560]=.03125
        x.requires_grad_(True)
        model=RendererObservation(n);got=model(x)
        expected=torch.zeros_like(got.detach())
        for k,(hz,q) in enumerate(zip(CENTERS,Q)):
            a=[0.,0.];b=[0.,0.];avg=[0.,0.,0.]
            alpha=math.sin(math.tau*hz/48000)/(2*q);beta=2*math.cos(math.tau*hz/48000)
            for h in range(n//BLOCK):
                power=[0.,0.]
                for t in range(h*BLOCK,(h+1)*BLOCK):
                    for side in range(2):
                        v=float(x.detach()[0,side,t]);y=(alpha*v+a[side])/(1+alpha)
                        a[side]=beta*y+b[side];b[side]=-alpha*v-(1-alpha)*y;power[side]+=y*y
                e=[math.sqrt(v/480.) for v in (power[0],power[1],sum(power))]
                flux=[max(0,e[i]-avg[i]) for i in range(3)]
                for i in range(3):avg[i]+=(.6 if e[i]>avg[i] else .08)*(e[i]-avg[i])
                expected[0,h,k]=torch.tensor(e[:2]+flux,dtype=torch.float64)
        self.assertLess(float((expected-got.detach()).abs().max()),1e-12)
        z=x.detach().clone();z[:,:,2*BLOCK:]*=2
        self.assertLess(float((model(z)[:,:2]-got.detach()[:,:2]).abs().max()),1e-12)
        self.assertTrue(bool(torch.isfinite(torch.autograd.grad(got.square().sum(),x)[0]).all()))

    def test_finite_zero_gradient_and_train_pooled_scales(self):
        m=RendererObservation(BLOCK)
        z=torch.zeros((1,2,BLOCK),dtype=torch.float64,requires_grad=True)
        q=z.detach().clone();q[:,:,12]=.25
        target=m(q).detach();scales=calibrated_scales(target,0)
        terms=components(m(z),target,0,scales)
        g=torch.autograd.grad(sum(terms.values()),z)[0]
        self.assertTrue(bool(torch.isfinite(g).all()))
        self.assertTrue(torch.equal(g,torch.zeros_like(g)))
        # Exact silence has no informative local RMS gradient; target scale
        # still meaningful and positive instead of per-source divide by zero.
        self.assertTrue(all(v>0 for v in scales.values()))
        self.assertTrue(all(float(v.detach())>0 for v in terms.values()))

    def test_mask_box_shared_nyquist_and_imaginary_edges(self):
        shape=(1,3,2,7)
        m=FreeMask(torch.complex(torch.zeros(shape),torch.zeros(shape)))
        with torch.no_grad():
            m.real[:]=3.;m.imag[:]=-2.
        m.project_();m.validate();v=m()
        self.assertTrue(torch.equal(v.real[...,-1],v.real[...,-2]))
        self.assertTrue(torch.equal(v.imag[...,0],torch.zeros_like(v.imag[...,0])))
        self.assertTrue(torch.equal(v.imag[...,-1],torch.zeros_like(v.imag[...,-1])))
        self.assertEqual(float(v.real.detach().max()),1+R)
        self.assertEqual(float(v.imag.detach().min()),-R)
        loss=(v.real+v.imag).square().sum()
        gs=torch.autograd.grad(loss,tuple(m.parameters()))
        self.assertTrue(all(bool(torch.isfinite(g).all()) for g in gs))


if __name__=='__main__': unittest.main()
