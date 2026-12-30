"""Offline reference-assisted dialogue cancellation on fresh, coincident speech."""
import concurrent.futures
import gzip
import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import correlate

from data import audit, write_manifest
from established_acquire import candidates, fetch
from local_guard import atomic, digest, Guard, read

E = Path(__file__).parent/'evidence'


def acquire(root, count=18, exclude=()):
    root.mkdir(exist_ok=True, parents=True)
    guard = Guard(root)
    prior = []
    for name in ('fsd50k','fsd-speech','mls','musan'):
        with gzip.open(E/f'source-conditioned/{name}-acquisition.json.gz') as f:
            prior.extend(json.load(f)['rows'])
    for name in ('teacher/corpus','interference/unseen-manifest',
                 'interference/unseen2-manifest', 'pan/manifest', *exclude):
        with gzip.open(E/(name+'.jsonl.gz')) as f:
            prior.extend(map(json.loads,f))
    groups = {r['group'] for r in prior}
    ids = {r.get('dataset_id') for r in prior}
    plan = []
    for role in ('dialogue','physical'):
        n = 0
        for r in candidates(root,5000,role,ids,'eval',groups):
            if r['group'] in groups:
                continue
            groups.add(r['group'])
            plan.append(r)
            n += 1
            if n == count:
                break
    guard.reserve(len(plan)*3_000_000)
    atomic(root/'plan.json',plan)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        items = list(pool.map(lambda r: fetch(root,r),plan))
    records = list(audit(items,guard))
    for row in records:
        if any(r.get(k)==row[k] for r in prior for k in ('sha256','fingerprint','sketch')):
            row['split'] = 'quarantine'
            row['reasons'].append('prior match')
    write_manifest(root,records)
    print('eligible',[(role,sum(r['split']=='validation' and r['label']==role for r in records))
                      for role in ('dialogue','physical')])


N = 38400
LENGTH = 26400
FROZEN = E/'echo/manifest.jsonl.gz'


def delayed(ref, lag):
    x = np.zeros(N)
    x[lag:lag+len(ref)] = ref
    return x


def cancel(x, bank):
    """Matching pursuit on dry waveforms. No ID, pan, gain or paired control."""
    power = np.linalg.norm(x)
    if not power:
        return x.copy(), 0
    scores = np.stack([correlate(x,r,mode='valid',method='fft') for r in bank])
    index, lag = np.unravel_index(abs(scores).argmax(),scores.shape)
    gain = scores[index,lag]
    if abs(gain) < .45*power:
        return x.copy(), 0
    ref = bank[index]
    direct = delayed(ref,lag)
    residual = x-gain*direct
    echo = correlate(residual,ref,mode='valid',method='fft')
    echo[:lag+48] = 0
    second = abs(echo).argmax()
    if abs(echo[second]) < .08*abs(gain):
        return residual, 1
    basis = np.stack([direct,delayed(ref,second)],axis=1)
    return x-basis@np.linalg.lstsq(basis,x,rcond=None)[0], 2


RATES = (99,100,101)


def expand(bank):
    from scipy.signal import resample_poly
    for i,line in enumerate(bank):
        for rate in RATES:
            v = resample_poly(line,100,rate)
            yield i,rate,v/np.linalg.norm(v)


def search(x, refs):
    if not refs or not np.any(x):
        return x.copy(), 0
    _,rate,ref = max(refs,key=lambda r: abs(correlate(x,r[2],mode='valid',method='fft')).max())
    y,taps = cancel(x,[ref])
    return y,rate if taps else 0


def benchmark(data,root,rate_test=False):
    from scipy.signal import resample_poly
    from semantic_train import corpus
    from semantic_render import PROFILE, run
    from teacher_basic_fit import crop48, pcm
    from teacher_source_conditioned import score_wave
    from teacher_learning_gate import summarize, compare
    from final_mixture_eval import assess

    records = corpus(data,required_splits=('validation',),required_roles=('physical','dialogue'))
    inventory = E/'echo/rate-manifest.jsonl.gz' if rate_test else FROZEN
    with gzip.open(inventory) as f:
        frozen = [r for r in map(json.loads,f) if r['split']=='validation']
    if [{k:v for k,v in r.items() if k!='path'} for r in records] != frozen:
        raise ValueError('source manifest changed')
    rng = np.random.default_rng(531098+int(rate_test))
    fx, voices = [[r for r in records if r['label']==role] for role in ('physical','dialogue')]
    dry = np.stack([crop48(r,LENGTH,rng) for r in voices]).astype(float)
    order = rng.permutation(len(dry))
    bank = dry[order]
    if rate_test:
        fx = fx[:2*len(voices)]
        voices = [r for r in voices for _ in range(2)]
        dry = np.repeat(dry,2,axis=0)
    bank /= np.linalg.norm(bank,axis=1,keepdims=True)
    cases, mixes, targets = [], [], []
    modes = ('rate',) if rate_test else ('isolated','direct','echo','rate')
    def norm(x,rms):
        return x*(rms/np.sqrt(np.mean(x*x)))
    for i,row in enumerate(fx):
        lag = int(rng.integers(1200,7500))
        delay = int(rng.integers(288,1200))
        gain = float(rng.uniform(.18,.4))
        db = -12 if i%2 else -4
        wave = dry[i]
        shifted = resample_poly(wave,100,101)
        direct = delayed(wave,lag)
        speech = [np.zeros(N),direct,direct+gain*delayed(wave,lag+delay),
                  delayed(shifted,lag)+gain*delayed(shifted,lag+delay)]
        # Position speech peak inside the event window, with identical dry
        # physical PCM across all four conditions. Never select by score.
        start = int(np.clip(np.argmax(abs(direct))-7200,1200,N-15600))
        effect = norm(delayed(crop48(row,14400,rng),start), .04*10**(db/20))
        speech[1:] = [norm(s,.04) for s in speech[1:]]
        scale = min(1.,.94/max(abs(x).max() for s in speech for x in (s,effect+s)))
        for mode,s in zip(modes,speech[-len(modes):]):
            mixes.extend([effect+s,s])
            targets.extend([effect,np.zeros(N)])
            for collection in (mixes,targets):
                collection[-2:] = [pcm(v*scale) for v in collection[-2:]]
            cases.append(dict(side=0,band='varied',level=.1 if i%2 else .5,mode=mode,
                              effect=row['sha256'],speech=voices[i]['sha256'],start=start,
                              lag=lag,delay=delay,gain=gain,scale=scale))
    root.mkdir(parents=True,exist_ok=False)
    def stereo(a):
        return np.stack([a,np.zeros_like(a)],axis=-1)
    for name,arr in [('mixed',mixes),('clean',targets)]:
        stereo(np.stack(arr)).tofile(root/(name+'.pcm'))
    np.save(root/'bank.npy',bank,allow_pickle=False)
    meta = dict(manifest=digest(inventory),bank=digest(root/'bank.npy'),cases=cases,
                mixed=digest(root/'mixed.pcm'),clean=digest(root/'clean.pcm'))
    atomic(root/'cases.json',meta)
    predictions, counts = zip(*(cancel(w.astype(float)/32768,bank) for w in mixes))
    detail = {}
    if rate_test:
        refs = list(expand(bank))
        estimates, chosen, wrong, absent = [], [], [], []
        for j,w in enumerate(mixes):
            x = w.astype(float)/32768
            pred,rate = search(x,refs)
            estimates.append(pred)
            chosen.append(rate)
            # Only the negative-control harness knows which line to omit.
            other = [r for r in refs if order[r[0]] != j//4]
            wrong.append(bool(np.array_equal(x,search(x,other)[0])))
            absent.append(bool(np.array_equal(x,search(x,[])[0])))
        detail = dict(grid=RATES, chosen=chosen, unchanged_wrong=wrong, unchanged_empty=absent)
    print('fixture',digest(root/'cases.json'),flush=True)
    for src,ref,ev in [('mixed','v2','observed'),('clean','clean-reference','clean')]:
        run('semantic-reference',root/(src+'.pcm'),root/(ref+'.raw'),PROFILE)
        run('semantic-observe',root/(src+'.pcm'),root/(ev+'.ev'),PROFILE)
    run('semantic-render',root/'clean.ev',root/'observed.ev',root/'oracle.raw',PROFILE)
    score_wave(root,root,'estimate',stereo(np.stack(predictions)))
    reports = {k:assess(root,root/(k+'.raw')) for k in ('v2','oracle','estimate')}
    if rate_test:
        score_wave(root,root,'search',stereo(np.stack(estimates)))
        reports['search'] = read(root/'search.json')
    metrics = {}
    for mode in modes:
        group = {k:dict(r,rows=[v for v in r['rows'] if v['mode']==mode]) for k,r in reports.items()}
        stats = {k:summarize(r) for k,r in group.items()}
        stats['gate'] = compare(group['v2'],group['search' if rate_test else 'estimate'])['credible_learnability']
        metrics[mode] = stats
        print(mode,[(k,v['all']['n'],v['all']['strict'],v['quiet']['n'],v['quiet']['strict'],
                     round(v['all']['attenuation_db'],2)) for k,v in stats.items() if k!='gate'],flush=True)
    atomic(root/'report.json',dict(meta=meta,counts=counts,reports=reports,metrics=metrics,
                                  **detail,privileged_bank=True,production_qualified=False))


if __name__ == '__main__':
    rate_test = '--rate' in sys.argv
    args = [Path(x).resolve() for x in sys.argv[1:] if x != '--rate']
    if len(args)==1:
        if rate_test:
            acquire(args[0],10,('echo/manifest',))
        else:
            acquire(args[0])
    else:
        benchmark(*args,rate_test=rate_test)
