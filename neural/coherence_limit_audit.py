"""Privileged feasibility diagnostic, never inference, training, or reserve scoring.

Compare the existing grouped mask with the best Euclidean disk projection
for every individual STFT bin on the already-exposed train and dev panels.
Only clean references make either projection possible.
"""
import argparse
from pathlib import Path
import numpy as np
import torch
from teacher_coherence import Separator, feasible, CLIP, HOP, PIN
from teacher_source_conditioned import score_wave
from local_guard import atomic, digest, read
from final_mixture_eval import verify_render_identity


def disk_project(ratio):
    offset = ratio - .5
    return .5 + .5 * offset / offset.abs().clamp_min(.5)


@torch.no_grad()
def audit(work):
    torch.set_num_threads(2)
    net = Separator()
    for name in ('dev', 'train'):
        root = work / name
        out = work / (name + '-disk-diagnostic')
        out.mkdir(exist_ok=True)
        if digest(root / 'cases.json') != PIN[name]:
            raise ValueError('only the original exposed train/dev panels may be used')
        verify_render_identity(root, required=True)
        meta = read(root / 'cases.json')

        def spectra(key):
            path = root / (key + '.pcm')
            if digest(path) != meta[key]:
                raise ValueError('altered waveform')
            x = torch.from_numpy(np.fromfile(path, '<i2')
                                 .reshape(-1, CLIP, 2).astype('f') / 32768)
            return net.analyse(x.transpose(1, 2).reshape(-1, CLIP))

        x, t = spectra('mixed'), spectra('clean')
        ratio = t * x.conj() / x.abs().square().clamp_min(1e-15)
        masks = {'group-disk': feasible(net, x, t).index_select(1, net.bands),
                 'bin-disk': disk_project(ratio)}
        data = {}
        for tag, mask in masks.items():
            estimate = x * mask
            y = torch.istft(estimate, 960, HOP, window=net.window, length=CLIP)
            y = y.reshape(-1, 2, CLIP).transpose(1, 2)
            summary = score_wave(root, out, tag, y.numpy())
            error = (estimate - t).abs().square().sum((1, 2)).reshape(-1, 2).sum(1)[::2]
            energy = t.abs().square().sum((1, 2)).reshape(-1, 2).sum(1)[::2]
            data[tag] = dict(summary=summary, relative_tf_error=(error / energy.clamp_min(1e-15)).sqrt().tolist())
        data.update(diagnostic_only=True, cases=digest(root / 'cases.json'))
        atomic(out / 'diagnostic.json', data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    audit(parser.parse_args().work)
