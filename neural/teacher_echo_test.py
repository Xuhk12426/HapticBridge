import gzip
import json
import unittest
import numpy as np

from teacher_echo import cancel, delayed, E, FROZEN, LENGTH, N


class ReferenceTest(unittest.TestCase):
    def test_unknown_lags_and_absence(self):
        rng = np.random.default_rng(90)
        bank = rng.normal(size=(3,LENGTH))
        bank /= np.linalg.norm(bank,axis=1,keepdims=True)
        x = 2*delayed(bank[1],2400)+.5*delayed(bank[1],3018)
        y, taps = cancel(x,bank)
        self.assertEqual(taps,2)
        self.assertLess(np.linalg.norm(y),.01)
        missing = np.delete(bank,1,axis=0)
        np.testing.assert_array_equal(cancel(x,missing)[0],x)
        self.assertEqual(cancel(np.zeros(N),bank)[1],0)

    def test_unexposed_groups(self):
        with gzip.open(FROZEN) as f:
            rows = [r for r in map(json.loads,f) if r['split']=='validation']
        groups = {r['group'] for r in rows}
        self.assertEqual(len(rows),34)
        self.assertEqual(len(groups),34)
        for name in ('interference/unseen-manifest','interference/unseen2-manifest','pan/manifest'):
            with gzip.open(E/(name+'.jsonl.gz')) as f:
                self.assertTrue(groups.isdisjoint(r['group'] for r in map(json.loads,f)))
        for name in ('fsd50k','fsd-speech'):
            with gzip.open(E/f'source-conditioned/{name}-acquisition.json.gz') as f:
                self.assertTrue(groups.isdisjoint(r['group'] for r in json.load(f)['rows']))

    def test_small_grid(self):
        from teacher_echo import expand, search
        refs = list(expand(np.random.default_rng(7).normal(size=(2,LENGTH))))
        for _, rate, v in refs[:3]:
            x = delayed(v,900)+.22*delayed(v,1430)
            y, selected = search(x,refs)
            self.assertEqual(selected,rate)
            self.assertLess(np.linalg.norm(y),.01)
            for bad in (refs[3:],[]):
                np.testing.assert_array_equal(search(x,bad)[0],x)
