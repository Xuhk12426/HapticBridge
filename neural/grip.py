"""Offline two-band activity experiment. No application or install ABI changes."""
import argparse
from pathlib import Path
import subprocess

import numpy as np
from scipy.signal import butter, lfilter

from evaluate import DLL, LAB, envelope, metrics, quality_gates, summarize
from local_guard import Guard, atomic, digest, read
from mix import HOP, RATE, pcm

FIXTURE = Path(__file__).parent/'evidence/replay/fixture-validation-8-pilot.json'
EVIDENCE = FIXTURE.parents[1]/'grip'
CROSSOVER = butter(1,3400,fs=RATE)
HISTORY = 40


def split(wave):
    """Return complementary low and high residuals [hop,sample,grip,band]."""
    if wave.ndim!=2 or wave.shape[1]!=2 or len(wave)%HOP or not np.isfinite(wave).all():
        raise ValueError('expected finite stereo hops')
    low = lfilter(*CROSSOVER,wave,axis=0)
    return np.stack((low,wave-low),axis=-1).reshape(-1,HOP,2,2)


def power(x):
    return np.einsum('ij...,ij...->i...',x,x)


def target(mix,clean):
    return np.minimum(1,np.sqrt(power(clean)/np.maximum(power(mix),1e-16)))


def constrain(blocks,gains):
    """Avoid predicting different gains for an unresolved or coherent field."""
    if gains.shape!=(len(blocks),2,2) or not ((gains>=0)&(gains<=1)).all():
        raise ValueError('invalid gains')
    p = power(blocks)
    corr = (blocks[:,:,0]*blocks[:,:,1]).sum(1)/np.sqrt(p.prod(1)+1e-18)
    pan = (p[:,1]-p[:,0])/(p.sum(1)+1e-18)
    direct = np.sqrt(pan**2+(1-pan**2)*np.maximum(corr,0)**2)
    tie = (abs(corr)>.9)|(direct<.32)
    return np.where(tie[:,None,None],gains.max(1,keepdims=True),gains)


def private_pcm(wave,bands,gains):
    blocks = wave.reshape(-1,HOP,2)
    g = constrain(blocks,gains)
    y = np.einsum('ijkl,ikl->ijk',bands,g)
    # Cap both grips with one shared limiter, never increase hop power on either side.
    # A crossover tail on a newly silent channel must not mute the other.
    p = power(blocks)
    y = np.where(p[:,None,:]>0,y,0.)
    q = power(y)
    ratio = np.sqrt(np.divide(p,q,out=np.ones_like(q),where=q>p))
    scale = np.minimum(1,ratio.min(1))
    return pcm(y*scale[:,None,None]).reshape(-1,2)


def reference(source,dest):
    subprocess.run(['dotnet',DLL,'reference',source,dest,LAB/'static.json'],
                   check=True,timeout=600)


def replay(folder,fixture,out,kind,predict=None):
    if fixture['split']!='validation' or fixture['profile']!=digest(LAB/'static.json'):
        raise ValueError('validation only')
    paths = [folder/(name+'-input.pcm') for name in ('mixed','clean')]
    variant = fixture.get('variant','original')
    if ([digest(p) for p in paths]!=fixture['pcm'] or
            digest(folder/'v2.raw')!=read(EVIDENCE/'pins.json')[variant] or
            digest(folder/'clean.raw')!=fixture['reference']):
        raise ValueError('changed input or clean reference')
    out.mkdir(exist_ok=True,parents=True)
    def wave(p):
        return np.fromfile(p,'<i2').reshape(-1,2)/32768.
    mixed = wave(paths[0])
    bands = split(mixed)
    if kind=='oracle':
        gains = target(bands,split(wave(paths[1])))
    else:
        gains = predict(mixed)
    src,dst = out/(kind+'.pcm'),out/(kind+'.raw')
    private_pcm(mixed,bands,gains).tofile(src)
    reference(src,dst)
    env = {k:envelope(folder/(k+'.raw'),len(bands)) for k in ('v2','clean')}
    env[kind] = envelope(dst,len(bands))
    rows = [r for r in metrics(env,fixture['segments']) if r['path']==kind]
    report = summarize(rows)[kind]
    atomic(out/(kind+'-rows.json'),rows)
    atomic(out/(kind+'-summary.json'),report)
    atomic(out/(kind+'-result.json'),dict(filtered=digest(src),output=digest(dst),
           inputs=fixture['pcm'],failures=quality_gates(report)))
    for label in ('effect','quiet','dialogue','opposite','dense','pilot5'):
        row = report.get(label,{})
        print(kind,label,row.get('events'),row.get('missed'),row.get('direction',{}).get('mean'),
              row.get('retention',{}).get('mean'),row.get('off_db',{}).get('pooled'))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--controls',action='store_true')
    args = p.parse_args()
    guard = Guard(args.root)
    guard.check()
    guard.reserve(60_000_000)
    if args.controls:
        for variant in ('matched','same'):
            folder = args.root/'grip'/variant
            replay(folder,read(EVIDENCE/variant/'fixture.json'),folder,'oracle')
    else:
        replay(args.root/'balanced/gru/render',read(FIXTURE),args.root/'grip/original','oracle')
