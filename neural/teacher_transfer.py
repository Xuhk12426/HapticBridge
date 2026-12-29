"""Train a 553k-parameter SFX decoder on a frozen 1.4M-parameter pretrained
TIGER source-separation head. Original licensed weights are never committed.
Training uses known source stems; input and validation inference see mixture
only. This is offline research, not a real-time or deployable candidate.
"""
import argparse,hashlib,json,os,time
from pathlib import Path
from collections import defaultdict
import numpy as np,torch
from torch import nn
import torch.nn.functional as F
import soundfile as sf
from scipy.signal import resample_poly,butter,sosfilt
from local_guard import atomic,digest,read
from semantic_train import corpus
from teacher_probe import load_model, separate
from semantic_render import run,PROFILE
from final_mixture_eval import assess

RATE=44100;LEN=35280;SEED=322903
def snippet(row,n,rng):
    with sf.SoundFile(row['path']) as f:
        total=len(f);rate=f.samplerate;length=int(np.ceil(n*rate/RATE))
        candidates=[]
        for offset in rng.integers(max(1,total-length+1),size=4):
            f.seek(int(offset));v=f.read(length,dtype='float32',always_2d=True)
            if len(v):candidates.append(v[:,np.argmax((v*v).mean(0))])
        if not candidates:
            f.seek(0);v=f.read(length,dtype='float32',always_2d=True)
            if len(v):candidates.append(v[:,np.argmax((v*v).mean(0))])
    if not candidates:raise ValueError('empty decoded source')
    x=max(candidates,key=lambda v:np.mean(v*v))
    from math import gcd
    d=gcd(rate,RATE);x=resample_poly(x,RATE//d,rate//d).astype(np.float32)
    return np.pad(x,(0,max(0,n-len(x))))[:n]

class Scene:
    def __init__(self,rows,seed):
        self.rng=np.random.default_rng(seed)
        self.groups=defaultdict(lambda:defaultdict(list))
        for r in rows:
            self.groups[r['label']][(r['source'],r['group'])].append(r)
    def choice(self,role):
        domains=sorted({k[0] for k in self.groups[role]});d=domains[self.rng.integers(len(domains))]
        g=[v for k,v in self.groups[role].items() if k[0]==d];p=g[self.rng.integers(len(g))]
        return p[self.rng.integers(len(p))]
    def scene(self,i):
        rng=self.rng
        # Course intentionally retains matched isolated effects, negatives,
        # and increasingly hard simultaneous mixtures. Fixed scenario mix.
        mode=i%6
        roles=[('physical','dialogue','music'),('physical','dialogue','music'),('physical','music'),('physical','dialogue'),('physical',),('dialogue','music')][mode]
        stems={k:np.zeros(LEN,dtype=np.float32) for k in ('physical','dialogue','music')}
        src={}
        same=i%2==0
        for role in roles:
            row=self.choice(role);src[role]=row['sha256']
            if role=='physical':
                n=int(rng.integers(8000,24001));offset=int(rng.integers(3000,LEN-n+1))
                v=snippet(row,n,rng)
            else:n=LEN;offset=0;v=snippet(row,n,rng)
            if same:
                v=sosfilt(butter(4,[250,2500],btype='bandpass',fs=RATE,output='sos'),v).astype(np.float32)
            else:
                cutoff=float(rng.choice([4500,8000,14000,20000]));v=sosfilt(butter(4,cutoff,fs=RATE,output='sos'),v).astype(np.float32)
            # A common gain distribution for roles, with physically meaningful
            # hard negatives where speech/music are stronger. Avoid corpus-format shortcuts.
            rms=float(np.exp(rng.uniform(np.log(.018),np.log(.075))))
            if role=='physical' and mode==1:rms*=float(rng.uniform(.10,.35))
            v=v*rms/max(1e-6,float(np.sqrt(np.mean(v*v))))
            stems[role][offset:offset+n]=v
        x=sum(stems.values());peak=max(.01,float(abs(x).max()));scale=.94/peak
        x=x*scale;y=stems['physical']*scale
        return x.astype('f'),y.astype('f'),dict(mode=mode,common_band=same,sources=src)

def stft(x,model):
    return torch.stft(x,n_fft=model.win,hop_length=model.stride,window=torch.hann_window(model.win,device=x.device),return_complex=True)

def extract(model,x):
    """Capture the official separator representation without modifying its graph."""
    got=[]
    def hook(module,input,output):got.append(output.detach())
    h=model.separator.register_forward_hook(hook)
    try:
        with torch.no_grad():ref=model(x)
    finally:h.remove()
    if len(got)!=1:raise ValueError('unexpected encoder hook')
    z=got[0].reshape(len(x),model.nband,model.feature_dim,-1)
    return z,stft(x,model),ref[:,1]

def estimate(model,z,spec,idx=1):
    """Exact original complex decoder computation for requested source index."""
    pieces=[];offset=0
    for i,bw in enumerate(model.band_width):
        v=model.mask[i](z[:,i]).view(len(z),2,2,model.num_output,bw,-1)
        mask=v[:,0]*v[:,1].sigmoid()
        real=mask[:,0];imag=mask[:,1]
        real=real-(real.sum(1,keepdim=True)-1)/model.num_output
        imag=imag-imag.sum(1,keepdim=True)/model.num_output
        q=torch.complex(real[:,idx],imag[:,idx])*spec[:,offset:offset+bw]
        pieces.append(q);offset+=bw
    return torch.cat(pieces,1)

def synth(model,z,spec,idx=1):
    return torch.istft(estimate(model,z,spec,idx),n_fft=model.win,hop_length=model.stride,
                      window=torch.hann_window(model.win,device=z.device),length=LEN)

def data(model,rows,count,seed):
    maker=Scene(rows,seed);allz=[];alls=[];ally=[];allx=[];meta=[]
    for i in range(count):
        x,y,r=maker.scene(i);a=torch.tensor(x[None,:])
        z,s,ref=extract(model,a)
        # Exact source decoder reimplementation must reproduce upstream output.
        if i==0:
            with torch.no_grad():
                err=(synth(model,z,s)-ref).abs().max().item()
                if err>2e-5:raise ValueError('decoder parity '+str(err))
        allz.append(z.half());alls.append(s);ally.append(torch.from_numpy(y[None,:]));allx.append(a);meta.append(r)
        if (i+1)%12==0:print('cached',i+1,'/',count,flush=True)
    return (torch.cat(allz),torch.cat(alls),torch.cat(ally),torch.cat(allx),meta)

def objective(pred,y,x):
    # Weak effects receive event-relative influence, not a nuisance-dominated
    # absolute-power loss. Spectral envelope and timing over audible fidelity.
    positive=(y.square().mean(1).sqrt()>.0005)
    scale=torch.where(positive,y.square().mean(1).sqrt().clamp_min(.008),x.square().mean(1).sqrt().clamp_min(.008))
    a=pred.abs();b=y.abs()
    pa=(F.avg_pool1d(pred[:,None,:].square(),441,220)+1e-12).sqrt().squeeze(1)
    pb=(F.avg_pool1d(y[:,None,:].square(),441,220)+1e-12).sqrt().squeeze(1)
    env=(pa-pb).abs().mean(1)/scale
    w=.10*(pred-y).abs().mean(1)/scale # phase only weak auxiliary
    def mag(v,n,h):
        return torch.stft(v,n_fft=n,hop_length=h,window=torch.hann_window(n),return_complex=True).abs()
    magloss=0
    for n,h in [(512,128),(2048,512)]:
        aa,bb=mag(pred,n,h),mag(y,n,h)
        den=torch.where(positive,bb.mean((1,2)).clamp_min(.001),mag(x,n,h).mean((1,2)).clamp_min(.001))
        magloss+=(aa-bb).abs().mean((1,2))/den
    return (env+w+.35*magloss).mean(),env.detach().mean().item()

def score(model,sets):
    z,s,y,x,_=sets
    with torch.no_grad():
        outs=torch.cat([synth(model,z[i:i+4].float(),s[i:i+4]) for i in range(0,len(z),4)])
        loss,amp=objective(outs,y,x)
        ref=y.square().mean(1).sqrt();pred=outs.square().mean(1).sqrt();pos=ref>.0005
        ratio=(pred[pos]/ref[pos]).numpy()
        attenuation=10*np.log10(float(x[~pos].square().sum())/max(1e-12,float(outs[~pos].square().sum())))
        return dict(loss=float(loss),env_error=amp,median_amplitude=float(np.median(ratio)),negative_db=float(attenuation))

def fit(root,weights,out,train_count,dev_count,steps,threads):
    torch.set_num_threads(threads);torch.manual_seed(SEED);rng=np.random.default_rng(SEED)
    out.mkdir(exist_ok=True,parents=True)
    model,_=load_model(weights,'tiger')
    # Backbone frozen, only the original 553,557 mask parameters train.
    for p in model.parameters():p.requires_grad_(False)
    for p in model.mask.parameters():p.requires_grad_(True)
    model.eval()
    rows=corpus(root);tr=[r for r in rows if r['split']=='train'];va=[r for r in rows if r['split']=='validation']
    # Preflight actual backward before caching many clips; errors are immediate.
    pre=data(model,tr,2,SEED)
    z,s,y,x=pre[:4];pred=synth(model,z.float(),s);testloss,_=objective(pred,y,x)
    testloss.backward();nn.utils.clip_grad_norm_(model.mask.parameters(),2,error_if_nonfinite=True)
    model.zero_grad(set_to_none=True);del pre,z,s,y,x,pred,testloss
    train=data(model,tr,train_count,SEED);dev=data(model,va,dev_count,SEED+100)
    # Cache is strictly private and bound to this audited source manifest.
    torch.save(dict(manifest=digest(root/'manifest.jsonl'),teacher=digest(weights/'model.safetensors'),train=train,dev=dev),out/'features.pt')
    report=dict(manifest=digest(root/'manifest.jsonl'),teacher_weights=digest(weights/'model.safetensors'),params=sum(p.numel() for p in model.parameters()),trainable=sum(p.numel() for p in model.parameters() if p.requires_grad),train_count=train_count,dev_count=dev_count,steps=steps,curve=[],train_sources=train[-1],validation_sources=dev[-1],qualified=False)
    opt=torch.optim.AdamW(model.mask.parameters(),lr=.0002)
    for step in range(steps+1):
        if step in (0,steps) or step%50==0:
            metric=score(model,dev);report['curve'].append(dict(step=step,**metric));print(report['curve'][-1],flush=True)
            state=dict(mask=model.mask.state_dict(),optimizer=opt.state_dict(),step=step,manifest=report['manifest'],teacher=report['teacher_weights'],numpy_rng=rng.bit_generator.state)
            tmp=out/'decoder.new'
            with tmp.open('wb') as f:torch.save(state,f);f.flush();os.fsync(f.fileno())
            tmp.replace(out/'decoder.pt');report['checkpoint']=digest(out/'decoder.pt');atomic(out/'train.json',report)
        if step==steps:break
        ids=rng.choice(len(train[0]),4,replace=False)
        z,s,y,x=[t[ids] for t in train[:4]]
        pred=synth(model,z.float(),s);loss,_=objective(pred,y,x)
        if not torch.isfinite(loss):raise ValueError('nonfinite loss')
        opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.mask.parameters(),2,error_if_nonfinite=True);opt.step()
    return out

def infer(folder,weights,out,threads,tag):
    torch.set_num_threads(threads);model,_=load_model(weights,'tiger')
    info=read(out/'train.json');checkpoint=out/'decoder.pt'
    if digest(checkpoint)!=info['checkpoint']:raise ValueError('checkpoint changed')
    state=torch.load(checkpoint,weights_only=True,map_location='cpu')
    if state['teacher']!=digest(weights/'model.safetensors') or state['manifest']!=info['manifest']:raise ValueError('teacher/manifest changed')
    model.mask.load_state_dict(state['mask']);model.eval()
    x=np.fromfile(folder/'mixed.pcm','<i2').reshape(-1,38400,2).astype('f')/32768
    path=folder/(tag+'-effects.pcm');start=time.monotonic()
    with path.open('wb') as f:
        for i,v in enumerate(x):
            z=separate(model,1,v,'tiger')
            np.rint(np.clip(z,-1,32767/32768)*32768).astype('<i2').tofile(f)
            if (i+1)%12==0:print(tag,i+1,'/',len(x),round(time.monotonic()-start,2),flush=True)
    ev=folder/(tag+'.ev');raw=folder/(tag+'.raw')
    run('semantic-observe',path,ev,PROFILE);run('semantic-render',ev,folder/'observed.ev',raw,PROFILE)
    report=assess(folder,raw);report.update(checkpoint=digest(checkpoint),teacher=info['teacher_weights'],inference_seconds=time.monotonic()-start)
    atomic(folder/(tag+'.json'),report);print(report['summary'],flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('fit');q.add_argument('root',type=Path);q.add_argument('weights',type=Path);q.add_argument('out',type=Path);q.add_argument('--train-count',type=int,default=96);q.add_argument('--dev-count',type=int,default=24);q.add_argument('--steps',type=int,default=300);q.add_argument('--threads',type=int,default=4)
    q=s.add_parser('infer');q.add_argument('folder',type=Path);q.add_argument('weights',type=Path);q.add_argument('out',type=Path);q.add_argument('--threads',type=int,default=4);q.add_argument('--tag',default='tiger-transfer')
    a=p.parse_args()
    if a.action=='fit':fit(a.root.resolve(),a.weights.resolve(),a.out.resolve(),a.train_count,a.dev_count,a.steps,a.threads)
    else:infer(a.folder.resolve(),a.weights.resolve(),a.out.resolve(),a.threads,a.tag)
