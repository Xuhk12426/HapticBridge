import unittest
import numpy as np
import torch
from preliminary_oracle_pairs import oracle,digital_metrics
from train_preliminary import SPAN

class OracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_identity_and_zero_observation(self):
        torch.manual_seed(91)
        x=torch.rand(1,2,SPAN)*.3-.15
        a,b=oracle(x,x)
        torch.testing.assert_close(a,x,atol=1e-6,rtol=1e-5)
        torch.testing.assert_close(b,x,atol=1e-6,rtol=1e-5)
        # Nonzero isolated effect exactly canceled by nuisance cannot be
        # reconstructed from observed zero by either bounded projection.
        a,b=oracle(torch.zeros_like(x),x)
        self.assertEqual(float(a.abs().max()),0.)
        self.assertEqual(float(b.abs().max()),0.)

    def test_identity_threshold_and_silence(self):
        clean=np.array([[0.,0.],[.02,.02],[10.,8.],[2.,3.]])
        quiet=np.array([False,False,True,True])
        result=digital_metrics(clean,clean,quiet)
        self.assertEqual(result['strict_active'],2)
        self.assertEqual(result['strict_quiet'],2)
        self.assertEqual(result['inactive_false_energy'],0.)
        silent=digital_metrics(np.zeros_like(clean),clean,quiet)
        self.assertEqual(silent['strict_active'],0)
        self.assertEqual(silent['strict_quiet'],0)

if __name__=='__main__':unittest.main()
