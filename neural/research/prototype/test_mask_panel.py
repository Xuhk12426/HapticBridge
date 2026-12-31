import unittest
import torch
from mask_panel import project, cascade_factors, spectrum
from subband import Separator


def inject(head,real,imag):
    # Replace logits, never input spectrum or post-activation masks.
    planes = [real,imag] if head.phase else [real]
    logits = torch.stack(planes,2)[...,:-1].flatten(2,4).transpose(1,2)
    return head.out.register_forward_hook(lambda m,x,z:logits)


class MaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        g=torch.Generator().manual_seed(128)
        cls.x,cls.y=[spectrum(.02*torch.randn(1,2,1600,generator=g,dtype=torch.float64))
                     for _ in range(2)]

    @torch.no_grad()
    def test_cascade_logits(self):
        x,y=self.x,self.y
        for phase in (False, True):
            for p,q in [(project(x,y,.5 if phase else 0),torch.ones_like(x))]+(
                    [cascade_factors(x,y)] if phase else []):
                model=Separator(8,phase=phase).double().eval()
                for head,a in [(model.dialogue,p),(model.music,q)]:
                    real=torch.logit(1-a.real,eps=1e-12).unsqueeze(2)
                    imag=torch.atanh((-2*a.imag).clamp(-1+1e-12,1-1e-12)).unsqueeze(2)
                    inject(head,real,imag)
                out,_=model(x)
                torch.testing.assert_close(out[:,:,2],x*p*q,atol=1e-9,rtol=0)
                torch.testing.assert_close(out.sum(2),x)

    @torch.no_grad()
    def test_direct_logits(self):
        x,y=self.x,self.y
        for mx_absent in (True,False):
            a=project(x,y,.5 if mx_absent else 2/3)
            real=torch.stack([1-a.real,torch.zeros_like(a.real),a.real],2).clamp_min(1e-12).log()
            if mx_absent:
                raw=torch.stack([-a.imag,torch.zeros_like(a.imag),a.imag],2)
            else:
                raw=.75*torch.stack([-a.imag,-a.imag,a.imag],2)
            model=Separator(8,direct=True).double().eval()
            inject(model.dialogue,real,torch.atanh((2*raw).clamp(-1+1e-12,1-1e-12)))
            out,_=model(x)
            torch.testing.assert_close(out[:,:,2],x*a,atol=1e-9,rtol=0)
            torch.testing.assert_close(out.sum(2),x)

    def test_cancellation_and_shared_edge(self):
        x=torch.ones_like(self.x)
        y=torch.full_like(x,-.20)
        p,q=cascade_factors(x,y)
        self.assertLess(float((x*p*q-y)[...,1:-2].abs().max()),1e-5)
        self.assertGreater(float((x*p*(1-q))[...,1:-2].abs().mean()),0.)
        self.assertEqual(project(x,y).abs().max().item(),0.)
        y[...,-2:]=torch.tensor([1.,0.])
        torch.testing.assert_close(project(x,y).real[...,-2:],torch.full_like(y.real[...,-2:],.5))
        self.assertEqual(project(x*0,y).abs().max().item(),0.)
