"""Finalize completed binary-head checkpoints without rerunning training."""
import argparse
import hashlib
import json
from pathlib import Path

import torch

from n1_n2_poc import TwoStageCascade
from train_preliminary import validate_manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raw = args.manifest.read_bytes()
    manifest_hash = hashlib.sha256(raw).hexdigest()
    validate_manifest(raw)
    run = json.loads((args.output / 'run.json').read_text())
    panel_raw = (args.output / 'training_panel.json').read_bytes()
    if hashlib.sha256(panel_raw).hexdigest() != run['training_panel_sha256']:
        raise ValueError('saved training panel differs from checkpoint configuration')
    buckets = validate_manifest(panel_raw)
    checkpoint_path = args.output / 'current.pt'
    checkpoint = torch.load(checkpoint_path, map_location='cpu', weights_only=False)
    if run['manifest_sha256'] != manifest_hash or checkpoint['config'] != run:
        raise ValueError('manifest or saved run configuration differs from checkpoint')
    if checkpoint['cursor'] != run['updates']:
        raise ValueError('training checkpoint is incomplete')

    model = TwoStageCascade(run['width'], multiscale=run['variant'] == 'multiscale',
                            frequency_layout='ordered')
    model.load_state_dict(checkpoint['model'])
    pretrained = args.output / 'pretrained_heads.pt'
    torch.save({'n1': model.n1.state_dict(), 'n2': model.n2.state_dict(), 'config': run}, pretrained)
    train_count = sum(len(buckets[('train', role)]) for role in ('dx', 'mx', 'fx'))
    val_count = sum(len(buckets[('val', role)]) for role in ('dx', 'mx', 'fx'))
    val_music_families = sorted({family for row in buckets[('val', 'mx')]
                                 for family in row.get('families', [row.get('family')])})
    result = {
        'scope': 'isolated binary head pretraining diagnostic; no mixed-source acceptance or DnR qualification',
        'manifest_sha256': manifest_hash,
        'decoded_source_count': train_count + val_count,
        'train_source_rows': train_count,
        'validation_source_rows': val_count,
        'train_examples': {'n1': 36, 'n2': 24},
        'validation_examples': {'n1': 18, 'n2': 12},
        'validation_music_source_families': len(val_music_families),
        'validation_music_family_ids': val_music_families,
        'config': run,
        'elapsed_seconds': checkpoint.get('elapsed_seconds'),
        'checks': checkpoint['checks'],
        'checkpoint_sha256': hashlib.sha256(checkpoint_path.read_bytes()).hexdigest(),
        'pretrained_heads_sha256': hashlib.sha256(pretrained.read_bytes()).hexdigest(),
    }
    (args.output / 'result.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
