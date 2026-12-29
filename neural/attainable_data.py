"""Disjoint validation-only public recordings for causal target comparisons."""
import argparse
import hashlib
import json
from math import gcd
from pathlib import Path
import re
import subprocess
import tarfile

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from data import LIBRI, MB, asset, audit, download, libri_groups, put
from evaluate import DLL, LAB, attacks, envelope, rms
from local_guard import Guard, atomic, digest, read
from mix import HOP, pcm

INDEX = Path(__file__).parent/'evidence/attainable'
REV = '34bbe8b525b5ceff3804915ea745532af11f6055'
BASE = 'https://raw.githubusercontent.com/Mcamento8/open-game-sfx-index/'+REV+'/audio/impact-sounds/'
LIB = 'https://us.openslr.org/resources/12/dev-clean.tar.gz'
SAMPLES = HOP*100
MODES = ('opposite','same','center','anti','moving','room')


def recordings(folder,guard):
    for name,sha in read(INDEX/'kenney.json').items():
        dest = folder/name
        download(guard,BASE+name,dest,sha,MB)
        yield asset(dest,'Kenney',BASE+name,REV,'CC0-1.0','effect','Kenney','validation',
                    credit='Kenney Impact Sounds')
    sha,cap = LIBRI['dev-clean']
    archive = folder/'dev-clean.tar.gz'
    download(guard,LIB,archive,sha,cap)
    # Use the same component assignment as data.libri, materialize only
    # one utterance per validation reader. No final-test waveforms opened.
    seen,groups = set(),{}
    guard.reserve(50*MB)
    with tarfile.open(archive,'r|gz') as z:
        for m in z:
            guard.check()
            if m.name=='LibriSpeech/CHAPTERS.TXT' and m.size<10*MB:
                groups = libri_groups(z.extractfile(m).read().decode().splitlines(),'dev-clean')
            if not m.isfile() or not re.fullmatch(r'LibriSpeech/dev-clean/\d+/\d+/\d+-\d+-\d+\.flac',m.name):
                continue
            name = Path(m.name).name
            speaker = name.split('-')[0]
            group = groups[speaker]
            if int(hashlib.sha256(group.encode()).hexdigest(),16)%10!=8 or speaker in seen:
                continue
            if not 0<m.size<MB:
                continue
            dest = folder/name
            put(dest,z.extractfile(m).read())
            seen.add(speaker)
            yield asset(dest,'LibriSpeech',LIB+'#'+m.name,sha,'CC-BY-4.0','dialogue',
                        'LibriSpeech:'+group,'validation',credit='Panayotov et al.',speaker=speaker)
            if len(seen)>=12:
                break


def sources(root,guard):
    if digest(root/'manifest.jsonl')!=read(Path(__file__).parent/'evidence/replay/reproduction.json')['manifest']:
        # Allow a different absolute path, never a different reference population.
        from grip_fit import pilot_identity
        if pilot_identity(root/'manifest.jsonl')!=read(INDEX.parent/'grip/pins.json')['manifest_no_path']:
            raise ValueError('requires the unchanged pilot')
    with (root/'manifest.jsonl').open() as stream:
        seen = {row[k] for row in map(json.loads,stream) for k in ('group','sha256','fingerprint') if k in row}
    data = list(audit(recordings(root/'diagnostic',guard),guard))
    for row in data:
        if row['split']!='validation':
            continue
        if any(row[k] in seen for k in ('group','sha256','fingerprint')):
            raise ValueError('pilot overlap')
    public = [{k:v for k,v in row.items() if k!='path'} for row in data]
    if (INDEX/'sources.json').exists() and public!=read(INDEX/'sources.json'):
        raise ValueError('changed source record')
    atomic(root/'diagnostic/sources.json',public)
    return [[r for r in data if r['split']=='validation' and r['label']==role]
            for role in ('effect','dialogue')]


def mono(row):
    x,sr = sf.read(row['path'],always_2d=True)
    d = gcd(sr,12000)
    # Identical final 12 kHz -> 48 kHz step. Offline input preparation only.
    x = resample_poly(resample_poly(x.mean(1),12000//d,sr//d),4,1)
    return x/max(1e-12,np.abs(x).max())


def shape(x,mode,side):
    y = np.zeros((SAMPLES,2))
    y[8*HOP:80*HOP,side] = np.pad(x,(0,72*HOP))[:72*HOP]
    if mode=='center':
        y[:,1-side] = y[:,side]
    if mode=='anti':
        y[:,1-side] = -y[:,side]
    if mode=='moving':
        angle = np.clip((np.arange(SAMPLES)/HOP-8)/32,0,1)*np.pi/2
        y[:,1-side] = y[:,side]*np.sin(angle)
        y[:,side] *= np.cos(angle)
    if mode=='room':
        for lag,weight in ((379,.45),(819,-.29),(1301,.18)):
            y[lag:,1-side] += weight*y[:-lag,side]
    return y/max(1e-12,abs(y).max())


def render(folder,name,x):
    src,dst = folder/(name+'.pcm'),folder/(name+'.raw')
    x.tofile(src)
    subprocess.run(['dotnet',DLL,'reference-clips',src,dst,LAB/'static.json'],check=True,timeout=300)
    return envelope(dst,x.size//(2*HOP)).reshape(-1,100,2)


def freeze(root):
    folder = root/'diagnostic'
    folder.mkdir(exist_ok=True)
    guard = Guard(root)
    guard.check()
    guard.reserve(140*MB)
    effects,voices = sources(root,guard)
    print('screened',len(effects),len(voices),flush=True)
    if len(effects)<2 or not voices:
        raise ValueError('insufficient validation assets')
    cases,targets = [],[]
    for i,row in enumerate(effects):
        x = mono(row)
        for mode in MODES:
            for level in (.125,.25):
                cases.append(dict(mode=mode,level=level,side=i%2,fx=row['sha256'],
                                  voice=voices[i%len(voices)]['sha256']))
                targets.append(pcm(level*shape(x,mode,i%2)))
    targets = np.stack(targets)
    clean = render(folder,'targets',targets)
    voice = {r['sha256']:mono(r) for r in voices}
    reference,mixed = [],[]
    for s,a,ref in zip(cases,targets,clean):
        _,events = attacks(ref)
        s['onsets'] = events
        s['start'] = len(mixed)*100
        s['control'] = s['start']+100
        b = np.zeros_like(a)
        if not events or not 0<events[0]<80:
            s['excluded'] = 'no measurable onset'
        else:
            side = s['side']
            if s['mode'] in ('same','opposite') and any(ref[t,side]<=ref[t,1-side] for t in events):
                s['excluded'] = 'ambiguous clean side'
            t = events[0]
            v = voice[s['voice']]
            shift = t*HOP+HOP//2-int(abs(v).argmax())
            start,end = max(0,shift),min(80*HOP,len(v)+shift)
            b[start:end,side if s['mode']=='same' else 1-side] = pcm(.74*v[start-shift:end-shift])
            w = slice(max(0,t-2)*HOP,(t+3)*HOP)
            s['ratio'] = rms(b)/max(1e-12,rms(a))
            if not rms(b[w]) or rms(b[w])<2*rms(a[w]) or s['ratio']<2:
                s['excluded'] = 'insufficient overlap'
        if np.abs(a.astype(float)+b).max()>32767:
            raise ValueError('clipping')
        reference.extend((a,np.zeros_like(a)))
        mixed.extend((a+b,b))
    for key,array in [('clean',reference),('mixed',mixed)]:
        np.stack(array).tofile(folder/(key+'.pcm'))
    record = dict(split='validation',sources=digest(folder/'sources.json'),cases=cases,
                  profile=digest(LAB/'static.json'),reference=digest(folder/'targets.raw'),
                  pcm=[digest(folder/(k+'.pcm')) for k in ('mixed','clean')])
    for p in (INDEX/'fixture.json',folder/'fixture.json'):
        if p.exists() and read(p)!=record:
            raise ValueError('changed fixture')
    atomic(folder/'fixture.json',record)
    for mode in MODES:
        valid = [s for s in cases if s['mode']==mode and 'excluded' not in s]
        print(mode,len(valid),sum(len(s['onsets']) for s in valid))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    freeze(p.parse_args().root)
