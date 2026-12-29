"""Stateless, replayable source-group sampler and V2 supervision."""
import json
from math import gcd, isfinite
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import lfilter, resample_poly

CENTERS = np.array([32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000])
HOP = 240
RATE = 48000


def features(wave):
    # Match Band.Analyze on signed stereo, starting with a reset filter bank.
    out = []
    for w in 2*np.pi*CENTERS/RATE:
        a = np.sin(w)/4.8
        pair = lfilter([a,0,-a], [1+a,-2*np.cos(w),1-a], wave.T)
        l, r = pair.reshape(2,-1,HOP)
        ll, rr, lr = [(x*y).sum(1) for x,y in ((l,l),(r,r),(l,r))]
        out.extend([np.sqrt(ll/480), np.sqrt(rr/480), lr/np.sqrt(ll*rr+1e-18)])
    return np.array(out, dtype=np.float32).T.copy()


def energy(f):
    return f.reshape(len(f),14,3)[:,:,:2].reshape(len(f),28)


def pcm(x):
    return np.clip(np.rint(x*32768),-32768,32767).astype('<i2')


def training_role(label):
    return 'effect' if label=='physical' else label


def semantic_role(label):
    return 'physical' if label in ('effect','environment') else label


def valid_confidence(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and isfinite(value) and .8<=value<=1


def verify(root,guard=None,verify_assets_in=None):
    """Verify once before workers start, including global split independence."""
    from local_guard import Guard, digest
    guard = guard or Guard(root)
    index = {}
    permissions = set()
    parents = set()
    assets = []
    with (Path(root)/'manifest.jsonl').open(encoding='utf8') as stream:
        for row in map(json.loads,stream):
            if row['eligible'] is not True or row['split']=='quarantine':
                continue
            if row['split'] not in ('train','validation','test'):
                raise ValueError('unknown eligible partition')
            verify_asset=verify_assets_in is None or row['split'] in verify_assets_in
            if 'parent_sha256' in row:
                if not isinstance(row.get('evidence'),str) or not row['evidence'].strip():
                    raise ValueError('missing local eligibility evidence')
                parent = row['parent_sha256']
                permissions.add(row.get('rights_sha256'))
                if row.get('stream')!='0':
                    if verify_asset:parents.add((row.get('origin'),parent))
                elif parent!=row['sha256']:
                    raise ValueError('local source identity mismatch')
                if not parent or index.setdefault(('parent',parent),row['split'])!=row['split']:
                    raise ValueError('parent container leakage')
            elif row.get("distribution")=="private only":
                raise ValueError("missing local source identity")
            for field in ('group','sha256','fingerprint'):
                key = field,row[field]
                if not key[1] or index.setdefault(key,row['split']) != row['split']:
                    raise ValueError(f'partition leakage or missing identity: {key}')
            if not isinstance(row.get('license'),str) or not row['license'].strip() or row.get('reasons') or not valid_confidence(row.get('confidence')):
                raise ValueError('eligibility conflict')
            if row.get('label')=='music' and 'parent_sha256' not in row and row['license'] not in (
                    'CC0-1.0','PD-US pre-1923 composition and recording',
                    'PD-US government performance and pre-1923 composition'):
                raise ValueError('external music is not explicitly public-domain eligible')
            if verify_asset:assets.append((row['path'],row['sha256']))

    if permissions:
        if len(permissions)!=1 or None in permissions:
            raise ValueError("missing or inconsistent permission record")
        guard.bind_rights(permissions.pop())
        for path,parent in parents:
            guard.check()
            if not path or digest(path)!=parent:
                raise ValueError("approved container changed")

    for path,expected in assets:
        guard.check()
        if digest(path)!=expected:
            raise ValueError('source changed: '+path)


class Scenes:
    """Position is the entire sampling state, independent of prefetch and workers."""
    def __init__(self,root,split,frames=40,level=2,seed=491,focus=None):
        self.groups = {}
        self.frames,self.level,self.seed,self.focus = frames,level,seed,focus
        with (Path(root)/'manifest.jsonl').open(encoding='utf8') as stream:
            for row in map(json.loads,stream):
                label = training_role(row['label'])
                if (row['eligible'] is True and row['split']==split and
                    label in ('dialogue','effect','music','environment') and
                    row['channels'] in (1,2) and valid_confidence(row.get('confidence')) and
                    row['license'] and not row.get('reasons')):
                    self.groups.setdefault(label,{}).setdefault(row['group'],[]).append(row)
        if not {'effect','dialogue'} <= self.groups.keys():
            raise ValueError('insufficient eligible '+split+' sources')

    def stem(self,rng,label,pan=None):
        groups = self.groups[label]
        pool = groups[rng.choice(list(groups))]
        row = pool[rng.integers(len(pool))]
        n = self.frames*HOP
        with sf.SoundFile(row['path']) as f:
            rate = f.samplerate
            count = int(np.ceil(n*rate/RATE))
            f.seek(int(rng.integers(max(1,len(f)-count+1))))
            a = f.read(count,always_2d=True,dtype='float32')
        d = gcd(RATE,rate)
        a = resample_poly(a,RATE//d,rate//d,axis=0)[:n]
        if rng.random()<.25:
            a = a[:int(rng.uniform(.35,1)*len(a))]
        if rng.random()<.35:
            pole = rng.uniform(-.45,.85)
            a = lfilter([1-pole],[1,-pole],a,axis=0)
        if rng.random()<.13:
            a = np.tanh(6*lfilter([.15],[1,-.85],a,axis=0))
        if pan is not None or a.shape[1]==1:
            start,end = rng.uniform(-1,1,2) if pan is None else (pan,pan)
            if rng.random()<.5:
                end=start
            p = np.linspace(start,end,len(a))
            a = a.mean(1)[:,None]*np.sqrt(np.stack([1-p,1+p],1)/2)
        dst = np.zeros((n,2),dtype=np.float32)
        offset = rng.integers(n//3+1)
        dst[offset:offset+len(a)] = a[:n-offset]
        if rng.random()<.35:
            for delay in rng.integers(60,n//3,3):
                dst[delay:] += rng.uniform(.04,.23)*dst[:-delay,::-1]
        if rng.random()<.35:
            dst *= 1+.3*np.sin(np.arange(n)[:,None]*rng.uniform(.001,.01))
        return dst*(10**rng.uniform(-1.8,-.1)/max(.01,abs(dst).max())),row

    def scene(self,index,labels=None):
        rng = np.random.default_rng([self.seed,index])
        if labels is None:
            # Balance isolated role examples even late in the curriculum.
            wanted = [k for k in self.groups if k in ('effect','environment')]
            unwanted = [k for k in self.groups if k not in wanted]
            count = 1 if self.level==1 or rng.random()<.5 else rng.integers(2,self.level+1)
            labels = [rng.choice(wanted if rng.random()<.5 else unwanted) for _ in range(count)]
            if self.focus and rng.random()<.3:
                labels[0] = self.focus
        clean = np.zeros((self.frames*HOP,2),dtype=np.float32)
        noise = clean.copy()
        for label in labels:
            a,_ = self.stem(rng,label)
            if label in ('effect','environment'):
                clean += a
            else:
                noise += a
        # Apply the same time-varying bus gain to both references. A solo
        # remaster would be a different counterfactual under compression.
        mix = clean+noise
        peak = np.max(abs(mix),axis=1,keepdims=True)
        gain = np.minimum(1,.98/(peak+1e-8))
        if rng.random()<.4:
            gain *= (1+8*lfilter([.02],[1,-.98],peak,axis=0))**(-.55)
        return mix*gain,clean*gain

    def __getitem__(self,index):
        wave,clean = self.scene(index)
        x = features(pcm(wave)/32768.)
        ref = energy(features(clean))
        target = np.minimum(1,ref/np.maximum(1e-8,energy(x)))
        return x,target
