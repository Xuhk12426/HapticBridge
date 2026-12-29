"""Bounded mixed-source development diagnostic only. No live model or test set.

Build tests/NeuralLab Release, set HB_DOTNET and run:
  python -B neural/mixed.py train EXPANDED_DATA NEW_DIRECTORY
  python -B neural/mixed.py evaluate EXPANDED_DATA SAME_DIRECTORY
"""
import os
for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[name] = "1"

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import numpy as np
from scipy.signal import resample_poly, butter, sosfilt
import torch
from torch import nn
from torch.nn import functional as F

from evaluate import align, attacks, envelope, rms
from local_guard import atomic, digest, read
from semantic_alternative import features
import semantic_render as lab
from semantic_train import Block, decode, sample, SEED, FRAMES, HOP, N, RATE, ROLES

PIN = 'f11e215aaa7c2a291814af7a4c75d26fbfb01446863a5645167bfd67d49ca077'
PANELS = Path(__file__).resolve().parent/'evidence/semantic'
STEPS = 1500
SEED_MIX = 9138


def sha(x):
    return hashlib.sha256(x).hexdigest()


def sources(root):
    # Restrict even a larger data directory to the original reviewed bytes and partitions.
    payload = gzip.decompress((PANELS/'expanded-corpus.jsonl.gz').read_bytes())
    if sha(payload) != PIN:
        raise ValueError('manifest mismatch')
    rows = []
    partitions = {}
    for line in payload.splitlines():
        row = json.loads(line)
        if not row['eligible'] or row['reasons'] or row['split'] not in ('train','validation'):
            continue
        if (not row['credit'] or not row['license'] or row['confidence'] < .8 or
                (row['label']=='music' and row['license']!='CC0-1.0')):
            raise ValueError('unreviewed source')
        path = (root/row['path']).resolve()
        if not path.is_relative_to(root) or digest(path) != row['sha256']:
            raise ValueError(row['path'])
        for key in ('group','sha256','fingerprint'):
            if partitions.setdefault((key,row[key]),row['split']) != row['split']:
                raise ValueError('split leak')
        rows.append(dict(row,path=str(path)))
    if len(rows)!=565:
        raise ValueError('incomplete corpus')
    return rows


def pcm(x, sides):
    # Offline fixture synthesis. -1 is identical centered stereo, 0/1 hard left/right.
    y = resample_poly(x,3,1,axis=1)
    y = np.clip(np.rint(y*32768),-32768,32767).astype('<i2')
    return y[:,:,None] * (sides[:,None,None] != np.array([1,0]))


def observe(audio, folder, ref=False):
    audio.tofile(folder/'scene.pcm')
    lab.run('semantic-observe',folder/'scene.pcm',folder/'mix.ev',lab.PROFILE)
    obs = np.fromfile(folder/'mix.ev','<f8').reshape(len(audio),FRAMES,128)
    if not ref:
        return obs
    lab.run('semantic-reference',folder/'scene.pcm',folder/'v2.raw',lab.PROFILE)
    return obs, envelope(folder/'v2.raw',len(audio)*FRAMES).reshape(len(audio),FRAMES,2)


def bands(ev):
    return ev[...,:126].reshape(*ev.shape[:-1],18,7)


def side_state(ev, side):
    b = bands(ev)
    return np.concatenate([b[...,side], b[...,side+2]],-1).astype('float32')


def encode(x, state):
    # Observed level and short/long innovation relative to the local spectrum.
    # Both histories include only earlier completed 5 ms blocks.
    level = np.log1p(1000*state[:,:18])
    history = np.vstack((np.zeros((1,18)),np.cumsum(level,axis=0,dtype=float)))
    short, long = [(history[:-1]-history[np.maximum(0,np.arange(len(level))-w)])/w
                   for w in (3,24)]
    return np.column_stack([features(x),level/5,(level-short)/4,(level-long)/4,
                            state[:,18:]/(state[:,:18]+1e-4)]).astype('float32')


class Predictor(nn.Module):
    """Shared across grips. The three simultaneous roles condition two field estimates."""
    def __init__(self):
        super().__init__()
        self.body = nn.Sequential(nn.Conv1d(115,52,1),*(Block(52,d) for d in (1,2,4,8,16)))
        self.role = nn.Conv1d(52,3,1)
        self.fields = nn.Sequential(nn.Conv1d(55,40,1),nn.SiLU(),nn.Conv1d(40,36,1))

    def forward(self, acoustic, observed):
        h = self.body(acoustic.transpose(1,2))
        logits = self.role(h)
        residual = self.fields(torch.cat((h,logits.sigmoid()),dim=1))
        # Semantic prior plus learned per-band corrections. The attack is
        # predicted relative to physical level, independent of mixed flux.
        # A prior-only classifier cannot recover an attack under a steady bed.
        level, rise = residual.transpose(1,2).chunk(2,-1)
        role = logits.transpose(1,2)
        energy, flux = observed.chunk(2,-1)
        estimated = energy*torch.sigmoid(level + role[...,:1])
        attack = estimated*torch.sigmoid(rise + torch.logit(
            ((flux+1e-5)/(energy+2e-5)).clamp(.04,.96)))
        return role, torch.cat((estimated,attack),-1)


def shift(x, delta):
    v = np.zeros_like(x)
    if abs(delta)<len(x):
        v[max(delta,0):min(len(x)+delta,len(x))] = x[max(-delta,0):min(len(x)-delta,len(x))]
    return v


def amplitude(x):
    return np.sqrt(np.mean(x.reshape(FRAMES,HOP)**2,axis=1))


def active(x):
    a = amplitude(x)
    return a > max(.001,.025*a.max())


def fragment(y, rng, length, cutoff):
    size = length*HOP
    y = np.pad(y,(0,max(0,size-len(y)))) if len(y)<size else y
    offsets = rng.integers(len(y)-size+1,size=12)
    power = np.array([rms(y[o:o+size]) for o in offsets])
    valid = offsets[power>=max(1e-5,.08*power.max())]
    start = rng.choice(valid) if len(valid) else offsets[power.argmax()]
    x = sosfilt(butter(4,cutoff,fs=RATE,output='sos'),y[start:start+size]).astype('float32')
    return x/max(1e-6,float(np.max(abs(x))))


class Scenes:
    def __init__(self, rows, rng):
        self.rng = rng
        groups = [defaultdict(list) for _ in ROLES]
        for r in rows:
            if r['split']=='train':
                groups[ROLES.index(r['label'])][r['group']].append((r['sha256'],decode(r)))
        self.pools = [list(g.values()) for g in groups]
        self.used = set()

    def crop(self, role, cutoff):
        rng = self.rng
        for _ in range(30):
            groups = self.pools[role]
            g = groups[rng.integers(len(groups))]
            key,y = g[rng.integers(len(g))]
            length = 40 if rng.random()<.4 else int(rng.integers(24,150))
            x = fragment(y,rng,length,cutoff)
            x *= np.exp(rng.uniform(np.log(.035),np.log(.88)))
            pos = int(rng.integers(0,FRAMES-length+1))*HOP
            v = np.pad(x,(pos,N-len(x)-pos))
            if active(v).sum()>=3:
                self.used.add(key)
                return v
        raise ValueError('no usable fragment')

    def make(self, kind):
        # 0,1,2 isolated; 3,4 overlap; 5 both negatives; 6,7 weak effect;
        # 8 all three roles. Short matched and varied cuts shared across roles.
        rng = self.rng
        roles = [(0,),(1,),(2,),(0,1),(0,2),(1,2),(0,1),(0,2),(0,1,2)][kind]
        fields = np.zeros((3,N),'float32')
        cutoff = rng.choice([2500,3500,3500,3500,4500,5500,7000])
        for k in roles:
            fields[k] = self.crop(k,cutoff)
        if len(roles)>1:
            anchor = roles[0]
            # Align high-energy fragments while jittering relative onsets.
            first = np.flatnonzero(active(fields[anchor]))[0]
            t = first if rng.random()<.5 else amplitude(fields[anchor]).argmax()
            for k in roles[1:]:
                u = amplitude(fields[k]).argmax()
                fields[k] = shift(fields[k],int(np.clip(t+rng.integers(-3,4),0,159)-u)*HOP)
            if kind>=6:
                # Negative 6-22 dB stronger by peak 5 ms RMS.
                ratio = 10**rng.uniform(-1.1,-.3)
                strength = rng.uniform(.32,.86)
                fields[1:] *= strength/max(1e-6,abs(fields[1:].sum(0)).max())
                fields[0] *= ratio*amplitude(fields[1:].sum(0)).max()/amplitude(fields[0]).max()
        fields /= max(1.,abs(fields).max()/.93,abs(fields.sum(0)).max()/.93)
        bits = int(rng.choice([11,13,16]))
        fields = np.round(fields*2**(bits-1))/2**(bits-1)
        labels = np.stack([active(x) for x in fields],axis=1)
        return fields.sum(0),fields[0],labels


def prepare(rows, rng, folder):
    maker = Scenes(rows,rng)
    kind = np.repeat(np.arange(9),[512,384,384,256,256,128,256,256,128])
    rng.shuffle(kind)
    inputs = []
    for i in range(0,len(kind),128):
        q = kind[i:i+128]
        x,clean,y = map(np.stack,zip(*(maker.make(k) for k in q)))
        sides = np.zeros(len(x),int)
        observed = side_state(observe(pcm(x,sides),folder),0)
        target = np.zeros_like(observed)
        target[q==0] = observed[q==0]
        j = np.isin(q,[3,4,6,7,8])
        target[j] = side_state(observe(pcm(clean[j],sides[j]),folder),0)
        f = np.stack([encode(a,o) for a,o in zip(x,observed)])
        inputs.append((f,observed,target,y.astype('float32')))
        if i%512==0:
            print('prepared',i+len(q),flush=True)
    arrays = [torch.from_numpy(np.concatenate(v)) for v in zip(*inputs)]
    return kind,arrays,len(maker.used)


def objective(role,out,observed,clean,y):
    def average(v,w):
        return (v*w).sum()/w.sum().clamp_min(1)
    # Explicit early negative pressure and independent multi-label activity.
    starts = y*(1-F.pad(y[:,:-1],(0,0,1,0)))
    early = (starts+F.pad(starts[:,:-1],(0,0,1,0))).amax(-1,keepdim=True)
    w = 1+early*2
    ce = F.binary_cross_entropy_with_logits(role,y,reduction='none')
    classification = .5*(average(ce,y*w)+average(ce,(1-y)*w*(.15+y.amax(-1,keepdim=True))))
    # Supervise all 36 per-side tactile fields directly on the export scale.
    # A separate clip-normalized power penalty targets high-energy false impacts.
    err = abs(torch.log1p(1000*out)-torch.log1p(1000*clean))
    level, rise = err.chunk(2,-1)
    error = (level+.8*rise).mean(-1,keepdim=True)
    positive = (clean.amax(-1,keepdim=True)>1e-5).float()
    present = (observed.amax(-1,keepdim=True)>1e-5).float()
    recon = average(error,positive*w)+.65*average(error,(1-positive)*w*present)
    power = (out-clean).square().sum((1,2))/(observed.square().sum((1,2))+1e-6)
    return classification + .52*recon + .35*power.mean(), power.detach()


def train(rows,out):
    torch.manual_seed(SEED_MIX)
    rng = np.random.default_rng(SEED_MIX)
    started = time.monotonic()
    with TemporaryDirectory(dir=out) as tmp:
        kind,arrays,used = prepare(rows,rng,Path(tmp))
    net = Predictor()
    opt = torch.optim.AdamW(net.parameters(),lr=.0015)
    groups = [np.flatnonzero(kind==k) for k in range(9)]
    hardness = np.zeros(len(kind))
    report = dict(pin=PIN,parameters=sum(p.numel() for p in net.parameters()),
                  used_files=used,scenes=len(kind),curve=[],seed=SEED_MIX,qualified=False,
                  simultaneous_hops=int((arrays[-1].sum(-1)>1).sum()))
    history = []
    for step in range(1,STEPS+1):
        # 24 scenes/update. Keep isolated anchors throughout the curriculum.
        counts = ([8,8,8] if step<=350 else [6,4,4,4,4,2] if step<=850
                  else [6,3,3,2,2,2,2,2,2])
        batch = []
        for k,n in enumerate(counts):
            pool = groups[k]
            if step>150 and k in (1,2,5):
                # Replay one of the worst quartile energy leaks per negative type.
                worst = pool[np.argsort(hardness[pool])[-len(pool)//4:]]
                batch.append(rng.choice(worst))
                n -= 1
            batch.extend(rng.choice(pool,n,replace=False))
        a,m,c,y = [t[batch] for t in arrays]
        logits,pred = net(a,m)
        loss,power = objective(logits,pred,m,c,y)
        if not torch.isfinite(loss):
            raise ValueError('nonfinite loss')
        hardness[batch] = .5*hardness[batch]+.5*power.numpy()
        if step==1251:
            opt.param_groups[0]['lr'] = .0005
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(),2,error_if_nonfinite=True)
        opt.step()
        history.append(loss.item())
        if step in (1,150,350,600,850,1100,1250,1500):
            report['curve'].append(dict(step=step,mean_loss=float(np.mean(history)),
                                         seconds=time.monotonic()-started))
            history.clear()
            print(report['curve'][-1],flush=True)
            torch.save(dict(net=net.state_dict(),pin=PIN,step=step),out/'checkpoint.new')
            os.replace(out/'checkpoint.new',out/'checkpoint.pt')
            report['checkpoint'] = digest(out/'checkpoint.pt')
            atomic(out/'train.json',report)


@torch.inference_mode()
def infer(net, audio, observed):
    # Only the received stereo scene and its production observer state enter
    # inference. Fixture bandwidth is <=8 kHz, so sample at the hop's native
    # 16 kHz analysis phase. General 48 kHz input would require anti-aliasing.
    if not np.isfinite(observed).all() or audio.shape!=(len(observed),3*N,2):
        raise ValueError('invalid inference input')
    direct, hard = observed.copy(), observed.copy()
    probabilities = []
    for side in (0,1):
        state = side_state(observed,side)
        waveform = audio[:,::3,side].astype('float32')/32768
        data = np.stack([encode(x,m) for x,m in zip(waveform,state)])
        logits,fields = net(torch.from_numpy(data),torch.from_numpy(state))
        p = logits.sigmoid().numpy()
        probabilities.append(p)
        for k,v in enumerate(np.split(fields.numpy(),2,axis=-1)):
            bands(direct)[...,side+2*k] = v
            bands(hard)[...,side+2*k] *= p[...,0,None]>=.5
    for v in (direct,hard):
        b = bands(v)
        # Mono or identical stereo: this reconstructs the aggregate rise from
        # each predicted rise. Other spatial fields are observed only.
        b[...,6] = np.hypot(b[...,2],b[...,3])
        if not np.isfinite(v).all():
            raise ValueError('invalid prediction')
    return np.stack(probabilities,axis=1),direct,hard


def render(v,obs,folder):
    v.tofile(folder/'pred.ev')
    obs.tofile(folder/'actual.ev')
    lab.run('semantic-render',folder/'pred.ev',folder/'actual.ev',folder/'out.raw',lab.PROFILE)
    return envelope(folder/'out.raw',len(v)*FRAMES).reshape(len(v),FRAMES,2)


def paths(net,audio,folder,oracle=None):
    obs,v2 = observe(audio,folder,True)
    p,direct,hard = infer(net,audio,obs)
    out = dict(v2=v2,direct=render(direct,obs,folder),hard=render(hard,obs,folder))
    if oracle is not None:
        out['oracle'] = render(oracle,obs,folder)
    return obs,p,out


def causal_check(net,folder):
    rng = np.random.default_rng(73)
    x = rng.integers(-900,901,(1,N*3,2),dtype=np.int16)
    clips = np.repeat(x,5,0)
    for i,cut in enumerate((1,9,81,159),1):
        clips[i,cut*240:] = 0
    obs = observe(clips,folder)
    p,v,_ = infer(net,clips,obs)
    for i,cut in enumerate((1,9,81,159),1):
        np.testing.assert_array_equal(p[0,:,:cut],p[i,:,:cut])
        np.testing.assert_array_equal(v[0,:cut],v[i,:cut])
    zero = np.zeros_like(x)
    s = observe(zero,folder)
    assert not infer(net,zero,s)[1].any()
    s[0,0,0] = np.nan
    try:
        infer(net,zero,s)
    except ValueError:
        return True
    raise AssertionError('accepted non-finite observer')


def frames(y,p):
    result = {}
    for k,role in enumerate(ROLES):
        truth = y[...,k].astype(bool)
        pred = p[...,k]>=.5
        tp = int((truth&pred).sum())
        first = []
        for a,b in zip(truth,pred):
            if a.any():
                first.append(int(b.argmax()-a.argmax())*5 if b.any() else None)
        result[role] = dict(tp=tp,fp=int(pred.sum())-tp,fn=int(truth.sum())-tp,
            precision=tp/int(pred.sum()) if pred.any() else None,
            recall=tp/int(truth.sum()) if truth.any() else None,
            first_within_5ms=sum(t is not None and abs(t)<=5 for t in first),
            first_n=len(first),missing=first.count(None),lags=first)
    return result


def pooled(rows):
    def db(a,b):
        return float(10*np.log10(a/max(1e-18,b)))
    return dict(n=len(rows),attenuation_db=db(sum(r['ref_energy'] for r in rows),
                                              sum(r['energy'] for r in rows)) if rows else None,
                worst_db=min((db(r['ref_energy'],r['energy']) for r in rows),default=None))


def isolated(net, validation, panel, scale, folder):
    clips,roles,meta,labels = [],[],[],[]
    for r,a in validation:
        rng = np.random.default_rng([SEED,int(r['sha256'][:8],16),int(panel=='varied')])
        x,mask,_,_ = sample(a,rng,panel)
        if mask.sum()<3:
            continue
        role = ROLES.index(r['label'])
        y = np.zeros((FRAMES,3),bool)
        y[:,role] = mask
        clips.append(x*scale)
        labels.append(y)
        roles.append(role)
        meta.append(dict(group=r['group'],sha=r['sha256'],role=role))
    audio = pcm(np.stack(clips),np.full(len(clips),-1))
    obs,p,out = paths(net,audio,folder)
    np.testing.assert_array_equal(p[:,0],p[:,1])
    p = p[:,0]
    y = np.stack(labels)
    reports = {}
    for name,response in out.items():
        q = lab.measure(response,out['v2'],roles)
        for k,role in enumerate(ROLES):
            subset = [v for v in q['rows'] if v['role']==k]
            q['summary'][role].update(pooled(subset))
            q['summary'][role]['groups'] = {}
            for g in sorted(set(r['group'] for r in meta if r['role']==k)):
                group = [v for v in subset if meta[v['index']]['group']==g]
                q['summary'][role]['groups'][g] = dict(**pooled(group),kept=sum(v['retained'] for v in group))
            if k==0:
                events = []
                for v in subset:
                    i = v['index']
                    ref = out['v2'][i]
                    threshold,times = attacks(ref)
                    v['events'] = align(ref,response[i],threshold,times)
                    events.extend(v['events'])
                q['summary'][role]['attacks'] = dict(total=len(events),
                    detected=sum(ev['detected'] for ev in events),
                    no_lag=sum(ev['lag_ms'] is None for ev in events))
            if k:
                # First ten ms: classification leakage and actual rendered power.
                early = []
                false = 0
                for v in subset:
                    i = v['index']
                    t = int(y[i,:,k].argmax())
                    false += int((p[i,t:t+2,0]>=.5).any())
                    a,b = out['v2'][i,t:t+2],response[i,t:t+2]
                    if rms(a)>1:
                        early.append(dict(ref_energy=float((a*a).sum()),energy=float((b*b).sum())))
                q['summary'][role]['early'] = dict(**pooled(early),false_physical_first_two=false)
        reports[name] = q
    result = dict(inputs=sha(audio.tobytes()),meta=meta,frames=frames(y,p),reports=reports)
    if panel=='matched':
        old = read(PANELS/('combined-render'+('-quiet' if scale!=1 else '')+'.json'))
        if old['inputs']!=result['inputs'] or old['ids']!=[m['sha'] for m in meta]:
            raise ValueError('isolated baseline mismatch')
        result['prior_hard'] = old['reports']['hard']['summary']
    return result


def summarize(cases, path, collision=False):
    q = [c for c in cases if c['events']]
    pairs = [(e,c['paths'][path]['events'][i]) for c in q for i,e in enumerate(c['events'])
             if not collision or e['collision']]
    lags = [ev['lag_ms'] for _,ev in pairs if ev['lag_ms'] is not None]
    found = sum(ev['detected'] for _,ev in pairs)
    return dict(clips=len(cases),measurable=len(q),excluded=len(cases)-len(q),
        total=len(pairs),detected=found,missed=len(pairs)-found,
        missing_lag=len(pairs)-len(lags),lags=lags,
        recall=found/len(pairs) if pairs else None,
        local_contrast_half_and_timed=sum(int(ev['detected'] and ev['contrast']>=.5) for _,ev in pairs),
        paired_null_false=sum(ev['null_detection'] for _,ev in pairs),
        physical_predicted_at_clean_onset=sum(ev['role'] for _,ev in pairs),
        wrong_side=sum(ev['wrong'] for _,ev in pairs),
        background_only=sum(ev['leak'] for _,ev in pairs),
        median_contrast=float(np.median([ev['contrast'] for _,ev in pairs])) if pairs else None)


def mixtures(net,validation,quiet,folder):
    # Paired held-out effects, speech/music and additive mixtures, no clean
    # source information in the predictor. Hard-pan both sources to ONE side.
    rng = np.random.default_rng(3784)
    fx = []
    bg = {1:[],2:[]}
    for row,wave in validation:
        k = ROLES.index(row['label'])
        if k:
            bg[k].append((row,wave))
        else:
            x,mask,_,_ = sample(wave,np.random.default_rng([SEED,int(row['sha256'][:8],16),0]),'matched')
            if mask.sum()<3:
                continue
            x = shift(x,(54-int(mask.argmax()))*HOP)
            fx.append((row,x*((.14 if quiet else .38)/max(abs(x)))))
    sides = np.arange(len(fx))%2
    audio = pcm(np.stack([x for _,x in fx]),sides)
    ce,clean = observe(audio,folder,True)
    frozen = [attacks(v) for v in clean]
    reports = {}
    for role,pool in bg.items():
        bk,meta = [],[]
        for i,(r,x) in enumerate(fx):
            threshold,events = frozen[i]
            anchor = events[0] if events else 54
            # Longer, independently recorded negative bed at the same bandwidth.
            # Align an energetic interior block; do not seek a model failure.
            other,y = pool[i%len(pool)]
            fragment_y = fragment(y,rng,FRAMES,3500)
            peak = int(amplitude(fragment_y)[32:128].argmax())+32
            bed = shift(fragment_y,(anchor-peak)*HOP)
            bed *= .55/max(1e-6,float(np.max(abs(bed))))
            bk.append(bed)
            meta.append(dict(physical=r['sha256'],negative=other['sha256'],
                             group=r['group'],negative_group=other['group'],side=int(sides[i])))
        background = pcm(np.stack(bk),sides)
        full = audio.astype(np.int32)+background
        if abs(full).max()>32767:
            raise ValueError('additive clipping')
        mixed = full.astype('<i2')
        raw = np.concatenate((mixed,background))
        # Only the oracle path sees clean observer fields. Its paired null is zero.
        obs,post,rendered = paths(net,raw,folder,np.concatenate((ce,np.zeros_like(ce))))
        n = len(fx)
        labels = np.zeros((2*n,FRAMES,3),bool)
        channel = np.tile(sides,2)
        post = post[np.arange(n*2),channel]
        for i,(_,x) in enumerate(fx):
            labels[i,:,0] = active(x)
            labels[i,:,role] = labels[i+n,:,role] = active(bk[i])
        for i,c in enumerate(meta):
            threshold,events = frozen[i]
            side = c['side']
            c.update(threshold=threshold,events=[],paths={})
            for t in events:
                # Coincident acoustic energy, beyond merely sharing the lowpass.
                # Same narrow production bin >=25% of that stem's strongest fine
                # RMS at this exact hop, and background >=6 dB stronger locally.
                a,b = [bands(z)[4:,side] for z in (ce[i,t],obs[n+i,t])]
                z = slice(t*240,(t+1)*240)
                effect = rms(audio[i,z,side])
                negative = rms(background[i,z,side])
                shared = np.flatnonzero((a>=.25*a.max())&(b>=.25*b.max())&(a>1e-5)&(b>1e-5))
                c['events'].append(dict(t=t,shared=shared.tolist(),effect_rms=effect,negative_rms=negative,
                     collision=bool(len(shared) and effect>1 and negative>=2*effect)))
            for name,env in rendered.items():
                response,null = env[i],env[n+i]
                evs = align(clean[i],response,threshold,events,null,side)
                null_events = align(clean[i],null,threshold,events,null,side)
                if any(v['detected'] for v in null_events):
                    raise ValueError('paired null accepted')
                for j,ev in enumerate(evs):
                    t = ev['onset']
                    w = slice(max(0,t-1),min(FRAMES,t+2))
                    contrast = np.maximum(response[w,side]-null[w,side],0)
                    ev.update(null_detection=null_events[j]['detected'],contrast=rms(contrast)/max(1e-9,rms(clean[i,w,side])),
                         role=int(post[i,t,0]>=.5),
                         wrong=int((response[w,1-side]>=threshold).any()),
                         leak=int((null[w,side]>=threshold).any()))
                c['paths'][name] = dict(events=evs,ref_energy=float((rendered['v2'][n+i]**2).sum()),
                    energy=float((null**2).sum()))
        summary = {}
        for name in rendered:
            negatives = [c['paths'][name] for c in meta if c['paths'][name]['ref_energy']>2*FRAMES]
            summary[name] = dict(all=summarize(meta,name),collision=summarize(meta,name,True),
                negative=pooled(negatives),
                families={g:summarize([c for c in meta if c['group']==g],name)
                          for g in sorted({c['group'] for c in meta})})
        reports[ROLES[role]] = dict(inputs=sha(raw.tobytes()),clean=sha(audio.tobytes()),
            reference=sha(clean.tobytes()),cases=meta,summary=summary,
            mixed_frames=frames(labels[:n],post[:n]),negative_frames=frames(labels[n:],post[n:]))
    return reports


def evaluate(rows,out):
    training = read(out/'train.json')
    checkpoint = out/'checkpoint.pt'
    if digest(checkpoint)!=training['checkpoint']:
        raise ValueError('checkpoint changed')
    state = torch.load(checkpoint,map_location='cpu',weights_only=True)
    if state['step']!=STEPS or state['pin']!=PIN:
        raise ValueError('incomplete run')
    net = Predictor()
    net.load_state_dict(state['net'])
    net.eval()
    validation = [(r,decode(r)) for r in rows if r['split']=='validation']
    result = dict(qualified=False,pin=PIN,checkpoint=training['checkpoint'],
                  source=digest(__file__),profile=digest(lab.PROFILE),dll=digest(lab.DLL),
                  torch=torch.__version__,numpy=np.__version__)
    with TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        result['causal_silence_nan_checks'] = causal_check(net,folder)
        for panel,scale,tag in [('matched',1.,'normal'),('matched',.1,'quiet'),('varied',1.,'varied')]:
            result[tag] = isolated(net,validation,panel,scale,folder)
            print(tag,{r:(v['kept'],v['n'],v['attenuation_db'])
                       for r,v in result[tag]['reports']['direct']['summary'].items()},flush=True)
            atomic(out/'metrics.json',result)
        for quiet,tag in [(True,'overlap_quiet'),(False,'overlap_normal')]:
            result[tag] = mixtures(net,validation,quiet,folder)
            print(tag,{r:v['summary']['direct']['all']['recall'] for r,v in result[tag].items()},flush=True)
            atomic(out/'metrics.json',result)

if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action',choices=('train','evaluate'))
    p.add_argument('data',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    torch.set_num_threads(1)
    rows = sources(args.data.resolve())
    out = args.out.resolve()
    if args.action=='train':
        out.mkdir()
        train(rows,out)
    else:
        evaluate(rows,out)

