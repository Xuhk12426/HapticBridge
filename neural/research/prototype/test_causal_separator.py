"""Numerical nonmusical diagnostics only; no datasets, playback or fitting."""
import unittest

import torch

from causal_separator import (Cascade, Direct, FRAME, HOP,
                              MAX_LOOKAHEAD_SAMPLES, PREFIX, Stream, full_sequence)


class Mechanics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)

    def model(self, family, dtype=torch.float32):
        torch.manual_seed(2027)
        return family(16).to(dtype=dtype)

    def input(self, length=1903, dtype=torch.float32):
        g = torch.Generator().manual_seed(11)
        x = 0.2 * (torch.rand(1, 2, length, generator=g, dtype=dtype) * 2 - 1)
        # Numeric signed impulses: quiet, asymmetric and opposite polarity.
        for i, a, b in [(0,.05,0), (127,-.2,.21), (511,.00003,-.00004)]:
            if i < length:
                x[0, 0, i], x[0, 1, i] = a, b
        return x

    def streamed(self, model, x, sizes):
        stream = Stream(model)
        outputs = []
        consumed = 0
        emitted = 0
        for size in sizes:
            if consumed == x.shape[-1]:
                break
            b = stream.push(x[..., consumed:consumed+size])
            consumed += min(size,x.shape[-1]-consumed)
            self.assertEqual(b.start, emitted)
            emitted += b.samples.shape[-1]
            self.assertLess(stream.analysis.shape[-1], FRAME)
            self.assertEqual(stream.ola.shape[-1], FRAME)
            self.assertEqual(stream.den.shape[-1], FRAME)
            self.assertLessEqual(emitted, max(0, consumed-PREFIX))
            # Every output sample is emitted by the declared upper bound,
            # modulo an incomplete input hop and host chunk arrival.
            self.assertGreaterEqual(emitted,max(0,(consumed//HOP)*HOP-PREFIX))
            outputs.append(b.samples)
        self.assertEqual(consumed,x.shape[-1])
        b=stream.flush()
        self.assertEqual(b.start,emitted)
        outputs.append(b.samples)
        with self.assertRaises(ValueError):stream.flush()
        with self.assertRaises(ValueError):stream.push(x)
        self.assertIsNone(stream.states)
        self.assertIsNone(stream.analysis)
        return torch.cat(outputs, dim=-1)

    def test_full_stream_parity_and_consistency(self):
        for family in (Cascade,Direct):
            model=self.model(family)
            for length in (1,HOP-1,HOP,FRAME,1903):
                with self.subTest(family=family.__name__,length=length):
                    x=self.input(length)
                    with torch.no_grad():
                        ref=full_sequence(model,x)
                    self.assertEqual(ref.shape,(1,3,2,length))
                    for chunks in ([1,63,191,32,1024,2048],[length],[HOP]*20):
                        result=self.streamed(model,x,chunks)
                        torch.testing.assert_close(result,ref,rtol=1e-5,atol=1e-7)
                    torch.testing.assert_close(ref.sum(1),x,rtol=1e-5,atol=2e-7)
                    self.assertTrue(torch.isfinite(ref).all())

    def test_future_independence_reset_and_silence(self):
        for family in (Cascade,Direct):
            model=self.model(family)
            x=self.input(2101)
            # Preserve a prefix. For each emitted aligned sample, future
            # samples beyond declared lookahead cannot affect the result.
            prefix=1700
            y=x.clone();y[...,prefix:]=-y[...,prefix:]
            a,b=Stream(model),Stream(model)
            out=a.push(x[...,:prefix]); other=b.push(y[...,:prefix])
            self.assertEqual(out.start,0)
            self.assertGreater(out.samples.shape[-1],0)
            torch.testing.assert_close(out.samples,other.samples,rtol=0,atol=0)
            with torch.no_grad():
                xx=full_sequence(model,x)
                yy=full_sequence(model,y)
            safe=max(0,(prefix//HOP)*HOP-PREFIX)
            self.assertEqual(out.samples.shape[-1],safe)
            torch.testing.assert_close(xx[...,:safe],yy[...,:safe],rtol=1e-5,atol=1e-7)
            torch.testing.assert_close(xx[...,:safe],out.samples,rtol=1e-5,atol=1e-7)
            torch.testing.assert_close(yy[...,:safe],other.samples,rtol=1e-5,atol=1e-7)
            a.push(x[...,prefix:]);a.flush()
            a.reset()
            fresh=a.push(torch.zeros_like(x))
            fin=a.flush()
            silent=torch.cat((fresh.samples,fin.samples),-1)
            self.assertEqual(silent.shape,(1,3,2,x.shape[-1]))
            self.assertEqual(int(torch.count_nonzero(silent)),0)
            # No phase invention in the absent right channel; joint features
            # may change masks but cannot create a right-channel spectrum.
            mono=x.clone();mono[:,1]=0
            with torch.no_grad():
                out=full_sequence(model,mono)
            self.assertEqual(int(torch.count_nonzero(out[:,:,1])),0)

    def test_signed_passthrough_timestamp_and_interleaved_state(self):
        # Independent oracle routes the complete mixture to one stem.
        # Includes negative polarity, DC and alternating-sign Nyquist content.
        class ExactPass(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.anchor=torch.nn.Parameter(torch.tensor(0.0))
            def forward(self,spectrum,state=None):
                zero=torch.zeros_like(spectrum)
                return torch.stack((zero,zero,spectrum),2),state

        model=ExactPass()
        x=torch.empty(1,2,777)
        x[:,0]=-.125
        x[:,1,::2]=.2; x[:,1,1::2]=-.2
        x[...,301]=torch.tensor([.9,-.8])
        s=Stream(model)
        emitted=[]
        for i in range(0,x.shape[-1],HOP):
            block=s.push(x[...,i:i+HOP])
            if block.samples.shape[-1]:
                # Host just supplied this hop; final sample timestamps are
                # exactly the earliest finalized HOP, no implicit correction.
                self.assertEqual(i+HOP,block.start+FRAME)
                emitted.append(block.samples)
        emitted.append(s.flush().samples)
        result=torch.cat(emitted,-1)
        torch.testing.assert_close(result[:,2],x,rtol=1e-6,atol=1e-7)
        self.assertEqual(int(torch.count_nonzero(result[:,:2])),0)
        for family in (Cascade,Direct):
            model=self.model(family,dtype=torch.float64)
            a,b=self.input(2013,torch.float64),self.input(2013,torch.float64).flip((1,))*.1
            first,second=Stream(model),Stream(model)
            aa,bb=[],[]
            for i in range(0,2013,239):
                aa.append(first.push(a[...,i:i+239]).samples)
                bb.append(second.push(b[...,i:i+239]).samples)
            aa.append(first.flush().samples);bb.append(second.flush().samples)
            with torch.no_grad():
                torch.testing.assert_close(torch.cat(aa,-1),full_sequence(model,a),rtol=1e-10,atol=1e-12)
                torch.testing.assert_close(torch.cat(bb,-1),full_sequence(model,b),rtol=1e-10,atol=1e-12)
            first.reset()
            y=self.streamed(model,a,[240,257,2048])
            partial=first.push(a).samples; final=first.flush().samples
            torch.testing.assert_close(torch.cat((partial,final),-1),y,rtol=1e-10,atol=1e-12)

    def test_real_mask_cancellation_falsifier(self):
        # Mathematical signed counterexample, not an audio corpus:
        # X is observed zero despite nonzero mutually cancelling clean stems.
        # The real-mask architecture necessarily predicts all-zero outputs.
        # This is a documented identifiability/representation limit, not a
        # success criterion for learned source recovery.
        physical=self.input(777)
        interference=-physical
        observed=physical+interference
        for family in (Cascade,Direct):
            with torch.no_grad():
                pred=full_sequence(self.model(family),observed)
            self.assertEqual(int(torch.count_nonzero(pred)),0)
            self.assertGreater(float((pred[:,2]-physical).abs().max()),0)

    def test_joint_stereo_feature_dependency_and_partial_cancellation(self):
        for family in (Cascade,Direct):
            model=self.model(family)
            x=self.input(777).requires_grad_()
            # Verify actual cross-channel dependency rather than just shape.
            out=full_sequence(model,x)
            gradient=torch.autograd.grad(out[:,2,0].square().sum(),x)[0]
            self.assertGreater(float(gradient[:,1].abs().sum()),0)
            self.assertTrue(torch.isfinite(gradient).all())
            # Numerical same-bin partial cancellation: hidden signed source
            # exceeds the mixture at this bin. Nonnegative real masks cannot
            # reproduce either phase-inverted or >mixture-magnitude targets.
            physical=torch.zeros(1,1,2,FRAME//2+1,dtype=torch.complex64)
            physical[...,0,17]=.8+.4j
            interference=-.95*physical
            mix=physical+interference
            with torch.no_grad():
                predicted,_=model(mix)
            self.assertGreater(float(physical.abs().max()),float(mix.abs().max())*10)
            self.assertLessEqual(float(predicted.abs().max()),float(mix.abs().max())+1e-7)
            torch.testing.assert_close(predicted.sum(2),mix,rtol=1e-5,atol=1e-7)

    def test_pcm16_240_block_timestamp_assembly(self):
        from causal_separator import pcm16_checked
        model=self.model(Cascade)
        x=self.input(240*5)
        s=Stream(model)
        received=0; pending=x.new_empty(1,2,0); output=[]; next_sample=0; first_ready_after=None
        for offset in range(0,x.shape[-1],240):
            block=s.push(x[...,offset:offset+240])
            self.assertEqual(block.start,received)
            received+=block.samples.shape[-1]
            pending=torch.cat((pending,block.samples[:,2]),-1)
            while pending.shape[-1]>=240:
                if first_ready_after is None:
                    first_ready_after=offset+240
                output.append((next_sample,pcm16_checked(pending[...,:240])))
                next_sample+=240;pending=pending[...,240:]
        block=s.flush()
        self.assertEqual(block.start,received)
        pending=torch.cat((pending,block.samples[:,2]),-1)
        while pending.shape[-1]>=240:
            output.append((next_sample,pcm16_checked(pending[...,:240])))
            next_sample+=240;pending=pending[...,240:]
        self.assertEqual(pending.shape[-1],0)
        self.assertEqual(first_ready_after,720) # 15 ms input packet assembly at 48 kHz
        self.assertEqual([index for index,_ in output],list(range(0,1200,240)))
        with torch.no_grad():
            reference=pcm16_checked(full_sequence(model,x)[:,2])
        actual=torch.cat([value for _,value in output],-1)
        self.assertLessEqual(int((reference.int()-actual.int()).abs().max()),1)
        exact=torch.tensor([[[-1.,32767/32768],[0.,-1/32768]]])
        expected=torch.tensor([[[-32768,32767],[0,-1]]],dtype=torch.int16)
        self.assertTrue(torch.equal(pcm16_checked(exact),expected))
        for bad in [torch.tensor([[[1.1],[0.]]]),torch.tensor([[[1.],[0.]]]),
                    torch.tensor([[[-1.1],[0.]]]),torch.tensor([[[float('nan')],[0.]]])]:
            with self.assertRaises(ValueError):pcm16_checked(bad)

    def test_cascade_stage_gradient_paths(self):
        model=self.model(Cascade)
        x=self.input(1103)
        def positive_norm(module):
            grads=[p.grad for p in module.parameters()]
            self.assertTrue(all(g is not None and torch.isfinite(g).all() for g in grads))
            self.assertGreater(sum(float(g.abs().sum()) for g in grads),0)
        # N1 intermediate objective (DX plus non-dialogue residual).
        out=full_sequence(model,x)
        intermediate=(out[:,0]-.2*x).square().mean()+(out[:,1:].sum(1)-.8*x).square().mean()
        intermediate.backward()
        positive_norm(model.dialogue)
        # N2-only effect objective must reach both stages through the actual
        # predicted residual (not detached or clean-target conditioned).
        model.zero_grad(set_to_none=True)
        out=full_sequence(model,x)
        (out[:,2]-.6*x).square().mean().backward()
        positive_norm(model.dialogue);positive_norm(model.music)

    def test_invalid_input_and_empty(self):
        stream=Stream(self.model(Cascade))
        x=self.input(100)
        for wrong in (x[:,0],x[:,:1],x.double(),x*100,
                      torch.full_like(x,float('nan')),torch.full_like(x,float('inf'))):
            with self.assertRaises(ValueError):stream.push(wrong)
            self.assertEqual(stream.received,0)
        self.assertEqual(stream.push(x[...,:0]).samples.shape[-1],0)
        with self.assertRaises(ValueError):stream.push(x.expand(2,-1,-1))
        stream.model.double()
        with self.assertRaises(ValueError):stream.push(x.double())
        self.assertEqual(stream.received,0)
        stream.model.float()
        self.assertEqual(stream.flush().samples.shape[-1],0)

    def test_finite_gradients_one_mechanics_update(self):
        for family in (Cascade,Direct):
            model=self.model(family)
            x=self.input(1103)
            # Arbitrary algebraic partition used exclusively to verify loss's
            # gradient connectivity; this is NOT semantic supervision/training.
            target=x[:,None]*x.new_tensor([.2,.3,.5])[None,:,None,None]
            before=[p.detach().clone() for p in model.parameters()]
            opt=torch.optim.SGD(model.parameters(),lr=.001)
            opt.zero_grad()
            out=full_sequence(model,x)
            loss=(out-target).square().mean()
            loss.backward()
            self.assertTrue(torch.isfinite(loss))
            self.assertTrue(all(p.grad is not None and torch.isfinite(p.grad).all()
                                for p in model.parameters()))
            self.assertGreater(sum(float(p.grad.abs().sum()) for p in model.parameters()),0)
            opt.step() # exactly one bounded update, no optimization campaign
            self.assertTrue(any(not torch.equal(a,b) for a,b in zip(before,model.parameters())))
            self.assertTrue(all(torch.isfinite(p).all() for p in model.parameters()))


if __name__ == '__main__':
    unittest.main()
