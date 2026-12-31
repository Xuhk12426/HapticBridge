import unittest
import torch
from train_preliminary import SPAN,CONTEXT,SCORE
from preliminary_gram_retention import gram_retention

class GramRetentionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_joint_projection_correlated_sources(self):
        t=torch.arange(SPAN)/48000
        f=(.014*torch.sin(2*torch.pi*400*t))[None,None].repeat(1,2,1)
        d=(.03*torch.sin(2*torch.pi*400*t)+.04*torch.cos(2*torch.pi*500*t))[None,None].repeat(1,2,1)
        y=torch.stack((d,torch.zeros_like(f),f),dim=1)
        ideal=y.clone();loss,s=gram_retention(ideal,y)
        self.assertLess(float(loss),1e-4);self.assertEqual(s['valid_windows'],10)
        self.assertAlmostEqual(s['mean_alpha'],1.,places=5);self.assertAlmostEqual(s['mean_abs_beta'],0.,places=5)
        pred=ideal.clone();pred[:,2]=.5*f+.2*d;pred.requires_grad_(True)
        loss,s=gram_retention(pred,y)
        self.assertGreater(float(loss.detach()),.1)
        self.assertAlmostEqual(s['mean_alpha'],.5,places=5);self.assertAlmostEqual(s['mean_abs_beta'],.2,places=5)
        loss.backward();self.assertTrue(torch.isfinite(pred.grad).all());self.assertGreater(float(pred.grad.norm()),0.)

    def test_absent_or_collinear_safe(self):
        f=torch.full((1,2,SPAN),.02);y=torch.stack((2*f,torch.zeros_like(f),f),dim=1)
        p=y.clone().requires_grad_(True);v,s=gram_retention(p,y)
        self.assertEqual(s['valid_windows'],0);self.assertEqual(float(v.detach()),0.)
        v.backward();self.assertTrue(torch.isfinite(p.grad).all())
        y[:,2]=0;p=y.clone().requires_grad_(True);v,s=gram_retention(p,y)
        self.assertEqual(s['valid_windows'],0);v.backward();self.assertTrue(torch.isfinite(p.grad).all())

if __name__=='__main__':unittest.main()
