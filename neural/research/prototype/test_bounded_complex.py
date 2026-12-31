"""Non-musical numerical counterexamples; no learned-quality inference."""
import math
import unittest
import torch

from bounded_complex import BoundedComplex, bounded_split
from causal_separator import Direct, FRAME, FREQ, HOP, PREFIX, Stream, full_sequence, pcm16_checked


class BoundedComplexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)

    def test_controlled_partial_cancellation_and_zero(self):
        x = torch.zeros(1, 1, 2, FREQ, dtype=torch.complex128)
        x[..., 0, 3] = 1
        x[..., 1, 4] = 1e-22
        masks = torch.full((1, 1, 3, 2, FREQ), 1/3, dtype=torch.float64)
        target = torch.tensor(.60+.20j, dtype=x.dtype)
        correction = target - 1/3
        for rho in (0., .25, .5, 1.):
            real = torch.zeros(1, 1, 2, 2, FREQ, dtype=torch.float64)
            imag = torch.zeros(1, 1, 2, 2, FREQ-2, dtype=torch.float64)
            if rho:
                scale = math.sqrt(2)/rho
                real[...,0,0,3] = math.atanh(max(-.999999999, min(.999999999, correction.real.item()*scale)))
                imag[...,0,0,2] = math.atanh(max(-.999999999, min(.999999999, correction.imag.item()*scale)))
            y = bounded_split(x,masks,real,imag,rho)
            err = abs(y[0,0,0,0,3]-target).item()
            print(f"rho={rho}: partial cancellation target error={err:.9g}")
            if rho >= .5:
                self.assertLess(err,1e-12)
            else:
                self.assertGreater(err,.05)
            torch.testing.assert_close(y.sum(2),x,atol=1e-15,rtol=1e-14)
            self.assertEqual(torch.count_nonzero(y[...,0]).item(),0)
            bound = (masks + torch.tensor([rho,rho,2*rho],dtype=masks.dtype).view(1,1,3,1,1))*x.abs().unsqueeze(2)
            self.assertTrue(torch.all(y.abs() <= bound+1e-14))
            self.assertLess(y[0,0,0,1,4].abs().item(),1e-21)

    def test_signed_range_and_unidentifiable_cancellation(self):
        g=torch.Generator().manual_seed(771)
        x=torch.complex(torch.randn(2,3,2,FREQ,generator=g,dtype=torch.float64),
                        torch.randn(2,3,2,FREQ,generator=g,dtype=torch.float64))
        x[...,0]=x[...,0].real.clone().to(x.dtype)
        x[...,-1]=x[...,-1].real.clone().to(x.dtype)
        x[...,10]=0
        masks=torch.softmax(torch.randn(2,3,3,2,FREQ,generator=g,dtype=torch.float64),2)
        real=torch.randn(2,3,2,2,FREQ,generator=g,dtype=torch.float64)*12
        imag=torch.randn(2,3,2,2,FREQ-2,generator=g,dtype=torch.float64)*12
        for rho in (0.,.25,.5,1.):
            y=bounded_split(x,masks,real,imag,rho)
            b=(masks+torch.tensor([rho,rho,2*rho],dtype=masks.dtype).view(1,1,3,1,1))*x.abs().unsqueeze(2)
            self.assertTrue((y.abs()<=b+1e-13).all())
            torch.testing.assert_close(y.sum(2),x,atol=1e-14,rtol=1e-14)
            self.assertEqual(torch.count_nonzero(y[...,[0,-1]].imag).item(),0)
            # Clean nonzero sources could cancel in this observed bin; no
            # bounded multiplicative estimator can distinguish them from silence.
            clean=torch.tensor([1+2j,-1-2j,0j],dtype=x.dtype)
            self.assertEqual(clean.sum().item(),0j)
            self.assertGreater(clean.abs().max().item(),0)
            self.assertEqual(torch.count_nonzero(y[...,10]).item(),0)
            # A hypothetical |D| > (mD+rho)|X| cannot be covered either.
            self.assertTrue((3*x.abs()>b[:,:,0]).any())

    def test_stream_baseline_gradient_and_endpoints(self):
        torch.manual_seed(351)
        x = (torch.rand(1,2,1297,dtype=torch.float64)-.5)*.5
        model = BoundedComplex().double()
        baseline = Direct().double()
        baseline.head.load_state_dict(model.head.state_dict())
        model.rho=0.
        torch.testing.assert_close(full_sequence(model,x), full_sequence(baseline,x),atol=1e-14,rtol=1e-12)
        model.rho=.5
        ref=full_sequence(model,x)
        target=torch.rand_like(ref)*.03
        (ref-target).square().mean().backward()
        for name,p in model.named_parameters():
            self.assertIsNotNone(p.grad,name)
            self.assertTrue(torch.isfinite(p.grad).all(),name)
            self.assertGreater(torch.count_nonzero(p.grad).item(),0,name)
            if name.startswith(("real.","imag.","head.logits.")):
                self.assertTrue((p.grad.reshape(p.shape[0],-1).abs().sum(1)>0).all(),name)
        stream=Stream(model)
        chunks=[]
        for c in x.split(177,dim=-1):
            chunks.append(stream.push(c).samples)
        chunks.append(stream.flush().samples)
        torch.testing.assert_close(torch.cat(chunks,-1),ref,atol=1e-12,rtol=1e-10)
        torch.testing.assert_close(ref.sum(1),x,atol=1e-12,rtol=1e-10)
        stream.reset()
        prefix=1000
        out=stream.push(x[...,:prefix]).samples
        y=x.clone(); y[...,prefix:]=-y[...,prefix:]
        safe=max(0,(prefix//HOP)*HOP-PREFIX)
        self.assertEqual(out.shape[-1],safe)
        torch.testing.assert_close(full_sequence(model,y)[...,:safe],out,atol=1e-12,rtol=1e-10)
        mono=x.clone(); mono[:,1]=0
        self.assertEqual(torch.count_nonzero(full_sequence(model,mono)[:,:,1]).item(),0)
        spectrum=torch.fft.rfft(x[...,:FRAME],dim=-1).unsqueeze(1)
        out,_=model(spectrum)
        self.assertEqual(torch.count_nonzero(out[...,[0,-1]].imag).item(),0)

    def test_bounded_spectrum_does_not_guarantee_pcm_range(self):
        # Equal anti-polarity roles can each be larger than original PCM.
        model=BoundedComplex(rho=1).double()
        with torch.no_grad():
            for p in model.parameters(): p.zero_()
            model.head.logits.bias.reshape(3,2,FREQ)[2].fill_(20)
            model.real.bias.fill_(-20)
        x=torch.full((1,2,800),.9,dtype=torch.float64)
        y=full_sequence(model,x)[:,2]
        self.assertGreater(y.abs().max().item(),1)
        print("PCM overshoot:",y.abs().max().item())
        with self.assertRaises(ValueError):
            pcm16_checked(y)


if __name__ == "__main__":
    unittest.main()
