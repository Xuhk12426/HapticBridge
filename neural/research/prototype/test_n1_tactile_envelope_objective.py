"""Small numerical nonmusic fixtures; no actual model training."""
import unittest
import numpy as np
import torch
from on_demand_curriculum import Sample
from subband import Head
import train_expanded_curriculum as old
from n1_tactile_envelope_objective import envelope,tactile_terms,terms,base_loss,auxiliary_loss

class ObjectiveTests(unittest.TestCase):
    def test_zero_identity_and_silent_gradient(self):
        t=torch.zeros(1,2,480);t[:,0,:240]=.012;t[:,1,240:]=.016
        y=t.detach().clone().requires_grad_(True)
        v=tactile_terms(y,t,t)
        self.assertTrue(all(float(a)==0. for a in v))
        auxiliary_loss(v).backward();self.assertTrue(torch.equal(y.grad,torch.zeros_like(y)))
        z=torch.zeros_like(t,requires_grad=True)
        v=tactile_terms(z,t,t);auxiliary_loss(v).backward()
        self.assertGreater(float(v[0]),.9)
        self.assertTrue(torch.isfinite(z.grad).all());self.assertTrue(torch.count_nonzero(z.grad)==0)
        # Existing waveform supervision is live even if RMS at exact zero
        # has no gradient (don't claim auxiliary alone rescues silence).
        z.grad=None;((z-t).square().sum()).backward()
        self.assertGreater(float(z.grad.abs().sum()),0.)
        self.assertEqual(float(envelope(torch.zeros(1,2,240)).abs().max()),0.)
    def test_nuisance_and_direction(self):
        x=torch.ones(1,2,480)*.01
        y=(.3*x).requires_grad_();q=tactile_terms(y,torch.zeros_like(x),x)
        self.assertEqual(float(q[0]),0.);self.assertEqual(float(q[1]),0.)
        self.assertAlmostEqual(float(q[2]),.09,places=5);q[2].backward()
        self.assertTrue(torch.isfinite(y.grad).all());self.assertGreater(float(y.grad.abs().sum()),0.)
        t=x.clone();t[:,1]=0
        y=x.clone();y[:,0]=0
        self.assertGreater(float(tactile_terms(y,t,t)[0]),1.)
    def test_scored_temporal_direction(self):
        x=torch.zeros(1,2,720);x[:,:,240:480]=.01
        y=torch.zeros_like(x);y[:,:,480:]=.01
        rms,delta,n=tactile_terms(y,x,x)
        self.assertGreater(float(rms),0.);self.assertGreater(float(delta),float(rms))
    def test_original_terms_and_gradients_exact(self):
        torch.set_num_threads(1)
        torch.manual_seed(10)
        head=Head(8,1,phase=True,signed=True,frequency_layout="ordered")
        a=np.random.default_rng(5).normal(0,.01,(2,1680)).astype(np.float32)
        targets=np.zeros((3,*a.shape),np.float32);targets[2]=a
        s=Sample(a,targets,240,960,{})
        u=old.terms(head,s,"n1");g1=torch.autograd.grad(base_loss(u),tuple(head.parameters()))
        v,aux=terms(head,s);g2=torch.autograd.grad(base_loss(v),tuple(head.parameters()),retain_graph=True)
        self.assertTrue(all(torch.equal(a,b) for a,b in zip(u,v)))
        self.assertTrue(all(torch.equal(a,b) for a,b in zip(g1,g2)))
        g3=torch.autograd.grad(auxiliary_loss(aux),tuple(head.parameters()))
        self.assertTrue(all(torch.isfinite(g).all() for g in g3))
        self.assertGreater(sum(float(g.square().sum()) for g in g3),0.)
if __name__=="__main__":unittest.main()
