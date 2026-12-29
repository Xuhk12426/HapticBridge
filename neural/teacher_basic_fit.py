"""Controlled interpolation diagnostic using actual tactile evidence and renderer.

A trained kernel predictor has no scene identifiers, source metadata or clean
waveforms at inference. Exact interpolation tests whether the input/target
plumbing and nonlinear guard can represent the requested mapping. This is
explicitly NOT evidence of generalization or a proposed deployed model.
"""
import argparse
import collections
import math
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from scipy.signal import resample_poly, butter, sosfilt
from local_guard import atomic, digest, read
from semantic_train import corpus
from semantic_render import run, PROFILE
from final_mixture_eval import assess
from teacher_learning_gate import summarize, compare

RATE=48000
HOP=240
FR=160
CLIP=FR*HOP
SEED=772048
DEV_GROUPS={'oculus','holizna','wildfire-0ad'}
# Transform is continuous at zero; no log floor or sigmoid dead gradients.
SCALE=1e-5

def crop48(row,n,rng):
    with sf.SoundFile(row['path']) as f:
        rate=f.samplerate
        span=min(len(f),max(1,math.ceil(n*rate/RATE)))
        candidates=[]
        for p in rng.integers(0,max(1,len(f)-span+1),size=5):
            f.seek(int(p));z=f.read(span,always_2d=True,dtype='float32')
            if len(z):candidates.append(z[:,np.square(z).mean(0).argmax()])
    if not candidates:
        # Some Ogg decoders report empty data after a seek near stream
        # boundaries. Reopen and read a bounded original fragment.
        z,rate=sf.read(row['path'],frames=span,always_2d=True,dtype='float32')
        if len(z):candidates.append(z[:,np.square(z).mean(0).argmax()])
    if not candidates:raise ValueError('no decoded samples '+row['sha256'])
    z=max(candidates,key=lambda v:np.square(v).mean())
    g=math.gcd(rate,RATE)
    z=resample_poly(z,RATE//g,rate//g).astype('float32')
    return np.pad(z,(0,max(0,n-len(z))))[:n]

def pcm(x):
    return np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')

def side_state(ev):
    b=ev[...,:126].reshape(*ev.shape[:-1],18,7)
    return np.concatenate((b[...,0],b[...,2]),-1).astype('float32')

def bounds(t,o):
    p=torch.minimum(t[...,:18],o[...,:18])
    r=torch.minimum(t[...,18:]*p/t[...,:18].clamp_min(1e-12),p)
    return torch.cat((p,r),-1)

def make_scenes(rows,count,stage,seed,diverse=False):
    """Identical physical-source IDs and crops across stages; harder backgrounds
    are added to the same physical wave (gains change only if clipping).
    No arbitrary origin/sample-rate/band shortcuts; common-band matched subset.
    """
    rng=np.random.default_rng(seed)
    by=collections.defaultdict(lambda:collections.defaultdict(list))
    for row in sorted(rows,key=lambda r:r['sha256']):
        by[row['label']][row['group']].append(row)
    if any(not by[r] for r in ('physical','dialogue','music')):raise ValueError('missing source role')
    def choose(role,i):
        groups=sorted(by[role]);g=groups[i%len(groups)]
        return by[role][g][rng.integers(len(by[role][g]))]
    mix=[];clean=[];cases=[]
    for i in range(count):
        difficulty=min(stage,(0 if i%5==0 else 1 if i%5==1 else stage)) if diverse else stage
        f=choose('physical',i);d=choose('dialogue',i);m=choose('music',i)
        n=int(rng.integers(9000,18000));begin=int(rng.integers(3000,CLIP-n-1200))
        a=np.zeros(CLIP,dtype='f');a[begin:begin+n]=crop48(f,n,rng)
        dx=crop48(d,CLIP,rng);mx=crop48(m,CLIP,rng)
        # Apply exactly the same band restriction to all roles for half the clips.
        common=(i//2)%2==0
        if common:
            sos=butter(3,[250,2500],btype='bandpass',fs=RATE,output='sos')
            a,dx,mx=[sosfilt(sos,x).astype('f') for x in (a,dx,mx)]
        def gain(v,rms):
            den=np.sqrt(np.mean(v*v))
            if den<1e-7:raise ValueError('silent source crop')
            return v*(rms/den)
        quiet=i%2==1
        fx=gain(a,float(np.exp(rng.uniform(np.log(.003 if quiet else .012),np.log(.012 if quiet else .055)))) if diverse else .006 if quiet else .025)
        # Same clean physical target at each stage; difficulty is nuisance level.
        b=np.zeros_like(fx) if difficulty==0 else gain(dx,float(rng.uniform(.002,.012) if difficulty==1 else rng.uniform(.02,.07)) if diverse else .003 if difficulty==1 else .04)
        if difficulty==2:b=b+gain(mx,float(rng.uniform(.015,.065)) if diverse else .035)
        scale=min(1.,.94/max(.001,float(max(abs(fx+b).max(),abs(fx).max(),abs(b).max()))))
        def stereo(v):
            z=np.zeros((CLIP,2),dtype='<i2');z[:,0]=pcm(v*scale);return z
        mix.extend([stereo(fx+b),stereo(b)]);clean.extend([stereo(fx),stereo(np.zeros_like(fx))])
        cases.append(dict(side=0,level=.1 if quiet else .5,band='common' if common else 'varied',
            effect=f['sha256'],speech=d['sha256'] if difficulty else '',music=m['sha256'] if difficulty==2 else '',
            effect_group=f['group'],speech_group=d['group'] if difficulty else '',music_group=m['group'] if difficulty==2 else '',begin=begin,duration=n,difficulty=difficulty))
    return np.stack(mix),np.stack(clean),cases

def panel(root,out,count,stage,seed,split,diverse=False):
    out.mkdir(exist_ok=False,parents=True)
    rows=corpus(root)
    if split=='train':rows=[r for r in rows if r['split']=='train' and r['group'] not in DEV_GROUPS]
    elif split=='dev':rows=[r for r in rows if r['split']=='train' and r['group'] in DEV_GROUPS]
    else:rows=[r for r in rows if r['split']=='validation']
    x,y,cases=make_scenes(rows,count,stage,seed,diverse)
    x.tofile(out/'mixed.pcm');y.tofile(out/'clean.pcm')
    atomic(out/'cases.json',dict(seed=seed,stage=stage,split=split,diverse=diverse,manifest=digest(root/'manifest.jsonl'),
        mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),cases=cases))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:
        run('semantic-reference',out/(src+'.pcm'),out/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:
        run('semantic-observe',out/(src+'.pcm'),out/(dst+'.ev'),PROFILE)
    run('semantic-render',out/'clean.ev',out/'observed.ev',out/'oracle.raw',PROFILE)
    for tag in ('oracle','v2'):atomic(out/(tag+'.json'),assess(out,out/(tag+'.raw')))
    print('panel',stage,split,summarize(read(out/'oracle.json')),flush=True)

def features(samples,o,mode):
    """Magnitude-only baseline; complex or waveform add recoverable phase.
    Identical target, alignment, context and observer fields for every arm.
    The centered 20 ms waveform view contains all original PCM samples."""
    x=torch.as_tensor(samples,dtype=torch.float32)
    parts=[]
    for n in (512,2048):
        z=torch.stft(x,n_fft=n,hop_length=HOP,window=torch.hann_window(n),return_complex=True)[...,:FR]
        # 128 linear bins on each transform so high frequencies aren't lost.
        mag=torch.nn.functional.adaptive_avg_pool1d(z.abs().transpose(1,2),128)
        parts.append(torch.log1p(mag*1000/n))
    a=torch.cat(parts+[torch.log1p(o*1000)],-1)
    context=torch.cat([a[:,(torch.arange(FR)+k).clamp(0,FR-1)] for k in (-8,-2,0,2,8)],-1)
    if mode=='magnitude':return context
    if mode=='complex':
        z=torch.stft(x,n_fft=1024,hop_length=HOP,window=torch.hann_window(1024),return_complex=True)[...,:FR].transpose(1,2)
        q=torch.cat((torch.asinh(z.real/0.05),torch.asinh(z.imag/0.05)),-1)
    elif mode=='waveform':
        q=torch.nn.functional.pad(x,(480,480)).unfold(1,960,HOP)[:,:FR]
        q=torch.asinh(q/.005)
    else:raise ValueError(mode)
    return torch.cat((context,q),-1)

def load_panel(root,mode):
    s=np.fromfile(root/'mixed.pcm','<i2').reshape(-1,CLIP,2)[:,:,0].astype('f')/32768
    ev=np.fromfile(root/'observed.ev','<f8').reshape(-1,FR,128)
    y=np.fromfile(root/'clean.ev','<f8').reshape(-1,FR,128)
    o=torch.from_numpy(side_state(ev));t=bounds(torch.from_numpy(side_state(y)),o)
    return features(s,o,mode),t,o

def output(root,p,tag):
    o=np.fromfile(root/'observed.ev','<f8').reshape(-1,FR,128)
    e=o.copy();b=e[...,:126].reshape(-1,FR,18,7)
    p=p.detach().cpu().numpy().reshape(-1,FR,36)
    b[...,0]=p[...,:18];b[...,1]=0;b[...,2]=p[...,18:];b[...,3]=0;b[...,6]=p[...,18:]
    v=root/(tag+'.ev');raw=root/(tag+'.raw');e.tofile(v)
    run('semantic-render',v,root/'observed.ev',raw,PROFILE)
    r=assess(root,raw);atomic(root/(tag+'.json'),r);v.unlink();raw.unlink()
    return summarize(r)

def distance(a,b):
    return (a.square().sum(1)[:,None]+b.square().sum(1)[None,:]-2*a@b.T).clamp_min(0)/a.shape[1]

def fit_kernel(root,out,mode,paired=True,threads=4,normalized=False):
    torch.set_num_threads(threads)
    x,t,o=load_panel(root,mode)
    mask=torch.ones(x.shape[:2],dtype=torch.bool)
    if not paired:mask[1::2]=False
    a=x[mask];y=torch.asinh(t[mask]/SCALE)
    # All scaling is derived exclusively from mixture input, not clean targets.
    mean=a.mean(0);std=a.std(0).clamp_min(.05)
    a=((a-mean)/std).double()
    rng=torch.Generator().manual_seed(SEED)
    ix=torch.randperm(len(a),generator=rng)[:min(512,len(a))]
    d=distance(a[ix],a[ix]);width=d[d>1e-8].median().item()/16
    width=max(width,1e-5)
    k=torch.exp(-distance(a,a)/width)
    target=y.double()*k.sum(1,keepdim=True) if normalized else y.double()
    k.diagonal().add_(1e-7)
    w=torch.cholesky_solve(target,torch.linalg.cholesky(k))
    out.mkdir(exist_ok=True,parents=True)
    suffix=('-paired' if paired else '-positive')+('-normalized' if normalized else '')
    cp=out/(mode+suffix+'.pt')
    torch.save(dict(mode=mode,mean=mean,std=std,train=a.float(),weight=w.float(),width=width,paired=paired,normalized=normalized),cp)
    # Use exact saved model, not fitted targets in the scoring path.
    p=predict_kernel(cp,x,o)
    row=dict(mode=mode,paired=paired,normalized=normalized,training_frames=len(a),width=width,
        field_l1=float((p-t).abs().mean()),field_relative=float((p-t).norm()/t.norm().clamp_min(1e-8)),
        checkpoint=digest(cp),renderer=output(root,p,'kernel-'+mode+suffix))
    atomic(out/(cp.stem+'.json'),row);print(row,flush=True)
    return row

@torch.no_grad()
def predict_kernel(cp,x,o):
    s=torch.load(cp,weights_only=True,map_location='cpu');a=s['train'].double()
    q=((x.reshape(-1,x.shape[-1])-s['mean'])/s['std']).double()
    w=s['weight'].double()
    def predict(v):
        logits=-distance(v,a)/s['width']
        # The unnormalized narrow RBF fit silently approaches zero outside
        # training support. This ablation separates that numerical failure
        # from genuine inference. Stabilized normalization is NOT an
        # authorization to extrapolate unsupported effects in deployment.
        k=logits.softmax(1) if s.get('normalized') else logits.exp()
        return k@w
    y=torch.cat([predict(v) for v in q.split(256)])
    # No extrapolated energy above real observer bounds. No invented timing.
    return bounds((torch.sinh(y.clamp(0,12))*SCALE).float().reshape(*x.shape[:2],36),o)

def numerical_audit(root,models):
    """Training-panel diagnosis only. Quantify tiny unsupported residues;
    never use the label-zero or unbounded references as learned inference."""
    torch.set_num_threads(4)
    x,t,o=load_panel(root,'magnitude')
    report={'exact_36':output(root,t,'exact-36')}
    run('semantic-render',root/'clean.ev','-',root/'unbounded-oracle.raw',PROFILE)
    atomic(root/'unbounded-oracle.json',assess(root,root/'unbounded-oracle.raw'))
    report['unbounded']=summarize(read(root/'unbounded-oracle.json'))
    for mode in ('magnitude','complex','waveform'):
        cp=models/(mode+'-paired.pt')
        if not cp.exists():continue
        x,t,o=load_panel(root,mode);z=predict_kernel(cp,x,o)
        row={'zero_target_max':float(z[t==0].max()),'relative_error':float((z-t).norm()/t.norm().clamp_min(1e-12))}
        # Numerical cutoff is diagnostic only, a factor >30,000 below a
        # single input PCM count. Do not alter hardware thresholds.
        for floor in (1e-10,1e-9,1e-8):
            row[str(floor)]=output(root,torch.where(z<floor,0,z),mode+'-tiny-'+str(floor))
        row['oracle_zero_diagnostic']=output(root,torch.where(t==0,0,z),mode+'-exact-zero-diagnostic')
        report[mode]=row
    atomic(root/'numeric-audit.json',report);print(report,flush=True)

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
    q=sub.add_parser('panel');q.add_argument('corpus',type=Path);q.add_argument('out',type=Path);q.add_argument('--count',type=int,default=16);q.add_argument('--stage',type=int,choices=(0,1,2),required=True);q.add_argument('--seed',type=int,default=SEED);q.add_argument('--split',choices=('train','dev','validation'),default='train');q.add_argument('--diverse',action='store_true')
    q=sub.add_parser('fit');q.add_argument('panel',type=Path);q.add_argument('out',type=Path);q.add_argument('--mode',choices=('magnitude','complex','waveform'),required=True);q.add_argument('--positive-only',action='store_true');q.add_argument('--normalized',action='store_true');q.add_argument('--threads',type=int,default=4)
    q=sub.add_parser('evaluate');q.add_argument('panel',type=Path);q.add_argument('checkpoint',type=Path);q.add_argument('--tag',default='kernel-heldout')
    q=sub.add_parser('audit');q.add_argument('panel',type=Path);q.add_argument('models',type=Path)
    a=p.parse_args()
    if a.cmd=='panel':panel(a.corpus.resolve(),a.out.resolve(),a.count,a.stage,a.seed,a.split,a.diverse)
    elif a.cmd=='fit':fit_kernel(a.panel.resolve(),a.out.resolve(),a.mode,not a.positive_only,a.threads,a.normalized)
    elif a.cmd=='audit':numerical_audit(a.panel.resolve(),a.models.resolve())
    else:
        torch.set_num_threads(4);s=torch.load(a.checkpoint,weights_only=True,map_location='cpu');x,t,o=load_panel(a.panel,s['mode'])
        print(output(a.panel,predict_kernel(a.checkpoint,x,o),a.tag),flush=True)
if __name__=='__main__':main()
