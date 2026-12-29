"""Score rendered digital stereo, never audible reconstruction. Fail closed."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from local_guard import atomic, read, Guard
from mix import Scenes, pcm, RATE, HOP
from models import KINDS

LAB = Path(__file__).resolve().parents[1]/'tests'/'NeuralLab'
DLL = LAB/'bin/Release/net10.0/NeuralLab.dll'


def stimuli(root,split,n,pilot=None):
    ds = Scenes(root,split,frames=80,seed=237 if split=='validation' else 9721)
    # Segments include release, followed by additional unscored decay time.
    waves,segments = [],[]
    cursor = 0
    def add(label,a,b):
        nonlocal cursor
        assert a.shape==b.shape and len(a)%HOP==0
        waves.append(np.stack((pcm(a),pcm(b))))
        waves.append(np.zeros((2,60*HOP,2),dtype='<i2'))
        segments.append((label,cursor,cursor+len(a)//HOP+20))
        cursor += len(a)//HOP+60
    z = np.zeros((RATE//2,2))
    add('silence',z,z)
    for i in range(n):
        for label in ds.groups:
            a,b = ds.scene(i,[label])
            add(label,a,b)
        rng = np.random.default_rng([i,ds.seed])
        pan = (-1)**i
        a,_ = ds.stem(rng,'effect',pan)
        b,_ = ds.stem(rng,'dialogue',-pan)
        add('lateral',a,a)
        add('opposite',.35*a+.6*b,.35*a)
        add('quiet',.075*a+.75*b,.075*a)
        add('dense',*ds.scene(i,list(ds.groups)*2))
    t = np.arange(RATE)/RATE
    for hz in [70,9000,19000]:
        a = .25*np.sin(2*np.pi*hz*t)*(np.sin(2*np.pi*4*t)**4)
        lateral = np.column_stack((a*(1-t),a*t))
        add(f'moving{hz}',lateral,lateral)
    if pilot:
        def wave(name):
            x,sr = sf.read(pilot/(name+'.wav'))
            assert sr==RATE
            return x
        add('pilot5',wave('mixed-five-sources'),wave('physical-effects-reference'))
        a = wave('music')
        add('procedural_bed',a,np.zeros_like(a))
    return np.concatenate(waves,axis=1),segments


def rms(x):
    return float(np.sqrt(np.mean(x*x)))


def db(x,y):
    return float(20*np.log10((x+1e-9)/(y+1e-9)))


def metrics(env,segments):
    rows = []
    for label,start,end in segments:
        clean = env['clean'][start:end]
        base = env['v2'][start:end]
        ref = rms(clean)
        for name,v in env.items():
            a = v[start:end]
            amp = rms(a)
            row = dict(label=label,path=name,peak=float(a.max()),ref=ref,amp=amp)
            if rms(base)>1:
                row['attenuation_db'] = db(rms(base),amp)
            if ref>1:
                row['retention'] = amp/ref
                row['distortion'] = abs(1-amp/ref)
                row['env_error'] = rms(a-clean)/ref
                threshold = max(1,.2*float(clean.max()))
                onset = lambda w: int(np.flatnonzero(w.max(1)>=threshold)[0]) if w.max()>=threshold else len(w)
                lag = onset(a)-onset(clean)
                row['lag_ms'] = lag*5
                row['detected'] = int(abs(lag)<=1 and amp>=.5*ref)
                p = clean[:,1]-clean[:,0]
                usable = (abs(p)>.25*clean.sum(1)) & (clean.max(1)>threshold)
                if usable.any():
                    row['direction'] = float(np.mean((p*(a[:,1]-a[:,0]))[usable]>0))
            # Excess where the clean renderer is inactive, plus envelope error
            # across the whole clip. Neither estimates isolated acoustic stems.
            off = clean.max(1)<max(1,.05*clean.max())
            if off.any() and rms(base[off])>1:
                row['off_db'] = db(rms(base[off]),rms(a[off]))
            rows.append(row)
    return rows


def summarize(rows):
    result = {}
    for row in rows:
        group = result.setdefault(row['path'],{}).setdefault(row['label'],{})
        for k,v in row.items():
            if k not in ('label','path'):
                group.setdefault(k,[]).append(v)
    for path in result.values():
        for group in path.values():
            for k,v in group.items():
                group[k] = dict(n=len(v),mean=float(np.mean(v)),
                                p05_50_95=np.percentile(v,[5,50,95]).tolist())
    return result


def gates(summary,bench,live=False):
    errors = []
    def check(group,key,limit,lower=True):
        val = summary.get(group,{}).get(key)
        if not val or (val['mean']<limit if lower else val['mean']>limit):
            errors.append(f'{group}.{key} '+(str(val['mean']) if val else 'missing'))
    for label in ('dialogue','music'):
        check(label,'attenuation_db',15)
    for label in ('effect','environment','lateral','moving70','moving9000','moving19000'):
        check(label,'retention',.9)
        check(label,'distortion',.1,False)
        check(label,'lag_ms',5,False)
    check('quiet','detected',.9)
    check('opposite','off_db',10)
    for label in ('lateral','opposite','moving70','moving9000','moving19000'):
        check(label,'direction',.95)
    check('silence','peak',0,False)
    if bench['failed'] or not bench['hits'] or bench['inferenceP99Ms'] is None or bench['inferenceP99Ms']>2:
        errors.append('inference')
    if bench['blockP99Ms']>=5:
        errors.append('block')
    if live and bench['misses']:
        errors.append('missed deadlines')
    return errors


def compare(model,out,signals,live=False):
    waves,segments = signals
    out.mkdir(parents=True,exist_ok=True)
    waves[0].tofile(out/'mixed-input.pcm')
    waves[1].tofile(out/'clean-input.pcm')
    subprocess.run(['dotnet',DLL,'live' if live else 'compare',out/'mixed-input.pcm',
                    out/'clean-input.pcm',model,out,LAB/'static.json'],check=True,timeout=900)
    bench = read(out/'benchmark.json')
    env = {}
    for name in bench:
        data = np.fromfile(out/(name+'.raw'),dtype='<i2').reshape(-1,HOP,2).astype(float)
        env[name] = np.sqrt((data*data).mean(1))
    rows = metrics(env,segments)
    summary = summarize(rows)
    failures = gates(summary['neural'],bench['neural'],live)
    for row in rows:
        if (row['path']=='neural' and row['label'] in ('lateral','effect')
                and row.get('lag_ms',0)>5):
            failures.append('transient deadline')
            break
    atomic(out/'rows.json',rows)
    atomic(out/'summary.json',summary)
    atomic(out/'failures.json',failures)
    return summary['neural'],bench['neural'],failures


def rank(result):
    summary,bench,errors = result
    def mean(label,key,fallback):
        return summary.get(label,{}).get(key,{}).get('mean',fallback)
    return (len(errors)+sum(mean(k,'env_error',2) for k in ('effect','quiet','opposite','dense'))
            +sum(max(0,15-mean(k,'attenuation_db',0))/15 for k in ('dialogue','music'))
            +1-mean('opposite','direction',0)+.1*(bench['inferenceP99Ms'] or 10))


def campaign(root,config,guard,batches,fit):
    guard.reserve(600_000_000)
    signals = stimuli(root,'validation',12)
    scores = {}
    for kind in KINDS:
        guard.check()
        path = root/'qualification'/kind
        result = compare(path/'model.onnx',path/'render',signals)
        if result[1]['inferenceP99Ms']<=2 and result[1]['blockP99Ms']<5:
            scores[kind] = rank(result)
    if not scores:
        raise ValueError('no deployable architecture')
    choice = min(scores,key=scores.get)
    atomic(root/'selection.json',dict(scores=scores,choice=choice))
    import torch
    warm = torch.load(root/'qualification'/choice/'checkpoints/best.pt',
                      map_location='cpu',weights_only=True)
    # Size initial training by measured throughput. Absolute watchdog is independent.
    steps = max(1000,int(32*3600*config['sequences_s']/
                         (config['batch_size']*config['accumulation'])))
    report,_ = fit(root,root,config,guard,choice,steps,batches,
                   max(10,min(500,steps//80)),36*3600,warm)
    variants = {}
    for mode,file in [('fp32','model'),('dynamic','dynamic'),('static','static')]:
        guard.check()
        if 'error' in report['export'][mode]:
            continue
        result = compare(root/(file+'.onnx'),root/('validation-'+file),signals)
        variants[file] = (result[2],rank(result),result[1]['inferenceP99Ms'])
    valid = [k for k,(errors,score,ms) in variants.items() if not errors
             and score<=variants['model'][1] and ms<=variants['model'][2]]
    atomic(root/'variants.json',variants)
    if not valid:
        raise ValueError('validation gates failed, see variants.json. Holdout unused.')
    file = min(valid,key=lambda k:variants[k][2])
    guard.check()
    with (root/'holdout.used').open('x') as marker:
        marker.write(config['manifest'])
    final = compare(root/(file+'.onnx'),root/'final',stimuli(root,'test',32),True)
    if final[2]:
        raise ValueError('locked evaluation failed: '+str(final[2]))
    with (root/'providers.csv').open('w') as f:
        subprocess.run([sys.executable,LAB/'providers.py',root/'final'],stdout=f,check=True)
    atomic(root/'candidate.json',dict(artifact=file+'.onnx',reference='model.onnx',
           manifest=config['manifest'],qualified=False,
           pending=['independent provider review','hardware','native priority','distribution']))
    return 0


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--pilot',type=Path)
    p.add_argument('--run',default='balanced')
    p.add_argument('--live',action='store_true')
    p.add_argument('--kind',choices=KINDS)
    args=p.parse_args()
    signals = stimuli(args.root,'validation',8,args.pilot)
    for k in [args.kind] if args.kind else KINDS:
        path=args.root/args.run/k
        result=compare(path/'model.onnx',path/('live' if args.live else 'render'),signals,args.live)
        print(k,rank(result),result[2])
