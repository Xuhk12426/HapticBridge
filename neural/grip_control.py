"""Matched-bandwidth and same-side diagnostics derived only from the frozen pilot."""
import argparse
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

from evaluate import attacks, envelope, metrics, rms, summarize
from grip import EVIDENCE, FIXTURE, HOP, LAB, reference
from local_guard import Guard, atomic, digest, read
from mix import pcm


def narrow(wave):
    # Apply the identical 6 kHz round-trip to both roles offline. Never
    # insert the zero-phase resampler into an estimator or playback.
    return resample_poly(resample_poly(wave,1,8,axis=0),8,1,axis=0)[:len(wave)]


def prepare(root,same):
    folder = root/'balanced/gru/render'
    frozen = read(FIXTURE)
    if frozen['split']!='validation' or digest(LAB/'static.json')!=frozen['profile']:
        raise ValueError('expected frozen validation profile')
    paths = [folder/(name+'-input.pcm') for name in ('mixed','clean')]
    if [digest(p) for p in paths]!=frozen['pcm']:
        raise ValueError('wrong source')
    mixed,clean = (np.memmap(p,'<i2','r').reshape(-1,HOP,2) for p in paths)
    out = root/'grip'/('same' if same else 'matched')
    out.mkdir(exist_ok=True,parents=True)
    inputs,targets,segments = [],[],[]
    def add(label,x,t,**metadata):
        start = len(inputs)*140
        pad = lambda a: np.pad(a,((0,60*HOP),(0,0)))
        inputs.append(pad(x))
        targets.append(pad(t))
        segments.append(dict(label=label,start=start,end=start+100,**metadata))
        return start
    for s in frozen['segments']:
        if s['label']!='quiet' or 'excluded' in s:
            continue
        def bandlimit(wave,t):
            return pcm(narrow(wave[t:t+80].reshape(-1,2)/32768.))
        a = bandlimit(clean,s['start'])
        b = bandlimit(mixed,s['control'])
        if same:
            b = b[:,::-1]
        # Keep the effect and control exactly aligned through a shared
        # constant headroom adjustment, even for coincident peaks.
        peak = max(np.abs(a.astype(float)+v).max() for v in (b,b[:,::-1]))
        if peak>32760:
            a,b = [np.rint(v.astype(float)*(32760/peak)).astype('<i2') for v in (a,b)]
        z = np.zeros_like(a)
        add('effect',a,a)
        control = add('dialogue',b,z)
        add('quiet',a+b,a,control=control,**{k:s[k] for k in ('side','level','source','fx','voice')})
    mix = np.concatenate(inputs)
    truth = np.concatenate(targets)
    for name,wave,key in [('clean',truth,'clean'),('mixed',mix,'v2')]:
        src,dst = out/(name+'-input.pcm'),out/(key+'.raw')
        wave.tofile(src)
        reference(src,dst)
    blocks = len(mix)//HOP
    env = {k:envelope(out/(k+'.raw'),blocks) for k in ('clean','v2')}
    for s in segments:
        if s['label']!='quiet':
            continue
        ref = env['clean'][s['start']:s['end']]
        _,events = attacks(ref)
        s['onsets'] = events
        if not events or events[0]==0 or events[0]>=80:
            s['excluded'] = 'no measurable clean onset'
            continue
        if any(ref[t,s['side']]<=ref[t,1-s['side']] for t in events):
            s['excluded'] = 'ambiguous clean side'
            continue
        a,b = targets[s['start']//140],inputs[s['control']//140]
        window = slice(max(0,events[0]-2)*HOP,min(80,events[0]+3)*HOP)
        s['speech_over_cue'] = rms(b)/max(rms(a),1e-12)
        if s['speech_over_cue']<2 or not rms(b[window]) or rms(b[window])<2*rms(a[window]):
            s['excluded'] = 'insufficient speech overlap'
    fixture = dict(split='validation',variant=out.name,segments=segments,
                   pcm=[digest(out/(n+'-input.pcm')) for n in ('mixed','clean')],
                   reference=digest(out/'clean.raw'),profile=frozen['profile'])
    file = out/'fixture.json'
    if (read(EVIDENCE/out.name/'fixture.json')!=fixture or
            digest(out/'v2.raw')!=read(EVIDENCE/'pins.json')[out.name] or
            (file.exists() and read(file)!=fixture)):
        raise ValueError('changed control')
    atomic(file,fixture)
    stats = summarize(metrics(env,segments))
    atomic(out/'controls.json',stats)
    print(out.name,stats['v2']['quiet']['events'],stats['v2']['quiet']['missed'],flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    root = parser.parse_args().root
    guard = Guard(root)
    guard.check()
    guard.reserve(100_000_000)
    for same in (False,True):
        prepare(root,same)
