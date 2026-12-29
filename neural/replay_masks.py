"""Validation-only representation probes. Never open the locked holdout here."""
import argparse
import subprocess
from pathlib import Path

import numpy as np

from evaluate import LAB, DLL, envelope, metrics, summarize
from local_guard import atomic, digest, read
from mix import HOP, features, energy


def temporal(paths,folder,out,fixture):
    # Independent per-grip PCM attenuation BEFORE V2. One gain per 5 ms.
    # Requires clean stems and is a feasibility experiment only.
    x,t = [np.fromfile(p,'<i2').reshape(-1,HOP,2).astype(float) for p in paths]
    power = lambda a: np.einsum('ijk,ijk->ik',a,a)
    gain = np.minimum(1,np.sqrt(power(t)/np.maximum(1,power(x))))
    src,dst = out/'hop.pcm',out/'hop.raw'
    np.rint(x*gain[:,None,:]).astype('<i2').tofile(src)
    subprocess.run(['dotnet',DLL,'reference',src,dst,LAB/'static.json'],check=True,timeout=600)
    env = {k:envelope(folder/(k+'.raw'),len(x)) for k in ('v2','clean')}
    env['hop'] = envelope(dst,len(x))
    rows = [r for r in metrics(env,fixture['segments']) if r['path']=='hop']
    atomic(out/'hop-rows.json',rows)
    atomic(out/'hop-summary.json',summarize(rows))


def probe(folder,fixture,hop=False):
    if fixture['split']!='validation' or fixture['profile']!=digest(LAB/'static.json'):
        raise ValueError('requires matching validation fixture')
    paths = [folder/(name+'-input.pcm') for name in ('mixed','clean')]
    if ([digest(p) for p in paths]!=fixture['pcm']
            or digest(folder/'clean.raw')!=fixture['reference']):
        raise ValueError('replay identity mismatch')
    out = folder/'probes'
    out.mkdir(exist_ok=True)
    if hop:
        return temporal(paths,folder,out,fixture)
    def energies(file):
        wave = np.fromfile(file,'<i2').reshape(-1,2)
        return energy(features(wave/32768.)).reshape(-1,14,2)
    x,ref = map(energies,paths)
    env = {k:envelope(folder/(k+'.raw'),len(x)) for k in ('v2','clean')}
    ratios = np.minimum(1,ref/np.maximum(x,1e-8))
    linked = np.minimum(1,(x*ref).sum(2)/(x*x).sum(2).clip(1e-16))
    for name,mask in [('stem_ratio',ratios),('linked',np.repeat(linked[:,:,None],2,2))]:
        file = out/(name+'.raw')
        gains = out/(name+'.f32')
        mask.astype('<f4').tofile(gains)
        subprocess.run(['dotnet',DLL,'masks',paths[0],gains,file,LAB/'static.json'],
                       check=True,timeout=600)
        env[name] = envelope(file,len(x))
    rows = [r for r in metrics(env,fixture['segments']) if r['path'] not in ('v2','clean')]
    atomic(out/'rows.json',rows)
    atomic(out/'summary.json',summarize(rows))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('fixture',type=Path)
    parser.add_argument('--hop',action='store_true')
    args = parser.parse_args()
    probe(args.folder,read(args.fixture),args.hop)
