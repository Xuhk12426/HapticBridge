"""Focused falsification of hop-limited clean-informed references."""
import unittest
import numpy as np
from attainable import METHODS, HOP, power, project, measure, summary
from mix import pcm


class Projections(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(902)
        self.x,self.t = rng.uniform(-.55,.55,(2,14,HOP,2))

    def test_identity_and_rejection(self):
        for name in METHODS:
            y,_ = project(self.x,self.x,name)
            np.testing.assert_array_equal(pcm(y),pcm(self.x))
            z,_ = project(self.x,0*self.x,name)
            if name!='v2':
                self.assertFalse(z.any())

    def test_no_future_hops(self):
        for name in METHODS:
            y,_ = project(self.x,self.t,name)
            a,b = self.x.copy(),self.t.copy()
            a[6:] = b[6:] = 0
            z,_ = project(a,b,name)
            np.testing.assert_array_equal(y[:6],z[:6])

    def test_energy_and_mirror(self):
        for name in METHODS:
            y,c = project(self.x,self.t,name)
            self.assertTrue((power(y)<=power(self.x)+1e-10).all())
            z,_ = project(self.x[:,:,::-1],self.t[:,:,::-1],name)
            np.testing.assert_allclose(y,z[:,:,::-1],atol=1e-12)
            if c is not None:
                self.assertTrue(((c>=0)&(c<=1)).all())

    def test_exact_cancellation_and_unobserved_grip(self):
        self.x[:7] = 0
        self.x[:,:,1] = 0
        for name in METHODS:
            y,c = project(self.x,self.t,name)
            self.assertFalse(y[:7].any())
            self.assertFalse(y[:,:,1].any())
            if c is not None:
                self.assertFalse(c[:7].any())

    def test_attack_localization(self):
        self.t[:] = 0
        self.t[:,48:96] = self.x[:,48:96]
        attack,_ = project(self.x,self.t,'attack')
        np.testing.assert_array_equal(attack,self.t)
        activity,_ = project(self.x,self.t,'activity')
        self.assertTrue(activity[:,:48].any())

    def test_unrepresentable_same_band_components(self):
        # Two bins in one group. A single complex coefficient cannot
        # retain only one equal-level component without residual error.
        t = np.arange(HOP)*(2*np.pi/HOP)
        a,b = [np.sin(k*t)[None,:,None]*np.ones((1,1,2))*.2 for k in (4,5)]
        y,_ = project(a+b,a,'phase')
        np.testing.assert_allclose(y,.5*(a+b),atol=1e-12)

    def test_unmeasurable_antiphase_retained(self):
        env = {k:np.zeros((2,100,2)) for k in ('clean','v2')}
        cases = [dict(mode='anti',onsets=[],level=.125,excluded='no measurable onset')]
        stats = summary(measure(env,cases,'anti'))['v2']['anti']
        self.assertEqual((stats['excluded'],stats['events']),(1,0))

    def test_hybrid_is_locally_bounded(self):
        y,_ = project(self.x,self.t,'hybrid')
        local = lambda x: power(x.reshape(-1,HOP//5,2))
        self.assertTrue((local(y)<=np.minimum(local(self.x),local(self.t))+1e-11).all())

    def test_invalid_values(self):
        self.x[0,0,0] = np.nan
        for name in METHODS:
            with self.assertRaises(ValueError):
                project(self.x,self.t,name)


if __name__=='__main__':
    unittest.main()
