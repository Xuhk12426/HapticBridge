"""Numerical own-component checks; actual native renderer verification separate."""
import unittest
import numpy as np
import torch
from broad_route_margin_loss import BroadRouteObservation, clean_ordinary_labels, threshold_components


class BroadMarginTests(unittest.TestCase):
    def test_causal_covariance_swap_and_finite_gradient(self):
        n=3*240
        x=torch.zeros((1,2,n),dtype=torch.float64)
        x[0,0,10]=.13
        x[0,1,245]=-.04
        x[0,0,510]=-.1
        x.requires_grad_(True)
        obs=BroadRouteObservation(n)
        fields,lev=obs(x)
        swapped,ls=obs(x.flip(1))
        self.assertTrue(torch.allclose(fields[...,:2],swapped[...,:2].flip(-1),atol=1e-12,rtol=0))
        self.assertTrue(torch.allclose(fields[...,4],-swapped[...,4],atol=1e-12,rtol=0))
        self.assertTrue(torch.allclose(fields[...,5],swapped[...,5],atol=1e-12,rtol=0))
        self.assertTrue(torch.allclose(lev,ls,atol=1e-12,rtol=0))
        x2=x.detach().clone();x2[:,:,480:]*=2
        f2,l2=obs(x2)
        self.assertTrue(torch.allclose(fields[:,:2],f2[:,:2],atol=1e-12,rtol=0))
        self.assertTrue(torch.allclose(lev[:,:2],l2[:,:2],atol=1e-12,rtol=0))
        self.assertTrue(torch.isfinite(torch.autograd.grad(lev.sum(),x)[0]).all())

    def test_clean_masks_exclude_unsupported_and_silent(self):
        # Native clean observer semantics: coherent low Engine, body Impact,
        # then all-silent target. Third hop opposite fine evidence excludes
        # ordinary local branch despite broad low level.
        f=np.zeros((1,3,18,7),dtype=np.float64)
        f[0,0,0,:2]=.01
        f[0,0,0,5]=1
        f[0,0,1,:2]=.02
        f[0,0,1,5]=1
        f[0,0,1,6]=.02
        f[0,2,0,:2]=.02
        f[0,2,0,5]=0
        f[0,2,0,4]=.9
        f[0,2,4,0]=.02
        f[0,2,4,4]=-1
        f[0,2,5,1]=.02
        f[0,2,5,4]=1
        pos,neg,_,ordinary=clean_ordinary_labels(f)
        self.assertEqual(pos[0,0].tolist(),[True,True])
        self.assertEqual(neg[0,1].tolist(),[True,True])
        self.assertFalse(ordinary[0,2,0])

    def test_threshold_direction_and_dead_zone(self):
        p=torch.tensor([[[.004,.012,0.,0.]]],dtype=torch.float64,requires_grad=True)
        pos=np.array([[[True,False]]]);neg=~pos
        losses=threshold_components(p,pos,neg)
        self.assertAlmostEqual(float(losses["missed_cross"].detach()),.5)
        self.assertAlmostEqual(float(losses["false_cross"].detach()),.5)
        g=torch.autograd.grad(sum(losses.values()),p)[0]
        self.assertLess(float(g[0,0,0]),0)
        self.assertGreater(float(g[0,0,1]),0)
        z=torch.zeros((1,2,240),dtype=torch.float64,requires_grad=True)
        _,lev=BroadRouteObservation(240)(z)
        missed=threshold_components(lev,np.array([[[True,False]]]),np.zeros_like(pos))
        self.assertEqual(float(missed["missed_cross"].detach()),1.)
        g=torch.autograd.grad(sum(missed.values()),z)[0]
        self.assertTrue(torch.isfinite(g).all())
        self.assertEqual(float(g.abs().sum()),0.)


if __name__=="__main__":
    unittest.main()
