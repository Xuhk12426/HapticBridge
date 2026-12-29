"""Continue both fixed teacher arms using long-context paired clean-target
training, not a new acoustic architecture or restart. Same new mixture corpus,
same initialization history, same batches and losses; the Astra arm alone has
the saved eight auxiliary labels. No held-out samples in the fitting cache.
"""
import argparse,os,time
from pathlib import Path
from collections import defaultdict
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
from scipy.signal import resample_poly,butter,sosfilt
from local_guard import digest,atomic,read
from teacher_probe import load_model
from teacher_transfer import extract,stft
from teacher_context import crop48,pcm,CENTER,CLIP,LEN
from semantic_train import corpus
from semantic_render import run,PROFILE
from teacher_tactile import Decoder,loss_field,score
import mixed as m
SEED=501201

@torch.no_grad()
def encoder(model,x):
    # Exact upstream TIGER bottleneck and shared separator; skip only the
    # unused waveform mask decoder. Verify parity against official hook.
    spec=stft(x,model);v=torch.stack([spec.real,spec.imag],1)
    off=0;features=[]
    for i,bw in enumerate(model.band_width):
        f=v[:,:,off:off+bw].contiguous().view(len(x),bw*2,-1)
        features.append(model.BN[i](f));off+=bw
    z=torch.stack(features,1)
    return model.separator(z.view(len(x),model.nband,model.feature_dim,-1)).reshape(len(x),model.nband,model.feature_dim,-1)
def cropz(z,model):
    start=CENTER/48000*44100/model.stride;count=int(.8*44100)//model.stride+1
    i=torch.arange(count)+start;left=i.floor().long();frac=i-left
    return z[...,left]*(1-frac)+z[...,left+1]*frac

def obs48(folder,x,tag):
    audio=np.zeros((len(x),CLIP,2),dtype='<i2');audio[:,:,0]=pcm(x)
    p=folder/(tag+'.pcm');e=folder/(tag+'.ev');audio.tofile(p)
    run('semantic-observe',p,e,PROFILE)
    return torch.from_numpy(m.side_state(np.fromfile(e,'<f8').reshape(len(x),160,128),0))

def cache(root,weights,folder,count,threads):
    torch.set_num_threads(threads)
    rows=[r for r in corpus(root) if r['split']=='train']
    rng=np.random.default_rng(SEED);groups=defaultdict(lambda:defaultdict(list))
    for r in rows:groups[r['label']][r['source']].append(r)
    def choose(role):
        pool=list(groups[role].values());a=pool[rng.integers(len(pool))];return a[rng.integers(len(a))]
    folder.mkdir(exist_ok=False)
    mixtures=[];targets=[];labels=[];meta=[]
    for i in range(count):
        roles=[('physical','dialogue','music'),('physical','dialogue','music'),('physical','dialogue'),('physical','music'),('physical',),('dialogue','music')][i%6]
        a={r:np.zeros(LEN,dtype=np.float32) for r in ('physical','dialogue','music')};ids={}
        for role in roles:
            r=choose(role);ids[role]=r['sha256']
            if role=='physical':
                n=int(rng.integers(9600,19001));offset=CENTER+int(rng.integers(2400,CLIP-n-1200))
            else:n=LEN;offset=0
            u=crop48(r,n,rng)
            if role!='physical' and np.sqrt(np.mean(u[CENTER:CENTER+CLIP]**2))<1e-5:u=np.roll(u,CENTER)
            # Some matched-band scenes, others use genuine full-spectrum source.
            if i%2==0:u=sosfilt(butter(4,[250,2500],btype='bandpass',fs=48000,output='sos'),u).astype('f')
            level=float(rng.uniform(.025,.08))
            if role=='physical' and i%6==1:level*=float(rng.uniform(.10,.35))
            u=u*level/max(1e-6,float(np.sqrt(np.mean(u*u))))
            a[role][offset:offset+n]=u
        x=sum(a.values());peak=max(.01,float(abs(x).max()));gain=.94/peak
        mixtures.append(x*gain);targets.append(a['physical']*gain)
        labels.append([float(k in roles) for k in ('physical','dialogue','music')]);meta.append(dict(sources=ids,mode=i%6))
    x=np.stack(mixtures);y=np.stack(targets);bg=x-y
    model,_=load_model(weights,'tiger')
    # Validate the accelerated shared encoder is numerically the same as the
    # official forward hook before using it for training.
    test=torch.tensor(resample_poly(x[:1,:CLIP],147,160,axis=1).astype('f'))
    z,_,_=extract(model,test);z2=encoder(model,test)
    torch.testing.assert_close(z,z2,rtol=1e-5,atol=2e-6)
    features=[]
    allwaves=np.concatenate((x,bg));start=time.monotonic()
    for i in range(0,len(allwaves),2):
        a=resample_poly(allwaves[i:i+2],147,160,axis=1).astype('f')
        peak=np.maximum(abs(a).max(1,keepdims=True),1e-8)
        a=a*.94/peak
        z=encoder(model,torch.tensor(a));features.append(cropz(z,model).half())
        if (i+2)%8==0:print('context training cache',i+2,'/',len(allwaves),round(time.monotonic()-start,1),flush=True)
    z,nz=torch.cat(features).chunk(2)
    center=lambda v:v[:,CENTER:CENTER+CLIP]
    d=dict(manifest=digest(root/'manifest.jsonl'),teacher=digest(weights/'model.safetensors'),
           train_z=z,train_o=obs48(folder,center(x),'mix'),train_y=obs48(folder,center(y),'clean'),train_roles=torch.tensor(labels),
           null_z=nz,null_o=obs48(folder,center(bg),'null'),train_meta=meta)
    torch.save(d,folder/'context-cache.pt');print('context cache ready',count,flush=True)

def balanced(pred,target,observed):
    # Relative active-bin target and inactive-bin energy leakage are separate.
    # Prior aggregate objectives underweight quiet, narrow, short events.
    target=torch.minimum(target,observed)
    peak=target.amax((1,2),keepdim=True)
    active=target>torch.maximum(peak*.02,torch.tensor(.00004))
    error=(pred-target).abs()/(target+.00005)
    pos=(error*active).sum()/active.sum().clamp_min(1)
    leakage=(pred/(observed+.00005)*(~active)).sum()/(~active).sum().clamp_min(1)
    return pos+.3*leakage

def fit(base,context,parent,out,steps,threads):
    torch.set_num_threads(threads);torch.manual_seed(SEED);rng=np.random.default_rng(SEED)
    d=torch.load(base,weights_only=True,map_location='cpu');c=torch.load(context,weights_only=True,map_location='cpu')
    if d['teacher']!=c['teacher'] or d['manifest']!=c['manifest']:raise ValueError('source mismatch')
    # Exact STFT length is floor(T/hop)+1, not rounded+1. Reuse already
    # computed fractional-timestamp embeddings, removing the extra tail frame.
    for k in ('train_z','null_z'):
        if c[k].shape[-1]==d[k].shape[-1]+1:c[k]=c[k][...,:d[k].shape[-1]]
        if c[k].shape[-1]!=d[k].shape[-1]:raise ValueError('context/short frame mismatch')
    prior=read(parent/'train.json');cp=parent/'decoder.pt'
    if prior['checkpoint']!=digest(cp):raise ValueError('parent changed')
    state=torch.load(cp,weights_only=True,map_location='cpu')
    net=Decoder();net.load_state_dict(state['model']);opt=torch.optim.AdamW(net.parameters(),lr=.00035)
    out.mkdir(exist_ok=False);report=dict(parent=digest(cp),with_astra=prior['with_astra'],steps=steps,seed=SEED,teacher=d['teacher'],manifest=d['manifest'],base_cache=digest(base),context_cache=digest(context),parameters=sum(x.numel() for x in net.parameters()),curve=[],qualified=False)
    if prior['with_astra']:report['annotation']=d['astra_annotation_sha']
    for step in range(steps+1):
        if step%100==0 or step==steps:
            q=score(net,d);report['curve'].append(dict(step=step,**q));print(prior['with_astra'],report['curve'][-1],flush=True)
            tmp=out/'decoder.new'
            with tmp.open('wb') as f:torch.save(dict(model=net.state_dict(),optimizer=opt.state_dict(),step=step,teacher=d['teacher'],rng=rng.bit_generator.state),f);f.flush();os.fsync(f.fileno())
            tmp.replace(out/'decoder.pt');report['checkpoint']=digest(out/'decoder.pt');atomic(out/'train.json',report)
        if step==steps:break
        ix=rng.choice(len(c['train_z']),8,replace=False);jx=rng.choice(len(d['train_z']),4,replace=False)
        z,o,t,rz,ro,y=[torch.cat((c[k][ix],d[k][jx])) for k in ('train_z','train_o','train_y','null_z','null_o','train_roles')]
        role,p=net(z.float(),o);rnull,n=net(rz.float(),ro);zero=torch.zeros_like(n)
        ny=y.clone();ny[:,0]=0
        pos=loss_field(p,t,o);neg=loss_field(n,zero,ro)
        scale=t.square().mean((1,2)).sqrt().clamp_min(.00005)
        contrast=((p-n-t).abs().mean((1,2))/scale).mean()
        semantic=F.binary_cross_entropy_with_logits(role,y)+F.binary_cross_entropy_with_logits(rnull,ny)
        j=rng.choice(len(d['astra_z']),4,replace=False)
        aux=F.binary_cross_entropy_with_logits(net.roles(d['astra_z'][j].float()),d['astra_roles'][j]) if prior['with_astra'] else 0.
        loss=pos+.6*neg+.6*contrast+.25*semantic+.15*aux+.35*balanced(p,t,o)
        opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),2,error_if_nonfinite=True);opt.step()
if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('cache');q.add_argument('root',type=Path);q.add_argument('weights',type=Path);q.add_argument('folder',type=Path);q.add_argument('--count',type=int,default=40);q.add_argument('--threads',type=int,default=6)
    q=s.add_parser('fit');q.add_argument('base',type=Path);q.add_argument('context',type=Path);q.add_argument('parent',type=Path);q.add_argument('out',type=Path);q.add_argument('--steps',type=int,default=400);q.add_argument('--threads',type=int,default=4)
    a=p.parse_args()
    if a.action=='cache':cache(a.root.resolve(),a.weights.resolve(),a.folder.resolve(),a.count,a.threads)
    else:fit(a.base.resolve(),a.context.resolve(),a.parent.resolve(),a.out.resolve(),a.steps,a.threads)
