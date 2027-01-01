import unittest
import torch
from subband import Head
from train_n1_gain_diversity import analysis,scored_objective
from train_n1_waveform_fork import (SPAN,class_mean,loss_terms)
from n1_gradient_competition import per_example,objective_probe,stats,combine

class GradientCompetitionTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1);torch.manual_seed(17021)
        self.h=Head(4,1,phase=True,signed=True,frequency_layout='ordered')
        self.x=torch.randn(4,2,SPAN)*.015
        self.z=torch.cat([analysis(x.numpy()) for x in self.x]);self.labels=[True,False,True,False]

    def test_actual_loss_and_composite_derivatives(self):
        probe=objective_probe(self.h,self.z,self.x,self.labels)
        p=tuple(self.h.parameters());direct=[]
        for i in (0,2):
            v,r=per_example(self.h,self.z[i:i+2],self.x[i:i+2],self.labels[i:i+2])
            ref=loss_terms(self.h,self.z[i:i+2],self.x[i:i+2],self.labels[i:i+2])
            for q,t in zip(v,ref):torch.testing.assert_close(class_mean(q,self.labels[i:i+2]),t)
            a,b,c=ref;direct.append(torch.autograd.grad(.5*(a+b+20*c),p))
        g=combine((1.,direct[0]),(1.,direct[1]));norm=stats(g,g)['norm_a']
        # The independently assembled corrected direction is b in all pair stats.
        self.assertAlmostEqual(probe['directions']['dx_spectral_vs_corrected_direction']['all']['norm_b'],norm,places=6)
        self.assertTrue(all(x.grad is None for x in p))

    def test_opposing_and_zero_gradient(self):
        a=(torch.tensor([1.,2.]),);b=(torch.tensor([-1.,-2.]),)
        s=stats(a,b);self.assertAlmostEqual(s['cosine'],-1.);self.assertEqual(s['first_order_derivative_along_negative_b'],5.)
        self.assertIsNone(stats(a,(torch.zeros(2),))['cosine'])
