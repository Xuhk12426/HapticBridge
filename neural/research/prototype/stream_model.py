"""Exact-model loading for legacy and POC4 research streaming replays."""
import hashlib
import io
import json
from pathlib import Path

import torch


VARIANTS = ('legacy', 'poc4-baseline', 'poc4-multiscale')
POC4_SOURCE_FILES = ('train_n1_n2_binary.py', 'subband.py', 'n1_n2_poc.py',
                     'train_preliminary.py', 'causal_separator.py',
                     'train_dnr_prototype.py')


def poc4_source_sha256():
    root = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for name in POC4_SOURCE_FILES:
        digest.update(name.encode() + b'\0' + (root / name).read_bytes())
    return digest.hexdigest()


def build_poc4_model(variant):
    from n1_n2_poc import TwoStageCascade
    if variant not in VARIANTS[1:]:
        raise ValueError('Expected an explicit POC4 cascade variant')
    multiscale = variant == 'poc4-multiscale'
    return TwoStageCascade(40 if multiscale else 48, multiscale=multiscale,
                           frequency_layout='ordered')


def load_stream_model(folder, variant='legacy', expected_checkpoint_sha256=None, *, expected_run=None):
    """Use an explicit variant; fail closed on hash, config or model mismatch.

    For POC4 the expected current.pt hash must come from the independently
    verified handoff, not be inferred from the checkpoint under test.
    Only complete checkpoints are accepted. No training or source audio.
    """
    folder = Path(folder)
    if variant == 'legacy':
        from train_preliminary import make_model, canonical, sha
        report = json.loads((folder / 'subband.json').read_bytes())
        data = (folder / 'subband.pt').read_bytes()
        digest = sha(data)
        if digest != report['checkpoint'] or (expected_checkpoint_sha256 is not None
                                              and digest != expected_checkpoint_sha256):
            raise ValueError('checkpoint mismatch')
        state = torch.load(io.BytesIO(data), map_location='cpu', weights_only=True)
        if sha(canonical(report['config'])) != state['config_sha256']:
            raise ValueError('config mismatch')
        model = make_model('subband', 16)
    elif variant in VARIANTS[1:]:
        if (not isinstance(expected_checkpoint_sha256, str)
                or len(expected_checkpoint_sha256) != 64
                or any(c not in '0123456789abcdef' for c in expected_checkpoint_sha256)):
            raise ValueError('POC4 requires the verified current.pt SHA256')
        from train_dnr_prototype import exact_bytes, unique_json
        run = unique_json(exact_bytes(folder / 'run.json'))
        if expected_run is not None and run != expected_run:
            raise ValueError('POC4 run config changed during validation')
        data = exact_bytes(folder / 'current.pt', expected_sha=expected_checkpoint_sha256, cap=128*1024**2)
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected_checkpoint_sha256:
            raise ValueError('checkpoint mismatch')
        if (run.get('schema') != 'HB-N1N2-BINARY-POC-4'
                or run.get('variant') != variant.removeprefix('poc4-')
                or run.get('width') != (40 if variant == 'poc4-multiscale' else 48)
                or run.get('source_sha256') != poc4_source_sha256()):
            raise ValueError('POC4 source/config/variant mismatch')
        state = torch.load(io.BytesIO(data), map_location='cpu', weights_only=True)
        if (state.get('config') != run or state.get('cursor') != run.get('updates')
                or type(run.get('updates')) is not int or run['updates'] < 1):
            raise ValueError('Checkpoint config or completion mismatch')
        model = build_poc4_model(variant)
        if (sum(p.numel() for p in model.n1.parameters()) != run.get('parameters_per_head')
                or sum(p.numel() for p in model.parameters()) != run.get('total_parameters')):
            raise ValueError('POC4 parameter budget mismatch')
    else:
        raise ValueError('Unknown streaming variant')
    if variant in VARIANTS[1:]:
        expected = model.state_dict()
        observed = state['model']
        if (set(expected) != set(observed) or any(not isinstance(observed[k], torch.Tensor)
                or observed[k].shape != expected[k].shape or observed[k].dtype != expected[k].dtype
                or not torch.isfinite(observed[k]).all() for k in expected)):
            raise ValueError('POC4 weight key, shape, dtype or finite check failed')
    model.load_state_dict(state['model'], strict=True)
    return model.eval(), digest
