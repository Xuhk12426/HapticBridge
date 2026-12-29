"""Clean-informed 5 ms representation tests. Never an estimator or shipping ABI."""
import argparse
import hashlib
from pathlib import Path

import numpy as np

from attainable_data import HOP, INDEX, LAB, MODES, SAMPLES, render
from evaluate import attacks, metrics, rms, summarize
from local_guard import Guard, atomic, digest, read
from mix import pcm

METHODS = ('v2','activity','attack','magnitude','phase','confidence','hybrid')
# A group of three FFT coefficients per low band, merging upper rolloff.
BINS = [*range(0,31,3),36,48,64,84,104]


def power(x):
    return np.sum(abs(x)**2,axis=1,keepdims=True)


def ratio(a,b):
    return np.divide(a,b,out=np.zeros_like(a),where=b>0)


def temporal(x,t,n):
    shape = (-1,n,2)
    a,b = x.reshape(shape),t.reshape(shape)
    return (a*np.sqrt(np.minimum(1,ratio(power(b),power(a))))).reshape(x.shape)


def spectral(x,t,phase):
    # Least squares projection within a hop, with a bounded complex rotation
    # or a magnitude-only energy ratio. No synthesis without mixture support.
    a,b = [np.fft.rfft(v,axis=1) for v in (x,t)]
    weights = np.full((1,a.shape[1],1),2.)
    weights[:,[0,-1]] = 1
    pool = lambda v: np.add.reduceat(weights*v,BINS,axis=1)
    energy = pool(abs(a)**2)
    if phase:
        g = ratio(pool(a.conj()*b),energy)
        g /= np.maximum(1,abs(g))
    else:
        g = np.sqrt(np.minimum(1,ratio(pool(abs(b)**2),energy)))
    y = a*np.repeat(g,np.diff(BINS+[a.shape[1]]),axis=1)
    return np.fft.irfft(y,n=HOP,axis=1)


def project(x,t,method):
    if x.shape!=t.shape or x.shape[1:]!=(HOP,2) or not np.isfinite([x,t]).all():
        raise ValueError('invalid stereo hops')
    confidence = None
    if method=='v2':
        y = x
    elif method in ('activity','attack'):
        y = temporal(x,t,HOP if method=='activity' else HOP//5)
    elif method=='hybrid':
        # Preserve phase of the mixture in each group, then recover the
        # 1 ms contour within a strict local energy ceiling on each side.
        shape = (-1,HOP//5,2)
        a = spectral(x,t,False).reshape(shape)
        ceiling = np.minimum(power(x.reshape(shape)),power(t.reshape(shape)))
        y = (a*np.sqrt(ratio(ceiling,power(a)))).reshape(x.shape)
    elif method in ('magnitude','phase','confidence'):
        y = spectral(x,t,method!='magnitude')
        if method=='confidence':
            # An optimistic oracle for how well a complex projection fits
            # the clean stereo field. A single confidence preserves symmetry.
            energy = power(t).sum(2,keepdims=True)
            confidence = np.clip(1-ratio(power(y-t).sum(2,keepdims=True),energy),0,1)
            y = confidence*y+(1-confidence)*temporal(x,t,HOP//5)
    else:
        raise ValueError(method)
    if (not np.isfinite(y).all() or (power(y)>power(x)+1e-10).any() or
            np.any((power(x)==0)&(power(y)!=0))):
        raise ValueError('unsupported output energy')
    return y,confidence


def measure(env,cases,mode):
    # Only hard-panned pairs support the original quiet direction test.
    paired = mode in ('same','opposite')
    rows = []
    for i,s in enumerate(cases):
        if s['mode']!=mode:
            continue
        ref = env['clean'][2*i]
        threshold,events = attacks(ref)
        if events!=s['onsets']:
            raise ValueError('changed reference')
        if 'excluded' in s:
            for key,v in env.items():
                rows.append(dict(label='quiet' if paired else mode,source=i,path=key,start=0,
                                 level=s['level'],excluded=s['excluded'],peak=float(v[2*i].max()),
                                 ref=rms(ref),amp=rms(v[2*i])))
            continue
        seg = dict(label='quiet' if paired else mode,start=0,end=100,control=100,
                   onsets=events,level=s['level'],source=i,side=s['side'],speech_over_cue=s['ratio'])
        clips = {k:a[2*i:2*i+2].reshape(200,2) for k,a in env.items()}
        for row in metrics(clips,[seg,dict(label='dialogue',start=100,end=200)]):
            row['source'] = i
            if row['label']!='dialogue':
                v = clips[row['path']][:100]
                # Signed energy balance over active clean frames. Count
                # spurious lateralization separately from dropout on center.
                pan = lambda a: ratio(a[:,1]-a[:,0],a.sum(1))
                active = ref.max(1)>=threshold
                r,y = pan(ref)[active],pan(v)[active]
                row['pan_error'] = float(np.mean(abs(r-y)))
                if mode in ('center','anti'):
                    row['lateralized'] = int((abs(y)>.25).sum())
                    row['dropout'] = int((v.max(1)[active]<threshold).sum())
                    row['active'] = len(r)
            rows.append(row)
    if not rows:
        raise ValueError('empty group')
    return rows


def summary(rows):
    report = summarize(rows)
    for path,groups in report.items():
        clips = [r for r in rows if r['path']==path and 'pan_error' in r]
        if not clips:
            continue
        errors = [r['pan_error'] for r in clips]
        groups['pan'] = dict(mean=float(np.mean(errors)),worst=max(errors),
                             p05_50_95=np.percentile(errors,[5,50,95]).tolist())
        for field in ('active','dropout','lateralized'):
            if field in clips[0]:
                groups['pan'][field] = sum(r[field] for r in clips)
    return report


def compare(root,reuse=False):
    guard = Guard(root)
    guard.check()
    guard.reserve(100_000_000)
    folder = root/'diagnostic'
    frozen = read(INDEX/'fixture.json')
    if (frozen['split']!='validation' or frozen!=read(folder/'fixture.json') or
            frozen['sources']!=digest(INDEX/'sources.json') or
            frozen['profile']!=digest(LAB/'static.json') or
            frozen['reference']!=digest(folder/'targets.raw') or
            frozen['pcm']!=[digest(folder/(k+'.pcm')) for k in ('mixed','clean')]):
        raise ValueError('wrong fixture')
    cases = frozen['cases']
    x,t = [np.memmap(folder/(k+'.pcm'),'<i2','r').reshape(2*len(cases),SAMPLES,2)
           for k in ('mixed','clean')]
    if np.any(t[1::2]) or not np.array_equal(x[::2].astype(int)-x[1::2],t[::2]):
        raise ValueError('invalid additive controls')
    clean = envelope_from_file(folder/'targets.raw',len(cases))
    ref = np.zeros((len(x),100,2))
    ref[::2] = clean
    env = {'clean':ref}
    records = {}
    # The C# command resets every clip, so identical silence, clean
    # controls and repeated sides can reuse the same measured output.
    cache = {}
    for i,clip in enumerate(t[::2]):
        cache[hashlib.sha256(clip).digest()] = clean[i]
    for method in METHODS:
        guard.check()
        if reuse and method!='hybrid':
            rec = read(INDEX/'render.json')[method]
            data = np.load(folder/(method+'-envelope.npy'),allow_pickle=False)
            if data.shape!=ref.shape or hashlib.sha256(data).hexdigest()!=rec['envelope']:
                raise ValueError('cached envelope differs from pinned result')
            records[method],env[method] = rec,data
            continue
        out = np.empty_like(x)
        conf = []
        clipped = 0
        for i in range(len(x)):
            a,b = [v[i].reshape(-1,HOP,2)/32768. for v in (x,t)]
            y,c = project(a,b,method)
            clipped += int((np.abs(y)>=1).sum())
            out[i] = pcm(y).reshape(-1,2)
            if c is not None and i%2==0:
                active = power(b).sum(2).ravel()>0
                conf.append(float(c[active].mean()))
        if clipped:
            raise ValueError('output clipping')
        keys = [hashlib.sha256(clip).digest() for clip in out]
        missing = {k:v for k,v in zip(keys,out) if k not in cache}
        if missing:
            fresh = render(folder,'candidate',np.stack(list(missing.values())))
            cache.update(zip(missing,fresh,strict=True))
        env[method] = np.stack([cache[k] for k in keys])
        records[method] = dict(pcm=hashlib.sha256(out).hexdigest(),
                               envelope=hashlib.sha256(env[method]).hexdigest(),
                               clip_confidence=conf,clipped=clipped)
        atomic(folder/(method+'-record.json'),records[method])
        np.save(folder/(method+'-envelope.npy'),env[method],allow_pickle=False)
        print(method,flush=True)
    rows = {mode:measure(env,cases,mode) for mode in MODES}
    reports = {mode:summary(group) for mode,group in rows.items()}
    for name,payload in [('rows',rows),('summary',reports),('render',records)]:
        atomic(folder/(name+'.json'),payload)
    for mode,group in reports.items():
        for method,g in group.items():
            v = g.get('quiet',g.get(mode))
            if v['events']==0:
                print(mode,method,'no measurable references')
                continue
            print(mode,method,v['events']-v['missed'],v['events'],round(v['env_error']['mean'],3),
                  round(g['pan']['mean'],3))


def envelope_from_file(path,n):
    from evaluate import envelope
    return envelope(path,n*100).reshape(n,100,2)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--reuse',action='store_true',help='Use pinned diagnostic envelopes for the five prior targets and baseline')
    args = p.parse_args()
    compare(args.root,args.reuse)
