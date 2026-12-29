"""Unit checks. Actual paired scores require the NeuralLab CLI run."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import torch

import teacher_fit_astra as a


class FitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)

    def test_pinned_subset_and_prior(self):
        eligible = a.reviewed()
        groups = list(a.sources())
        self.assertEqual(len(groups), 12)
        self.assertEqual(len({r['sha256'] for group in groups for r in group}), 27)
        for effect, speech, music in groups:
            self.assertEqual(music['license'], 'CC0-1.0')
            for row in (effect, speech, music):
                self.assertEqual(row['split'], 'train')
                self.assertNotIn(row['group'], ('oculus', 'LibriSpeech:book:19810', 'holizna'))
        for case in a.prior()['cases']:
            for name in ('effect', 'speech', 'music'):
                if case[name]:
                    self.assertIn(case[name], eligible)

    def test_unverified_audio_rejected_before_decode(self):
        effect = next(a.sources())[0]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/(effect['sha256']+'.wav')).write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'source identity changed'):
                a.crop(root, effect, 240, None)
            (root/'mixed.pcm').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'original fixture changed'):
                a.freeze(root, root/'out', True)

    def test_sign_and_silence(self):
        wave = torch.randn(1, a.CLIP)
        self.assertTrue(torch.equal(a.features(wave, 'magnitude'), a.features(-wave, 'magnitude')))
        for mode in ('complex', 'wave'):
            x = a.features(wave, mode)
            self.assertGreater(x.norm(), 1)
            torch.testing.assert_close(x, -a.features(-wave, mode))
            self.assertEqual(a.features(wave*0, mode).count_nonzero(), 0)

    def test_bound_preserves_rise_and_capped_ratio(self):
        obs = torch.zeros(1, a.FRAMES, 36)
        obs[..., :18] = .03
        target = torch.zeros_like(obs)
        target[..., :18], target[..., 18:] = .06, .04
        pred = a.bound(target, obs)
        torch.testing.assert_close(pred[..., :18], obs[..., :18])
        torch.testing.assert_close(pred[..., 18:], target[..., 18:]/2)
        self.assertEqual(a.bound(target, obs*0).count_nonzero(), 0)

    def test_relative_loss_and_silent_gradient(self):
        t = torch.rand(2, a.FRAMES, 36)*.01
        q = torch.zeros_like(t, requires_grad=True)
        loss = a.physical_loss(q, t)
        loss.backward()
        self.assertTrue(torch.isfinite(q.grad).all())
        self.assertTrue((q.grad < 0).all())
        exact = (t*100).sqrt()
        self.assertEqual(a.physical_loss(exact, t), 0)
        pred = .8*exact
        scale = torch.tensor([.001, 1.]).reshape(2, 1, 1)
        torch.testing.assert_close(a.physical_loss(pred, t),
                                   a.physical_loss(pred*scale.sqrt(), t*scale))

    def test_model_does_not_consult_neighbor_or_pair_order(self):
        for mode in ('wave', 'complex', 'magnitude'):
            x = a.features(torch.randn(3, a.CLIP), mode)
            o = torch.rand(len(x), a.FRAMES, 36)
            net = a.Physical(x.shape[-1])
            net.detail = a.detail_head(x.shape[-1])
            gate = a.suppression(x.shape[-1])
            p = a.predict(net, x, o, gate)
            torch.testing.assert_close(a.predict(net, x.flip(0), o.flip(0), gate), p.flip(0))
            torch.testing.assert_close(a.predict(net, x[1:2], o[1:2], gate), p[1:2])
            self.assertTrue((p[..., :18] <= o[..., :18]).all())
            self.assertTrue((p[..., 18:] <= p[..., :18]).all())
            self.assertEqual(a.predict(net, x, o*0, gate).count_nonzero(), 0)

    def test_polarity_pooling_is_symmetric_and_per_clip(self):
        first = torch.tensor([[[0., 1.]], [[.1, .2]], [[1., 0.]]])
        second = torch.tensor([[[1., 0.]], [[.5, .3]], [[.2, 0.]]])
        expected = torch.tensor([[[.5, .5]], [[.5, .3]], [[1., 0.]]])
        self.assertTrue(torch.equal(a.symmetric(first, second), expected))
        self.assertTrue(torch.equal(a.symmetric(second, first), expected))

    def test_one_bad_positive_blocks_suppression(self):
        for key in ('field_error', 'envelope_error'):
            metrics = dict(field_error=[.01]*12, envelope_error=[.01]*12)
            self.assertTrue(a.physical_ready(metrics))
            metrics[key][-1] = .2
            self.assertFalse(a.physical_ready(metrics))


if __name__ == '__main__':
    unittest.main()
