"""Frozen POC4 development-only diagnostic, never training or DnR qualification.

Actual N1->N2 uses a single complex-STFT cascade and shared WOLA. Clean-input
N2 is a separate counterfactual, not a deployable path. No test audio is opened.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import torch
from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from stream_model import load_stream_model
from train_n1_n2_binary import bounded_panel
from train_preliminary import CONTEXT, SCORE, ROLES, validate_manifest, mixture, decode
from train_dnr_prototype import exact_bytes, unique_json

BLOCK = 240
QUIET_RMS = 10 ** (-65 / 20)


def prepare_panel(manifest_raw, panel_raw, run):
    """Bind the precise original panel and recording-family split before decode."""
    expected, _ = bounded_panel(manifest_raw)
    if (expected != panel_raw or hashlib.sha256(manifest_raw).hexdigest() != run.get('manifest_sha256')
            or hashlib.sha256(panel_raw).hexdigest() != run.get('training_panel_sha256')):
        raise ValueError('POC4 exact source manifest or panel mismatch')
    if run.get('schema') != 'HB-N1N2-BINARY-POC-4' or run.get('updates') != 200:
        raise ValueError('Expected a completed POC4 200-update run')
    buckets = validate_manifest(panel_raw)
    return {key: rows for key, rows in buckets.items() if key[0] == 'val'}


def decode_validation(root, buckets):
    bank, receipts, hashes = {}, {}, set()
    for key, rows in buckets.items():
        if key[0] != 'val':
            raise ValueError('Diagnostic can only decode the development validation panel')
        bank[key] = []
        for row in rows:
            samples, receipt = decode(root, row)
            if receipt['decoded_sha256'] in hashes:
                raise ValueError('Duplicate decoded source PCM')
            hashes.add(receipt['decoded_sha256'])
            receipts[row['id']] = receipt
            bank[key].append((row, samples))
    return bank, receipts


def measure(pred, target, mixture_pcm):
    """Measure all 5 ms blocks, including absent and very quiet references."""
    def crop(x):
        a = np.asarray(x, dtype=np.float64)[..., CONTEXT:CONTEXT + SCORE]
        if a.shape != (2, SCORE) or not np.isfinite(a).all():
            raise ValueError('Invalid finite stereo scored interval')
        return a.reshape(2, -1, BLOCK)
    p, y, x = (crop(v) for v in (pred, target, mixture_pcm))
    reference = np.square(y).sum(axis=(0, 2))
    estimate = np.square(p).sum(axis=(0, 2))
    error = np.square(p - y).sum(axis=(0, 2))
    source_mix = np.square(x).sum(axis=(0, 2))
    quiet = (reference > 0) & (reference < 2 * BLOCK * QUIET_RMS ** 2)
    stratified = {'zero': reference == 0, 'quiet': quiet, 'ordinary': (reference > 0) & ~quiet}
    def aggregate(mask):
        ref, out, err, mix = (float(v[mask].sum()) for v in (reference, estimate, error, source_mix))
        return {'blocks': int(mask.sum()), 'target_energy': ref, 'output_energy': out,
                'error_energy': err, 'mixture_energy': mix,
                'relative_error_power': err / ref if ref > 0 else None,
                'output_target_power_ratio': out / ref if ref > 0 else None,
                'error_mixture_power_ratio': err / mix if mix > 0 else None}
    return {'all': aggregate(np.ones(len(reference), dtype=bool)),
            'strata': {k: aggregate(m) for k, m in stratified.items()},
            'target_rms_lr': np.sqrt(np.square(y).mean(axis=(1, 2))).tolist(),
            'output_rms_lr': np.sqrt(np.square(p).mean(axis=(1, 2))).tolist()}


def connected_groups(rows):
    """Transitive closure of shared declared aliases; repeated aliases are not votes."""
    parent = list(range(len(rows)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    def union(i, j):
        parent[find(i)] = find(j)
    owners = {}
    for i, row in enumerate(rows):
        for src in row['sources']:
            for alias in src['families']:
                if alias in owners:
                    union(i, owners[alias])
                else:
                    owners[alias] = i
    groups = {}
    for i in range(len(rows)):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def mean_present(values):
    v = [x for x in values if x is not None]
    return float(np.mean(v)) if v else None


def macro(rows, keys):
    """Equal case weighting within each connected component, equal components.

    Report pooled energy ratios separately; they can favor louder examples.
    A zero target has no relative-to-target denominator, but leakage remains.
    """
    result = {}
    components = connected_groups(rows)
    selectors = {'all': lambda v: v['all'], **{
        k: (lambda v, name=k: v['strata'][name]) for k in ('zero','quiet','ordinary')}}
    for key in keys:
        result[key] = {}
        for name, select in selectors.items():
            values = []
            for group in components:
                totals = [select(rows[i]['metrics'][key]) for i in group]
                totals = [v for v in totals if v['blocks'] > 0]
                if not totals:
                    continue
                reference = sum(v['target_energy'] for v in totals)
                error = sum(v['error_energy'] for v in totals)
                mix_energy = sum(v['mixture_energy'] for v in totals)
                values.append({'rows': len(totals), 'blocks': sum(v['blocks'] for v in totals),
                               'target_energy': reference, 'error_energy': error,
                               'output_energy': sum(v['output_energy'] for v in totals), 'mixture_energy': mix_energy,
                               'mean_case_relative_error_power': mean_present(v['relative_error_power'] for v in totals),
                               'mean_case_error_mixture_power_ratio': mean_present(v['error_mixture_power_ratio'] for v in totals),
                               'pooled_relative_error_power': error/reference if reference > 0 else None,
                               'pooled_error_mixture_power_ratio': error/mix_energy if mix_energy > 0 else None})
            result[key][name] = {'components': len(components), 'components_with_blocks': len(values),
                'positive_reference_components': sum(v['mean_case_relative_error_power'] is not None for v in values),
                'macro_relative_error_power': mean_present(v['mean_case_relative_error_power'] for v in values),
                'macro_error_mixture_power_ratio': mean_present(v['mean_case_error_mixture_power_ratio'] for v in values),
                'groups': values}
    return result


def paired_delta(actual, clean):
    """Subtract clean N2 error/leakage from actual N2 on identical references."""
    def diff(a, b):
        if a['blocks'] != b['blocks'] or a['target_energy'] != b['target_energy'] or a['mixture_energy'] != b['mixture_energy']:
            raise ValueError('Paired metric reference mismatch')
        return {k+'_delta': a[k]-b[k] if a[k] is not None and b[k] is not None else None
                for k in ('relative_error_power','error_mixture_power_ratio','error_energy','output_energy')}
    return {'all': diff(actual['all'],clean['all']),
            'strata': {k: diff(actual['strata'][k], clean['strata'][k]) for k in actual['strata']}}


def actual_and_clean(model, x, target):
    """Single WOLA for actual cascade; no extra residual re-analysis."""
    clean_residual = target[1] + target[2]
    peak = float(max(np.max(np.abs(x)), np.max(np.abs(clean_residual)), np.max(np.abs(target))))
    common_gain = min(1.0, .95 / max(peak, 1e-12))
    x = np.asarray(x * common_gain, dtype=np.float32)
    target = np.asarray(target * common_gain, dtype=np.float32)
    xt = torch.from_numpy(x[None])
    clean_residual = target[1] + target[2]
    with torch.inference_mode():
        actual = full_sequence(model, xt)[0].cpu().numpy()
        clean = full_sequence(SoloStage(model.n2, 'n2').eval(), torch.from_numpy(clean_residual[None]))[0].cpu().numpy()
    return x, target, actual, clean, common_gain


def model_hash(model):
    h = hashlib.sha256()
    for name, tensor in model.state_dict().items():
        h.update(name.encode() + b'\0' + tensor.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--run-folder', type=Path, required=True)
    p.add_argument('--checkpoint-sha256', required=True)
    p.add_argument('--variant', choices=('poc4-baseline', 'poc4-multiscale'), required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--threads', type=int, default=1)
    a = p.parse_args()
    if a.output.exists() or not 1 <= a.threads <= 16:
        raise ValueError('New output path and bounded positive thread count required')
    manifest_raw = exact_bytes(a.manifest)
    panel_raw = exact_bytes(a.run_folder / 'training_panel.json')
    run = unique_json(exact_bytes(a.run_folder / 'run.json'))
    buckets = prepare_panel(manifest_raw, panel_raw, run)
    # The caller must supply independently rights-reviewed and authorized media.
    torch.set_num_threads(a.threads); torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    model, digest = load_stream_model(a.run_folder, a.variant, a.checkpoint_sha256, expected_run=run)
    if any(not torch.isfinite(value).all() for value in model.state_dict().values()):
        raise ValueError('Nonfinite frozen state')
    before = model_hash(model)
    bank, receipts = decode_validation(a.root, buckets)
    # Predetermined diagnostics; neither choose cases from model predictions nor
    # advance the acceptance curriculum. Native stereo quality remains untested.
    seed = run['seed'] + 1
    specs = [('isolated', i, False) for i in range(18)] + [('pairs', i, True) for i in range(12)]
    rows = []
    for stage, index, comparable in specs:
        x, target, meta = mixture(bank, 'val', stage, index, seed, replay=False,
                                  channel_mode='matched_mono', quiet_design=False, comparable=comparable)
        x, target, actual, clean, gain = actual_and_clean(model, x, target)
        residual = target[1] + target[2]
        metrics = {'n1_dialogue': measure(actual[0], target[0], x),
                   'n1_actual_residual': measure(actual[1]+actual[2], residual, x),
                   'n2_clean_music': measure(clean[1], target[1], x),
                   'n2_clean_fx': measure(clean[2], target[2], x),
                   'n2_actual_music': measure(actual[1], target[1], x),
                   'n2_actual_fx': measure(actual[2], target[2], x)}
        rows.append({'stage': stage, 'index': index, 'active': meta['active'],
                     'sources': meta['sources'], 'case_transform': meta, 'common_gain': gain,
                     'metrics': metrics, 'paired_clean_to_actual_error_delta': {
                         role: paired_delta(metrics['n2_actual_'+role],metrics['n2_clean_'+role])
                         for role in ('music','fx')}})
    if model_hash(model) != before:
        raise RuntimeError('Frozen model parameters changed')
    summary = {}
    for row in rows:
        key = '+'.join(row['active'])
        summary.setdefault(key, []).append(row)
    summary = {k: macro(v, list(v[0]['metrics'])) for k, v in summary.items()}
    result = {'scope': 'frozen development-only diagnostic; no training, final test or POC GO',
              'checkpoint_sha256': digest, 'manifest_sha256': run['manifest_sha256'],
              'training_panel_sha256': run['training_panel_sha256'], 'seed': seed,
              'decoded_validation_sources': receipts, 'model_sha256': before, 'rows': rows,
              'summary': summary, 'family_limit': 'Declared alias closure only, not near-duplicate clearance'}
    with a.output.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False); f.write('\n')

if __name__ == '__main__':
    main()
