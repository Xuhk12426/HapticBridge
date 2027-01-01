import unittest

import torch

from train_n1_n2_binary import objective


class FixedMask:
    def __init__(self, values):
        self.values=values

    def __call__(self,z,state=None,return_mask=False):
        mask=torch.zeros_like(z).unsqueeze(2)
        for i,value in enumerate(self.values):
            mask[i].fill_(complex(*value))
        return None,None,mask


class BinaryObjectiveTests(unittest.TestCase):
    def test_full_complex_output_error_and_per_example_normalization(self):
        z=torch.ones(2,3,2,5,dtype=torch.complex64)
        head=FixedMask(((.8,.1),(.2,.2)))
        labels=(1,0)
        first=objective(head,z,labels)
        z[1]*=10
        second=objective(head,z,labels)
        self.assertAlmostEqual(float(first),.065,places=6)
        torch.testing.assert_close(first,second,atol=1e-7,rtol=0)

    def test_requires_both_binary_classes(self):
        z=torch.ones(2,1,2,3,dtype=torch.complex64)
        with self.assertRaises(ValueError):
            objective(FixedMask(((1.,0.),(1.,0.))),z,(1,1))


if __name__=='__main__':
    unittest.main()
