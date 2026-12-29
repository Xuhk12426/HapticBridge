"""Offline diagnostic of blind spatial separation and learned source assignment."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import torch
from scipy.signal import butter, sosfilt
from torch import nn

from final_mixture_eval import assess
from local_guard import atomic, digest, read
from semantic_render import PROFILE, run
from semantic_train import corpus
from teacher_basic_fit import crop48, pcm
from teacher_learning_gate import summarize, compare
from teacher_source_conditioned import CLIP, CENTER, CONTEXT, RATE, score_wave
from teacher_source_adapter import field, bounded

MANIFEST = Path(__file__).parent/'evidence/pan/manifest.jsonl.gz'
SEED = 319022
BAND = butter(3, [250, 2500], btype='bandpass', fs=RATE, output='sos')
MID = slice(CENTER, CENTER+CLIP)


def rows(data, split):
    records = corpus(data, required_roles=('dialogue','physical'))
    with gzip.open(MANIFEST) as f:
        frozen = [r for r in map(json.loads, f) if r['split'] == split]
    selected = [r for r in records if r['split'] == split]
    if [{k:v for k,v in r.items() if k != 'path'} for r in selected] != frozen:
        raise ValueError('source manifest changed')
    return selected


def demix(x):
    """Whiten then jointly diagonalize local stereo covariances.

    In 2D the trace-free part rotates by twice the demixing angle.
    PCA on these vectors maximizes the summed squared diagonal contrasts.
    Project each component back to the original channels, including sign.
    """
    x = np.asarray(x, dtype=np.float64)
    power, axes = np.linalg.eigh(x.T @ x)
    if power[0] <= max(1e-12, power[1]*1e-4):
        return x[None]
    z = x @ (axes / np.sqrt(power))
    blocks = z.reshape(-1, 960, 2)
    c = blocks.transpose(0,2,1) @ blocks
    v = np.stack([c[:,0,0]-c[:,1,1], 2*c[:,0,1]], axis=1)
    v /= np.trace(c, axis1=1, axis2=2).clip(.05/len(c))[:,None]
    direction = np.linalg.eigh(v.T @ v)[1][:,-1]
    angle = .5*np.arctan2(direction[1], direction[0])
    a, b = np.cos(angle), np.sin(angle)
    components = z @ np.array([[a,-b],[b,a]])
    return components.T[:,:,None] * (components.T @ x)[:,None,:]


def features(wave):
    # Level-independent voice cues. No angle, direction, case, source
    # duration, center location or other clip is passed to the network.
    x = torch.as_tensor(wave.copy(), dtype=torch.float32)
    frames = x.unfold(0, 1920, 480)*torch.hann_window(1920)
    energy = frames.square().sum(-1)
    frames = frames[energy >= energy.max()*.0025]
    power = torch.fft.rfft(frames, n=3840).abs().square()
    power /= power.sum(1, keepdim=True).clamp_min(1e-12)
    ac = torch.fft.irfft(power)[:, 80:800:8] * 1920
    edges = np.unique(np.geomspace(1,1921,48).round().astype(int))
    bands = torch.diff(power.cumsum(-1)[:,edges-1],dim=-1)
    y = torch.cat([torch.log1p(1e4*bands)/6, ac, ac.amax(1,keepdim=True)], 1)
    return torch.cat([y.mean(0), y.std(0,correction=0), y.amax(0)])


def network(width):
    return nn.Sequential(nn.Linear(width,48), nn.ReLU(), nn.Linear(48,1))


def fit(data, path):
    torch.manual_seed(SEED)
    rng = np.random.default_rng(SEED)
    inputs, labels = [], []
    for r in rows(data, 'train'):
        for length in (CONTEXT, 14400):
            x = crop48(r,length,rng)
            for wave in (x, sosfilt(BAND,x)):
                inputs.append(features(wave))
                labels.append(float(r['label']=='dialogue'))
    x, y = torch.stack(inputs), torch.tensor(labels)
    mu, sd = x.mean(0), x.std(0).clamp_min(.025)
    net = network(len(mu))
    opt = torch.optim.AdamW(net.parameters(),lr=.002)
    for _ in range(160):
        loss = nn.functional.binary_cross_entropy_with_logits(net((x-mu)/sd).flatten(), y)
        opt.zero_grad()
        loss.backward()
        opt.step()
    # Transparent numeric checkpoint. Store no PCM or upstream model.
    atomic(path, dict(manifest=digest(MANIFEST),seed=SEED,steps=160,mean=mu.tolist(),
                      std=sd.tolist(),weights={k:t.tolist() for k,t in net.state_dict().items()}))
    print('saved', digest(path), 'examples', len(y), flush=True)


def load(path):
    s = read(path)
    if s['manifest'] != digest(MANIFEST):
        raise ValueError('training inventory changed')
    net = network(len(s['mean']))
    net.load_state_dict({k:torch.tensor(t) for k,t in s['weights'].items()})
    return net.eval(), torch.tensor(s['mean']), torch.tensor(s['std'])


@torch.no_grad()
def extract(x, model):
    net, mu, sd = model
    parts = demix(x)
    mono = [v[:,np.argmax((v*v).sum(0))] for v in parts]
    logits = net((torch.stack([features(v) for v in mono])-mu)/sd).flatten()
    # One coherent source: keep if more likely physical. For two components
    # solve the speech/effect permutation without consulting direction.
    selected = int(logits.argmin())
    if len(parts)==1 and logits[0]>0:
        return np.zeros_like(x), 1
    return parts[selected], len(parts)


MODES = ('isolated', 'coincident', 'offset', 'reflection')


def pan(deg):
    return np.array([np.cos(np.deg2rad(deg)), np.sin(np.deg2rad(deg))])


def normalize(x, rms):
    power = np.sqrt(np.sum(x[MID]**2)/CLIP)
    if power < 1e-7:
        raise ValueError('empty crop')
    return x*(rms/power)


def freeze(data, root):
    records = rows(data,'validation')
    rng = np.random.default_rng(SEED+1)
    pools = {}
    for r in sorted(records,key=lambda r:r['sha256']):
        pools.setdefault((r['label'],r['bandwidth_hz']>8000),[]).append(r)
    cases, context, clean = [], [], []
    for i in range(24):
        wide = i%4 != (i//4)%4
        f,d = [pools[role,wide].pop() for role in ('physical','dialogue')]
        length = int(rng.integers(9600,17280))
        start = CENTER+int(rng.integers(3000,CLIP-length-1200))
        effect = np.zeros(CONTEXT)
        effect[start:start+length] = crop48(f,length,rng)
        # Place a real speech peak inside the effect window without wrapping.
        speech = crop48(d,CONTEXT,rng)
        shift = start+length//2-int(np.abs(speech).argmax())
        speech = np.pad(speech,(CONTEXT,CONTEXT))[CONTEXT-shift:2*CONTEXT-shift]
        common = i%4 < 2
        if common:
            effect,speech = (sosfilt(BAND,z) for z in (effect,speech))
        side, quiet = (i//4)%2, bool(i%2)
        # Both sources on the same half. Counterbalance which is more lateral.
        angle = float(rng.uniform(6,15))
        a,b = (angle,angle+24) if (i//2+i//4)%2 else (angle+24,angle)
        if side:
            a,b = 90-a,90-b
        db = -12 if quiet else -4
        fx = normalize(effect[:,None]*pan(a), .04*10**(db/20))
        same = speech[:,None]*pan(a)
        off = speech[:,None]*pan(b)
        echo = off.copy()
        echo[576:] += .25*speech[:-576,None]*pan(90-b)
        voices = [np.zeros_like(fx)]+[normalize(s,.04) for s in (same,off,echo)]
        scale = min(1.,.94/max(abs(x).max() for s in voices for x in (s,fx+s)))
        for mode,v in zip(MODES, voices):
            ref = pcm(fx[MID]*scale)
            context.extend((pcm((fx+v)*scale),pcm(v*scale)))
            clean.extend((ref,np.zeros_like(ref)))
            cases.append(dict(index=i, mode=mode, effect=f['sha256'], speech=d['sha256'],
                              side=side, level=.1 if quiet else .5, band='common' if common else 'varied',
                              db=None if mode=='isolated' else db, angle=a,
                              voice_angle=None if mode=='isolated' else a if mode=='coincident' else b,
                              start=start-CENTER, length=length, scale=scale))
    root.mkdir(exist_ok=False,parents=True)
    x = np.stack(context)
    x.tofile(root/'context.pcm')
    x[:,MID].tofile(root/'mixed.pcm')
    np.stack(clean).tofile(root/'clean.pcm')
    atomic(root/'cases.json', dict(cases=cases,seed=SEED+1,manifest=digest(MANIFEST),
            **{k:digest(root/(k+'.pcm')) for k in ('context','mixed','clean')}))
    for src,ref,ev in [('mixed','v2','observed'),('clean','clean-reference','clean')]:
        run('semantic-reference',root/(src+'.pcm'),root/(ref+'.raw'),PROFILE)
        run('semantic-observe',root/(src+'.pcm'),root/(ev+'.ev'),PROFILE)
    run('semantic-render',root/'clean.ev',root/'observed.ev',root/'oracle.raw',PROFILE)
    print('frozen',digest(root/'cases.json'),flush=True)


PANEL = 'c03ff47e2e9f6b0ae87439ee8b2a3d0efc4ba1de6850017020776ac42fe8af2d'
CHECKPOINT = '0c478925ff7c32591bf3bc5e02bde34d6f9650d05edb334bb95a87c859175f7c'


def score(root, checkpoint):
    if digest(root/'cases.json') != PANEL or digest(checkpoint) != CHECKPOINT:
        raise ValueError('unrecognized panel or model')
    meta = read(root/'cases.json')
    if any(digest(root/(k+'.pcm'))!=meta[k] for k in ('context','mixed','clean')):
        raise ValueError('inputs changed')
    model = load(checkpoint)
    context = np.memmap(root/'context.pcm',mode='r',dtype='<i2').reshape(-1,CONTEXT,2)
    waves, ranks = [], []
    for x in context:
        pred, rank = extract(x.astype('f')/32768, model)
        waves.append(pred[MID].copy())
        ranks.append(rank)
    score_wave(root,root,'spatial',np.stack(waves))
    results = {k:assess(root,root/(k+'.raw')) for k in ('v2','oracle','spatial')}
    observed = field(root/'observed.ev')
    target = bounded(field(root/'clean.ev'),observed)
    recovered = bounded(field(root/'spatial.ev'),observed)
    relative = ((recovered-target).flatten(1).norm(dim=1) /
                target.flatten(1).norm(dim=1).clamp_min(1e-9))[::2]
    metrics = {}
    for mode in MODES:
        partial = {k:dict(r, rows=[row for row in r['rows'] if row['mode']==mode])
                   for k,r in results.items()}
        stats = {k:summarize(r) for k,r in partial.items()}
        stats['gate'] = compare(partial['v2'],partial['spatial'])['credible_learnability']
        ix = [i for i,c in enumerate(meta['cases']) if c['mode']==mode]
        stats['two_sources'] = sum(ranks[2*i]==2 for i in ix)
        stats['two_control'] = sum(ranks[2*i+1]==2 for i in ix)
        stats['median_relative_field_error'] = float(np.median(relative[ix].numpy()))
        metrics[mode] = stats
        print(mode,json.dumps(stats),flush=True)
    atomic(root/'diagnosis.json',dict(panel=PANEL,checkpoint=CHECKPOINT,fixture=meta,
           metrics=metrics,results=results,ranks=ranks,relative_field_error=relative.tolist(),
           production_qualified=False))


def main():
    torch.set_num_threads(2)
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='action', required=True)
    for name, keys in [('fit',['data','checkpoint']), ('freeze',['data','panel']), ('score',['panel','checkpoint'])]:
        p = cmds.add_parser(name)
        for key in keys:
            p.add_argument(key,type=Path)
    args = parser.parse_args()
    if args.action == 'fit':
        fit(args.data,args.checkpoint)
    elif args.action == 'freeze':
        freeze(args.data,args.panel)
    else:
        score(args.panel,args.checkpoint)


if __name__ == '__main__':
    main()
