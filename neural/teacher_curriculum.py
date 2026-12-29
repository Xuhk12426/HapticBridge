"""Offline teacher learnability; native renderer bounds and diverse mixtures.
No deployment, model-size assumption, future-sample restriction or test tuning.
"""
import argparse, json, time, os, hashlib
from pathlib import Path
from collections import defaultdict, Counter
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from scipy.signal import butter,sosfilt
from semantic_train import corpus
from teacher_context import crop48,pcm
from semantic_render import run,PROFILE
from final_mixture_eval import assess
from teacher_learning_gate import summarize,compare
from local_guard import atomic,digest,read
import mixed as m

RATE=48000; HOP=240; FR=160; CLIP=FR*HOP; PAD=19200; LENGTH=CLIP+2*PAD
SEED=981287
DEV_GROUPS={'oculus','LibriSpeech:book:19810','holizna'}
def banks(n,nb):
    f=torch.fft.rfftfreq(n,1/RATE)
    # Linear below 220 Hz, logarithmic above; all frequencies through 24 kHz.
    edges=torch.cat((torch.linspace(0,220,8)[:-1],torch.logspace(np.log10(220),np.log10(24000),nb-5)))
    a,b,c=edges[:-2,None],edges[1:-1,None],edges[2:,None]
    q=torch.clamp(torch.minimum((f-a)/(b-a),(c-f)/(c-b)),min=0)
    return q/q.sum(-1,keepdim=True).clamp_min(1e-8)
def acoustic(x):
    """Time-centered offline magnitude and transient observations, up to Nyquist."""
    v=torch.as_tensor(x,dtype=torch.float32); parts=[]
    for n,nb in ((2048,100),(512,48)):
        z=torch.stft(v,n_fft=n,hop_length=HOP,window=torch.hann_window(n),return_complex=True)
        p=(z.abs()/n).square()
        e=torch.sqrt(torch.einsum('bfk,cf->bkc',p,banks(n,nb))+1e-12)
        g=torch.log1p(e*2500)
        parts.extend((g,g-F.pad(g[:,:-1],(0,0,1,0))))
    return torch.cat(parts,-1)[:,:LENGTH//HOP].contiguous()
def bounds(t,o):
    """Mirror C# per-grip hard level cap; rise is bounded by predicted level,
    NOT by mixture rise: an impact may occur under a sustained loud bed."""
    tl,tf=t.chunk(2,-1);ol,_=o.chunk(2,-1)
    level=torch.minimum(tl,ol)
    rise=torch.minimum(tf*level/tl.clamp_min(1e-12),level)
    return torch.cat((level,rise),-1)
def decode(logits,o):
    energy,_=o.chunk(2,-1); lp,rp=logits.chunk(2,-1)
    p=energy*lp.sigmoid()
    return torch.cat((p,p*rp.sigmoid()),-1)

class Residual(nn.Module):
    def __init__(self,w,d):
        super().__init__()
        self.conv=nn.Sequential(nn.GroupNorm(8,w),nn.Conv1d(w,w,3,padding=d,dilation=d,groups=8),nn.SiLU(),nn.Conv1d(w,w,1))
    def forward(self,x):return x+self.conv(x)
class Direct(nn.Module):
    def __init__(self,dim=296,width=160):
        super().__init__()
        self.inp=nn.Conv1d(dim,width,1)
        self.layers=nn.Sequential(*(Residual(width,d) for d in (1,2,4,8,16,32,1,2,4)))
        self.head=nn.Sequential(nn.Conv1d(width+72,width,1),nn.SiLU(),nn.Conv1d(width,36,1))
        self.role=nn.Conv1d(width,3,1)
    def logits(self,x,o):
        h=self.layers(self.inp(x.transpose(1,2)))
        start=(h.shape[-1]-FR)//2
        h=h[...,start:start+FR]
        v=torch.log1p(o*2000)/5
        dv=v-F.pad(v[:,:-1],(0,0,1,0))
        q=self.head(torch.cat((h,v.transpose(1,2),dv.transpose(1,2)),1)).transpose(1,2)
        return q,self.role(h).transpose(1,2)
    def forward(self,x,o):
        q,r=self.logits(x,o);return decode(q,o),r

def objective(p,t,o,neg=None,null_o=None,phase=2):
    # Give each recording and each active frame a fair relative penalty.
    t=bounds(t,o); mask=t>torch.maximum(t.amax((1,2),keepdim=True)*.025,torch.full_like(t,.00003))
    scale=t.square().mean((1,2),keepdim=True).sqrt().clamp_min(.00008)
    err=(p-t).abs()
    active=((err/(t+scale*.10))*mask).sum((1,2))/mask.sum((1,2)).clamp_min(1)
    miss=((t-p).clamp_min(0)/(t+scale*.10)*mask).sum((1,2))/mask.sum((1,2)).clamp_min(1)
    energy=(err/scale).mean((1,2))
    pl=p[...,:18].square().sum(-1).add(1e-12).sqrt()
    tl=t[...,:18].square().sum(-1).add(1e-12).sqrt()
    # Normalized temporal envelope, derivative; active onset and quiet events
    # cannot be rewarded via global attenuation or mean power alone.
    e=(pl-tl).abs().mean(-1)/tl.mean(-1).clamp_min(.00008)
    lag=((pl[:,1:]-pl[:,:-1])-(tl[:,1:]-tl[:,:-1])).abs().mean(-1)/tl.mean(-1).clamp_min(.00008)
    loss=(.8*active+1.2*miss+.6*energy+.6*e+.2*lag).mean()
    if neg is not None:
        negscale=null_o.square().mean((1,2),keepdim=True).sqrt().clamp_min(.00008)
        suppression=(neg/negscale).mean()
        contrast=((p-neg-t).abs()/scale).mean()
        loss+=([.08,.20,.35][phase]*suppression+.5*contrast)
    return loss
def logit_loss(q,t,o,negative=False):
    """Direct supervision of bounded gain and independent rise targets.
    Unlike L1 on a sigmoid output, a wrongly silent logit still gets a
    gradient. Positive and inactive fields are normalized separately."""
    t=bounds(t,o)
    tl,tr=t.chunk(2,-1);ol,_=o.chunk(2,-1);ql,qr=q.chunk(2,-1)
    support=ol>2e-6
    active=tl>torch.maximum(tl.amax((1,2),keepdim=True)*.015,torch.full_like(tl,2e-5))
    g=(tl/ol.clamp_min(1e-9)).clamp(.0002,.9998)
    r=(tr/tl.clamp_min(1e-9)).clamp(.0002,.9998)
    gl=F.smooth_l1_loss(ql,torch.logit(g),reduction='none')
    rl=F.smooth_l1_loss(qr,torch.logit(r),reduction='none')
    def avg(v,mask):return ((v*mask).sum((1,2))/mask.sum((1,2)).clamp_min(1)).mean()
    # A positive target must never vanish to make many zero bins easier.
    # The control loss is added separately at an explicit curriculum weight.
    if negative:return avg(gl,support)
    pos=avg(gl,active&support)+.35*avg(rl,active)
    inactive=avg(gl,(~active)&support)
    pred=decode(q,o);p=pred[...,:18]
    scale=tl.amax((1,2),keepdim=True).clamp_min(.00005)
    envelope=(torch.log1p(p/scale*10)-torch.log1p(tl/scale*10)).abs()
    return pos+.25*inactive+.6*avg(envelope,active)+.15*avg(envelope,~active)

def absolute_decode(q,o):
    """Absolute physical evidence instead of an ill-conditioned tiny mask."""
    level,rise=(q-5).clamp(-14,0).exp().chunk(2,-1)
    ol,_=o.chunk(2,-1)
    level=torch.minimum(level,ol);rise=torch.minimum(rise,level)
    return torch.cat((level,rise),-1)

class Absolute(Direct):
    def forward(self,x,o):
        q,r=self.logits(x,o);return absolute_decode(q,o),r

def absolute_loss(q,t,o,negative=False):
    t=bounds(t,o);support=torch.cat((o[...,:18]>2e-6,o[...,:18]>2e-6),-1)
    peak=t.amax((1,2),keepdim=True).clamp_min(5e-5)
    # Regress clean evidence amplitudes in log space. Log targets remain
    # finite for silence. No sigmoid dead gradients or dependence on mixed flux.
    target=torch.log(t.clamp_min(1e-6))+5
    err=F.smooth_l1_loss(q,target,reduction='none')
    weight=(t/peak).sqrt()
    def avg(v,w):return ((v*w).sum((1,2))/w.sum((1,2)).clamp_min(1e-8)).mean()
    if negative:return avg(err,support.float())
    # Weight fields by physical intensity and preserve event level before
    # tackling silent bins. Peak-relative amplitude error and envelope avoid
    # many negligible bins outvoting the strong physical transient.
    active=t>peak*.015
    p=absolute_decode(q,o);ratio=(p-t)/peak
    pl=p[...,:18].square().sum(-1).add(1e-12).sqrt()
    tl=t[...,:18].square().sum(-1).add(1e-12).sqrt()
    envelope=(pl-tl).abs()/tl.amax(-1,keepdim=True).clamp_min(5e-5)
    envweight=(tl/tl.amax(-1,keepdim=True).clamp_min(5e-5)).sqrt()
    el=(envelope*envweight).sum(-1)/envweight.sum(-1).clamp_min(1e-8)
    return avg(err,weight*support)+.08*avg(err,(~active&support).float())+2*avg(ratio.abs(),weight)+1.2*avg((-ratio).clamp_min(0),weight)+2*el.mean()

def paired_retention(p,n,t,o):
    t=bounds(t,o)
    peak=t.amax((1,2),keepdim=True).clamp_min(.00005)
    w=(t/peak).sqrt()
    # Deliberately penalize quiet event missingness even when the control
    # is also silent, rather than rewarding removal of all physical energy.
    missing=(t-(p-n)).clamp_min(0)/peak
    return ((missing*w).sum((1,2))/w.sum((1,2)).clamp_min(1e-8)).mean()

def roles(t,bg_roles):
    return torch.cat(((t[...,:18].amax(-1,keepdim=True)>torch.maximum(t[...,:18].amax((1,2),keepdim=True)*.025,torch.full_like(t[...,:1],.00003))).float(),
        bg_roles[:,None,:].expand(-1,FR,-1)),dim=-1)

class Mixer:
    def __init__(self,rows,seed):
        self.rng=np.random.default_rng(seed);self.groups=defaultdict(lambda:defaultdict(list));self.use=Counter()
        for r in rows:self.groups[r['label']][r['source']].append(r)
    def choose(self,role):
        # domain balance first, then stratified rotated source use.
        pool=list(self.groups[role].values())
        group=pool[self.rng.integers(len(pool))]
        candidates=self.rng.choice(len(group),min(8,len(group)),replace=False)
        row=min((group[i] for i in candidates),key=lambda r:self.use[r['sha256']])
        self.use[row['sha256']]+=1;return row
    def one(self,stage):
        g=self.rng; src={}; a={r:np.zeros(LENGTH,np.float32) for r in ('physical','dialogue','music')}
        # Stage 0: one weak nuisance; stage 1: varied one/two; stage 2: difficult same side.
        mode=int(g.integers(0,4))
        wanted=('physical','dialogue') if mode==0 else ('physical','music') if mode==1 else ('physical','dialogue','music')
        if stage==0 and mode>=2:wanted=('physical',)
        if stage==1 and mode==3:wanted=('physical',)
        # Class-independent filter for some genuinely overlapping bands.
        filt=sosfilt; sos=butter(3,[250,2500],btype='bandpass',fs=RATE,output='sos') if g.random()<.28 else None
        for r in wanted:
            row=self.choose(r);src[r]=row['sha256']
            n=int(g.integers(6000,27001)) if r=='physical' else LENGTH
            start=PAD+int(g.integers(0,CLIP-n+1)) if r=='physical' else 0
            if r!='physical' and g.random()<.25:
                n=int(g.integers(12000,LENGTH+1)); start=int(g.integers(0,LENGTH-n+1))
            u=crop48(row,n,g)
            if sos is not None:u=filt(sos,u).astype('f')
            rms=float(np.sqrt(np.mean(u*u)))
            if rms<1e-6:
                u=crop48(row,n,g);rms=float(np.sqrt(np.mean(u*u)))
            if rms<1e-6:raise ValueError('silent asset '+row['sha256'])
            u=u/rms
            if r=='physical':
                target_rms=float(np.exp(g.uniform(np.log(.012),np.log(.065))))
                if stage==2 and g.random()<.55:target_rms*=float(g.uniform(.1,.35))
            else:
                ranges=[(.003,.018),(.012,.045),(.025,.075)]
                target_rms=float(g.uniform(*ranges[stage]))
            a[r][start:start+n]=u*target_rms
        f=a['physical']; b=a['dialogue']+a['music']; x=f+b
        gain=min(1.,.94/max(.001,float(max(abs(x).max(),abs(f).max(),abs(b).max()))))
        # Quantize once on the exact waveforms passed to production observation.
        return [pcm(k*gain) for k in (x,b,f)],dict(stage=stage,sources=src,band='common' if sos is not None else 'varied',level=.1 if np.linalg.norm(f)<.35*np.linalg.norm(b) else .5,roles=[int(r in wanted) for r in ('dialogue','music')])
def observe(folder,waves,tag):
    stereo=np.zeros((len(waves),CLIP,2),dtype='<i2');stereo[:,:,0]=waves[:,PAD:PAD+CLIP]
    path=folder/(tag+'.pcm');ev=folder/(tag+'.ev')
    stereo.tofile(path);run('semantic-observe',path,ev,PROFILE)
    e=np.fromfile(ev,'<f8').reshape(len(waves),FR,128)
    path.unlink();ev.unlink()
    return m.side_state(e,0)
def cache(root,out,count,devcount,threads):
    torch.set_num_threads(threads);out.mkdir(exist_ok=False)
    rows=[r for r in corpus(root) if r['split']=='train'];report=dict(dev_groups=sorted(DEV_GROUPS),manifest=digest(root/'manifest.jsonl'),seed=SEED,counts={},records={})
    for split,total,seed in [('train',count,SEED),('validation',devcount,SEED+7)]:
        maker=Mixer([r for r in rows if (r['group'] in DEV_GROUPS)==(split=='validation')],seed);meta=[]
        for chunk,start in enumerate(range(0,total,64)):
            items=[maker.one(min(2,(3*i)//total) if split=='train' else 2) for i in range(start,min(total,start+64))]
            waves=np.stack([k for k,_ in items]);meta.extend(v for _,v in items)
            x,b,t=waves.transpose(1,0,2)
            with torch.no_grad():
                mx=acoustic(x.astype('f')/32768).half();bg=acoustic(b.astype('f')/32768).half()
            o=observe(out,x,'x');bo=observe(out,b,'b');y=observe(out,t,'y')
            # Keep compact cache of features, not raw copyrighted media.
            np.savez(out/f'{split}-{chunk:03d}.npz',x=mx.numpy(),b=bg.numpy(),o=o,no=bo,y=y,stage=np.array([v['stage'] for _,v in items]),role=np.array([v['roles'] for _,v in items],np.float32))
            if split=='validation':
                # Hold out complete paired scenes for real renderer scores.
                for name,v in [('mixed',np.stack((x,b),1)),('clean',np.stack((t,np.zeros_like(t)),1))]:
                    audio=np.zeros((2*len(x),CLIP,2),dtype='<i2');audio[:,:,0]=v.reshape(-1,LENGTH)[:,PAD:PAD+CLIP]
                    with (out/(name+'.pcm')).open('ab') as f:audio.tofile(f)
                cases=[dict(side=0,level=v['level'],band=v['band'],effect=v['sources']['physical'],speech=v['sources'].get('dialogue',''),music=v['sources'].get('music','')) for ti,(_,v) in zip(t,items)]
                report.setdefault('dev_cases',[]).extend(cases)
            print(split,min(total,start+64),'/',total,'sources',len(maker.use),flush=True)
        report['counts'][split]=dict(scenes=total,unique_sources=len(maker.use),sources=dict(maker.use))
        report['records'][split]=meta
        atomic(out/'cache.json',report)
    atomic(out/'cases.json',dict(seed=SEED,manifest=report['manifest'],cases=report['dev_cases'],mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm')))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:run('semantic-reference',out/(src+'.pcm'),out/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:run('semantic-observe',out/(src+'.pcm'),out/(dst+'.ev'),PROFILE)
    run('semantic-render',out/'clean.ev',out/'observed.ev',out/'oracle.raw',PROFILE)
    for tag in ('v2','oracle'):atomic(out/(tag+'.json'),assess(out,out/(tag+'.raw')))
    print('CACHE COMPLETE',flush=True)
def load_cache(root,split):
    # 2k scenes ~500 MB RAM; feature FP16 stored, only batches converted FP32.
    parts=[dict(np.load(f)) for f in sorted(root.glob(split+'-*.npz'))]
    return {k:torch.from_numpy(np.concatenate([a[k] for a in parts])) for k in parts[0]}
def output_render(root,p,n,tag):
    o=np.fromfile(root/'observed.ev','<f8').reshape(-1,FR,128);out=o.copy()
    a=torch.stack((p,n),1).reshape(-1,FR,36).detach().cpu().numpy()
    levels,rise=np.split(a,2,-1);q=m.bands(out);q[...,0]=levels;q[...,1]=0;q[...,2]=rise;q[...,3]=0;q[...,6]=rise
    ev=root/(tag+'.ev');raw=root/(tag+'.raw');out.tofile(ev)
    run('semantic-render',ev,root/'observed.ev',raw,PROFILE)
    r=assess(root,raw);atomic(root/(tag+'.json'),r)
    ev.unlink();raw.unlink()
    return summarize(r)
@torch.no_grad()
def predictions(net,d,batch=16):
    pp=[];nnn=[]
    for i in range(0,len(d['x']),batch):
        p,_=net(d['x'][i:i+batch].float(),d['o'][i:i+batch]);n,_=net(d['b'][i:i+batch].float(),d['no'][i:i+batch]);pp.append(p);nnn.append(n)
    return torch.cat(pp),torch.cat(nnn)
def fit(root,out,steps,threads,width=160,resume=None,stop_at=None,balanced_roles=False):
    torch.set_num_threads(threads);torch.manual_seed(SEED)
    rng=np.random.default_rng(SEED);out.mkdir(exist_ok=False)
    d=load_cache(root,'train');v=load_cache(root,'validation')
    net=Absolute(d['x'].shape[-1],width);opt=torch.optim.AdamW(net.parameters(),lr=.001)
    first=0
    if resume:
        state=torch.load(resume,weights_only=True,map_location='cpu')
        if state['dim']!=d['x'].shape[-1] or state['width']!=width:raise ValueError('checkpoint mismatch')
        net.load_state_dict(state['model']);opt.load_state_dict(state['optimizer']);rng.bit_generator.state=state['rng'];first=state['step']
        if first>=steps:raise ValueError('no remaining updates')
        for group in opt.param_groups:group['lr']=.00055
    report=dict(strategy='balanced physical role ranking and absolute paired fields' if balanced_roles else 'absolute fields; explicit paired nuisance and physical contrast' if resume else 'absolute-log-energy + weighted physical miss + paired retention; independent rise',parent=digest(resume) if resume else None,first=first,cache=digest(root/'cache.json'),parameters=sum(p.numel() for p in net.parameters()),steps=steps,curve=[],qualified=False,threads=threads)
    end=min(steps,stop_at) if stop_at is not None else steps
    if end<first:raise ValueError('stop before resume')
    for step in range(first,end+1):
        stage=min(2,3*step//max(1,1800 if balanced_roles else steps))
        if step==first or step==end or step%200==0:
            net.eval();p,n=predictions(net,v);metric=output_render(root,p,n,'curriculum-'+str(step))
            with torch.no_grad():
                ids=torch.tensor(np.concatenate([np.flatnonzero(d['stage'].numpy()==k)[:16] for k in range(3)]))
                q,_=net.logits(d['x'][ids].float(),d['o'][ids]);train_loss=float(absolute_loss(q,d['y'][ids],d['o'][ids]))
            row=dict(step=step,stage=stage,train_loss=train_loss,validation=metric);report['curve'].append(row)
            print(row,flush=True);net.train()
            tmp=out/'decoder.new';torch.save(dict(model=net.state_dict(),optimizer=opt.state_dict(),step=step,rng=rng.bit_generator.state,dim=d['x'].shape[-1],width=width),tmp);tmp.replace(out/'decoder.pt')
            report['checkpoint']=digest(out/'decoder.pt')
            if resume:
                import shutil
                shutil.copyfile(out/'decoder.pt',out/f'step-{step:04d}.pt')
            atomic(out/'train.json',report)
        if step==end:break
        # 65% current difficulty, rest prior easier cases; avoid forgetting.
        cur=np.flatnonzero(d['stage'].numpy()==stage);pre=np.flatnonzero(d['stage'].numpy()<=stage)
        ids=np.r_[rng.choice(cur,10),rng.choice(pre,6)]
        x,b,o,no,y,r=[d[k][ids] for k in ('x','b','o','no','y','role')]
        q,logit=net.logits(x.float(),o);nq,nlogit=net.logits(b.float(),no)
        p=absolute_decode(q,o);n=absolute_decode(nq,no)
        label=roles(y,r);null=label.clone();null[...,0]=0
        loss=absolute_loss(q,y,o)+[.015,.04,.10][stage]*absolute_loss(nq,torch.zeros_like(y),no,True)+.6*paired_retention(p,n,y,o)+.08*(F.binary_cross_entropy_with_logits(logit,label)+F.binary_cross_entropy_with_logits(nlogit,null))
        if resume:
            t=bounds(y,o);peak=t.amax((1,2),keepdim=True).clamp_min(.00005);w=(t/peak).sqrt()
            noise=(n/peak*w).sum((1,2))/w.sum((1,2)).clamp_min(1e-8)
            loss=absolute_loss(q,y,o)+[.03,.10,.18][stage]*absolute_loss(nq,torch.zeros_like(y),no,True)+[.6,1.2,2.0][stage]*paired_retention(p,n,y,o)+[.05,.15,.35][stage]*noise.mean()
            # Clip-level nuisance roles are not frame annotations.
            loss+=.08*(F.binary_cross_entropy_with_logits(logit[...,:1],label[...,:1])+F.binary_cross_entropy_with_logits(nlogit[...,:1],null[...,:1]))
            loss+=.04*(F.binary_cross_entropy_with_logits(logit[...,1:].amax(1),r)+F.binary_cross_entropy_with_logits(nlogit[...,1:].amax(1),r))
        if balanced_roles:
            # Rebalance each clip rather than letting inactive bins dominate;
            # matched semantic ranking gives a gradient even when the
            # predicted tactile field is almost zero.
            a=label[...,:1];l=logit[...,:1];nl=nlogit[...,:1]
            def masked(v,m):return ((v*m).sum((1,2))/m.sum((1,2)).clamp_min(1)).mean()
            positive=masked(F.softplus(-l),a);inactive=masked(F.softplus(l),1-a)
            null=F.softplus(nl).mean();ranking=masked(F.softplus(1-(l-nl)),a)
            loss=absolute_loss(q,y,o)+.08*absolute_loss(nq,torch.zeros_like(y),no,True)+1.4*paired_retention(p,n,y,o)+.12*noise.mean()
            loss+=.7*positive+.2*inactive+.35*null+.75*ranking
            loss+=.04*(F.binary_cross_entropy_with_logits(logit[...,1:].amax(1),r)+F.binary_cross_entropy_with_logits(nlogit[...,1:].amax(1),r))
        opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),3,error_if_nonfinite=True);opt.step()
def evaluate(root,out,tag,threads):
    torch.set_num_threads(threads);state=torch.load(out/'decoder.pt',weights_only=True,map_location='cpu')
    net=Absolute(state['dim'],state['width']).eval();net.load_state_dict(state['model'])
    if digest(root/'context.pcm')!=read(root/'cases.json')['context']:raise ValueError('locked context changed')
    data=np.fromfile(root/'context.pcm','<i2').reshape(-1,144000,2)
    center=int(read(root/'cases.json')['center']);half=PAD;data=data[:,center-half:center+CLIP+half]
    obs=np.fromfile(root/'observed.ev','<f8').reshape(len(data),FR,128)
    e=obs.copy();q=m.bands(e)
    with torch.no_grad():
        for side in (0,1):
            for i in range(0,len(data),16):
                z=acoustic(data[i:i+16,:,side].astype('f')/32768)
                o=torch.from_numpy(m.side_state(obs[i:i+16],side));p,_=net(z,o)
                a,b=np.split(p.numpy(),2,-1);q[i:i+16,...,side]=a;q[i:i+16,...,side+2]=b
    q[...,6]=np.hypot(q[...,2],q[...,3]);ev=root/(tag+'.ev');raw=root/(tag+'.raw');e.tofile(ev)
    run('semantic-render',ev,root/'observed.ev',raw,PROFILE)
    r=assess(root,raw);atomic(root/(tag+'.json'),r);print(summarize(r),flush=True)
    ev.unlink();raw.unlink()
def freeze_final(root,out,exclude_files,count=16,groups=('openttd-opensfx',)):
    """Locked original validation families, neither training nor dev groups.
    New physical IDs not present in either earlier contextual panel."""
    from teacher_context import LEN as LONG,CENTER,peak
    rng=np.random.default_rng(SEED+99)
    rows=[r for r in corpus(root) if r['split']=='validation']
    excluded={v['effect'] for f in exclude_files for v in read(f)['cases']}
    physical=sorted([r for r in rows if r['label']=='physical' and r['group'] in groups and r['sha256'] not in excluded],key=lambda r:r['sha256'])
    speech=[r for r in rows if r['label']=='dialogue'];music=[r for r in rows if r['label']=='music' and r['duration']>=3.]
    if len(physical)<count:raise ValueError('insufficient fresh effects')
    out.mkdir(exist_ok=False)
    cases=[];long=[];short=[];clean=[]
    for i,j in enumerate(rng.choice(len(physical),count,replace=False)):
        r=physical[j];d=speech[rng.integers(len(speech))];m=music[rng.integers(len(music))]
        for level in (.5,.1):
            for band in ('common','varied'):
                n=int(rng.integers(9600,18001));start=CENTER+int(rng.integers(2400,CLIP-n-1200))
                f=np.zeros(LONG,dtype='f');a=crop48(r,n,rng)
                dx=crop48(d,LONG,rng);mx=crop48(m,LONG,rng)
                if np.sqrt(np.mean(dx[CENTER:CENTER+CLIP]**2))<1e-5:dx=np.roll(dx,CENTER)
                if band=='common':
                    sos=butter(4,[250,2500],btype='bandpass',fs=RATE,output='sos')
                    a,dx,mx=[sosfilt(sos,v).astype('f') for v in (a,dx,mx)]
                if min(np.std(a),np.std(dx[CENTER:CENTER+CLIP]),np.std(mx))<1e-6:continue
                f[start:start+n]=peak(a,.08*level);bg=peak(dx,.04)+peak(mx,.04)
                gain=min(1.,.94/max(.0001,float(max(abs(f+bg).max(),abs(bg).max(),abs(f).max()))))
                side=i%2
                def stereo(w):
                    x=np.zeros((LONG,2),dtype='f');x[:,side]=w*gain;return pcm(x)
                a,b,t=map(stereo,(f+bg,bg,f))
                long.extend((a,b));short.extend((a[CENTER:CENTER+CLIP],b[CENTER:CENTER+CLIP]));clean.extend((t[CENTER:CENTER+CLIP],np.zeros((CLIP,2),'<i2')))
                cases.append(dict(side=side,level=level,band=band,effect=r['sha256'],speech=d['sha256'],music=m['sha256'],onset_sample=start-CENTER))
    for name,x in [('context',long),('mixed',short),('clean',clean)]:np.stack(x).tofile(out/(name+'.pcm'))
    atomic(out/'cases.json',dict(seed=SEED+99,manifest=digest(root/'manifest.jsonl'),cases=cases,mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),context=digest(out/'context.pcm'),center=CENTER))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:run('semantic-reference',out/(src+'.pcm'),out/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:run('semantic-observe',out/(src+'.pcm'),out/(dst+'.ev'),PROFILE)
    run('semantic-render',out/'clean.ev',out/'observed.ev',out/'oracle.raw',PROFILE)
    for tag in ('v2','oracle'):atomic(out/(tag+'.json'),assess(out,out/(tag+'.raw')))
    print('frozen',len(cases),'independent paired scenes',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    a=s.add_parser('cache');a.add_argument('root',type=Path);a.add_argument('out',type=Path);a.add_argument('--count',type=int,default=2048);a.add_argument('--devcount',type=int,default=96);a.add_argument('--threads',type=int,default=4)
    a=s.add_parser('fit');a.add_argument('root',type=Path);a.add_argument('out',type=Path);a.add_argument('--steps',type=int,default=1600);a.add_argument('--threads',type=int,default=4);a.add_argument('--width',type=int,default=160);a.add_argument('--resume',type=Path);a.add_argument('--stop-at',type=int);a.add_argument('--balanced-roles',action='store_true')
    a=s.add_parser('evaluate');a.add_argument('root',type=Path);a.add_argument('out',type=Path);a.add_argument('--tag',default='curriculum');a.add_argument('--threads',type=int,default=4)
    a=s.add_parser('freeze');a.add_argument('root',type=Path);a.add_argument('out',type=Path);a.add_argument('exclude',type=Path,nargs='+');a.add_argument('--count',type=int,default=16);a.add_argument('--groups',nargs='+',default=['openttd-opensfx'])
    a=p.parse_args()
    if a.action=='freeze':freeze_final(a.root.resolve(),a.out.resolve(),a.exclude,a.count,a.groups)
    elif a.action=='cache':cache(a.root.resolve(),a.out.resolve(),a.count,a.devcount,a.threads)
    elif a.action=='fit':fit(a.root.resolve(),a.out.resolve(),a.steps,a.threads,a.width,a.resume,a.stop_at,a.balanced_roles)
    else:evaluate(a.root.resolve(),a.out.resolve(),a.tag,a.threads)
