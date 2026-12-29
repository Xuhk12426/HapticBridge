"""Direct tactile correction of the phase-sensitive acoustic teacher.

The source waveform is an auxiliary feature only. The final prediction
directly estimates the clean physical tactile fields. Full-batch L-BFGS on
the fixed calibration set tests optimization rather than another stochastic
training schedule. Research only; do not deploy any checkpoint.
"""
import argparse
from pathlib import Path
import time
import numpy as np
import torch
from torch import nn
from teacher_basic_fit import features,side_state,output,pcm,bounds,FR,CLIP,SCALE
from teacher_phase_source import PhaseTeacher,data
from semantic_render import run,PROFILE
from teacher_learning_gate import summarize
from local_guard import atomic,digest,read

class Residual(nn.Module):
    def __init__(self,dim,width=512):
        super().__init__()
        self.input=nn.Linear(dim,width)
        self.hidden=nn.Sequential(nn.SiLU(),nn.Linear(width,width),nn.SiLU(),nn.Linear(width,width),nn.SiLU())
        self.out=nn.Linear(width,36)
        nn.init.zeros_(self.out.weight);nn.init.zeros_(self.out.bias)
    def forward(self,x,base):
        h=self.input(x);return base+self.out(h+self.hidden(h))

def extract(root,ckpt):
    x,y,o,t=data(root)
    cp=torch.load(ckpt,weights_only=True,map_location='cpu')
    net=PhaseTeacher(cp['width']);net.load_state_dict(cp['model']);net.eval()
    with torch.no_grad():p=torch.cat([net(v) for v in x.split(8)]).clamp(-1,32767/32768)
    stereo=np.zeros((len(p),CLIP,2),'<i2');stereo[:,:,0]=pcm(p.numpy())
    path=root/'residual-source.pcm';ev=root/'residual-source.ev'
    stereo.tofile(path);run('semantic-observe',path,ev,PROFILE)
    q=torch.from_numpy(side_state(np.fromfile(ev,'<f8').reshape(-1,FR,128)))
    path.unlink();ev.unlink()
    q=bounds(q,o)
    inp=torch.cat((features(x,o,'magnitude'),features(p,q,'magnitude')),dim=-1)
    return inp,torch.asinh(q/SCALE),o,bounds(t,o)

def decode(z,o):
    return bounds(torch.sinh(z.clamp(0,13))*SCALE,o)

def fit(root,out,phase,steps,threads,width,paired=False,resume=None,linear=False):
    torch.set_num_threads(threads);torch.manual_seed(772048)
    x,base,o,t=extract(root,phase)
    scale=o.amax((1,2),keepdim=True).clamp_min(.00005)
    if linear:base=torch.sinh(base)*SCALE/scale
    shape=x.shape
    mask=torch.ones(shape[:2],dtype=torch.bool)
    if not paired:mask[1::2]=False
    if resume:
        cp=torch.load(resume,weights_only=True,map_location='cpu')
        mean,std=cp['mean'],cp['std']
        if cp['phase']!=digest(phase) or cp.get('linear',False)!=linear or cp['width']!=width:raise ValueError('source teacher or output parameterization changed')
    else:mean,std=x[mask].mean(0),x[mask].std(0).clamp_min(.05)
    f=(x-mean)/std
    net=Residual(shape[-1],width)
    if resume:net.load_state_dict(cp['model'])
    opt=torch.optim.LBFGS(net.parameters(),lr=.8,max_iter=5,history_size=10,line_search_fn='strong_wolfe',tolerance_grad=1e-10,tolerance_change=1e-12)
    out.mkdir(exist_ok=False,parents=True)
    oracle=summarize(read(root/'oracle.json'))
    report=dict(phase=digest(phase),linear=linear,panel=digest(root/'cases.json'),parameters=sum(p.numel() for p in net.parameters()),paired=paired,curve=[],qualified=False)
    best=(-1,-1,-1);start=time.monotonic()
    ids=torch.arange(len(x)) if paired else torch.arange(0,len(x),2)
    # Meaningful field transform, exact zeros possible. Relative error per
    # clip and active-only loss prevent loud scenes dominating quiet ones.
    target=t[ids]/scale[ids] if linear else torch.asinh(t[ids]/SCALE)
    peak=t[(ids//2)*2].amax((1,2)).clamp_min(.00005)
    weight=(t[ids]/peak[:,None,None]).sqrt()
    active=weight.sum((1,2)).clamp_min(1e-8)
    for step in range(steps+1):
        if step%5==0 or step==steps:
            with torch.no_grad():
                z=net(f,base);p=bounds((z*scale).clamp_min(0),o) if linear else decode(z,o)
                actual=output(root,p,'direct-'+out.name+'-'+str(step))
                zero=p.clone();zero[1::2]=0
                positive=output(root,zero,'direct-'+out.name+'-zero-control-'+str(step))
                score=actual if paired else positive
                key=(score['all']['strict'],score['quiet']['strict'],score['all']['relaxed'])
                row=dict(step=step,elapsed=time.monotonic()-start,renderer=actual,positive_diagnostic=positive,
                  relative_field_error=float((p[::2]-t[::2]).norm()/t[::2].norm().clamp_min(1e-9)))
                report['curve'].append(row);print(row,flush=True)
                state=dict(model=net.state_dict(),width=width,dim=shape[-1],mean=mean,std=std,phase=digest(phase),step=step,linear=linear)
                torch.save(state,out/f'step-{step:04d}.pt')
                if key>best:
                    best=key;torch.save(state,out/'best.pt');report['best']=dict(step=step,metric=key,checkpoint=digest(out/'best.pt'))
                atomic(out/'train.json',report)
                if key[0]>=oracle['all']['strict'] and key[1]>=oracle['quiet']['strict'] and key[2]>=oracle['all']['relaxed'] and (not paired or actual['all']['attenuation_db']>=6):
                    report['gate']=True;report['gate_step']=step;atomic(out/'train.json',report);break
        if step==steps:break
        def closure():
            opt.zero_grad()
            z=net(f[ids],base[ids]);p=bounds((z*scale[ids]).clamp_min(0),o[ids]) if linear else decode(z,o[ids])
            # Unclipped signed transform loss still supplies a gradient when
            # a nonlinear output or the safety cap saturates.
            el=(z-target).square().mean((1,2))
            scaled=(p-t[ids])/peak[:,None,None]
            local=(scaled.square()*weight).sum((1,2))/active
            missing=(((-scaled).clamp_min(0)).square()*weight).sum((1,2))/active
            loss=el+4*local+2*missing+scaled.square().mean((1,2))
            if linear:
                # The waveform/field transform objective can improve global
                # error while reducing strong-event amplitude. Supervise the
                # *raw linear* prediction first, at each clip's clean peak.
                # This has a nonzero gradient even outside valid bounds.
                raw=(z-target)*scale[ids]/peak[:,None,None]
                w=(t[ids]/peak[:,None,None]).sqrt()
                on=(raw.square()*w).sum((1,2))/active
                miss=(((-raw).clamp_min(0)).square()*w).sum((1,2))/active
                loss=5*on+3*miss+raw.square().mean((1,2))
            if paired:loss=loss[::2].mean()+.25*loss[1::2].mean()
            else:loss=loss.mean()
            loss.backward()
            return loss
        opt.step(closure)

def evaluate(root,cp,phase,tag,threads):
    torch.set_num_threads(threads)
    s=torch.load(cp,weights_only=True,map_location='cpu')
    if s['phase']!=digest(phase):raise ValueError('source teacher changed')
    x,b,o,t=extract(root,phase)
    model=Residual(s['dim'],s['width']);model.load_state_dict(s['model']);model.eval()
    with torch.no_grad():
        if s.get('linear'):
            scale=o.amax((1,2),keepdim=True).clamp_min(.00005)
            z=model((x-s['mean'])/s['std'],torch.sinh(b)*SCALE/scale)
            p=bounds((z*scale).clamp_min(0),o)
        else:p=decode(model((x-s['mean'])/s['std'],b),o)
    print(output(root,p,tag),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel',type=Path);p.add_argument('phase',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--steps',type=int,default=60);p.add_argument('--width',type=int,default=512);p.add_argument('--threads',type=int,default=4)
    p.add_argument('--paired',action='store_true');p.add_argument('--linear',action='store_true');p.add_argument('--resume',type=Path);p.add_argument('--evaluate',type=Path);a=p.parse_args()
    if a.evaluate:evaluate(a.panel.resolve(),a.evaluate.resolve(),a.phase.resolve(),a.out.name,a.threads)
    else:fit(a.panel.resolve(),a.out.resolve(),a.phase.resolve(),a.steps,a.threads,a.width,a.paired,a.resume,a.linear)
