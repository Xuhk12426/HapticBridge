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
        # Isolate file corruption from the preceding partition violation.
        manifest.write_text(json.dumps(row)+'\n')
        p.write_bytes(b'2')
        with self.assertRaisesRegex(ValueError,'changed'):
            verify(self.root)

    def test_bank_cannot_cross_splits(self):
        import hashlib
        rows = []
        for name in ('train','validation'):
            p = self.root/name
            p.write_bytes(name.encode())
            rows.append(dict(eligible=True,path=str(p),split=name,group=name,
                             license='fixture',evidence='test',confidence=1,
                             parent_sha256='same bank',fingerprint=name,
                             sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
        (self.root/'manifest.jsonl').write_text('\n'.join(map(json.dumps,rows)))
        with self.assertRaisesRegex(ValueError,'container leakage'):
            verify(self.root)

    def test_reject_mute_swap_and_late(self):
        x = np.zeros((40,2))
        x[10:25,0] = 1500
        labels = [dict(label='lateral',start=0,end=40)]
        for signal,bad in [(x[:,::-1],'direction'),(x*0,'retention'),(np.roll(x,2,0),'lag_ms')]:
            report = summarize(metrics(dict(v2=x,neural=signal,clean=x),labels))
            fails = gates(report['neural'],dict(failed=False,hits=40,inferenceP99Ms=1,blockP99Ms=2))
            self.assertTrue(any('lateral.'+bad in s for s in fails))

    def test_all_attacks_and_control(self):
        clean = np.zeros((80,2))
        clean[6:12,0] = clean[21:28,0] = 20
        seg = dict(label='quiet',start=0,end=40,level=.125,source=3,side=0,
                   control=40,speech_over_cue=3,onsets=[6,21])
        def score(out,bg=None):
            signal = out.copy()
            if bg is not None:
                signal[40:] = bg[:40]
            rows = metrics(dict(v2=clean,neural=signal,clean=clean),[seg])
            return summarize(rows)['neural']['quiet']
        self.assertEqual(score(clean)['missed'],0)
        self.assertEqual(score(clean,clean)['missing'],2)
        self.assertEqual(score(clean[:,::-1])['missed'],2)
        lost = clean.copy()
        lost[20:] = 0
        report = score(lost)
        self.assertEqual((report['missing'],report['lag_ms']['n']),(1,1))
        late = clean.copy()
        late[20:] = np.roll(late[20:],2,axis=0)
        report = score(late)
        self.assertEqual((report['missed'],report['missing']),(1,0))
        self.assertEqual(report['lag_ms']['max'],10)
        self.assertIn('quiet.lag_ms.max 10',gates({'quiet':report},{}))
        with self.assertRaises(ValueError):
            score(clean*np.nan)

    def test_pool_before_log(self):
        ref = np.repeat([[2.,2.],[200.,200.]],10,axis=0)
        env = dict(clean=ref*0,v2=ref,neural=np.full_like(ref,2))
        segments = [dict(label='dialogue',start=i,end=i+10) for i in (0,10)]
        result = summarize(metrics(env,segments))['neural']['dialogue']['attenuation_db']
        self.assertAlmostEqual(result['mean'],20.)
        self.assertAlmostEqual(result['pooled'],10*np.log10(5000.5))

    def test_deadline_accounting(self):
        bench = dict(failed=False,hits=39,misses=0,blocks=40,delayed=True,
                     startupOrReset=1,inferenceP99Ms=1,blockP99Ms=2)
        baseline = gates({},bench,True)
        for change in [dict(hits=38,startupOrReset=2),dict(misses=1,hits=38),
                       dict(delayed=False),dict(blockP99Ms=float('nan')),dict(blockP99Ms=5)]:
            self.assertGreater(len(gates({},bench|change,True)),len(baseline))

    def test_real_optimizer_recovery(self):
        import soundfile as sf
        from train import fit, validation
        from local_guard import Pause
        from unittest.mock import patch

        root = self.root
        rows = []
        for split in ('train','validation'):
            for i,label in enumerate(('dialogue','effect')):
                p = root/(split+label+'.wav')
                sf.write(p,.2*np.sin(np.arange(12000)*(.02+i*.1)),48000)
                rows.append(dict(eligible=True,path=str(p),label=label,group=p.stem,split=split,
                                 channels=1,license='test fixture',confidence=1))
        (root/'manifest.jsonl').write_text('\n'.join(map(json.dumps,rows)))
        batches = validation(root,count=2)
        config = dict(device='cpu',batch_size=2,workers=0,accumulation=2,prefetch=0,
                      amp=False,manifest='test')
        class Interrupt(Guard):
            def progress(self,step,**kwargs):
                self.step = step

            def check(self):
                if getattr(self,'step',0)==3:
                    raise Pause('simulated cancellation')
        def trial(folder,guard):
            return fit(root,root/folder,config,guard,'gru',6,batches,2,60)

        with patch('train.export',return_value={}):
            trial('control',Guard(root))
            with self.assertRaises(Pause):
                trial('resume',Interrupt(root))
            trial('resume',Guard(root))
        identity = dict(config=config,kind='gru',steps=6,interval=2,version=2)
        a,b = (restore(root/name/'checkpoints',identity) for name in ('control','resume'))
        self.assertEqual(b['position'],24)
        self.assertEqual(a['focus'],b['focus'])
        for k in ('model','optimizer','scheduler','scaler','metrics','stage','best'):
            torch.testing.assert_close(a[k],b[k],rtol=0,atol=0)
        with patch('train.export',side_effect=Pause('export')):
            with self.assertRaises(Pause):
                trial('resume',Guard(root))
        config['manifest']='changed'
        with self.assertRaisesRegex(ValueError,'changed'):
            trial('resume',Guard(root))

    def test_torn_best_and_holdout(self):
        from train import run
        for generation in (1,2):
            save(self.root,dict(identity='x',step=generation,best=1/generation),
                 f'best-{generation%2}',Guard(self.root))
        (self.root/'best-0.pt.sha256').write_text('torn')
        self.assertEqual(restore(self.root,'x',True)['step'],1)
        (self.root/'holdout.used').touch()
        with self.assertRaisesRegex(ValueError,'already opened'):
            run(self.root,True)

    def test_real_stem_target_is_rejected(self):
        from evaluate import quality_gates
        folder = Path(__file__).parent/'evidence'/'replay'
        results = json.loads((folder/'probes'/'summary.json').read_text())
        for name in ('linked','stem_ratio'):
            errors = quality_gates(results[name])
            self.assertTrue(any(s.startswith('quiet.detected') for s in errors))
        self.assertEqual(results['stem_ratio']['quiet']['events'],55)
        self.assertEqual(results['stem_ratio']['quiet']['missed'],23)

    def test_no_false_success_for_empty_report(self):
        self.assertTrue(gates({},dict(failed=False,hits=0,inferenceP99Ms=None,blockP99Ms=0)))


if __name__=='__main__':
    unittest.main()
