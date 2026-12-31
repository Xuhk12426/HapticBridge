"""Privileged mask feasibility on the frozen DX+FX DEV panel. No model fitting."""
import argparse
import json
import math
from pathlib import Path
import subprocess

import numpy as np
import torch
from torch.nn import functional as F

from causal_separator import FRAME, HOP, PREFIX, _analyse, _window, pcm16_checked
from digital_replay import Renderer
from preliminary_oracle_pairs import oracle, digital_metrics, acoustic_metrics
from preliminary_tactile_active_pairs import fixed_fx_pair, LEVELS
from train_preliminary import CONTEXT, SCORE, decode, sha, validate_manifest


def spectrum(v):
    frames = F.pad(v, (PREFIX, (-v.shape[-1])%HOP+PREFIX)).unfold(-1,FRAME,HOP)
    return _analyse(frames.transpose(1,2), _window(v))


def synth(z, length):
    window = _window(z.real)
    weighted = torch.fft.irfft(z,n=FRAME)*window
    b,t,c,_ = weighted.shape
    span = FRAME+HOP*(t-1)
    cols = weighted.permute(0,2,3,1).reshape(b,c*FRAME,t)
    num = F.fold(cols,(1,span),(1,FRAME),stride=(1,HOP)).reshape(b,c,span)
    den = F.fold(window.square().reshape(1,FRAME,1).expand(1,FRAME,t),
                 (1,span),(1,FRAME),stride=(1,HOP)).reshape(span)
    return num[...,PREFIX:PREFIX+length]/den[PREFIX:PREFIX+length]


def ratio(y,x):
    den = x.abs().square()
    return torch.where(den>1e-20,y*x.conj()/den.clamp_min(1e-20),torch.zeros_like(x))


def project(x,y,imag=.5,extra=0):
    # Least-squares approximation with the *same* real weight for the last
    # two bins. Nyquist has no imaginary component, unlike its neighbor.
    r = ratio(y,x)
    a = r.real.clamp(-extra,1+extra)
    top = (y[...,-2:]*x[...,-2:].conj()).real.sum(-1,keepdim=True)
    bottom = x[...,-2:].abs().square().sum(-1,keepdim=True)
    a[...,-2:] = (top/bottom.clamp_min(1e-20)).clamp(-extra,1+extra)
    b = r.imag.clamp(-imag,imag)
    b[...,0] = b[...,-1] = 0
    return torch.complex(a,b)


def cascade_factors(x,y):
    # Feasible FX-only diagnostic. Alternating constrained minimization from
    # several initializations. NOT a proof of global optimality. Each factor
    # is 1 minus the corresponding estimated source mask. Keep the best
    # feasible factorization per bin, with the last two bins selected jointly.
    base = project(x,y)
    first, second = base, torch.ones_like(base)
    def error(p,q):
        v = (x*p*q-y).abs().square()
        v[...,-2:] = v[...,-2:].sum(-1,keepdim=True)
        return v
    best = error(first,second)
    for start in (project(torch.ones_like(x),ratio(y,x).sqrt()),
                  project(torch.ones_like(x),torch.full_like(x,.25+.5j)),
                  project(torch.ones_like(x),torch.full_like(x,.25-.5j))):
        p = start
        for _ in range(4):
            q = project(x*p,y)
            p = project(x*q,y)
        e = error(p,q)
        first,second = torch.where(e<best,p,first),torch.where(e<best,q,second)
        best = torch.minimum(e,best)
    return first,second


def estimates(v,clean):
    x,y = spectrum(v),spectrum(clean)
    real,old = oracle(v,clean)
    yield 'historical_real',real
    yield 'historical_signed',old
    r = .5/math.sqrt(2)
    # On the DX+FX panel set MX=0 (closure of zero-valued sigmoid).
    # Direct centering can realize the same mask by opposite DX/FX imaginary
    # logits. In the FX-only direct arm the other two roles may both absorb
    # the opposite correction: (.5,-.5,-.5) centers to (2/3,-1/3,-1/3).
    for name,im,extra in [('subband_real',0,0),('cascade_or_direct_no_mx',.5,0),
                          ('direct_fx_only',2/3,0),('signed_no_mx',r,r)]:
        yield name,synth(x*project(x,y,im,extra),v.shape[-1])
    p,q = cascade_factors(x,y)
    yield 'cascade_fx_only',synth(x*p*q,v.shape[-1])
    yield 'spurious_music',synth(x*p*(1-q),v.shape[-1])


def render(pipe, v):
    s = torch.from_numpy(v[None,...,:CONTEXT+SCORE])
    pcm = pcm16_checked(s)[0].T.contiguous().numpy().astype('<i2').tobytes()
    output = b''.join(pipe.exchange(pcm[i:i+960],i==0) for i in range(0,len(pcm),960))
    blocks = np.frombuffer(output,'<i2').reshape(-1,2)[CONTEXT:].reshape(-1,240,2)
    return np.sqrt(np.mean(blocks.astype(np.float64)**2,axis=1))


def evaluate(args,pipe):
    source = Path(__file__).parent
    old = json.loads((source/'PRELIMINARY_ORACLE_PAIR_RECEIPT.json').read_bytes())
    raw = (source/'PRELIMINARY_EXPANDED_SOURCE_MANIFEST.json').read_bytes()
    if sha(raw)!=old['manifest_sha256'] or sha(args.profile.read_bytes())!=old['profile_sha256']:
        raise ValueError('Frozen panel mismatch')
    groups = validate_manifest(raw)
    bank = {key:[(row,decode(args.root,row)[0]) for row in groups[key]]
            for key in [('val','dx'),('val','fx')]}
    report = dict(manifest=sha(raw),renderer=sha(args.dll.read_bytes()),
                  profile=sha(args.profile.read_bytes()),summary={},rows=[])
    for level in LEVELS:
        rows = []
        for index in range(24):
            ex,fail = fixed_fx_pair(bank,index,level)
            if fail:
                continue
            v,y,meta = ex
            dx,_,clean = y
            ref = render(pipe,clean)
            active = ref.max(1)>=max(1.,float(ref.max())*.05)
            def rms(w):
                blocks=w[:,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)
                return np.sqrt(np.mean(blocks**2,axis=(0,2)))
            f,d = rms(clean),rms(dx)
            quiet = active & (f>=10**(-70/20)) & (d>=.001) & (f<=d*10**(-6/20))
            signals = {'baseline':v}
            signals.update({name:est[0].numpy() for name,est in
                            estimates(torch.from_numpy(v[None]),torch.from_numpy(clean[None]))})
            scores = {}
            for name,z in signals.items():
                if name=='spurious_music':
                    continue
                scores[name] = dict(digital_metrics(render(pipe,z),ref,quiet),
                    wave_error=acoustic_metrics(z,clean,dx)['relative_wave_error'])
            rows.append(dict(index=index,snr=level,quiet=int(quiet.sum()),scores=scores,
                false_music_rms_over_fx=float(np.linalg.norm(signals['spurious_music'])/np.linalg.norm(clean))))
        before = old['summary'][str(level)]
        summary = dict(feasible=len(rows),quiet=sum(row['quiet'] for row in rows))
        if summary['feasible']!=before['gain_feasible'] or summary['quiet']!=before['quiet_clean_active_blocks']:
            raise ValueError('Support changed')
        for name in rows[0]['scores']:
            scores=[row['scores'][name] for row in rows]
            summary[name]={k:sum(s[k] for s in scores) for k in scores[0]}
            summary[name]['mean_wave_error']=summary[name].pop('wave_error')/len(rows)
        for name,previous in [('baseline','baseline'),('historical_real','oracle_real'),
                               ('historical_signed','oracle_bounded_complex')]:
            if summary[name]['strict_quiet']!=before[previous]['strict_quiet']:
                raise ValueError('Historical renderer score mismatch')
        report['summary'][str(level)] = summary
        report['rows'].extend(rows)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('root','dll','profile'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    torch.set_num_threads(1)
    with subprocess.Popen(['dotnet',args.dll,'reference-pipe',args.profile],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as process:
        pipe=Renderer(process)
        pipe.verify(args.dll,args.profile)
        report=evaluate(args,pipe)
        process.stdin.close()
        if process.wait(timeout=10):
            raise RuntimeError('Renderer failure')
    print(json.dumps(report,indent=2,allow_nan=False))
