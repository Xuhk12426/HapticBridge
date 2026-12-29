import unittest
import torch
from teacher_direct_residual import Residual,decode
from teacher_random_readout import hid
from teacher_basic_fit import bounds,FR

class ReadoutTests(unittest.TestCase):
    def test_residual_identity_and_bounded_decode(self):
        torch.set_num_threads(1);torch.manual_seed(713)
        net=Residual(50,64)
        a=torch.randn(2,FR,50);b=torch.rand(2,FR,36)
        self.assertTrue(torch.equal(net(a,b),b))
        o=torch.rand(2,FR,36)*.01
        p=decode(net(a,b),o)
        self.assertTrue(torch.all(p[...,:18]<=o[...,:18]))
        self.assertTrue(torch.all(p[...,18:]<=p[...,:18]))
    def test_closed_form_hidden_readout_can_fit_without_gradient_training(self):
        torch.manual_seed(22)
        a=torch.randn(15,10,dtype=torch.float64);proj=torch.randn(10,20,dtype=torch.float64);bias=torch.randn(20,dtype=torch.float64)
        f=hid(a,proj,bias);y=torch.rand(15,6,dtype=torch.float64)
        kernel=f@f.T;kernel.diagonal().add_(1e-9)
        beta=f.T@torch.cholesky_solve(y,torch.linalg.cholesky(kernel))
        self.assertLess(float((f@beta-y).abs().max()),1e-5)

if __name__=='__main__':unittest.main()
