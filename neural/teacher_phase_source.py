"""Offline phase-sensitive source teacher with differentiable production band
observation. Research only: output is private evidence, not listening audio.

The C# renderer, bound and strict scorer remain authoritative. The differentiable
observer reproduces the published constant-Q analysis (single grip, zero initial
filter state) and supplies energy/envelope supervision, not a fake renderer.
"""
import argparse
from pathlib import Path
import time
import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from scipy.signal import lfilter
from teacher_basic_fit import RATE,HOP,FR,CLIP,side_state,bounds,pcm,output
from semantic_render import run,PROFILE
from local_guard import atomic,digest,read

CENTERS=(82,310,1300,4800,32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000)
NFFT=512
FFT_SIZE=2**math.ceil(math.log2(CLIP*2-1))
def filter_response(dtype=torch.float32):
    h=[];imp=np.zeros(CLIP);imp[0]=1
    for i,hz in enumerate(CENTERS):
        q=1 if i<4 else 2.4
        alpha=math.sin(math.tau*hz/RATE)/(2*q);beta=2*math.cos(math.tau*hz/RATE)
        h.append(lfilter([alpha/(1+alpha),0,-alpha/(1+alpha)],[1,-beta/(1+alpha),(1-alpha)/(1+alpha)],imp))
    return torch.fft.rfft(torch.tensor(np.stack(h),dtype=dtype),n=FFT_SIZE)

def observe_levels(x,resp):
    # Exact causal linear convolution, cropped before FFT circular wrap.
    v=torch.fft.irfft(torch.fft.rfft(x,n=FFT_SIZE)[:,None]*resp[None],n=FFT_SIZE)[...,:CLIP]
    return (v.reshape(len(x),18,FR,HOP).square().sum(-1)/480+1e-20).sqrt().transpose(1,2)

def observe_rise(level):
    avg=torch.zeros_like(level[:,0]);rr=[]
    for z in level.unbind(1):
        diff=z-avg;rr.append(diff.clamp_min(0));avg=avg+torch.where(diff>0,.6,.08)*diff
    return torch.stack(rr,1)

class Residual(nn.Module):
    def __init__(self,width,dilation):
        super().__init__()
        self.conv=nn.Sequential(nn.GroupNorm(8,width),nn.Conv1d(width,width,3,padding=dilation,dilation=dilation,groups=8),nn.SiLU(),nn.Conv1d(width,width,1))
    def forward(self,x):return x+self.conv(x)

class PhaseTeacher(nn.Module):
    def __init__(self,width=384):
        super().__init__()
        self.register_buffer('win',torch.hann_window(NFFT))
        self.inp=nn.Conv1d((NFFT//2+1)*3,width,1)
        self.body=nn.Sequential(*(Residual(width,d) for d in (1,2,4,8,16,32,1,2,4)))
        self.out=nn.Conv1d(width,(NFFT//2+1)*2,1)
        nn.init.zeros_(self.out.weight);nn.init.zeros_(self.out.bias)
    def spec(self,x):
        return torch.stft(x,n_fft=NFFT,hop_length=HOP,window=self.win,return_complex=True)
    def forward(self,x):
        scale=x.square().mean(-1,keepdim=True).sqrt().clamp_min(.001)
        z=self.spec(x/scale)/math.sqrt(NFFT)
        features=torch.cat((torch.asinh(z.real),torch.asinh(z.imag),torch.log1p(z.abs())),1)
        q=self.out(self.body(self.inp(features)))
        dr,di=q.chunk(2,1)
        w=(z+torch.complex(dr,di))*math.sqrt(NFFT)
        return torch.istft(w,n_fft=NFFT,hop_length=HOP,window=self.win,length=CLIP)*scale

def data(root):
    wave=lambda name:torch.from_numpy(np.fromfile(root/(name+'.pcm'),'<i2').reshape(-1,CLIP,2)[:,:,0].astype('f')/32768)
    evidence=lambda name:torch.from_numpy(side_state(np.fromfile(root/(name+'.ev'),'<f8').reshape(-1,FR,128)))
    return wave('mixed'),wave('clean'),evidence('observed'),evidence('clean')

def renderer(root,model,x,o,tag,zero_controls=False):
    with torch.no_grad():y=torch.cat([model(a) for a in x.split(8)]).clamp(-1,32767/32768)
    if zero_controls:y[1::2]=0 # explicit oracle diagnostic, never reported as model inference
    stereo=np.zeros((len(y),CLIP,2),dtype='<i2');stereo[:,:,0]=pcm(y.numpy())
    audio=root/(tag+'-private.pcm');obs=root/(tag+'-private.ev')
    stereo.tofile(audio);run('semantic-observe',audio,obs,PROFILE)
    q=torch.from_numpy(side_state(np.fromfile(obs,'<f8').reshape(-1,FR,128)))
    s=output(root,bounds(q,o),tag)
    audio.unlink();obs.unlink()
    return s

def fit(root,out,stage,steps,threads,width,resume=None,paired=False,lr=.0007,corrective=False):
    torch.set_num_threads(threads);torch.manual_seed(772048)
    x,y,o,t=data(root);response=filter_response()
    # Use 64-bit convolution parity test against actual C# mono observer.
    with torch.no_grad():
        p=observe_levels(x.double(),filter_response(torch.float64))
        rise=observe_rise(p)
        observed=torch.cat((p,rise),-1)
        err=float((observed-o.double()).abs().max())
        if err>2e-7:raise ValueError('production observer parity failed '+str(err))
    model=PhaseTeacher(width)
    if resume:model.load_state_dict(torch.load(resume,weights_only=True,map_location='cpu')['model'])
    opt=torch.optim.Adam(model.parameters(),lr=lr)
    rng=np.random.default_rng(772048);out.mkdir(exist_ok=False,parents=True)
    target=bounds(t,o)
    report=dict(stage=stage,paired=paired,corrective=corrective,parameters=sum(p.numel() for p in model.parameters()),observer_max_abs_err=err,curve=[],parent=digest(resume) if resume else None,
        panel=digest(root/'cases.json'),qualified=False)
    start=time.monotonic();best=(-1,-1,-1);failed=[]
    for step in range(steps+1):
        if step==0 or step==steps or step%50==0:
            model.eval()
            r=renderer(root,model,x,o,'phase-'+out.name+'-'+str(step))
            positive=renderer(root,model,x,o,'phase-'+out.name+'-positive-diagnostic-'+str(step),True)
            with torch.no_grad():
                predicted=torch.cat([model(v) for v in x[::2].split(4)])
                rmserr=((predicted-y[::2]).square().mean(-1).sqrt()/y[::2].square().mean(-1).sqrt().clamp_min(.0005)).mean()
                l=observe_levels(predicted,response);tgt=t[::2,...,:18]
                relerr=((l-tgt).square().sum((1,2)).sqrt()/tgt.square().sum((1,2)).sqrt().clamp_min(.00005)).mean()
            row=dict(step=step,elapsed=time.monotonic()-start,renderer=r,zero_control_diagnostic=positive,
                positive_waveform_relative_rmse=float(rmserr),positive_band_relative_error=float(relerr))
            if corrective:
                reference=read(root/'oracle.json')['rows']
                scored=read(root/('phase-'+out.name+('-' if paired else '-positive-diagnostic-')+str(step)+'.json'))['rows']
                # Fixed controlled fixture has every case measurable. Reweight
                # only actual training misses relative to clean-informed feasibility.
                if len(reference)!=len(x)//2:raise ValueError('corrective sampling requires every case measurable')
                failed=[i for i,(a,b) in enumerate(zip(reference,scored)) if a['kept'] and not b['kept']]
                row['oracle_recoverable_training_misses']=failed
            report['curve'].append(row);print(row,flush=True)
            selected=r if paired else positive
            key=(selected['all']['strict'],selected['quiet']['strict'],selected['all']['relaxed'],r['all']['attenuation_db'])
            cp=out/f'step-{step:04d}.pt';torch.save(dict(model=model.state_dict(),optimizer=opt.state_dict(),step=step,width=width,rng=rng.bit_generator.state),cp)
            if key>best:
                best=key;torch.save(dict(model=model.state_dict(),step=step,width=width),out/'best.pt');report['best']=dict(step=step,metric=key,checkpoint=digest(out/'best.pt'))
            atomic(out/'train.json',report)
            oracle=summarize_reference(root)
            gate=key[0]>=oracle['all']['strict'] and key[1]>=oracle['quiet']['strict'] and key[2]>=oracle['all']['relaxed'] and (not paired or r['all']['attenuation_db']>=6) and positive['all']['strict']>=oracle['all']['strict']-1
            if gate:
                report['gate']=True;report['gate_step']=step;atomic(out/'train.json',report);break
            model.train()
        if step==steps:break
        if corrective and failed:
            hard=rng.choice(failed,min(2,len(failed)),replace=False)
            rest=np.setdiff1d(np.arange(len(x)//2),hard)
            ids=np.r_[hard,rng.choice(rest,4-len(hard),replace=False)]*2
        else:ids=rng.choice(len(x)//2,4,replace=False)*2
        if paired:ids=np.r_[ids,ids+1]
        p=model(x[ids])
        # Absolute targets, no gain logits, no classification/reg penalty.
        # Each physical recording contributes regardless of its strength.
        base=torch.tensor(ids//2*2)
        scale=y[base].square().mean(-1).sqrt().clamp_min(.0005)
        pscale=scale[:,None]
        waveform=((p-y[ids]).abs()/pscale).mean(-1)
        # Equal absolute source energy in phase-sensitive complex space.
        a=model.spec(p/pscale);b=model.spec(y[ids]/pscale)
        spectral=(a-b).abs().mean((1,2))/math.sqrt(NFFT)
        z=observe_levels(p,response);rise=observe_rise(z)
        pred=bounds(torch.cat((z,rise),-1),o[ids]);tr=target[ids]
        peak=target[base].amax((1,2)).clamp_min(.00005)
        # Explicit per-clip band energy and temporal structure. Note the
        # pre-guard term avoids a zero-gradient saturation in clipped fields.
        lev=(pred-tr).abs()/peak[:,None,None]
        env=(pred[...,:18].square().sum(-1)+1e-18).sqrt()
        true=(tr[...,:18].square().sum(-1)+1e-18).sqrt()
        envloss=(env-true).abs().mean(-1)/peak
        loss=waveform+.35*spectral+3*lev.mean((1,2))+1.5*envloss
        if corrective:
            # Failed strict cases have near-perfect mean waveform and band
            # error but underestimated active haptic amplitude. Concentrate
            # strictly on recovering existing clean targets. Do not boost
            # ground truth or change the safety cap.
            weight=(tr/peak[:,None,None]).clamp_min(0).sqrt()
            den=weight.sum((1,2)).clamp_min(1e-8)
            active=(lev*weight).sum((1,2))/den
            miss=(((tr-pred).clamp_min(0)/peak[:,None,None])*weight).sum((1,2))/den
            ew=(true/true.amax(-1,keepdim=True).clamp_min(.00005)).sqrt()
            temporal=((env-true).abs()*ew).sum(-1)/ew.sum(-1).clamp_min(1e-8)/peak
            # Reduced waveform fidelity weight: waveform need not sound
            # right if the actual tactile observer sees the intended effect.
            loss=.15*waveform+.05*spectral+3*lev.mean((1,2))+2*active+2*miss+2*temporal+envloss
        if paired:
            # Explicit nuisance supervision introduced only after positive
            # stage acceptance; don't allow easy zero controls to overwhelm.
            q=len(ids)//2;loss=loss[:q].mean()+.25*loss[q:].mean()
        else:loss=loss.mean()
        opt.zero_grad();loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),10,error_if_nonfinite=True)
        opt.step()
    report['checkpoint']=digest(out/'best.pt');atomic(out/'train.json',report)

def summarize_reference(root):
    from teacher_learning_gate import summarize
    return summarize(read(root/'oracle.json'))

def main():
    p=argparse.ArgumentParser();p.add_argument('panel',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--stage',type=int,required=True);p.add_argument('--steps',type=int,default=400)
    p.add_argument('--width',type=int,default=384);p.add_argument('--threads',type=int,default=4)
    p.add_argument('--resume',type=Path);p.add_argument('--paired',action='store_true');p.add_argument('--lr',type=float,default=.0007)
    p.add_argument('--evaluate',type=Path);p.add_argument('--corrective',action='store_true')
    a=p.parse_args()
    if a.evaluate:
        torch.set_num_threads(a.threads);s=torch.load(a.evaluate,weights_only=True,map_location='cpu');model=PhaseTeacher(s['width']);model.load_state_dict(s['model']);model.eval()
        x,y,o,t=data(a.panel);print(renderer(a.panel,model,x,o,a.out.name))
    else:fit(a.panel.resolve(),a.out.resolve(),a.stage,a.steps,a.threads,a.width,a.resume,a.paired,a.lr,a.corrective)
if __name__=='__main__':main()
