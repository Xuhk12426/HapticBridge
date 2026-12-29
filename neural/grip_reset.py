"""Secondary validation with a fresh V2 instance per 500 ms clip."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from evaluate import DLL, LAB, attacks, envelope, metrics, rms, summarize
from grip import EVIDENCE, HOP
from grip_providers import VARIANTS, PATHS, fixture, pairs
from local_guard import Guard, atomic, digest, read


def isolate(root,name,guard):
    data = fixture(name)
    if data['split']!='validation' or data['profile']!=digest(LAB/'static.json'):
        raise ValueError('expected validation profile')
    work = root/'grip'/name
    src = root/'balanced/gru/render' if name=='original' else work
    selected = [s for s in data['segments'] if s['label'] in
                ('effect','lateral','environment','opposite','dense')]
    selected += pairs(name)
    segments,starts = [],[]
    for s in selected:
        if s['end']-s['start']!=100:
            raise ValueError('expected 500 ms reference')
        t = len(starts)*100
        starts.append(s['start'])
        seg = dict(s,start=t,end=t+100)
        if s['label']=='quiet':
            starts.append(s['control'])
            seg['control'] = t+100
        segments.append(seg)
    files = dict(zip(('v2','clean'),[src/'mixed-input.pcm',src/'clean-input.pcm']))
    pins = dict(zip(('v2','clean'),data['pcm']))
    for kind in ('oracle','learned'):
        files[kind] = work/(kind+'.pcm')
        pins[kind] = read(EVIDENCE/name/(kind+'-result.json'))['filtered']
    def clips(key):
        if digest(files[key])!=pins[key]:
            raise ValueError('source changed')
        x = np.memmap(files[key],'<i2','r').reshape(-1,HOP,2)
        return np.concatenate([x[t:t+100] for t in starts])
    with tempfile.TemporaryDirectory(dir=work) as folder:
        a,b = Path(folder)/'input.pcm',Path(folder)/'output.raw'
        with a.open('wb') as stream:
            for key in PATHS:
                clips(key).tofile(stream)
        guard.check()
        subprocess.run(['dotnet',DLL,'reference-clips',a,b,LAB/'static.json'],check=True,timeout=600)
        guard.check()
        waves = envelope(b,len(starts)*100*len(PATHS))
        env = dict(zip(PATHS,np.split(waves,len(PATHS))))
        hashes = dict(input=digest(a),output=digest(b))
    clean,mixed = clips('clean'),clips('v2')
    changed = []
    for s in segments:
        t = s['start']
        if s['label'] in ('effect','lateral','environment'):
            if (not np.array_equal(clean[t:t+100],mixed[t:t+100]) or
                    not np.array_equal(env['clean'][t:t+100],env['v2'][t:t+100])):
                raise ValueError('isolated identity failed')
        if s['label']!='quiet':
            continue
        ref = env['clean'][t:t+100]
        _,events = attacks(ref)
        if events!=s['onsets']:
            changed.append(dict(start=t,prior=s['onsets'],reset=events))
        s['onsets'] = events
        if not events or not 0<events[0]<80:
            s['excluded'] = 'no measurable clean onset'
        elif any(ref[i,s['side']]<=ref[i,1-s['side']] for i in events):
            s['excluded'] = 'ambiguous clean side'
        else:
            window = slice(max(0,events[0]-2),min(80,events[0]+3))
            cue = clean[t:t+80][window]
            speech = mixed[t+100:t+180][window]
            if not rms(speech) or rms(speech)<2*rms(cue):
                s['excluded'] = 'insufficient speech overlap'
    rows = metrics(env,segments)
    summary = summarize(rows)
    result = dict(hashes=hashes,starts=starts,changes=changed,rows=rows,summary=summary)
    atomic(work/'reset.json',result)
    for key in PATHS:
        v = summary[key]
        print(name,key,'changed',len(changed),[(label,v[label]['events'],v[label]['missed'],
              v[label]['excluded']) for label in ('quiet','effect','dense') if label in v],flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    root = p.parse_args().root
    guard = Guard(root)
    guard.check()
    guard.reserve(80_000_000)
    for name in VARIANTS:
        isolate(root,name,guard)
