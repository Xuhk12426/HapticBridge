import unittest

import torch

from deadline_replay import Playout
from service_replay import simulate, compare, PERIOD


class ReplayTests(unittest.TestCase):
    def test_pcm16_bounds(self):
        p = Playout(1)
        x = torch.zeros(2,240)
        x[0] = -1
        x[1] = 32767/32768
        self.assertIsNone(p.tick(x))
        self.assertFalse(p.submit(p.epoch,0,torch.ones_like(x)))
        with self.assertRaises(ValueError):
            p.tick(torch.ones_like(x))
        self.assertTrue(p.submit(p.epoch,0,x))
        torch.testing.assert_close(p.tick(x)[2],x)

    def test_alignment_against_required_input(self):
        # Independently reason from the last FFT frame covering each
        # requested output interval, instead of replaying service.
        n = 240
        for d in (3,4):
            v = simulate([0]*n,[PERIOD*i for i in range(n)],delay=d)
            misses = sum(384+((240*(i+1)+127)//128)*128 > 240*(i+d)
                         for i in range(n-d))
            self.assertEqual(v['fallback'],misses)
            self.assertEqual(misses,29 if d==3 else 0)

    def test_exact_deadline_and_epoch(self):
        # With delay 4 the required third chunk for block 0 may complete
        # exactly at 20 ms. One extra microsecond forces fallback.
        polls = [PERIOD*i for i in range(5)]
        self.assertEqual(simulate([0,0,10000,0,0],polls)['fallback'],0)
        self.assertEqual(simulate([0,0,10001,0,0],polls)['fallback'],1)
        v = simulate([0]*10,[PERIOD*i for i in range(10)],epoch_ticks=5)
        self.assertEqual((v['processed_resets'],v['emitted'],v['fallback']),(2,2,0))
        self.assertGreater(v['stale'],0)

    def test_bounded_overload_and_recovery(self):
        service = [45000]+[1500]*99
        result = compare(dict(eager=service,traced=service))
        for clock in result.values():
            for pair in clock.values():
                self.assertEqual(pair['eager'],pair['traced'])
                r = pair['eager']
                self.assertEqual(r['max_waiting'],3)
                self.assertGreater(r['dropped_inputs'],0)
                self.assertGreater(r['processed_resets'],1)
                self.assertGreater(r['fallback'],0)
                self.assertLess(r['fallback'],r['emitted'])

    def test_invalid_trace(self):
        for times, arrivals in [([],[]), ([1,-1],[0,5000]), ([0,0],[0,1]),
                                ([1,2],[8000,5000]), ([1,2],[0])]:
            with self.assertRaises(ValueError):
                simulate(times,arrivals)
