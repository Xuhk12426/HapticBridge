"""Opt-in direct tactile-evidence feasibility, then bounded CPU learning.
No model is installed, no locked test used, no production training."""
import argparse, hashlib, json, os, subprocess
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from math import gcd
import soundfile as sf
from local_guard import Guard, digest, atomic, read
from mix import pcm
import attainable_data as ad
from attainable import measure, summary
from evaluate import envelope

FIELDS=128
HOPS=100
PROFILE=ad.LAB/'static.json'
DOTNET=os.environ.get('HB_DOTNET','dotnet')

def run(*args):
    subprocess.run([DOTNET,ad.DLL,*args],check=True,timeout=600)

def observed(src,dst):
    run('tactile-observe',src,dst,PROFILE)
    arr=np.fromfile(dst,'<f8').reshape(-1,HOPS,FIELDS)
    if not np.isfinite(arr).all(): raise ValueError('nonfinite evidence')
    return arr

def render(pred,mix,dst,redistribute=False):
    run('tactile-redistribute' if redistribute else 'tactile-render',pred,mix,dst,PROFILE)
    return envelope(dst,dst.stat().st_size//960).reshape(-1,HOPS,2)

def validation(root):
    """Recreate only the exact pinned held-out validation records.
    Training uses other source groups; no fitting on these records."""
    from data import download, analyze
    manifest=[json.loads(l) for l in (root/'manifest.jsonl').open()]
    pinned=read(ad.INDEX/'sources.json')
    forbidden={v[k] for v in pinned for k in ('group','sha256','fingerprint')}
    train=[r for r in manifest if r['split']=='train' and r['eligible']]
    if any(r.get(k) in forbidden for r in train for k in ('group','sha256','fingerprint')):
        raise ValueError('validation source overlaps training')
    # The original exact source document already binds the accepted IDs and
    # decoded metadata. Recheck bytes; never train on these recordings.
    def sources(folder,guard):
        result=[]
        for v in pinned:
            if v['source']=='Kenney':
                dst=folder/'diagnostic'/v['origin'].rsplit('/',1)[-1]
                download(guard,v['origin'],dst,v['sha256'],10**6)
            else:
                matches=[r for r in manifest if r['sha256']==v['sha256'] and r['group']==v['group'] and r['split']=='validation']
                if len(matches)!=1: raise ValueError('missing pinned voice')
                dst=Path(matches[0]['path'])
            if digest(dst)!=v['sha256']: raise ValueError('source mismatch')
            actual=analyze(dst)
            for key in ('fingerprint','rate','channels','duration','bandwidth_hz'):
                if actual[key]!=v[key]: raise ValueError('source metadata changed '+key)
            result.append(dict(v,path=str(dst)))
        atomic(folder/'diagnostic/sources.json',pinned)
        return [[r for r in result if r['label']==label] for label in ('effect','dialogue')]
    ad.sources=sources
    # ad.freeze uses the same production renderer and checks the pinned PCM
    # hashes. Use only its reference-clips command; don't alter the fixture.
    ad.freeze(root)

def clip_metrics(env,cases):
    # Physical-event proxy: ONE labeled effect per clip, not every threshold
    # crossing. Require paired same-side contrast, energy and temporal shape
    # over clean-active frames AND an onset within 5 ms; detect false-positive
    # contrast outside the reference window. Interpret as clip retention, not
    # independent sample-level physical or perceived motor verification.
    results={}
    for name,v in env.items():
        out=[]
        for i,c in enumerate(cases):
            if c['mode']!='same' or 'excluded' in c:continue
            side=c['side']; ref=env['clean'][2*i,:,side]
            x=v[2*i,:,side]; bg=v[2*i+1,:,side]
            signal=np.maximum(0,x-bg)
            active=ref>=max(1,.2*ref.max())
            on=np.flatnonzero(active)
            if not len(on):continue
            expected=ref[active]
            amp=float(np.linalg.norm(signal[active])/max(1e-12,np.linalg.norm(expected)))
            cosine=float(np.dot(signal,ref)/(max(1e-12,np.linalg.norm(signal)*np.linalg.norm(ref))))
            hits=np.flatnonzero(signal>=max(1,.2*ref.max()))
            lag=None if not len(hits) else int(hits[0]-on[0])*5
            leak=float(np.linalg.norm(np.maximum(0,signal[~active]-ref[~active]))/max(1e-12,np.linalg.norm(ref)))
            ok=amp>=.9 and amp<=1.1 and cosine>=.8 and lag is not None and abs(lag)<=5 and leak<=.5
            out.append(dict(source=c['fx'],amp=amp,cosine=cosine,lag=lag,off_ratio=leak,retained=bool(ok)))
        results[name]=dict(n=len(out),retained=sum(x['retained'] for x in out),
            mean_amplitude=float(np.mean([x['amp'] for x in out])),min_amplitude=min(x['amp'] for x in out),
            worst_amplitude=max(x['amp'] for x in out),rows=out)
    return results

def oracle(root):
    folder=root/'diagnostic'; case=read(ad.INDEX/'fixture.json')
    if case!=read(folder/'fixture.json') or [digest(folder/(n+'.pcm')) for n in ('mixed','clean')]!=case['pcm']:
        raise ValueError('validation identity changed')
    x=observed(folder/'mixed.pcm',folder/'mixed.ev')
    t=observed(folder/'clean.pcm',folder/'clean.ev')
    clean=render(folder/'clean.ev','-',folder/'direct-clean.raw')
    mix=render(folder/'mixed.ev','-',folder/'direct-mixed.raw')
    bounded=render(folder/'clean.ev',folder/'mixed.ev',folder/'direct-bounded.raw')
    redistributed=render(folder/'clean.ev',folder/'mixed.ev',folder/'direct-redistributed.raw',True)
    run('reference-clips',folder/'clean.pcm',folder/'clean-reference.raw',PROFILE)
    run('reference-clips',folder/'mixed.pcm',folder/'mixed-reference.raw',PROFILE)
    # Feature export/import must reproduce exactly the baseline router, not
    # quietly change strength, route selection or timings.
    for raw,ref in [('direct-clean','clean-reference'),('direct-mixed','mixed-reference')]:
        a,b=[np.fromfile(folder/(p+'.raw'),'<i2').astype(int) for p in (raw,ref)]
        err=np.abs(a-b)
        if err.max()>1: raise ValueError('feature roundtrip differs '+raw+': '+str(err.max()))
    env=dict(clean=clean,v2=mix,bounded=bounded,redistributed=redistributed)
    rows={m:measure(env,case['cases'],m) for m in ad.MODES}
    report={m:summary(r) for m,r in rows.items()}
    clips=clip_metrics(env,case['cases'])
    atomic(folder/'foundation-oracle.json',dict(report=report,clips=clips,
        identities={k:digest(folder/k) for k in ('clean.pcm','mixed.pcm','clean.ev','mixed.ev','clean-reference.raw','mixed-reference.raw','direct-bounded.raw','direct-redistributed.raw')}))
    print('Oracle same-side clips:',{k:{f:v for f,v in val.items() if f!='rows'} for k,val in clips.items()},flush=True)
    for name in ('bounded','redistributed'):
        g=report['same'][name]['quiet']
        print(name,'oracle quiet',g['events']-g['missed'],g['events'],flush=True)
    return x,t,env,case

def make_train(root,n):
    rows=[json.loads(l) for l in (root/'manifest.jsonl').open()]
    # Use authentic speech at 16 kHz, not narrowband spoken digits. Both roles
    # receive identical bandwidth randomization and resampling. Group and
    # fingerprint holdouts are independently checked against pinned sources.
    held={r[k] for r in read(ad.INDEX/'sources.json') for k in ('group','fingerprint','sha256')}
    groups={}
    for r in rows:
        if r['split']!='train' or not r['eligible'] or r.get('reasons') or r['confidence']<.8:continue
        if any(r[k] in held for k in ('group','fingerprint','sha256')):raise ValueError('partition overlap')
        if r['label']=='dialogue' and r['source']!='LibriSpeech':continue
        if r['label'] not in ('effect','environment','dialogue'):continue
        groups.setdefault(r['label'],{}).setdefault(r['group'],[]).append(r)
    rng=np.random.default_rng(761)
    def stem(label,rate,side,gain):
        files=groups[label]; selected=files[rng.choice(list(files))]
        r=selected[rng.integers(len(selected))]
        with sf.SoundFile(r['path']) as f:
            sr=f.samplerate; count=int(.35*sr)
            f.seek(int(rng.integers(max(1,len(f)-count+1))))
            y=f.read(count,always_2d=True).mean(1)
        d=gcd(sr,rate);y=resample_poly(y,rate//d,sr//d)
        d=gcd(48000,rate);y=resample_poly(y,48000//d,rate//d)[:16800]
        y=y/max(.00001,abs(y).max())
        a=np.zeros((24000,2));start=int(rng.integers(0,30))*240
        length=min(len(y),len(a)-start)
        a[start:start+length]=gain*y[:length,None]*np.sqrt(np.array([1-side,1+side])/2)
        return a
    mix=[];clean=[]
    roles=list(groups)
    for i in range(n):
        rate=int(rng.choice([8000,10000,12000,14000]))
        side=float(rng.choice([-1,0,1]))
        a=np.zeros((24000,2));b=a.copy()
        if i%5!=0:
            a=stem('environment' if 'environment' in roles and rng.random()<.2 else 'effect',rate,side,rng.uniform(.04,.35))
        if i%5!=1:
            b=stem('dialogue',rate,side if i%3 else -side,rng.uniform(.15,.65))
        peak=max(1,abs(a+b).max()/.95)
        mix.append(pcm((a+b)/peak));clean.append(pcm(a/peak))
    f=root/'foundation';f.mkdir(exist_ok=True)
    for k,v in [('mix',mix),('clean',clean)]:np.stack(v).tofile(f/(k+'.pcm'))
    x=observed(f/'mix.pcm',f/'mix.ev');t=observed(f/'clean.pcm',f/'clean.ev')
    return x,t,{label:len(gr) for label,gr in groups.items()}

def encode(a):
    # Positive levels/rises use log compression; pan/correlation stay signed.
    out=a.copy();v=out[...,:126].reshape(*out.shape[:-1],18,7)
    for k in (0,1,2,3,6):v[...,k]=np.log1p(100*v[...,k])/np.log(301.)
    out[...,-2]/=32
    return out.astype('float32')

def acoustic_context(path):
    """20 ms causal spectral texture (ending exactly at each 5 ms boundary).
    Preserve information that the renderer's band energy summaries discard.
    Each clip begins with zero past, never future samples."""
    pcm16=np.fromfile(path,'<i2').reshape(-1,HOPS*240,2).astype(np.float32)/32768
    a=np.pad(pcm16,((0,0),(720,0),(0,0)))
    w=np.lib.stride_tricks.sliding_window_view(a,960,axis=1)[:,::240]
    # [clip, hop, grip, sample]; normalize energy, with fixed filter bins.
    spec=abs(np.fft.rfft(w*np.hanning(960),axis=-1))**2
    centers=np.fft.rfftfreq(960,1/48000)
    edges=np.geomspace(50,24001,33);edges[0]=0
    result=[]
    for lo,hi in zip(edges[:-1],edges[1:]):
        selected=(centers>=lo)&(centers<hi)
        level=np.sqrt(spec[...,selected].sum(-1))/480
        result.append(np.log1p(100*level)/np.log(301))
    return np.stack(result,-1).reshape(-1,HOPS,64).astype('float32')

def direct_model():
    import torch
    from torch import nn
    class Direct(nn.Module):
        def __init__(self):
            super().__init__();self.gru=nn.GRU(FIELDS+64,64,batch_first=True);self.head=nn.Linear(64,FIELDS+2)
        def forward(self,z):
            raw=self.head(self.gru(z)[0]);y=raw[...,:FIELDS];activity=raw[...,FIELDS:]
            v=y[...,:126].reshape(*y.shape[:-1],18,7)
            m=z[...,:126].reshape(*z.shape[:-1],18,7)
            # Residual absolute evidence initialized from the observation,
            # rather than a nearly silent constant. Independent flux,
            # covariance and level corrections remain direct predictions.
            # No band mask is applied to the mixture-derived class.
            o=torch.stack([(torch.logit(m[...,k].clamp(1e-5,1-1e-5))+v[...,k]).sigmoid()
                           if k in (0,1,2,3,6) else (m[...,k]+v[...,k]).clamp(-1,1)
                           for k in range(7)],-1)
            # Per-grip physical activity is a separately supervised decision.
            # It conditions direct evidence without modifying listening audio.
            # A soft probability avoids discontinuous hard gating.
            g=activity.sigmoid().unsqueeze(-2)
            o=torch.stack((o[...,0]*g[...,0],o[...,1]*g[...,1],
                           o[...,2]*g[...,0],o[...,3]*g[...,1],
                           o[...,4],o[...,5],o[...,6]*g.max(-1).values),-1)
            return torch.cat((o.flatten(-2),(z[...,126:127]+y[...,-2:-1]).clamp(-1,1),
                              (z[...,127:128]+y[...,-1:]).clamp(0,1)),-1),activity
    return Direct()

def learn(root,x,t,env,case,redistribute=False,steps=160):
    import torch
    from torch import nn
    torch.set_num_threads(1);torch.manual_seed(761)
    a,b,groups=make_train(root,192)
    ax=torch.from_numpy(np.concatenate((encode(a),acoustic_context(root/'foundation/mix.pcm')),-1))
    by=torch.from_numpy(encode(b))
    net=direct_model()
    with torch.no_grad():
        net.head.weight.zero_();net.head.bias.zero_()
        net.head.bias[FIELDS:]=2.
    opt=torch.optim.AdamW(net.parameters(),lr=.002)
    rng=np.random.default_rng(234)
    # Training cue labels derived from clean physical source evidence and
    # clean production output, not from speech bandwidth or dialogue loudness.
    f=root/'foundation'
    train_env=render(f/'clean.ev','-',f/'clean-physical.raw')
    rawclean=b[...,:126].reshape(len(b),HOPS,18,7)
    activity=torch.from_numpy(((rawclean[...,:2].max(2)>.002)|(train_env>1)).astype('float32'))
    losses=[];active_losses=[];activity_losses=[]
    for i in range(steps):
        # Warm up isolated roles without extra optimizer budget; keep them
        # in the later mixed stage to prevent forgetting.
        if i<50:
            pool=np.array([j for j in range(len(ax)) if j%5 in (0,1)])
            ix=rng.choice(pool,size=8)
        else:ix=rng.integers(len(ax),size=8)
        y,logit=net(ax[ix]);target=by[ix]
        v=y[...,:126].reshape(8,HOPS,18,7);r=target[...,:126].reshape(8,HOPS,18,7)
        # Balanced level and transient supervision with direction only where
        # the clean reference has support. No clean input reaches the model.
        ids=[0,1,2,3,6]; amp=r[...,:2].max(-1).values
        # Give real active evidence a separate normalized loss, so thousands
        # of silent/out-of-band values cannot dominate the optimizer.
        delta=(v[...,ids]-r[...,ids]).abs()
        active=(r[...,ids]>.075).float()
        active_loss=(delta*active*(1+2*r[...,ids])).sum()/active.sum().clamp_min(1)
        quiet=1-active
        quiet_loss=(delta*quiet).sum()/quiet.sum().clamp_min(1)
        # Penalize erased activity more than tiny errors below threshold;
        # still penalize excess amplitude and all dialogue-only output.
        missed=((r[...,ids]-v[...,ids]).relu()*active).sum()/active.sum().clamp_min(1)
        direction=((v[...,4:6]-r[...,4:6]).abs()*amp[...,None]).sum()/(2*amp.sum().clamp_min(1))
        physical=activity[ix]
        bce=nn.functional.binary_cross_entropy_with_logits(logit,physical,reduction='none')
        pos=(bce*physical).sum()/physical.sum().clamp_min(1)
        neg=(bce*(1-physical)).sum()/(1-physical).sum().clamp_min(1)
        gate_loss=(pos+neg)*.5
        loss=active_loss+.9*quiet_loss+.8*missed+.15*direction+.05*(y[...,-2:]-target[...,-2:]).abs().mean()+.45*gate_loss
        active_losses.append(float(active_loss.detach()));activity_losses.append(float(gate_loss.detach()))
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),2);opt.step()
        losses.append(float(loss.detach()))
    with torch.no_grad():
        y,activity_pred=net(torch.from_numpy(np.concatenate((encode(x),acoustic_context(root/'diagnostic/mixed.pcm')),-1)))
        y=y.numpy().astype('float64')
        activity_pred=activity_pred.sigmoid().numpy()
    v=y[...,:126].reshape(*y.shape[:-1],18,7)
    for k in (0,1,2,3,6):v[...,k]=np.minimum(2,np.expm1(np.log(301)*v[...,k])/100)
    y[...,-2]=np.round(y[...,-2]*32)
    folder=root/'diagnostic';y.tofile(folder/'learned.ev')
    env['learned']=render(folder/'learned.ev',folder/'mixed.ev',folder/'direct-learned.raw',redistribute)
    # Private development checkpoint. Never package or ship this model.
    torch.save(dict(state=net.state_dict(),manifest=digest(root/'manifest.jsonl'),steps=steps,
                    architecture='causal-acoustic-context-direct-activity'),root/'foundation'/'candidate.pt')
    r={m:summary(measure(env,case['cases'],m)) for m in ad.MODES}
    c=clip_metrics(env,case['cases'])
    atomic(folder/'foundation-learned-context.json',dict(architecture='causal-acoustic-context-direct-activity',steps=steps,parameters=sum(p.numel() for p in net.parameters()),groups=groups,loss_first=losses[0],loss_last=losses[-1],active_loss_first=active_losses[0],active_loss_last=active_losses[-1],activity_loss_first=activity_losses[0],activity_loss_last=activity_losses[-1],report=r,clips=c))
    print('Learned same-side', {k:{f:v for f,v in val.items() if f!='rows'} for k,val in c.items()})

def isolated_probe(root):
    import torch
    torch.set_num_threads(1)
    folder=root/'diagnostic';checkpoint=root/'foundation'/'candidate.pt'
    state=torch.load(checkpoint,weights_only=True,map_location='cpu')
    if state['manifest']!=digest(root/'manifest.jsonl') or state['architecture']!='causal-acoustic-context-direct-activity':
        raise ValueError('candidate identity changed')
    net=direct_model();net.load_state_dict(state['state']);net.eval()
    x=np.fromfile(folder/'clean.ev','<f8').reshape(-1,HOPS,FIELDS)
    with torch.no_grad():
        y,_=net(torch.from_numpy(np.concatenate((encode(x),acoustic_context(folder/'clean.pcm')),-1)))
        y=y.numpy().astype('float64')
    v=y[...,:126].reshape(*y.shape[:-1],18,7)
    for k in (0,1,2,3,6):v[...,k]=np.minimum(2,np.expm1(np.log(301)*v[...,k])/100)
    y[...,-2]=np.round(y[...,-2]*32)
    y.tofile(folder/'isolated-predicted.ev')
    output=render(folder/'isolated-predicted.ev',folder/'clean.ev',folder/'isolated-learned.raw')
    ref=envelope(folder/'clean-reference.raw',len(x)*HOPS).reshape(-1,HOPS,2)
    cases=read(folder/'fixture.json')['cases']
    rows=[]
    for i,c in enumerate(cases):
        if c['mode']!='same' or 'excluded' in c:continue
        a,b=output[2*i],ref[2*i]
        rows.append(dict(source=c['fx'],level=c['level'],retention=float(np.linalg.norm(a)/np.linalg.norm(b)),
                         relative_error=float(np.linalg.norm(a-b)/np.linalg.norm(b))))
    report=dict(checkpoint=digest(checkpoint),n=len(rows),mean=float(np.mean([r['retention'] for r in rows])),
                worst=min(r['retention'] for r in rows),rows=rows,
                within_10_percent=sum(.9<=r['retention']<=1.1 for r in rows))
    atomic(folder/'foundation-isolated.json',report)
    print('isolated effect retention:',{k:v for k,v in report.items() if k!='rows'})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--learn',action='store_true');p.add_argument('--isolated-probe',action='store_true')
    args=p.parse_args();root=args.root.resolve()
    if args.isolated_probe:
        isolated_probe(root);raise SystemExit(0)
    validation(root)
    x,t,e,c=oracle(root)
    if args.learn:
        from local_guard import read
        result=read(root/'diagnostic/foundation-oracle.json')
        chosen=None
        for name in ('bounded','redistributed'):
            g=result['report']['same'][name]['quiet'];cl=result['clips'][name]
            if (g['events']-g['missed'])/g['events']>=.9 and cl['retained']/cl['n']>=.9:
                chosen=name;break
        if chosen is None:
            raise SystemExit('Representation fails independent retention gate; training not started.')
        learn(root,x,t,e,c,chosen=='redistributed')
