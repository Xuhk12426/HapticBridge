import unittest
import torch
from causal_separator import FREQ,full_sequence
from train_preliminary import SPAN,parity,CONTEXT,SCORE,objective
from preliminary_conditioning import ConditionedCascade
from preliminary_complex_n1 import ComplexConditionedCascade,N1Only,BOX,RHO,load_exact_parent,expand_n1_width
from preliminary_phase_sensitive_training import phase_targets

class ComplexN1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_zero_init_parent_exact(self):
        torch.manual_seed(21)
        parent=ConditionedCascade(4,True);model=ComplexConditionedCascade(4)
        load_exact_parent(model,parent.state_dict())
        x=torch.rand(1,2,SPAN)*.2-.1
        a=full_sequence(parent,x);b=full_sequence(model,x)
        torch.testing.assert_close(a,b,atol=2e-6,rtol=1e-5)
        torch.testing.assert_close(b.sum(1),x,atol=2e-6,rtol=1e-5)

    def test_function_preserving_width_expansion(self):
        torch.manual_seed(29);parent=ComplexConditionedCascade(16);wide=expand_n1_width(parent,32)
        self.assertEqual(wide.music.rnn.hidden_size,16);self.assertEqual(wide.dialogue.rnn.hidden_size,32)
        x=torch.rand(1,2,SPAN)*.05
        torch.testing.assert_close(full_sequence(wide,x),full_sequence(parent,x),atol=2e-6,rtol=1e-5)
        self.assertTrue(all(torch.equal(v,parent.music.state_dict()[k]) for k,v in wide.music.state_dict().items()))
        y=torch.stack((x*.8,torch.zeros_like(x),x*.2),dim=1)
        opt=torch.optim.Adam(wide.dialogue.parameters(),lr=.003)
        nonzero_new_hidden=False
        for _ in range(3):
            opt.zero_grad(set_to_none=True)
            pred=full_sequence(N1Only(wide.dialogue),x);wave,_=objective(pred,y);b,c=phase_targets(wide,x,y)
            (wave+b+c).backward()
            nonzero_new_hidden|=bool(wide.dialogue.project.weight.grad[16:].abs().max()>0)
            opt.step()
        self.assertTrue(nonzero_new_hidden)

    def test_endpoint_bound_zero_and_actual_gradients(self):
        torch.manual_seed(22)
        model=ComplexConditionedCascade(4)
        X=torch.randn(1,4,2,FREQ,dtype=torch.complex64)
        _,_,_,correction=model.dialogue.separate(X)
        self.assertTrue(torch.equal(correction.imag[...,0],torch.zeros_like(correction.imag[...,0])))
        self.assertTrue(torch.equal(correction.imag[...,-1],torch.zeros_like(correction.imag[...,-1])))
        self.assertLessEqual(float(correction.detach().abs().max()),RHO+1e-7)
        old={n:p.detach().clone() for n,p in model.music.named_parameters()}
        x=torch.rand(2,2,SPAN)*.1-.05
        f=torch.roll(x,7,-1)*.2;d=x-f;y=torch.stack((d,torch.zeros_like(x),f),dim=1)
        optim=torch.optim.Adam(model.parameters(),lr=.001)
        p=full_sequence(N1Only(model.dialogue),x);wave,_=objective(p,y);bce,c=phase_targets(model,x,y)
        (wave+bce+c).backward()
        for n,v in model.dialogue.named_parameters():
            self.assertIsNotNone(v.grad);self.assertTrue(torch.isfinite(v.grad).all())
        self.assertGreater(float(model.dialogue.correction_real.weight.grad.norm()),0.)
        self.assertGreater(float(model.dialogue.correction_imag.weight.grad.norm()),0.)
        self.assertTrue(all(v.grad is None for v in model.music.parameters()))
        optim.step()
        _,_,_,learned=model.dialogue.separate(X)
        self.assertGreater(float(learned.detach().abs().max()),0.)
        self.assertLessEqual(float(learned.detach().abs().max()),RHO+1e-7)
        self.assertEqual(float(learned.imag[...,0].detach().abs().max()),0.)
        self.assertEqual(float(learned.imag[...,-1].detach().abs().max()),0.)
        self.assertTrue(all(torch.equal(v,old[n]) for n,v in model.music.named_parameters()))
        out=full_sequence(model,x);torch.testing.assert_close(out.sum(1),x,atol=2e-6,rtol=1e-5)
        zero=full_sequence(model,torch.zeros_like(x))
        self.assertEqual(float(zero.detach().abs().max()),0.)
        ex=(x[0].numpy(),y[0].numpy(),{})
        self.assertLess(parity(model,ex)['stream_chunk_max_abs'],2e-6)

if __name__=='__main__':unittest.main()
