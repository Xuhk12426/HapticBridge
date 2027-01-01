"""Synthetic numeric engineering fixture, not semantic learning."""
import unittest
import torch
from causal_separator import Stream,full_sequence,FREQ,FRAME,HOP
from n1_n2_poc import SoloStage
from subband import Head
from traced_available_hops import TracedAvailableHops,AvailableHopStream

class AvailableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        torch.manual_seed(47)
        cls.model=SoloStage(Head(4,1,phase=True,signed=True,frequency_layout='ordered'),'n1').eval()
        cls.graph=TracedAvailableHops(cls.model).eval()

    @torch.no_grad()
    def test_future_second_frame_cannot_change_first_output(self):
        a=torch.randn(1,1,2,FREQ,dtype=torch.complex64)*.05
        b=torch.randn_like(a)*.05
        first,s1=self.graph(a)
        second,s2=self.graph(b,s1)
        both,s=self.graph(torch.cat((a,b),dim=1))
        torch.testing.assert_close(first,both[:,:1],atol=2e-6,rtol=0)
        torch.testing.assert_close(second,both[:,1:],atol=2e-6,rtol=0)
        torch.testing.assert_close(s,s2,atol=2e-6,rtol=0)
        changed,_=self.graph(torch.cat((a,b+7),dim=1))
        torch.testing.assert_close(first,changed[:,:1],atol=2e-6,rtol=0)

    @torch.no_grad()
    def test_timestamps_irregular_and_large_chunks_no_wait(self):
        ref,bat=Stream(self.model),AvailableHopStream(self.graph)
        parts=[];source=[]
        for n in (0,1,239,240,17,128,511,4097,41,240):
            wave=torch.randn(1,2,n)*.02
            source.append(wave)
            a,b=ref.push(wave),bat.push(wave)
            self.assertEqual(a.start,b.start)
            torch.testing.assert_close(a.samples,b.samples,atol=2e-6,rtol=0)
            self.assertLess(bat.analysis.shape[-1],FRAME)
            parts.append(b.samples)
        a,b=ref.flush(),bat.flush()
        self.assertEqual(a.start,b.start)
        torch.testing.assert_close(a.samples,b.samples,atol=2e-6,rtol=0)
        parts.append(b.samples)
        full=full_sequence(self.model,torch.cat(source,-1))
        torch.testing.assert_close(full,torch.cat(parts,-1),atol=2e-6,rtol=0)
        self.assertGreater(bat.calls[2],0)
        self.assertLessEqual(bat.max_analysis_samples,FRAME+HOP)
        self.assertIsNone(bat.analysis)

    @torch.no_grad()
    def test_reset_and_shared_graph_state_isolation(self):
        a,b,ref=AvailableHopStream(self.graph),AvailableHopStream(self.graph),Stream(self.model)
        for _ in range(4):
            x=torch.randn(1,2,240)*.03
            a.push(-x)
            left,right=b.push(x),ref.push(x)
            self.assertEqual(left.start,right.start)
            torch.testing.assert_close(left.samples,right.samples,atol=2e-6,rtol=0)
        a.reset();ref.reset();b.reset()
        x=torch.randn(1,2,1000)*.03
        y,z=a.push(x),ref.push(x)
        torch.testing.assert_close(y.samples,z.samples,atol=2e-6,rtol=0)
        self.assertEqual(torch.count_nonzero(self.graph.zero).item(),0)
        with self.assertRaises(ValueError):
            self.graph(torch.zeros(1,3,2,FREQ,dtype=torch.complex64))

if __name__=='__main__': unittest.main()
