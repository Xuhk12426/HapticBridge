"""Targeted gain-shortcut correction, not a longer repeat of the failed fit.
Identical counterfactual mixtures are replayed at two gains, and isolated
dialogue, music, physical events are matched in input RMS/peak distributions.
Teacher/targets see stems only during fitting; inference sees the mix alone.
"""
import argparse,os,time
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np,torch
from torch.nn import functional as F
import mixed as m
from mixed_continue import checked,Paired,AUDIT
from fine_mixed import Fine,encode,relative_event_loss,isolated,infer
from local_guard import digest,atomic,read
SEED=75103;STEPS=750

def make(rows,scratch,rng):
    maker=Paired(rows,rng)
    trip=[];solo=[]
    # Same 5ms physical/nuisance identity at two common level scales, each
    # triplet includes exact physical-only and nuisance-only controls.
    for _ in range(6):
        mix,fx,y=map(np.stack,zip(*(maker.make(rng.choice([3,4,6,7,8])) for _ in range(32))))
        tri=np.stack([mix,fx,mix-fx])
        gains=np.exp(rng.uniform(np.log(.08),np.log(1.),size=(2,32)))
        wave=(tri[None]*gains[:,None,:,None]).reshape(-1,m.N)
        labels=np.stack([y,y.copy(),y.copy()]);labels[1,:,:,1:]=False;labels[2,:,:,0]=False
        labels=np.repeat(labels[None],2,axis=0)
        # Keep the same semantic labels across gains. Render scoring still
        # excludes signals below the fixed numerical measurability floor.
        audio=m.pcm(wave,np.zeros(len(wave),int))
        obs=m.side_state(m.observe(audio,scratch),0)
        inp=np.stack([encode(a,b) for a,b in zip(wave,obs)])
        trip.append([v.reshape(2,3,32,*v.shape[1:]) for v in (inp,obs,labels.reshape(-1,m.FRAMES,3).astype('float32'))])
        # Independent isolated controls share the same peak-level distribution
        # at matched gains across roles; no source-specific intensity shortcut.
        kinds=np.repeat(np.arange(3),32);rng.shuffle(kinds)
        x,_,a=map(np.stack,zip(*(maker.make(k) for k in kinds)))
        level=np.exp(rng.uniform(np.log(.012),np.log(.8),len(x)))
        x=x*level[:,None]/np.maximum(1e-7,abs(x).max(1,keepdims=True))
        audio=m.pcm(x,np.zeros(len(x),int));obs=m.side_state(m.observe(audio,scratch),0)
        inp=np.stack([encode(a,b) for a,b in zip(x,obs)])
        target=obs*(kinds==0)[:,None,None]
        solo.append((inp,obs,target,a.astype('float32')))
    return ([torch.from_numpy(np.concatenate(v,axis=2)) for v in zip(*trip)],
            [torch.from_numpy(np.concatenate(v)) for v in zip(*solo)])

def train(manifest,parent,out,resume=False):
    r=checked(manifest);torch.manual_seed(SEED);rng=np.random.default_rng(SEED);out.mkdir(exist_ok=resume)
    orig=parent/'checkpoint.pt'
    if digest(orig)!=read(parent/'train.json')['checkpoint']:raise ValueError('parent changed')
    state=torch.load(orig,weights_only=True,map_location='cpu');net=Fine();net.load_state_dict(state['net'])
    opt=torch.optim.AdamW(net.parameters(),lr=.00055);start=time.monotonic()
    report=dict(seed=SEED,steps=STEPS,audit=AUDIT,parent=digest(orig),parameters=sum(p.numel() for p in net.parameters()),curve=[],qualified=False)
    first=1
    saved=None
    if resume:
        prior=read(out/'train.json')
        if not prior or any(prior[k]!=report[k] for k in ('seed','steps','audit','parent','parameters')):
            raise ValueError('campaign identity changed')
        checkpoint=out/'checkpoint.pt'
        if digest(checkpoint)!=prior['checkpoint']:raise ValueError('checkpoint hash changed')
        saved=torch.load(checkpoint,weights_only=True,map_location='cpu')
        if saved['audit']!=AUDIT or saved['step']!=prior['curve'][-1]['step']:
            raise ValueError('checkpoint step or audit changed')
        if saved['step']>=STEPS:
            print('Verified completed bounded run; no additional training',flush=True);return
        report=prior;first=saved['step']+1
    with TemporaryDirectory(dir=out) as temp:trip,solo=make(r,Path(temp),rng)
    if saved:
        net.load_state_dict(saved['net']);opt.load_state_dict(saved['optimizer']);rng.bit_generator.state=saved['rng']
    for step in range(first,STEPS+1):
        ix=rng.choice(trip[0].shape[2],8,replace=False)
        a,o,y=[v[:,:,ix].flatten(0,2) for v in trip]
        logits,p=net(a,o);p=p.reshape(2,3,8,*p.shape[1:]); obs=o.reshape(2,3,8,*o.shape[1:])
        fx=obs[:,1].flatten(0,1);bg=obs[:,2].flatten(0,1)
        target=torch.stack((obs[:,1],obs[:,1],torch.zeros_like(obs[:,2])),dim=1).flatten(0,2)
        task,_=m.objective(logits,p.flatten(0,2),o,target,y)
        anchor=relative_event_loss(p[:,1].flatten(0,1),fx).mean()
        contrast=relative_event_loss((p[:,0]-p[:,2]).flatten(0,1),fx).mean()
        # Penalize role changes on the same scaled mixture without forcing
        # exact identical tactile intensity; the direct output scales naturally.
        q=logits.reshape(2,3,8,*logits.shape[1:]).sigmoid()
        invariant=(q[0]-q[1]).abs().mean()
        j=rng.choice(len(solo[0]),16,replace=False)
        xa,ob,t,ya=[v[j] for v in solo];l,z=net(xa,ob)
        solo_loss,_=m.objective(l,z,ob,t,ya)
        loss=task+solo_loss+2*anchor+2*contrast+.75*invariant
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),2,error_if_nonfinite=True);opt.step()
        if step in (1,150,300,500,STEPS):
            report['curve'].append(dict(step=step,loss=float(loss.detach()),anchor=float(anchor.detach()),contrast=float(contrast.detach()),gain_invariance=float(invariant.detach()),seconds=time.monotonic()-start))
            temp=out/'checkpoint.new'
            with temp.open('wb') as f:
                torch.save(dict(net=net.state_dict(),optimizer=opt.state_dict(),audit=AUDIT,step=step,rng=rng.bit_generator.state),f);f.flush();os.fsync(f.fileno())
            temp.replace(out/'checkpoint.pt');report['checkpoint']=digest(out/'checkpoint.pt');atomic(out/'train.json',report);print(report['curve'][-1],flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('parent',type=Path);p.add_argument('out',type=Path);p.add_argument('--resume',action='store_true');a=p.parse_args();torch.set_num_threads(1);train(a.manifest.resolve(),a.parent.resolve(),a.out.resolve(),a.resume)
