"""Adversarial checks on the private two-band feasibility experiment."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch

from grip import EVIDENCE, FIXTURE, HOP, constrain, pcm, power, private_pcm, read, replay, split
from grip_fit import Grip, Window, describe, pilot_identity


class TestGrip(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(78)
        self.x = self.rng.uniform(-.9,.9,(HOP*40,2))
        self.g = self.rng.uniform(0,1,(40,2,2))

    def render(self,x,g):
        return private_pcm(x,split(x),g)

    def test_complementary_and_identity(self):
        np.testing.assert_allclose(split(self.x).sum(3).reshape(-1,2),self.x,atol=1e-15)
        np.testing.assert_array_equal(self.render(self.x,np.ones_like(self.g)),pcm(self.x))
        self.assertFalse(self.render(self.x,np.zeros_like(self.g)).any())

    def test_cut_cannot_mute_active_side(self):
        wave = np.full((HOP*2,2),.2)
        wave[HOP:,0] = 0
        out = self.render(wave,np.array([[[1.,0.],[1.,0.]]]*2))
        self.assertFalse(out[HOP:,0].any())
        self.assertTrue((out[HOP:,1]>6000).all())

    def test_no_gain_above_unity_after_rounding_allowance(self):
        out = self.render(self.x,self.g)/32768.
        rms = lambda x: np.sqrt(power(x.reshape(-1,HOP,2))/HOP)
        self.assertTrue((rms(out)<=rms(self.x)+.5/32768).all())
        for bad in (-.01,1.01,np.nan,np.inf):
            self.g[0,0,0] = bad
            with self.assertRaises(ValueError):
                self.render(self.x,self.g)

    def test_linked_fields_and_mirror(self):
        for sign in (-1,1):
            x = self.x.copy()
            x[:,1] = sign*x[:,0]
            tied = constrain(x.reshape(-1,HOP,2),self.g)
            np.testing.assert_array_equal(tied[:,0],tied[:,1])
        np.testing.assert_array_equal(self.render(self.x,self.g)[:,::-1],
                                      self.render(self.x[:,::-1],self.g[:,::-1]))
        model = Window(Grip().eval())
        x = torch.from_numpy(describe(self.x))
        torch.testing.assert_close(model(x.flip(0)),model(x).flip(0))

    def test_no_future_hops(self):
        x = self.x.copy()
        n = 24
        x[n*HOP:] = 0
        net = Grip().eval()
        five_ms = lambda w: net(torch.from_numpy(describe(w))).sigmoid()[:,:n]
        torch.testing.assert_close(five_ms(self.x),five_ms(x),rtol=0,atol=0)
        np.testing.assert_array_equal(self.render(x,self.g)[:n*HOP],self.render(self.x,self.g)[:n*HOP])

    def test_pins_and_refuse_test(self):
        left,right = [read(EVIDENCE/v/'fixture.json') for v in ('matched','same')]
        for key in ('segments','reference','profile'):
            self.assertEqual(left[key],right[key])
        self.assertEqual(left['pcm'][1],right['pcm'][1])
        self.assertNotEqual(left['pcm'][0],right['pcm'][0])
        for key in ('split','profile'):
            with self.assertRaises(ValueError):
                replay(None,dict(read(FIXTURE),**{key:'test'}),None,'oracle')

    def test_relocated_pilot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'manifest.jsonl'
            def identity(file,split):
                path.write_text(json.dumps(dict(path=file,split=split)))
                return pilot_identity(path)
            self.assertEqual(identity('a','train'),identity('b','train'))
            self.assertNotEqual(identity('a','train'),identity('a','test'))


if __name__=='__main__':
    unittest.main()
