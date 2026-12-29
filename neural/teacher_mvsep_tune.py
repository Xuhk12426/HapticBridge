"""Targeted real acoustic-head fine-tuning, not a new smaller student model.

Retain the 26.9M-parameter cinematic foundation and train decoder heads on
precise clean-source references. It corrects output estimation before the
production tactile observer, with matched positive/control pairs and an
explicit quiet-relative envelope objective. No inference uses target stems.
"""
import argparse,time,os
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from scipy.signal import resample_poly
from demucs.apply import TensorChunk
from demucs.utils import center_trim
from local_guard import atomic,digest,read
from teacher_source_conditioned import load_mvsep,CONTEXT,CLIP,CENTER,score

def tensors(root):
    info=read(root/'cases.json')
    if info['context']!=digest(root/'context.pcm'):raise ValueError('panel changed')
    x=np.fromfile(root/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    # True clean stems exist only in training / objective validation. Input to
    # model is solely mixture. Use native 2ch with duplicate hard-panned audio
    # as in initial source-conditioned benchmark.
    y=np.memmap(root/'true-stems.pcm',dtype='<i2',mode='r',shape=(len(x),3,CONTEXT,2))
    return x,y

def batch(x,y,ids):
    # Match separated-side baseline: both model input channels receive the
    # active side for hard panned training examples. No channel used to infer
    # sound identity; center game capture can retain both channels.
    a=x[ids];b=np.array(y[ids],dtype='f')/32768
    side=np.mean(a*a,axis=1).argmax(1)
    w=np.stack([v[:,ch] for v,ch in zip(a,side)])
    t=np.stack([v[:,:,ch] for v,ch in zip(b,side)])
    w=resample_poly(w,147,160,axis=-1).astype('f')
    t=resample_poly(t,147,160,axis=-1).astype('f')
    return torch.from_numpy(w[:,None].repeat(2,axis=1)),torch.from_numpy(t[:,[2,0,1]]),side

def forward(m,a):
    length=a.shape[-1];valid=m.valid_length(length)
    # Apply_model's actual center padding, rather than train/eval mismatch.
    z=m(TensorChunk(a).padded(valid))
    return center_trim(z,length).mean(2)

def objective(p,t,phase):
    # Normalize pairs using clean physical source strength; loud sources
    # cannot hide missing quiet effects. Relative energy and timing matter
    # more than audible phase fidelity.
    target=t[::2,1];scale=(target.square().mean(-1,keepdim=True)+1e-9).sqrt().clamp_min(1e-4)
    a=p[::2,1]/scale;b=target/scale;c=p[1::2,1]/scale
    err=(a-b).abs().mean()
    def env(q,win,hop):return (F.avg_pool1d(q[:,None].square(),win,hop)+1e-8).sqrt()[:,0]
    for win,hop in ((220,110),(880,220),(2200,440)):
        e=env(a,win,hop);r=env(b,win,hop);delta=e-r
        err+=.25*(delta.abs()+2*delta.clamp_max(0).abs()).mean()
    # Keep other source estimates identifiable rather than transferring all
    # speech/music into physical output. Paired nuisance-only suppression is
    # introduced after physical recovery, never independent target leakage.
    nuisance=(p[:,[0,2]]-t[:,[0,2]]).abs().mean()/(t[:,[0,2]].abs().mean().clamp_min(1e-4))
    control=c.square().mean()
    return err+.06*nuisance+(.005 if phase==0 else .035 if phase==1 else .1)*control

def save_checkpoint(cp,path):
    tmp=path.with_suffix('.partial')
    with tmp.open('wb') as f:
        torch.save(cp,f);f.flush();os.fsync(f.fileno())
    tmp.replace(path)

def tune(train,dev,weights,out,steps,threads,resume=False):
    torch.set_num_threads(threads);torch.manual_seed(922079);rng=np.random.default_rng(922079)
    m=load_mvsep(weights);m.eval()
    for par in m.parameters():par.requires_grad_(False)
    for layer in (m.decoder[-1],m.tdecoder[-1]):
        for par in layer.parameters():par.requires_grad_(True)
    params={n:p for n,p in m.named_parameters() if p.requires_grad}
    opt=torch.optim.Adam(params.values(),lr=2e-5)
    x,y=tensors(train);dx,dy=tensors(dev);out.mkdir(exist_ok=resume,parents=True)
    # Preset development subset: independent of results. The whole frozen
    # dev panel is rendered after training; no final game is used to select.
    check=[0,1,6,7,12,13,18,19,24,25,30,31]
    check=[i for i in check if i<len(dx)]
    a,b,_=batch(dx,dy,check);curve=[]
    with torch.no_grad():
        from demucs.apply import apply_model
        canonical=apply_model(m,a[:1],shifts=0,split=False,progress=False).mean(2)
        actual=forward(m,a[:1])
        if not torch.allclose(canonical,actual,atol=1e-6,rtol=1e-4):raise ValueError('forward parity')
    train_order=rng.permutation(len(x)//2);history=[];best=1e9;t0=time.monotonic();first=0
    if resume:
        prior=read(out/'train.json');prior_step=prior['optimizer_steps']
        ck=torch.load(out/f'head-{prior_step:04d}.pt',map_location='cpu',weights_only=True)
        if ck['basis']!=digest(weights) or ck['train']!=digest(train/'cases.json') or ck['dev']!=digest(dev/'cases.json') or ck.get('total_steps',steps)!=steps:raise ValueError('resume identity mismatch')
        with torch.no_grad():
            for n,t in ck['state'].items():params[n].copy_(t)
        opt.load_state_dict(ck['optimizer']);curve=prior['curve'];best=min(x['dev_objective'] for x in curve);first=prior_step
    for step in range(first,steps+1):
        phase=0 if step<steps//3 else 1 if step<steps*2//3 else 2
        if (step%max(8,steps//3)==0 or step==steps) and not (resume and step==first):
            with torch.no_grad():
                ps=torch.cat([forward(m,z) for z in a.split(2)])
                metric=float(objective(ps,b,2));physical=float((ps[::2,1].square().mean(-1).sqrt()/b[::2,1].square().mean(-1).sqrt().clamp_min(1e-5)).median())
            row=dict(step=step,dev_objective=metric,median_physical_rms_ratio=physical,train_loss=float(np.mean(history[-8:])) if history else None,elapsed=time.monotonic()-t0);curve.append(row)
            cp=dict(state={n:p.detach().cpu() for n,p in params.items()},optimizer=opt.state_dict(),step=step,basis=digest(weights),train=digest(train/'cases.json'),dev=digest(dev/'cases.json'),seed=922079,total_steps=steps,trainable=sum(p.numel() for p in params.values()))
            save_checkpoint(cp,out/f'head-{step:04d}.pt')
            if metric<best:best=metric;save_checkpoint(cp,out/'best.pt')
            atomic(out/'train.json',dict(curve=curve,best_checkpoint=digest(out/'best.pt'),optimizer_steps=step,trainable=cp['trainable'],total_parameters=sum(p.numel() for p in m.parameters()),qualified=False))
            print(row,flush=True)
        if step==steps:break
        idx=int(train_order[step%len(train_order)]);ids=[idx*2,idx*2+1]
        v,t,_=batch(x,y,ids);p=forward(m,v);loss=objective(p,t,phase)
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(params.values(),1.0);opt.step();history.append(float(loss.detach()))
        if step%4==0:print('step',step+1,'loss',history[-1],flush=True)

@torch.no_grad()
def evaluate(root,weights,checkpoint,out,threads,native=False):
    torch.set_num_threads(threads);m=load_mvsep(weights)
    ck=torch.load(checkpoint,map_location='cpu',weights_only=True)
    # If the surrogate selects the original checkpoint, do not repeat the
    # unchanged model's existing actual-renderer evaluation. Falsify the
    # surrogate instead by rendering the final changed checkpoint once.
    selection='best-development-objective'
    if ck['step']==0 and checkpoint.name=='best.pt':
        last=sorted(checkpoint.parent.glob('head-*.pt'))[-1]
        if last!=checkpoint.parent/'head-0000.pt':
            checkpoint=last;ck=torch.load(checkpoint,map_location='cpu',weights_only=True)
            selection='final-changed-diagnostic; loss-selected checkpoint was unchanged'
    if ck['basis']!=digest(weights) or ck['train']==digest(root/'cases.json'):raise ValueError('wrong basis or training panel')
    params=dict(m.named_parameters())
    for n,t in ck['state'].items():
        if n not in params or params[n].shape!=t.shape or not torch.isfinite(t).all():raise ValueError('invalid head')
        params[n].copy_(t)
    x=np.fromfile(root/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    out.mkdir(exist_ok=False,parents=True);stems=np.zeros((len(x),3,CLIP,2),'f')
    for i in range(0,len(x),2):
        a=x[i:i+2];res=resample_poly(a,147,160,axis=1)
        if native:
            z=center_trim(m(TensorChunk(torch.from_numpy(res.transpose(0,2,1).copy())).padded(m.valid_length(res.shape[1]))),res.shape[1]).numpy()[:,[1,2,0]]
            zz=resample_poly(z,160,147,axis=-1).transpose(0,1,3,2)
            stems[i:i+len(a)]=zz[:,:,CENTER:CENTER+CLIP,:]
        else:
            for ch in range(2):
                w=res[:,:,ch]
                if np.max(np.abs(w))<1e-8:continue
                p=forward(m,torch.from_numpy(w[:,None].repeat(2,axis=1))).numpy()[:,[1,2,0]]
                p=resample_poly(p,160,147,axis=-1)
                stems[i:i+len(a),:,:,ch]=p[:,:,CENTER:CENTER+CLIP]
        if i%8==0:print('eval',i,len(x),flush=True)
    np.save(out/'stems.npy',stems)
    atomic(out/'inference.json',dict(kind='mvsep-tuned',weights=digest(weights),checkpoint=digest(checkpoint),checkpoint_step=ck['step'],selection=selection,context_seconds=2.4,panel=digest(root/'cases.json'),isolated=False,native_stereo=native,stems=digest(out/'stems.npy')))
    score(root,out)
if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='action',required=True)
    q=sp.add_parser('fit')
    for k in ('train','dev','weights','out'):q.add_argument(k,type=Path)
    q.add_argument('--steps',type=int,default=36);q.add_argument('--threads',type=int,default=3);q.add_argument('--resume',action='store_true')
    q=sp.add_parser('evaluate')
    for k in ('panel','weights','checkpoint','out'):q.add_argument(k,type=Path)
    q.add_argument('--threads',type=int,default=3);q.add_argument('--native-stereo',action='store_true');a=p.parse_args()
    if a.action=='fit':tune(a.train.resolve(),a.dev.resolve(),a.weights.resolve(),a.out.resolve(),a.steps,a.threads,a.resume)
    else:evaluate(a.panel.resolve(),a.weights.resolve(),a.checkpoint.resolve(),a.out.resolve(),a.threads,a.native_stereo)
