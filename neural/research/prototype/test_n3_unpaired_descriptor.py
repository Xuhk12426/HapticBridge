import unittest,torch
from n3_unpaired_descriptor import targets,DescriptorProbe,CurrentLinear,objective,verify_trunk_and_identity
class Tests(unittest.TestCase):
    def test_strict_history_and_independent_side(self):
        e=torch.zeros(1,130,128)
        e[0,122:126,0]=torch.tensor([.1,.2,.3,.4]);e[0,122:126,1]=torch.tensor([.8,.7,.6,.5])
        e[0,122:126,2]=torch.tensor([.1,.3,.2,.4]);e[0,126,0]=1.5;e[0,126,1]=1.2
        y=targets(e)
        self.assertEqual(y.shape,(1,4,180))
        self.assertAlmostEqual(y[0,0,90].item(),.25);self.assertAlmostEqual(y[0,0,91].item(),.65)
        self.assertAlmostEqual(y[0,0,92].item(),.4);self.assertAlmostEqual(y[0,0,0].item(),1.5)
        self.assertAlmostEqual(y[0,0,1].item(),1.2)
    def test_exact_identity_and_trunk_gradients(self):
        torch.manual_seed(1);torch.set_num_threads(1)
        e=torch.rand(1,130,128);e[...,126]=0
        model=DescriptorProbe();base=CurrentLinear();y=targets(e)
        r=verify_trunk_and_identity(model,e)
        self.assertTrue(r['identity']);self.assertLess(r['stream_max_abs'],2e-6);self.assertLess(r['prefix_max_abs'],2e-6)
        a,b=objective(model(e),y);a.backward()
        self.assertTrue(all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters() if p.requires_grad))
        self.assertTrue(all(p.grad is None and not bool((p!=0).any()) for p in model.backbone.output.parameters()))
        self.assertEqual(base(e).shape,y.shape);self.assertNotIn('output.weight',model.transfer_state())
if __name__=='__main__':unittest.main()
