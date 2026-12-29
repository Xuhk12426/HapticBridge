import gzip
import json
import unittest
import numpy as np

from teacher_pan import MANIFEST, demix, pan


class SpatialTest(unittest.TestCase):
    def test_nonstationary_overlap(self):
        # Orthogonal within each block but fully overlapping in time.
        rng = np.random.default_rng(9)
        z = np.stack([np.linalg.qr(rng.normal(size=(960,2)))[0] for _ in range(8)])
        z[::2,:,0] *= .1
        z[1::2,:,0] *= .4
        y = z.reshape(-1,2).T[:,:,None] * np.stack([pan(10),pan(34)])[:,None,:]
        x = y.sum(0)
        stems = demix(x)
        np.testing.assert_allclose(stems.sum(0), x, atol=1e-10)
        self.assertLess(min(np.linalg.norm(stems-y), np.linalg.norm(stems[::-1]-y)), 1e-9)
        swapped = demix(x[:,::-1])[:,:,::-1]
        self.assertLess(min(np.linalg.norm(swapped-y), np.linalg.norm(swapped[::-1]-y)), 1e-9)

    def test_rank_one_and_silence(self):
        for gain in (0.,.02):
            x = np.random.default_rng(1).normal(size=(9600,1))*gain*pan(21)
            np.testing.assert_array_equal(demix(x), x[None])

    def test_no_family_overlap(self):
        with gzip.open(MANIFEST) as f:
            records = list(map(json.loads,f))
        dev, held = [[r for r in records if r['split']==split] for split in ('train','validation')]
        self.assertEqual((len(dev),len(held),len({r['group'] for r in held})),(192,62,62))
        for key in ('dataset_id','group','sha256','fingerprint','sketch'):
            self.assertTrue({r[key] for r in dev}.isdisjoint(r[key] for r in held))
        for r in dev+held:
            self.assertIn(r['label'],('physical','dialogue'))
            self.assertIn(r['license'],('CC0-1.0','CC-BY-3.0','CC-BY-4.0'))
            self.assertTrue(r['eligible'] and r['credit'] and not r['reasons'])
