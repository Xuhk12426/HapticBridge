"""Independent failure probes. Run from the repository with unittest discover."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch

from evaluate import gates, metrics, summarize
from local_guard import Guard
from mix import features, verify
from models import Candidate, KINDS
from oracle import compare
from train import restore, save


class Probes(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_no_future(self):
        torch.manual_seed(36)
        a = torch.rand(3,40,42)
        b = a.clone()
        b[:,20:] = torch.rand_like(b[:,20:])
        for k in KINDS:
            net = Candidate(k)
            f = lambda x: net(x,net.initial(3))[0]
            torch.testing.assert_close(f(a)[:,:20],f(b)[:,:20],rtol=0,atol=0)
            self.assertTrue((f(a) != f(b)).any())

    def test_oracle_null_and_lateral(self):
        a = np.zeros((2400,2))
        a[:,0] = np.sin(np.arange(2400)*.03)
        self.assertEqual(features(a-a).max(),0)
        self.assertAlmostEqual(compare(a,-a)['independent'],1)
        result = compare(a,a[:,::-1])
        self.assertLess(result['independent'],1e-5)
        self.assertGreater(result['linked'],.5)

    def test_corruption(self):
        guard = Guard(self.root)
        for i in range(3):
            save(self.root,dict(identity='a',step=i),i,guard)
        (self.root/'2.pt').write_bytes(b'EOF')
        self.assertEqual(restore(self.root,'a')['step'],1)
        with self.assertRaises(ValueError):
            restore(self.root,'b')
        for i in range(2):
            (self.root/f'{i}.pt').write_bytes(b'EOF')
        with self.assertRaises(ValueError):
            restore(self.root,'a')

    def test_group_and_hash(self):
        import hashlib
        p = self.root/'source'
        p.write_bytes(b'1')
        row = dict(eligible=True,path=str(p),split='train',group='pack',
                   license='CC0',confidence=1,fingerprint='1',sha256=hashlib.sha256(b'1').hexdigest())
        manifest = self.root/'manifest.jsonl'
        manifest.write_text(json.dumps(row)+'\n')
        verify(self.root)
        with manifest.open('a') as f:
            f.write(json.dumps(dict(row,split='test'))+'\n')
        with self.assertRaisesRegex(ValueError,'leakage'):
            verify(self.root)
        p.write_bytes(b'2')
        with self.assertRaisesRegex(ValueError,'changed'):
            verify(self.root)

    def test_reject_mute_swap_and_late(self):
        x = np.zeros((40,2))
        x[10:25,0] = 1500
        labels = [('lateral',0,40)]
        for signal,bad in [(x[:,::-1],'direction'),(x*0,'retention'),(np.roll(x,2,0),'lag_ms')]:
            report = summarize(metrics(dict(v2=x,neural=signal,clean=x),labels))
            fails = gates(report['neural'],dict(failed=False,hits=40,inferenceP99Ms=1,blockP99Ms=2))
            self.assertTrue(any('lateral.'+bad in s for s in fails))

    def test_no_false_success_for_empty_report(self):
        self.assertTrue(gates({},dict(failed=False,hits=0,inferenceP99Ms=None,blockP99Ms=0)))


if __name__=='__main__':
    unittest.main()
