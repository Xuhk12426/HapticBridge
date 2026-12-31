import unittest
import torch
from curriculum import current, decision
from train_preliminary import make_model, full_sequence, stateful


class Gates(unittest.TestCase):
    def test_reject_and_replay(self):
        from curriculum import stage_decision
        rows = [dict(active=[r], fx_output_rms=.1, mix_rms=1,
                     physical=dict(count=10, strict_retained_bins=9),
                     fx_relative_error=.1) for r in ['dx','mx','fx']]
        for row in rows:
            is_fx = row['active'] == ['fx']
            row['actual_renderer'] = dict(scored_blocks=40,clean_energy=1 if is_fx else 0,
                clean_threshold_active_blocks=10 if is_fx else 0,
                candidate_strict_retained_active_blocks=9 if is_fx else 0,
                baseline_energy=1,candidate_energy=1 if is_fx else .01)
        dev = {'isolated': {'rows': rows}}
        def replay():
            return current([dict(step=1, stage='isolated', development=dev,
                                 decision=stage_decision('isolated', dev))], 1)
        self.assertEqual(replay(), 'pairs')
        rows[0]['fx_output_rms'] = .3
        self.assertIsNone(replay())
        dev['pairs'] = {'rows':[dict(r,active=[r['active'][0],'fx']) for r in rows[:2]]}
        self.assertIn('isolated/dx_leak',decision('pairs',dev)['failed'])
        with self.assertRaises(ValueError):
            current([dict(step=1, stage='pairs')], 1)

    @torch.no_grad()
    def test_stream(self):
        torch.set_num_threads(1)
        x = torch.randn(1,2,4099)*.1
        for kind in ['subband_context','subband','subband_direct','subband_signed',
                     'subband_real']:
            model = make_model(kind,8).eval()
            y = full_sequence(model,x)
            torch.testing.assert_close(y.sum(1),x,atol=1e-6,rtol=0)
            torch.testing.assert_close(stateful(model,x,[1,17,257,1000]),y,atol=1e-6,rtol=0)
            z=x.clone()
            z[...,2511:]=0
            torch.testing.assert_close(full_sequence(model,z)[...,:2000],y[...,:2000])

    def test_deadline_handoff(self):
        from deadline_replay import Playout
        p = Playout()
        epoch = p.epoch
        a = torch.ones(2,240)*.1
        for i in range(3):
            self.assertIsNone(p.tick(a*i))
        self.assertTrue(p.submit(epoch,0,-a))
        self.assertFalse(p.submit(epoch,0,a))
        self.assertFalse(p.submit(epoch,2,a*float('nan')))
        torch.testing.assert_close(p.tick(a)[2],-a)
        torch.testing.assert_close(p.tick(a)[2],a)
        self.assertFalse(p.submit(epoch,1,a))
        self.assertEqual(p.missed,1)
        p.reset()
        self.assertIsNone(p.tick(a))
        self.assertFalse(p.submit(epoch,0,a))
        for i in range(10000):
            result=p.tick(a)
            if i>=2:
                self.assertEqual(result[1],i-2)
            self.assertLessEqual(len(p.raw),3)
            self.assertFalse(p.ready)

    @torch.no_grad()
    def test_signed_mask_multiple_windows(self):
        from scaled_capacity import synthesis
        torch.set_num_threads(1)
        x=torch.randn(1,2,5000)*.1
        for frame in (512,1024,2048):
            model=make_model('subband_signed',8).eval()
            y=synthesis(model,x,frame,frame//4)
            self.assertEqual(tuple(y.shape),(1,3,2,5000))
            torch.testing.assert_close(y.sum(1),x,atol=2e-6,rtol=0)
