"""Single isolated feature ablation against the original 1,500-step semantic run.

No downloads, later corpus, new crops, deployment, overlap or selection of best step.
Run from repository root with python neural/semantic_alternative.py --root FIRST --out OUTPUT
"""
import os
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key] = '1'

import argparse,hashlib
from pathlib import Path
import time
from unittest.mock import patch

import numpy as np
import torch
import torch.nn.functional as F

from local_guard import read, digest, atomic
import semantic_train as base

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = ROOT/'hb-sem-first-run'
OUT = ROOT/'hb-sem-alternative'
MANIFEST = 'c463a47736120c2b4908d0442c98493694d82112180423bccc52495c6d0355d3'
MODEL = '56b34f166f081b79a360d7dd310034a56dc86695c4fa99943e94f351dc5ba016'
FIRST = '48cfc0fbb552245968b82e425ee2ec7139cf9fb414587d4edb28019bd4fb803d'
STEPS = 1200
BASE_FEATURES = base.features
FREQ = np.fft.rfftfreq(512,1/base.RATE)
EDGES = np.geomspace(60,7900,18)
BANK = np.stack([np.maximum(0,np.minimum((FREQ-a)/(b-a),(c-FREQ)/(c-b)))
                 for a,b,c in zip(EDGES,EDGES[1:],EDGES[2:])])
assert np.all(BANK.sum(1)>0)
BANK /= BANK.sum(1,keepdims=True)


def window(x,n):
    return np.lib.stride_tricks.sliding_window_view(np.pad(x,(n-base.HOP,0)),n)[::base.HOP]


def features(x):
    # 16 populated log bands, 16 within-band texture/persistence measures,
    # 4 pitch lag ranges and 4 immediate waveform statistics. Same 3 levels.
    w = window(x,400)
    ps = abs(np.fft.rfft(w*np.hanning(400),512,axis=1))**2
    log = np.log(np.maximum(np.sqrt(ps@BANK.T)/200,1e-6))
    broad = np.clip((log-log.max(1,keepdims=True))/8,-2,0)
    # Left-padded trailing 40 ms, 1024 FFT prevents circular alias up to 20 ms.
    long = window(x,640)
    power = abs(np.fft.rfft(long*np.hanning(640),1024,axis=1))**2
    texture = []
    for lo,hi in ((4,28),(28,80),(80,180),(180,506)):
        p = power[:,lo:hi]
        amp = np.sqrt(p/(p.sum(1,keepdims=True)+1e-7))
        texture.append(amp.max(1))
        texture.append(np.sum(amp,1)/np.sqrt(hi-lo))
        for lag in (4,13):
            texture.append(np.r_[np.zeros(lag),np.sum(amp[lag:]*amp[:-lag],axis=1)])
    ac = np.fft.irfft(power,1024,axis=1)
    for lo,hi in ((32,64),(64,128),(128,208),(208,321)):
        texture.append(np.maximum(0,ac[:,lo:hi].max(1))/(ac[:,0]+1e-6))
    hop = x.reshape(-1,base.HOP)
    sq = hop**2
    energy = sq.sum(1)+1e-7
    texture.extend([np.mean(hop[:,1:]*hop[:,:-1]<0,1),
                    np.sqrt(sq.max(1)/energy),
                    np.sqrt((np.diff(hop,axis=1)**2).sum(1)/energy)*.5,
                    (sq[:,40:].sum(1)-sq[:,:40].sum(1))/energy])
    level = np.log1p(100*np.sqrt(np.mean(w*w,axis=1)))/np.log(101)
    instant = np.log1p(100*np.sqrt(np.mean(sq,axis=1)))/np.log(101)
    rise = np.maximum(0,instant-np.r_[0,instant[:-1]])
    return np.column_stack((broad,*texture,level,instant,rise)).astype('float32')


def checks():
    x = np.random.default_rng(10).normal(0,.04,base.N).astype('float32')
    f = features(x)
    assert f.shape==(base.FRAMES,43) and np.isfinite(f).all()
    np.testing.assert_array_equal(f[:,-3:],BASE_FEATURES(x)[:,-3:])
    assert not features(np.zeros_like(x)).any()
    for n in (1,9,80,159):
        y = x.copy()
        y[base.HOP*n:] = 0
        np.testing.assert_array_equal(features(y)[:n],f[:n])


def replay(model,val,expected):
    model.eval()
    actual = base.evaluate(model,val)
    for panel,a in actual.items():
        b = expected[panel]
        for k in ('matrix','families','physical_frame_precision','physical_frame_recall','onset_within_5ms'):
            if a[k]!=b[k]:
                raise ValueError('initial checkpoint mismatch '+panel+' '+k)
    return actual


def diagnostics(net,val):
    # Complement the original all-frame precision with role-conditioned
    # false activation by time since onset. The training labels stay unchanged.
    x,y,meta = val
    with torch.no_grad():
        hard = torch.cat([net(z) for z in x.split(64)])[:,:,0].numpy()>=0
    active = y.numpy().sum(2)>0
    age = np.arange(base.FRAMES)[None,:]-active.argmax(1)[:,None]
    out = {}
    for k,role in enumerate(base.ROLES):
        ids = np.array([m['role']==k for m in meta])
        counts = {}
        for label,mask in [('0_10ms',age<2),('10_50ms',(age>=2)&(age<10)),('50ms_plus',age>=10)]:
            ix = active & ids[:,None] & mask
            counts[label] = [int((ix & hard).sum()),int(ix.sum())]
        out[role] = counts
    out['inactive'] = [int((hard & ~active).sum()),int((~active).sum())]
    return out


def experiment(root=ORIGINAL,out=OUT):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    checks()
    file = root/'semantic/isolated.pt'
    report_file = root/'semantic/isolated.json'
    manifest=digest(root/'manifest.jsonl');model_sha=digest(file);report_sha=digest(report_file)
    first=read(report_file)
    if first['manifest']!=manifest or first['curve'][-1]['step']!=1500:
        raise ValueError('requires an independently trained first-run baseline')
    rows=base.corpus(root)
    # Require the exact reviewed recording family split; absolute paths change
    # on re-acquisition. Historical file hashes remain in comparison.json.
    import gzip,json
    with gzip.open(Path(__file__).parent/'evidence/semantic/first-corpus.jsonl.gz','rt') as f:
        pinned={(r['sha256'],r['split'],r['label'],r['group']) for line in f
                if (r:=json.loads(line))['split'] in ('train','validation') and not r.get('reasons')}
    if {(r['sha256'],r['split'],r['label'],r['group']) for r in rows}!=pinned:
        raise ValueError('first-corpus recording identity differs')
    assert all(r['license'] and r['confidence']>=.8 for r in rows)
    assert all(r['license']=='CC0-1.0' for r in rows if r['label']=='music')
    out.mkdir(exist_ok=False,parents=True)
    # Reuse exact sample function and RNG. Load each recording just once.
    def both(x):
        return np.column_stack((BASE_FEATURES(x),features(x)))
    with patch.object(base,'features',both):
        sets = base.prepare(root,rows,False)
    tx,ty,tm = sets['train']
    vx,vy,vm = sets['validation']
    assert len(tx)==first['train_examples'] and len(vx)==first['validation_examples']
    prior = base.Semantic()
    state = torch.load(file,map_location='cpu',weights_only=True)
    assert state['step']==1500 and state['manifest']==manifest
    prior.load_state_dict(state['model'])
    original = (vx[:,:,:43].contiguous(),vy,vm)
    baseline = replay(prior,original,first['curve'][-1]['validation'])
    print('Initial model and panels reproduced',flush=True)
    tx = tx[:,:,43:].contiguous()
    val = (vx[:,:,43:].contiguous(),vy,vm)
    del sets
    groups = {}
    for i,m in enumerate(tm):
        groups.setdefault((m['role'],m['group']),[]).append(i)
    byrole = {k:[g for g in groups if g[0]==k] for k in range(3)}
    roles = torch.tensor([m['role'] for m in tm])
    probe_rng = np.random.default_rng(911)
    probe_ix = sorted(i for ids in groups.values() for panel in ('matched','varied')
        for i in probe_rng.choice([i for i in ids if tm[i]['panel']==panel],
        size=min(6,sum(tm[i]['panel']==panel for i in ids)),replace=False))
    probe = tx[probe_ix],ty[probe_ix],[tm[i] for i in probe_ix]
    torch.manual_seed(base.SEED)
    rng = np.random.default_rng(base.SEED)
    net = base.Semantic()
    opt = torch.optim.AdamW(net.parameters(),lr=.0015)
    count = sum(p.numel() for p in net.parameters())
    assert count==first['parameters']
    result = dict(manifest=manifest,checkpoint=model_sha,initial_report=report_sha,
                  base_code=digest(base.__file__),alternative_code=digest(__file__),
                  validation_sha=hashlib.sha256(vx.numpy().tobytes()+vy.numpy().tobytes()).hexdigest(),
                  original_1500=baseline,original_1000=first['curve'][-2]['validation'],
                  original_frame_counts=diagnostics(prior,original),parameters=count,
                  train_examples=len(tx),validation_examples=len(vx),seed=base.SEED,
                  torch_version=str(torch.__version__),cpu_threads=torch.get_num_threads(),
                  qualified=False,curve=[])
    assert first['curve'][-2]['step']==1000
    start = time.monotonic()
    for step in range(1,STEPS+1):
        ix = []
        for k in range(3):
            genuine = [g for g in byrole[k] if not g[1].startswith('hyak')]
            for j in range(8):
                pool = genuine if genuine and j<6 else byrole[k]
                ix.append(rng.choice(groups[pool[rng.integers(len(pool))]]))
        x,y = tx[ix],ty[ix]
        logits = net(x)
        lossmap = F.binary_cross_entropy_with_logits(logits,y,reduction='none')
        pos = (lossmap*y).sum()/y.sum().clamp_min(1)
        neg = (lossmap*(1-y)).sum()/(1-y).sum().clamp_min(1)
        a = y.sum(-1,keepdim=True)
        pooled = (logits*a).sum(1)/a.sum(1).clamp_min(1)
        loss = .5*(pos+neg)+.4*F.cross_entropy(pooled,roles[ix])
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),2,error_if_nonfinite=True)
        opt.step()
        if step in (300,600,1000,STEPS):
            net.eval()
            scores = base.evaluate(net,val)
            result['curve'].append(dict(step=step,loss=float(loss.detach()),validation=scores,
                training_probe=base.evaluate(net,probe),gate=base.group_gate(scores)))
            result['elapsed_s'] = time.monotonic()-start
            print(step,scores['all']['recall'],base.group_gate(scores),flush=True)
            if step==STEPS:
                result['alternative_frame_counts'] = diagnostics(net,val)
                future = val[0][:3].clone()
                changed = future.clone()
                changed[:,80:] = 0
                with torch.no_grad():
                    torch.testing.assert_close(net(future)[:,:80],net(changed)[:,:80],atol=1e-6,rtol=0)
                torch.save(dict(model=net.state_dict(),manifest=manifest,step=step,feature_mode='texture'),out/'alternative.pt')
                result['model_sha'] = digest(out/'alternative.pt')
            atomic(out/'comparison.json',result)
            net.train()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();experiment(a.root.resolve(),a.out.resolve())

