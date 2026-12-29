"""Inspect paired 500 ms clips with the existing host E, F and G packet audit."""
import argparse
import csv
import io
from pathlib import Path
import subprocess
import sys

from grip import EVIDENCE, FIXTURE, HOP
from local_guard import Guard, atomic, digest, read

VARIANTS = ('original','matched','same')
PATHS = ('clean','v2','oracle','learned')
ENCODERS = ('E','F-PRO','G-PRO','F-ULTRA','G-ULTRA','F-XL_HID','G-XL_HID','F-XL_ANDROID',
            'G-XL_ANDROID','G-PCM-V2','G-PCM-ULTRA','G-PCM-PRO','G-PCM-XL_HID','G-PCM-XL_ANDROID')


def fixture(name):
    return read(FIXTURE if name=='original' else EVIDENCE/name/'fixture.json')


def pairs(name):
    selected = [s for s in fixture(name)['segments'] if s['label']=='quiet' and 'excluded' not in s]
    if len(selected)!=20 or any(s['end']-s['start']!=100 for s in selected):
        raise ValueError('unexpected quiet controls')
    return selected


def inputs(root):
    for name in VARIANTS:
        folder = root/'grip'/name
        src = root/'balanced/gru/render' if name=='original' else folder
        for key in PATHS:
            if key in ('clean','v2'):
                expected = fixture(name)['reference'] if key=='clean' else read(EVIDENCE/'pins.json')[name]
                file = src/(key+'.raw')
            else:
                expected = read(folder/(key+'-result.json'))['output']
                file = folder/(key+'.raw')
            if digest(file)!=expected:
                raise ValueError('unexpected renderer output')
            with file.open('rb') as f:
                for s in pairs(name):
                    for offset in (s['start'],s['control']):
                        f.seek(offset*4*HOP)
                        pcm = f.read(100*4*HOP)
                        if len(pcm)!=100*4*HOP:
                            raise ValueError('truncated clip')
                        yield pcm


def summarize_packets(data):
    rows = {}
    for r in csv.DictReader(io.StringIO(data)):
        key = r.pop('fixture'),r.pop('provider')
        a = {k:int(v) for k,v in r.items()}
        if (key in rows or min(a.values())<0 or not a['reports'] or
                a['active_reports']>a['reports'] or
                bool(a['active_reports'])!=bool(a['peak_left'] or a['peak_right'])):
            raise ValueError('invalid packet row')
        rows[key] = a['peak_left'],a['peak_right']
    result = {}
    for name in VARIANTS:
        cases = pairs(name)
        for path in PATHS:
            counts = {}
            for encoder in ENCODERS:
                active = lateral = excess = control = 0
                for i,s in enumerate(cases):
                    key = f'scene-{name}-{path}-{i}-'
                    x = rows.pop((key+'cue',encoder))
                    bg = rows.pop((key+'control',encoder))
                    side = s['side']
                    active += max(x)>0
                    control += max(bg)>0
                    lateral += x[side]>x[1-side]
                    excess += x[side]>max(x[1-side],bg[side])
                counts[encoder] = dict(active=active,lateral=lateral,excess=excess,control=control)
            result.setdefault(name,{})[path] = counts
    if rows:
        raise ValueError('unexpected packet rows')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    root = parser.parse_args().root
    guard = Guard(root)
    guard.check()
    guard.reserve(5_000_000)
    tool = EVIDENCE.parents[2]/'tests/NeuralLab/providers.py'
    output = subprocess.run([sys.executable,tool,'--pairs'],input=b''.join(inputs(root)),
                            stdout=subprocess.PIPE,check=True,timeout=600).stdout
    report = summarize_packets(output.decode('ascii'))
    (root/'grip/providers.csv').write_bytes(output)
    atomic(root/'grip/providers.json',report)
