import unittest
import torch
from n3_source_supervision import source_time_loss

class SourceTimeSupervision(unittest.TestCase):
    def fixture(self):
        left=torch.zeros(1,2,960); right=left.clone()
        left[:,0,:]=.6
        right[:,1,480:720]=.015
        # Predeclared meaningful left reduction means actual aggregate
        # direction may change despite preserving each source's direction.
        left=left*.01
        full=left+right
        omitted=torch.stack((right,left),dim=1)
        return full,omitted
    def test_independently_justified_target_and_quiet(self):
        full,omit=self.fixture()
        self.assertEqual(float(source_time_loss(full,omit,full,omit)["loss"]),0)
        missing=omit[:,1]
        missing_omit=torch.stack((torch.zeros_like(missing),missing),dim=1)
        d=source_time_loss(missing,missing_omit,full,omit)
        self.assertGreater(float(d["per_source"]),.49)
        self.assertGreater(float(d["direction"]),0)
        self.assertGreater(float(source_time_loss(full*0,omit*0,full,omit)["loss"]),0)
    def test_wrong_side_and_timing(self):
        full,omit=self.fixture()
        self.assertGreater(float(source_time_loss(full.flip(1),omit.flip(2),full,omit)["direction"]),1)
        self.assertGreater(float(source_time_loss(full.roll(240,-1),omit.roll(240,-1),full,omit)["loss"]),0)
    def test_real_optimization(self):
        full,omit=self.fixture()
        # Both full and omit predictions derive from the same trainable gains.
        p=torch.nn.Parameter(torch.tensor([.5,.5]))
        opt=torch.optim.SGD([p],lr=.05)
        def loss():
            left=omit[:,1]*p[0]; right=omit[:,0]*p[1]
            return source_time_loss(left+right,torch.stack((right,left),1),full,omit)["loss"]
        initial=float(loss().detach())
        for _ in range(35):
            opt.zero_grad(); l=loss(); l.backward()
            self.assertTrue(torch.isfinite(p.grad).all())
            opt.step()
        self.assertLess(float(loss().detach()),initial*.1)
    def test_reject_nonfinite_and_alignment(self):
        full,omit=self.fixture()
        with self.assertRaises(ValueError): source_time_loss(full[:,:,:-1],omit,full,omit)
        with self.assertRaises(ValueError): source_time_loss(full,omit,full,omit,hop=0)
        full[0,0,0]=float("nan")
        with self.assertRaises(ValueError): source_time_loss(full,omit,full,omit)
if __name__=="__main__": unittest.main()
