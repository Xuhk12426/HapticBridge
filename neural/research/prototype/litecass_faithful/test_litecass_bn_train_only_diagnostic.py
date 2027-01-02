import copy,unittest
import torch
import litecass_bn_train_only_diagnostic as bn

class TestBN(unittest.TestCase):
    def test_fixed_train_scope(self):
        scenes=[{'scene':f'{i:06d}'} for i in range(60)]
        a=bn.selection(scenes,660,3)
        self.assertEqual(a,bn.selection(scenes,660,3))
        self.assertEqual(len(set(i//11 for i in a)),24)
        self.assertTrue(all(i%11==5 for i in a))
        with self.assertRaises(ValueError):bn.selection(scenes,659,3)

    def test_immutable_non_bn_and_frozen_eval(self):
        m=torch.nn.Sequential(torch.nn.Conv2d(2,3,1),torch.nn.BatchNorm2d(3),torch.nn.Dropout())
        old=copy.deepcopy(m.state_dict());layers=bn.only_bn_buffers(m)
        self.assertFalse(m[0].training);self.assertFalse(m[2].training)
        self.assertTrue(m[1].training);self.assertIsNone(m[1].momentum)
        with torch.no_grad():
            m(torch.randn(2,2,4,4));m(torch.randn(2,2,4,4))
            m.eval()
            result=bn.check_buffers(old,m,layers,2)
            self.assertEqual(len(result),3)
            with self.assertRaises(ValueError):bn.check_buffers(old,m,layers,3)
            m[0].weight.add_(1)
            with self.assertRaises(ValueError):bn.check_buffers(old,m,layers,2)

if __name__=='__main__':unittest.main()
