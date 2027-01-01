"""POC4 graph and checkpoint selection mechanics; no training or audio corpus."""
import hashlib
import json
import random
import tempfile
import unittest
from pathlib import Path

import torch

from causal_separator import Stream
from stream_model import VARIANTS, build_poc4_model, load_stream_model, poc4_source_sha256
from traced_hop import checked_graph


class POC4StreamingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)

    @torch.no_grad()
    def test_current_variants_trace_parity_reset_and_stream_isolation(self):
        for variant, expected_parameters in zip(VARIANTS[1:], (82086, 84126)):
            with self.subTest(variant=variant):
                torch.manual_seed(5731)
                model = build_poc4_model(variant).eval()
                self.assertEqual(sum(p.numel() for p in model.n1.parameters()),
                                 expected_parameters)
                graph, error = checked_graph(model)
                self.assertLessEqual(error, 2e-6)
                if variant == 'poc4-multiscale':
                    self.assertEqual([v.size(2) for v in graph.zero[0][1]],
                                     [2, 4, 8, 16, 32, 64])
                a, b, ref = Stream(graph), Stream(graph), Stream(model)
                rng = torch.Generator().manual_seed(52)

                def compare(left, right):
                    self.assertEqual(left.start, right.start)
                    torch.testing.assert_close(left.samples, right.samples, atol=2e-6, rtol=0)

                for _ in range(8):
                    x = torch.randn(1, 2, 240, generator=rng) * .05
                    a.push(-x)
                    compare(b.push(x), ref.push(x))
                compare(b.flush(), ref.flush())
                a.reset()
                b.reset()
                ref.reset()
                for _ in range(6):
                    x = torch.randn(1, 2, 240, generator=rng) * .03
                    compare(a.push(x), ref.push(x))
                compare(a.flush(), ref.flush())

                z = torch.zeros(1, 1, 2, 257, dtype=torch.complex64)
                with self.assertRaises(ValueError):
                    graph(z, (graph.zero[0],))
                with self.assertRaises(ValueError):
                    graph(z.to(torch.complex128))
                with self.assertRaises(ValueError):
                    graph(z.expand(1, 2, 2, 257))
                # Initial cache tree remains immutable across independent callers.
                def assert_zero(value):
                    if isinstance(value, tuple):
                        for v in value:
                            assert_zero(v)
                    else:
                        self.assertEqual(torch.count_nonzero(value).item(), 0)
                assert_zero(graph.zero)

    def test_verified_poc4_model_checkpoint_selection(self):
        # Random initialized weights and synthetic metadata are only a loader
        # fixture, never a trained checkpoint or POC result.
        for variant in VARIANTS[1:]:
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as destination:
                d = Path(destination)
                model = build_poc4_model(variant)
                run = {'schema': 'HB-N1N2-BINARY-POC-4',
                       'variant': variant.removeprefix('poc4-'),
                       'width': 48 if variant == 'poc4-baseline' else 40,
                       'source_sha256': poc4_source_sha256(),
                       'parameters_per_head': sum(p.numel() for p in model.n1.parameters()),
                       'total_parameters': sum(p.numel() for p in model.parameters()),
                       'updates': 200}
                (d/'run.json').write_text(json.dumps(run))
                state = {'config': run, 'cursor': 200, 'model': model.state_dict(),
                         'rng_state': random.Random(99).getstate(),
                         'torch_rng_state': torch.get_rng_state()}
                torch.save(state, d/'current.pt')
                digest = hashlib.sha256((d/'current.pt').read_bytes()).hexdigest()
                loaded, returned_digest = load_stream_model(d, variant, digest)
                self.assertEqual(digest, returned_digest)
                self.assertFalse(loaded.training)
                self.assertEqual(model.state_dict().keys(), loaded.state_dict().keys())
                for key, before in model.state_dict().items():
                    torch.testing.assert_close(before, loaded.state_dict()[key], atol=0, rtol=0)
                with self.assertRaises(ValueError):
                    load_stream_model(d, variant)
                with self.assertRaises(ValueError):
                    load_stream_model(d, variant, 'a' * 64)
                other = VARIANTS[1] if variant == VARIANTS[2] else VARIANTS[2]
                with self.assertRaises(ValueError):
                    load_stream_model(d, other, digest)

                with self.assertRaises(ValueError):
                    load_stream_model(d, variant, digest, expected_run=dict(run, width=-1))
                key = next(iter(state['model']))
                value = state['model'][key].clone()
                for bad in (value.double(), torch.full_like(value, float('nan'))):
                    state['model'][key] = bad
                    torch.save(state, d/'current.pt')
                    digest = hashlib.sha256((d/'current.pt').read_bytes()).hexdigest()
                    with self.assertRaises(ValueError):
                        load_stream_model(d, variant, digest)
                state['model'][key] = value
                state['cursor'] = 199
                torch.save(state, d/'current.pt')
                digest = hashlib.sha256((d/'current.pt').read_bytes()).hexdigest()
                with self.assertRaises(ValueError):
                    load_stream_model(d, variant, digest)
                run['source_sha256'] = 'a' * 64
                (d/'run.json').write_text(json.dumps(run))
                with self.assertRaises(ValueError):
                    load_stream_model(d, variant, digest)


if __name__ == '__main__':
    unittest.main()
