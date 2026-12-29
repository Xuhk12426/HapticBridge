"""Separate prior stream effects from model effects, retaining the primary gates."""
import argparse
from pathlib import Path

import numpy as np

from evaluate import metrics, summarize, envelope
from local_guard import read, digest, atomic
from mix import HOP


def matched(folder,fixture):
    inputs = [folder/(k+'-input.pcm') for k in ('mixed','clean')]
    if fixture['split']!='validation' or [digest(p) for p in inputs]!=fixture['pcm']:
        raise ValueError('validation fixture mismatch')
    mix,clean = (np.memmap(p,dtype='<i2',mode='r').reshape(-1,HOP,2) for p in inputs)
    segments = [s for s in fixture['segments'] if s['label'] in (
        'effect','environment','lateral','moving70','moving9000','moving19000','silence')]
    for s in segments:
        sl = slice(s['start'],s['end'])
        if not np.array_equal(mix[sl],clean[sl]):
            raise ValueError('isolated control stems differ')
    env = {k:envelope(folder/(k+'.raw'),len(mix)) for k in read(folder/'benchmark.json')}
    env['isolated_history'] = env['clean']
    env['clean'] = env['v2']
    rows = metrics(env,segments)
    return summarize([r for r in rows if r['path'] in ('isolated_history','v2','neural','combined')])


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('fixture',type=Path)
    args = p.parse_args()
    atomic(args.folder/'matched.json',matched(args.folder,read(args.fixture)))
