import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from local_guard import atomic, read, Guard, digest
from mix import Scenes, pcm, RATE, HOP
from models import KINDS

LAB = Path(__file__).resolve().parents[1]/'tests'/'NeuralLab'
DLL = LAB/'bin/Release/net10.0/NeuralLab.dll'
LEVELS = (.015625, .03125, .0625, .125, .25)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=float))))


def envelope(path, blocks):
    data = np.fromfile(path, dtype='<i2').reshape(blocks,HOP,2)
    return np.sqrt(np.einsum('ijk,ijk->ik',data,data,dtype=float)/HOP)


def crossings(level, threshold):
    active = level >= threshold
    return np.flatnonzero(active & ~np.r_[False, active[:-1]]).tolist()


def attacks(clean):
    threshold = max(1.,.2*float(clean.max()))
    return threshold, crossings(clean.max(1),threshold) if rms(clean)>1 else []


def pair(effect, speech, onset):
    # Both sources are hard-panned. Align the strongest speech sample to
    # the clean tactile onset and check actual PCM levels after cropping.
    background = np.zeros_like(speech)
    peak = np.abs(speech).max()
    if not peak:
        return None
    offset = onset*HOP + HOP//2 - int(np.argmax(abs(speech).max(1)))
    length = len(speech)-abs(offset)
    if length<=0:
        return None
    start = max(0,offset)
    background[start:start+length] = speech[max(0,-offset):max(0,-offset)+length]*(.9/peak)
    bg = pcm(background)
    window = slice(max(0,onset-2)*HOP,(onset+3)*HOP)
    if rms(bg)<2*rms(effect) or rms(bg[window])<2*rms(effect[window]) or not rms(bg[window]):
        return None
    return bg


def add_pcm_checked(a,b):
    summed=np.asarray(a,dtype=np.int32)+np.asarray(b,dtype=np.int32)
    if np.any((summed<-32768)|(summed>32767)):
        raise ValueError('paired fixture PCM would clip')
    return summed.astype('<i2')


def stimuli(root,split,n,pilot=None):
    ds = Scenes(root,split,frames=80,seed=237 if split=='validation' else 9721)
    waves,segments,pending = [],[],[]
    cursor = 0

    def add(label,a,b,**meta):
        nonlocal cursor
        if a.shape!=b.shape or len(a)%HOP or not np.isfinite([a,b]).all():
            raise ValueError('invalid fixture')
        waves.append(np.stack((pcm(a),pcm(b))))
        waves.append(np.zeros((2,60*HOP,2),dtype='<i2'))
        segments.append(dict(label=label,start=cursor,end=cursor+len(a)//HOP+20,**meta))
        cursor += len(a)//HOP+60
        return segments[-1]

    z = np.zeros((RATE//2,2))
    add('silence',z,z)
    stems = []
    for i in range(n):
        for label in ds.groups:
            add(label,*ds.scene(i,[label]))
        rng = np.random.default_rng([i,ds.seed])
        pan = (-1)**i
        a,fx = ds.stem(rng,'effect',pan)
        b,voice = ds.stem(rng,'dialogue',-pan)
        add('lateral',a,a)
        add('opposite',.35*a+.6*b,.35*a)
        add('quiet_negative',.075*a+.75*b,.075*a)
        add('dense',*ds.scene(i,list(ds.groups)*2))
        stems.append((a,b,int(pan>0),fx['sha256'],voice['sha256']))
    t = np.arange(RATE)/RATE
    for hz in [70,9000,19000]:
        a = .25*np.sin(2*np.pi*hz*t)*(np.sin(2*np.pi*4*t)**4)
        lateral = np.column_stack((a*(1-t),a*t))
        add(f'moving{hz}',lateral,lateral)
    if pilot:
        def wave(name):
            x,sr = sf.read(pilot/(name+'.wav'))
            if sr!=RATE:
                raise ValueError('pilot sample rate')
            return x
        add('pilot5',wave('mixed-five-sources'),wave('physical-effects-reference'))
        a = wave('music')
        add('procedural_bed',a,np.zeros_like(a))
    for i,(a,b,side,fx,voice) in enumerate(stems):
        effect = a.copy()
        effect[:,1-side] = 0
        speech = b.copy()
        speech[:,side] = 0
        empty = np.zeros_like(effect)
        for level in LEVELS:
            cue = effect*(level/max(1e-12,float(abs(effect).max())))
            seg = add('quiet',empty,cue,level=level,side=side,source=i,fx=fx,voice=voice)
            seg['control'] = add('speech_control',empty,empty)['start']
            pending.append((seg,speech))

    waves = np.concatenate(waves,axis=1)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        src,dst = Path(folder)/'clean.pcm',Path(folder)/'reference.pcm'
        waves[1].tofile(src)
        subprocess.run(['dotnet',DLL,'reference',src,dst,LAB/'static.json'],check=True,timeout=300)
        ref = envelope(dst,cursor)
        reference = digest(dst)
    for seg,speech in pending:
        start,end = seg['start'],seg['end']
        clean = ref[start:end]
        _,events = attacks(clean)
        seg['onsets'] = events
        if not events or events[0]==0 or events[0]>=ds.frames:
            seg['excluded'] = 'no measurable clean onset'
            continue
        if any(clean[t,seg['side']]<=clean[t,1-seg['side']] for t in events):
            seg['excluded'] = 'ambiguous clean side'
            continue
        sl = slice(start*HOP,start*HOP+len(speech))
        effect = waves[1,sl]
        background = pair(effect,speech,events[0])
        if background is None:
            seg['excluded'] = 'insufficient speech overlap'
            continue
        seg['speech_over_cue'] = rms(background)/rms(effect)
        waves[0,sl] = add_pcm_checked(effect,background)
        offset = seg['control']*HOP
        waves[0,offset:offset+len(background)] = background
    fixture = dict(version=2,split=split,n=n,seed=ds.seed,segments=segments,reference=reference,
                   profile=digest(LAB/'static.json'),pcm=[hashlib.sha256(w).hexdigest() for w in waves])
    file = root/f"fixture-{split}-{n}{'-pilot' if pilot else ''}.json"
    pinned = Path(__file__).parent/'evidence'/'replay'/file.name
    if pinned.exists() and read(pinned)!=fixture:
        raise ValueError('pinned pilot changed')
    if file.exists():
        if read(file)!=fixture:
            raise ValueError('frozen stimulus or reference changed')
    else:
        atomic(file,fixture)
    return waves,fixture


def energy_db(base,output):
    # A finite reporting floor for exactly muted output. Pool sums, never dB.
    return float(10*np.log10(base/max(output,1e-18)))


def align(clean, signal, threshold, events, background=None, side=None):
    if not events:
        return []
    if background is None:
        observed = signal.max(1)
    else:
        if side not in (0,1) or background.shape!=signal.shape:
            raise ValueError('invalid paired control')
        # A cue must be lateral and independently visible above its paired
        # distractor. This contrast is not a separated haptic waveform.
        observed = np.where(signal[:,side]>signal[:,1-side],
                            signal[:,side]-background[:,side],0.)
    candidates = crossings(observed,threshold)
    result = []
    for i,t in enumerate(events):
        left = (events[i-1]+t)//2+1 if i else 0
        right = (t+events[i+1])//2+1 if i+1<len(events) else len(signal)
        onset = min((j for j in candidates if left<=j<right),
                    key=lambda j:abs(j-t),default=None)
        lag = None if onset is None else (onset-t)*5
        detected = lag is not None and abs(lag)<=5
        if background is not None:
            detected = detected and rms(observed[left:right])>=.5*rms(clean[left:right,side])
        result.append(dict(onset=t,lag_ms=lag,detected=int(detected)))
    return result


def metrics(env,segments):
    if any(a.shape!=env['clean'].shape or not np.isfinite(a).all() or (a<0).any()
           for a in env.values()):
        raise ValueError('invalid envelope')
    rows = []
    for seg in segments:
        label,start,end = seg['label'],seg['start'],seg['end']
        clean = env['clean'][start:end]
        base = env['v2'][start:end]
        ref = rms(clean)
        threshold,events = attacks(clean)
        paired = label=='quiet'
        if paired and events!=seg['onsets']:
            raise ValueError('clean reference changed')
        for name,v in env.items():
            a = v[start:end]
            amp = rms(a)
            row = dict(label=label,path=name,start=start,peak=float(a.max()),ref=ref,amp=amp)
            if paired:
                row.update(level=seg['level'],source=seg['source'])
                if 'excluded' in seg:
                    row['excluded'] = seg['excluded']
                    rows.append(row)
                    continue
                if not events or seg.get('speech_over_cue',0)<2:
                    raise ValueError('unverified quiet pair')
            def record(key,x,y):
                if rms(x)>1:
                    num,den = float(np.sum(x*x)),float(np.sum(y*y))
                    row[key] = energy_db(num,den)
                    row[key+'_energy'] = [num,den]
            record('attenuation_db',base,a)
            if events:
                row['retention'] = amp/ref
                row['distortion'] = abs(1-amp/ref)
                row['env_error'] = rms(a-clean)/ref
                offset = seg.get('control')
                bg = v[offset:offset+end-start] if paired else None
                row['events'] = align(clean,a,threshold,events,bg,seg.get('side'))
                p = clean[:,1]-clean[:,0]
                usable = (abs(p)>.25*clean.sum(1)) & (clean.max(1)>=threshold)
                if usable.any():
                    row['direction'] = float(np.mean((p*(a[:,1]-a[:,0]))[usable]>0))
            off = clean.max(1)<max(1,.05*clean.max())
            if off.any():
                record('off_db',base[off],a[off])
                if 'direction' in row and label=='opposite':
                    record('resolvable_off_db',base[off],a[off])
            rows.append(row)
    return rows


def summarize(rows):
    groups = {}
    for row in rows:
        path = groups.setdefault(row['path'],{})
        path.setdefault(row['label'],[]).append(row)
        if row['label']=='quiet':
            path.setdefault(f"quiet@{row['level']}",[]).append(row)
    for path in groups.values():
        for label,clips in path.items():
            valid = [r for r in clips if 'excluded' not in r]
            events = [e for r in valid for e in r.get('events',[])]
            evidence = 'attenuation_db' if label in ('dialogue','music','speech_control',
                                                       'procedural_bed') else 'events'
            measured = sum(evidence in r for r in valid)
            stats = dict(clips=len(clips),measurable=measured,excluded=len(clips)-measured,
                         events=len(events),missing=sum(e['lag_ms'] is None for e in events),
                         missed=sum(not e['detected'] for e in events))
            def describe(k,v):
                if v:
                    stats[k] = dict(n=len(v),mean=float(np.mean(v)),min=min(v),max=max(v),
                                    p05_50_95=np.percentile(v,[5,50,95]).tolist())
            describe('lag_ms',[e['lag_ms'] for e in events if e['lag_ms'] is not None])
            describe('detected',[e['detected'] for e in events])
            for k in ('peak','ref','amp','attenuation_db','off_db','resolvable_off_db','retention','distortion',
                      'env_error','direction'):
                describe(k,[r[k] for r in valid if k in r])
                energies = [r[k+'_energy'] for r in valid if k+'_energy' in r]
                if energies:
                    stats[k]['pooled'] = energy_db(*np.sum(energies,axis=0))
            path[label] = stats
    return groups


def quality_gates(summary):
    errors = []
    def check(group,key,limit,lower=True,stat='mean'):
        val = summary.get(group,{}).get(key,{}).get(stat)
        if val is None or not np.isfinite(val) or (val<limit if lower else val>limit):
            errors.append(f'{group}.{key}.{stat} {val if val is not None else "missing"}')
    for label,key,target in [('dialogue','attenuation_db',15),('music','attenuation_db',15),
                             ('opposite','off_db',10),('opposite','resolvable_off_db',10)]:
        check(label,key,target,stat='pooled')
        check(label,key,target,stat='mean')
    isolated = ('effect','environment','lateral','moving70','moving9000','moving19000')
    for label in isolated:
        check(label,'retention',.9,stat='min')
        check(label,'distortion',.1,False,'max')
    for label in (*isolated,'quiet','opposite','dense'):
        group = summary.get(label,{})
        if not group.get('events') or group.get('missing')!=0:
            errors.append(label+'.missing transients')
        check(label,'lag_ms',5,False,'max')
        check(label,'lag_ms',-5,True,'min')
    check('quiet','detected',.9)
    for label in ('lateral','opposite','quiet','moving70','moving9000','moving19000'):
        check(label,'direction',.95)
    check('silence','peak',0,False,'max')
    return errors


def gates(summary,bench,live=False):
    errors = quality_gates(summary)
    latency = bench.get('inferenceP99Ms')
    if (bench.get('failed') is not False or not bench.get('hits') or latency is None
            or not np.isfinite(latency) or not 0<latency<=2):
        errors.append('inference')
    block = bench.get('blockP99Ms')
    if block is None or not np.isfinite(block) or not 0<block<5:
        errors.append('block')
    if bench.get('misses')!=0:
        errors.append('missed deadlines')
    if (bench.get('delayed')!=live or bench.get('startupOrReset')!=int(live)
            or bench.get('blocks')!=bench.get('hits',0)+int(live)):
        errors.append('startup/reset or incomplete predictions')
    return errors


def compare(model,out,signals,live=False,guard=None):
    waves,fixture = signals
    if guard:
        guard.check()
        guard.reserve(12*waves[0].nbytes+32_000_000)
        guard.progress('render',variant=out.name)
    out.mkdir(parents=True,exist_ok=True)
    if [hashlib.sha256(w).hexdigest() for w in waves]!=fixture['pcm']:
        raise ValueError('fixture changed')
    waves[0].tofile(out/'mixed-input.pcm')
    waves[1].tofile(out/'clean-input.pcm')
    subprocess.run(['dotnet',DLL,'live' if live else 'compare',out/'mixed-input.pcm',
                    out/'clean-input.pcm',model,out,LAB/'static.json'],check=True,timeout=1500)
    atomic(out/'identity.json',dict(model=digest(model),pcm=fixture['pcm'],reference=fixture['reference']))
    return score_render(out,fixture,model,live)


def score_render(out,fixture,model,live=False):
    # Recompute summaries without repeating costly inference or altering timings.
    if [digest(out/(n+'-input.pcm')) for n in ('mixed','clean')]!=fixture['pcm']:
        raise ValueError('render input identity mismatch')
    if read(out/'identity.json')!=dict(model=digest(model),pcm=fixture['pcm'],reference=fixture['reference']):
        raise ValueError('model or fixture changed')
    bench = read(out/'benchmark.json')
    if digest(out/'clean.raw')!=fixture['reference']:
        raise ValueError('V2 replay differs from calibration')
    blocks = (out/'clean-input.pcm').stat().st_size//(4*HOP)
    env = {name:envelope(out/(name+'.raw'),blocks) for name in bench}
    rows = metrics(env,fixture['segments'])
    summary = summarize(rows)
    failures = []
    for name in ('neural','combined'):
        if bench[name]['blocks']!=blocks:
            raise ValueError('incomplete benchmark')
        failures.extend(name+'.'+s for s in gates(summary[name],bench[name],live))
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
    from train import restore
    if (root/'holdout.used').exists():
        raise ValueError('holdout already opened')
    from production_readiness import require_qualified_production_route
    require_qualified_production_route()
    guard.reserve(600_000_000)
    signals = stimuli(root,'validation',12)
    selected = root/'selection.json'
    identity = dict(manifest=config['manifest'],pcm=signals[1]['pcm'],
                    reference=signals[1]['reference'],
                    models={k:digest(root/'qualification'/k/'model.onnx') for k in KINDS})
    saved = read(selected)
    if saved is not None:
        if saved.get('identity')!=identity or saved.get('choice') not in KINDS:
            raise ValueError('qualification or fixture changed during recovery')
        choice = saved['choice']
    else:
        scores = {}
        for kind in KINDS:
            guard.check()
            path = root/'qualification'/kind
            result = compare(path/'model.onnx',path/'render',signals,guard=guard)
            if not any(s.endswith(('.inference','.block','missed deadlines','incomplete predictions'))
                       for s in result[2]):
                scores[kind] = rank(result)
        if not scores:
            raise ValueError('no deployable architecture')
        choice = min(scores,key=scores.get)
        atomic(selected,dict(scores=scores,choice=choice,identity=identity))
    expected = dict(config=config,kind=choice,steps=2000,interval=100,version=2)
    warm = restore(root/'qualification'/choice/'checkpoints',expected,True)
    if warm is None:
        raise ValueError('missing qualification checkpoint')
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
        result = compare(root/(file+'.onnx'),root/('validation-'+file),signals,guard=guard)
        variants[file] = (result[2],rank(result),result[1]['inferenceP99Ms'])
    valid = [k for k,(errors,score,ms) in variants.items() if not errors
             and score<=variants['model'][1] and ms<=variants['model'][2]]
    atomic(root/'variants.json',variants)
    if not valid:
        raise ValueError('validation gates failed, see variants.json. Holdout unused.')
    file = min(valid,key=lambda k:variants[k][2])
    guard.check()
    guard.reserve(350_000_000)
    with (root/'holdout.used').open('x') as marker:
        marker.write(config['manifest'])
        marker.flush()
        os.fsync(marker.fileno())
    final = compare(root/(file+'.onnx'),root/'final',stimuli(root,'test',32),True,guard)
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
