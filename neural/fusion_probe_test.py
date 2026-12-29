import unittest
import numpy as np
import torch
from teacher_fusion_probe import FusionHead
from final_mixture_eval import directional_metrics,observable_direction
from teacher_learning_gate import credible_summary

class FusionAndDirection(unittest.TestCase):
    def test_equal_capacity_control_ignores_terminal(self):
        torch.set_num_threads(1);torch.manual_seed(12)
        a=torch.randn(2,8,18,192);b=torch.randn_like(a)
        o=torch.rand(2,2,8,18,2);o[...,1]=torch.minimum(o[...,1],o[...,0])
        s=torch.randn(2,2)
        stat=(torch.zeros(192),torch.ones(192),torch.zeros(192),torch.ones(192),torch.zeros(2),torch.ones(2))
        model=FusionHead()
        x=model(a,b,o,s,stat,'duplicate-early');y=model(a,b*30,o,s,stat,'duplicate-early')
        torch.testing.assert_close(x,y,rtol=0,atol=0)
        u=model(a,b,o,s,stat,'dual-stage');v=model(a,b*30,o,s,stat,'dual-stage')
        self.assertGreater(float((u-v).abs().max()),1e-5)
        self.assertTrue(torch.isfinite(u).all());self.assertTrue((u[...,0]<=o[...,0]).all())
        self.assertTrue((u[...,1]<=u[...,0]).all())
        self.assertEqual(float(model(a,b,torch.zeros_like(o),s,stat,'dual-stage').abs().sum()),0.)

    def test_low_amplitude_direction_cannot_earn_observable_credit(self):
        ref=np.array([[100.,0.],[0.,80.]])
        tiny=np.array([[1.,0.],[0.,1.]])
        q=directional_metrics(ref,tiny,np.zeros_like(ref));r=observable_direction(ref,tiny,np.zeros_like(ref))
        self.assertEqual(q['direction_correct'],2);self.assertEqual(r['correct'],0)
        true=observable_direction(ref,ref,np.zeros_like(ref))
        self.assertEqual(true['correct'],2)
        self.assertEqual(true['opposite_error_relative'],0.)
        moving=np.array([[100.,5.],[2.,80.]])
        wrong=np.array([[100.,20.],[50.,80.]])
        self.assertGreater(observable_direction(moving,wrong,np.zeros_like(moving))['opposite_error_relative'],.1)

    def test_observable_gate_nonregression(self):
        old={'all':dict(n=20,strict=3,relaxed=4,attenuation_db=0),'quiet':dict(n=10,strict=1,relaxed=2)}
        new={'all':dict(n=20,strict=7,relaxed=8,attenuation_db=8,observable_direction_accuracy=.4,baseline_observable_direction_accuracy=.8),'quiet':dict(n=10,strict=3,relaxed=5)}
        self.assertFalse(credible_summary(old,new))
        new['all']['observable_direction_accuracy']=.8
        self.assertTrue(credible_summary(old,new))

if __name__=='__main__':unittest.main()
