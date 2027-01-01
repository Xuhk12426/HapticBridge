"""Lightweight metadata/geometry engineering tests only, no trained inference."""
import unittest
import torch
from audit_trained_cascade_streaming import Assembler,storage_bytes,BLOCK,warmup_blocks,prediction_before_deadline,selection_due,HOP
from causal_separator import Block,Stream,full_sequence,FREQ
from n1_n2_poc import TwoStageCascade
from traced_available_hops import TracedAvailableHops,AvailableHopStream
from deadline_replay import Playout

class GeometryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):torch.set_num_threads(1)
 def test_source_timestamp_reblocking_and_gap_reset(self):
    a=Assembler();a.reset(4)
    z=torch.arange(540,dtype=torch.float32)[None,None,:].expand(1,2,-1)/540
    def block(lo,hi):
        return Block(lo,torch.stack((torch.zeros_like(z[...,lo:hi]),torch.zeros_like(z[...,lo:hi]),z[...,lo:hi]),1))
    self.assertEqual(a.push(block(0,128)),[])
    o=a.push(block(128,384));self.assertEqual(o[0][0],4)
    torch.testing.assert_close(o[0][1],z[0,:,:240])
    o=a.push(block(384,540));self.assertEqual(o[0][0],5)
    torch.testing.assert_close(o[0][1],z[0,:,240:480])
    self.assertEqual(a.pending.shape[-1],60)
    self.assertEqual(a.pending.untyped_storage().nbytes(),60*2*4)
    a.reset(11);self.assertEqual(a.push(block(0,128)),[])
    o=a.push(block(128,384));self.assertEqual(o[0][0],11)
    with self.assertRaises(ValueError):a.push(block(128,256))
 def test_playout_fallback_aligned_and_invalid_rejected(self):
    p=Playout(3);waves=[torch.full((2,240),float(i)/10) for i in range(7)]
    for i in range(3):self.assertIsNone(p.tick(waves[i]))
    self.assertFalse(p.submit(p.epoch,0,torch.full((2,240),2.)))
    e,i,z=p.tick(waves[3]);self.assertEqual(i,0);torch.testing.assert_close(z,waves[0])
    self.assertEqual(p.missed,1)
    self.assertTrue(p.submit(p.epoch,1,waves[1]*.5))
    e,i,z=p.tick(waves[4]);self.assertEqual(i,1);torch.testing.assert_close(z,waves[1]*.5)
    self.assertEqual(p.missed,1)
    self.assertFalse(p.submit(p.epoch,0,waves[0]))
 def test_combined_nested_state_and_wola_geometry(self):
    torch.manual_seed(712)
    model=TwoStageCascade(width=4,multiscale=False,frequency_layout='ordered').eval()
    g=TracedAvailableHops(model).eval()
    self.assertEqual(len(g.zero),2)
    with torch.inference_mode():
        a=torch.randn(1,1,2,FREQ,dtype=torch.complex64)*.03;b=torch.randn_like(a)*.03
        u,s1=g(a);v,s2=g(b,s1);both,s=g(torch.cat((a,b),dim=1));changed,_=g(torch.cat((a,b+3),dim=1))
        torch.testing.assert_close(u,both[:,:1],atol=2e-6,rtol=0)
        torch.testing.assert_close(v,both[:,1:],atol=2e-6,rtol=0)
        torch.testing.assert_close(u,changed[:,:1],atol=2e-6,rtol=0)
        for i in range(2):torch.testing.assert_close(s[i],s2[i],atol=2e-6,rtol=0)
        ref,bat=Stream(model),AvailableHopStream(g);pieces=[];waves=[]
        for n in (240,17,511,1,1200,240):
            x=torch.randn(1,2,n)*.02;waves.append(x)
            left,right=ref.push(x),bat.push(x);self.assertEqual(left.start,right.start)
            torch.testing.assert_close(left.samples,right.samples,atol=2e-6,rtol=0);pieces.append(right.samples)
        left,right=ref.flush(),bat.flush();self.assertEqual(left.start,right.start);pieces.append(right.samples)
        whole=torch.cat(waves,-1);rendered=torch.cat(pieces,-1)
        torch.testing.assert_close(rendered,full_sequence(model,whole),atol=2e-6,rtol=0)
        torch.testing.assert_close(rendered.sum(1),whole,atol=2e-6,rtol=0)
 def test_original_stft_grid_after_gap_and_scheduled_due(self):
    torch.manual_seed(19)
    model=TwoStageCascade(width=4,multiscale=False,frequency_layout='ordered').eval()
    # Gap starts off STFT grid at 720 samples (80 modulo 128). Replay only
    # actual post-gap samples; prefix zeros align original grid and are removed.
    x=torch.randn(1,2,240*20)*.04;gap=3;phase=(gap*BLOCK)%HOP
    self.assertEqual(phase,80);self.assertEqual(warmup_blocks(phase),7)
    with torch.inference_mode():
        full=full_sequence(model,x);g=TracedAvailableHops(model).eval();st=AvailableHopStream(g)
        asm=Assembler();asm.reset(gap,phase)
        self.assertEqual(asm.push(st.push(x.new_zeros(1,2,phase))),[])
        outputs=[]
        for i in range(gap,20):outputs.extend(asm.push(st.push(x[...,i*BLOCK:(i+1)*BLOCK])))
        outputs.extend(asm.push(st.flush()))
        self.assertEqual([j for j,_ in outputs],list(range(gap,20)))
        self.assertEqual(asm.pending.shape[-1],0)
        # Causal finite history has been reconstructed from real input. Full
        # continuous reference is now numerically equivalent, not merely a
        # locally shifted re-initialized STFT with different phase.
        for j,v in outputs:
            if j-gap>=warmup_blocks(phase):torch.testing.assert_close(v,full[0,2,:,j*BLOCK:(j+1)*BLOCK],atol=2e-6,rtol=0)
    due=selection_due(123,17,3)
    self.assertTrue(prediction_before_deadline(due,123,17,3))
    self.assertFalse(prediction_before_deadline(due+1,123,17,3))
 def test_unique_storage_accounting(self):
    x=torch.zeros(2,240);self.assertEqual(storage_bytes((x,x[:,:2])),x.untyped_storage().nbytes())
    self.assertEqual(storage_bytes((x,x.clone())),2*x.untyped_storage().nbytes())
if __name__=='__main__':unittest.main()
