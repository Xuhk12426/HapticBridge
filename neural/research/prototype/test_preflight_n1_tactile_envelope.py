import unittest
import numpy as np
from on_demand_curriculum import Sample
from preflight_n1_tactile_envelope import counterfactuals,calibrate
from train_expanded_curriculum import valid_pcm
class PreflightTests(unittest.TestCase):
    def test_orthogonal_fixture_and_single_grip(self):
        x=np.random.default_rng(3).normal(0,.03,(2,1680)).astype(np.float32)
        t=np.zeros((3,2,1680),np.float32);t[2]=x
        a,m=counterfactuals(Sample(x,t,240,960,{}))
        self.assertTrue(all(valid_pcm(y) for y in a.values()))
        self.assertAlmostEqual(m["orthogonal_clean_projection"],1.,places=6)
        self.assertLessEqual(m["orthogonal_relative_l2"],.100001)
        self.assertTrue(np.array_equal(a["left_grip_attenuate"][1],x[1]))
        self.assertTrue(np.array_equal(a["right_grip_attenuate"][0],x[0]))
    def test_mixed_dx_leak_targets(self):
        fx=np.random.default_rng(4).normal(0,.03,(2,1680)).astype(np.float32)
        dx=np.random.default_rng(6).normal(0,.01,(2,1680)).astype(np.float32)
        t=np.zeros((3,2,1680),np.float32);t[0]=dx;t[2]=fx
        a,m=counterfactuals(Sample(t.sum(0),t,240,960,{}))
        self.assertTrue(np.array_equal(a["identity"],fx))
        self.assertTrue(np.array_equal(a["mixed_dx_leak_quarter"],fx+.25*dx))
        self.assertTrue(np.array_equal(a["mixed_dx_leak_half"],fx+.5*dx))
    def test_absent_and_calibration(self):
        x=np.ones((2,1680),np.float32)*.01;t=np.zeros((3,2,1680),np.float32);t[0]=x
        a,m=counterfactuals(Sample(x,t,240,960,{}))
        self.assertFalse(a["identity"].any());self.assertTrue(np.array_equal(a["nuisance_leak_half"],.5*x))
        z=calibrate([{"role":"speech","base_grad":1.,"aux_grad":8.},
          {"role":"effects","base_grad":4.,"aux_grad":2.}],[{"base_grad":2.,"aux_grad":5.}])
        self.assertTrue(z["pass"]);self.assertLessEqual(z["scaled_role_medians"]["speech"],.25)
if __name__=="__main__":unittest.main()
