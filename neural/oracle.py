"""Representation ceilings using the existing ab30ddc pilot and real validation stems."""
from pathlib import Path
import argparse
import json

import numpy as np
import soundfile as sf
from scipy.signal import lfilter

from mix import Scenes, energy, features, HOP


def cases(root,pilot):
    def mono(label):
        a,sr = sf.read(pilot/(label+'.wav'))
        assert sr==48000
        return a.mean(1)
    def stereo(a,l,r):
        return np.stack([a*l,a*r],1)
    fx = mono('engine')+mono('impact')
    dialog = mono('speech')
    bed = mono('music')
    center = stereo(fx,1,1)
    left = stereo(dialog,1,0)
    t = np.linspace(0,1,len(fx))
    yield 'opposite',stereo(fx,0,1),left
    yield 'center_under_speech',center,left
    yield 'opposing_effects',stereo(fx,1,0)+stereo(mono('footstep'),0,1),left
    yield 'moving',stereo(fx,t,1-t),left
    yield 'reverb',center+.55*np.roll(center,1800,0),left+.7*np.roll(left[:,::-1],850,0)
    yield 'diffuse',stereo(fx,1,0)+stereo(np.roll(fx,1331),0,1),stereo(bed,1,1)
    yield 'antiphase',stereo(fx,1,-1),stereo(dialog,1,1)
    yield 'ambiguous',center,stereo(bed,1,1)
    # Matched subband, including an adversarial exact null.
    tone = np.sin(np.arange(len(fx))*2*np.pi*145/48000)
    yield 'shared_frequency',stereo(tone,.2,.2),stereo(tone,.4,.4)
    yield 'cancellation',center,-center
    ds = Scenes(root,'validation',frames=200)
    a,b = ds.scene(551,['dialogue','effect'])
    yield 'recorded',b,a-b


def compare(clean,unwanted):
    x,r = [features(a).reshape(-1,14,3) for a in [clean+unwanted,clean]]
    v,t = x[...,:2],r[...,:2]
    eps = 1e-16
    linked = np.minimum(1,(v*t).sum(2,keepdims=True)/((v*v).sum(2,keepdims=True)+eps))
    separate = np.minimum(1,t/(v+eps))
    power = lfilter([.4],[1,-.6],v**2,axis=0)
    cross = lfilter([.4],[1,-.6],x[...,2]*v.prod(2),axis=0)
    pan = (power[...,1]-power[...,0])/(power.sum(2)+eps)
    corr = cross/np.sqrt(power.prod(2)+eps)
    direct = np.sqrt(pan**2+(1-pan**2)*np.maximum(0,corr)**2)
    tied = (abs(corr)>.9)|(direct<.32)
    constrained = np.where(tied[...,None],linked,separate)
    # Mid/side power oracle discards the cross term. LR recovered equally,
    # illustrating why the signed inter-channel relation is indispensable.
    mid_side = np.repeat(np.sqrt((t*t).mean(2,keepdims=True)),2,axis=2)
    temporal = np.minimum(1,(v*t).sum((1,2))/((v*v).sum((1,2))+eps))
    def error(a):
        return float(np.linalg.norm(a-t)/(np.linalg.norm(t)+eps))
    return dict(linked=error(v*linked),independent=error(v*separate),
                spatial_constraint=error(v*constrained),ms_power_only=error(mid_side),
                temporal_gain=error(v*temporal[:,None,None]),
                full_reference_features=error(t),ideal_separated=error(energy(features(clean)).reshape(t.shape)))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('pilot',type=Path)
    args=parser.parse_args()
    print(json.dumps({k:compare(a,b) for k,a,b in cases(args.root,args.pilot)},indent=2))
