import unittest
import numpy as np
from texture_experiment import metric, sensor_target

class TextureTests(unittest.TestCase):
    def test_constant_silence_never_valid_correlation(self):
        v=np.full(19,np.log(1e-10))
        self.assertIsNone(metric(v,np.arange(19.),False)["corr"])
    def test_irregular_weighted_sensor_and_partial(self):
        t=np.array([0,100000,300000,700000,1000000,1300000,1700000,2000000],dtype=np.int64)
        a=np.zeros((len(t),3));a[:,0]=np.arange(len(t))
        # Interval [100000, 1700000) has exactly these dwell times.
        w=np.diff(t[1:7]);v=a[1:6,0]
        expected=np.log(np.average((v-np.average(v,weights=w))**2,weights=w))
        self.assertAlmostEqual(sensor_target(t,a,100000,1700000),expected)
        self.assertTrue(np.isnan(sensor_target(t,a,-1,1700000)))
        self.assertTrue(np.isnan(sensor_target(t,a,100000,2100000)))
    def test_reject_overlong_timestamp_gap(self):
        t=np.arange(10,dtype=np.int64)*3000000
        a=np.zeros((10,3));a[:,0]=np.arange(10)
        self.assertTrue(np.isnan(sensor_target(t,a,0,27000000)))
if __name__=="__main__":unittest.main()
