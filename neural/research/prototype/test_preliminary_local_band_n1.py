import unittest
import torch
from causal_separator import FREQ,full_sequence
from train_preliminary import SPAN,objective,parity
from preliminary_complex_n1 import ComplexConditionedCascade,N1Only,RHO
from preliminary_local_band_n1 import make_local_only
from preliminary_phase_sensitive_training import phase_targets

class LocalBandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_local_parent_parity_and_frozen_gradient(self):
        torch.manual_seed(33);parent=ComplexConditionedCascade(16);model=make_local_only(parent)
        x=torch.rand(1,2,SPAN)*.12-.06;y=torch.stack((x*.6,torch.zeros_like(x),x*.4),dim=1)
        torch.testing.assert_close(full_sequence(model,x),full_sequence(parent,x),atol=2e-6,rtol=1e-5)
        frozen={k:p.detach().clone() for k,p in model.named_parameters() if not p.requires_grad}
        opt=torch.optim.Adam([p for p in model.parameters() if p.requires_grad],lr=.003)
        seen_local_project=False
        for _ in range(3):
            opt.zero_grad(set_to_none=True);pred=full_sequence(N1Only(model.dialogue),x);wave,_=objective(pred,y);b,c=phase_targets(model,x,y)
            (wave+b+c).backward()
            self.assertTrue(all(p.grad is None for p in model.parameters() if not p.requires_grad))
            seen_local_project|=bool(model.dialogue.local_project.weight.grad.abs().max()>0)
            opt.step()
        self.assertTrue(seen_local_project)
        self.assertTrue(all(torch.equal(p,frozen[k]) for k,p in model.named_parameters() if k in frozen))
        out=full_sequence(model,x);torch.testing.assert_close(out.sum(1),x,atol=2e-6,rtol=1e-5)
        z=torch.randn(1,3,2,FREQ,dtype=torch.complex64)
        _,_,_,corr=model.dialogue.separate(z)
        self.assertLessEqual(float(corr.detach().abs().max()),RHO+1e-7)
        self.assertEqual(float(corr.imag[...,0].detach().abs().max()),0.)
        self.assertEqual(float(corr.imag[...,-1].detach().abs().max()),0.)
        self.assertEqual(float(full_sequence(model,torch.zeros_like(x)).detach().abs().max()),0.)
        self.assertLessEqual(parity(model,(x[0].numpy(),y[0].numpy(),{}))['stream_chunk_max_abs'],2e-6)

if __name__=='__main__':unittest.main()
