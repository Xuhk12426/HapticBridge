import unittest
import numpy as np
import torch
from poc4_n1_context_gain import choose_score, measure_n1, LONG_CONTEXT
from causal_separator import HOP
from n1_n2_poc import TwoStageCascade
from train_preliminary import CONTEXT, SCORE, RIGHT

class ContextGainTests(unittest.TestCase):
    def test_same_grid_and_short_history_not_invented(self):
        for length in (48000, 24500):
            x=np.full((2,length),.01,dtype=np.float32)
            start,hist=choose_score(x,12,'numeric')
            self.assertEqual((hist-CONTEXT)%HOP,0)
            self.assertLessEqual(hist,start)
            self.assertLessEqual(start+SCORE+RIGHT,length)
            self.assertEqual(hist==LONG_CONTEXT,length==48000)

    def test_baseline_short_and_long_same_score_grid(self):
        torch.set_num_threads(1);torch.manual_seed(2)
        head=TwoStageCascade(4).n1.eval()
        x=np.random.default_rng(3).normal(0,.01,(2,48000)).astype(np.float32)
        start,hist=choose_score(x,3,'numeric')
        a=measure_n1(head,x,'fx',start,CONTEXT,1.)
        b=measure_n1(head,x,'fx',start,hist,1.)
        for k in a:self.assertAlmostEqual(a[k],b[k],places=7)

if __name__=='__main__':unittest.main()
