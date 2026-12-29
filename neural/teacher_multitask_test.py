import unittest,torch
from teacher_curriculum import Absolute
from teacher_multitask import Rich,spectral_loss,magnitude
class RichTeacherTest(unittest.TestCase):
    def test_transfer_parity_and_spectral_gradient(self):
        torch.set_num_threads(1);torch.manual_seed(19)
        base=Absolute().eval();net=Rich().eval();missing,unexpected=net.load_state_dict(base.state_dict(),strict=False)
        self.assertFalse(unexpected);self.assertTrue(all(k.startswith(('clean.','background.','correction.')) for k in missing))
        x=torch.rand(2,320,296);o=torch.rand(2,160,36)*.05
        p,r=base(x,o);q,s=net(x,o)
        self.assertTrue(torch.allclose(p,q,atol=1e-7))
        self.assertTrue(torch.allclose(r,s,atol=1e-7))
        _,_,ps,bs=net.rich(x,o);_,_,ns,nbs=net.rich(x*.5,o)
        loss=spectral_loss(ps,ns,bs,nbs,magnitude(x*.15),magnitude(x*.5),2)
        loss.backward()
        self.assertTrue(torch.isfinite(loss))
        self.assertGreater(net.clean[-1].weight.grad.abs().sum().item(),0)
        self.assertGreater(net.background[-1].weight.grad.abs().sum().item(),0)
if __name__=='__main__':unittest.main()
