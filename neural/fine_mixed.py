"""Independent narrow-spectrum innovation ablation for source-conditioned tactile
learning. Bounded developmental, no activation. Preserves the causal features
and full V2 evidence, adds finer spectral residuals, not a larger network.
"""
import argparse, hashlib, json, os, time
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np, torch
from torch import nn
from torch.nn import functional as F
import mixed as m
from mixed_continue import checked,triples,AUDIT
from local_guard import atomic,digest

SEED=58723;STEPS=1000
BASE=m.encode
FREQ=np.fft.rfftfreq(512,1/m.RATE)
EDGES=np.geomspace(125,7900,34)
BANK=np.stack([np.maximum(0,np.minimum((FREQ-a)/(b-a),(c-FREQ)/(c-b))) for a,b,c in zip(EDGES,EDGES[1:],EDGES[2:])])
# Low-frequency narrow triangular bands may be empty at 31.25Hz FFT spacing.
# Use the nearest bin only there rather than silently produce a zero feature.
for i in range(len(BANK)):
    if BANK[i].sum()==0:BANK[i,np.argmin(np.abs(FREQ-EDGES[i+1]))]=1
BANK/=BANK.sum(1,keepdims=True)

def encode(x,state):
    base=BASE(x,state)
    win=np.lib.stride_tricks.sliding_window_view(np.pad(x,(320,0)),400)[::80]
    spec=np.abs(np.fft.rfft(win*np.hanning(400),512,axis=1))**2
    log=np.log1p(np.sqrt(spec@BANK.T))
    prior=np.vstack((np.zeros((1,32)),np.cumsum(log,axis=0)))
    ix=np.arange(len(log));hist=(prior[ix]-prior[np.maximum(0,ix-12)])/np.maximum(1,np.minimum(12,ix))[:,None]
    return np.column_stack([base,log/5,np.clip(log-hist,-4,4)/4]).astype('float32')

class Fine(nn.Module):
    def __init__(self):
        super().__init__()
        self.body=nn.Sequential(nn.Conv1d(179,46,1),*(m.Block(46,d) for d in (1,2,4,8,16)))
        self.role=nn.Conv1d(46,3,1)
        self.fields=nn.Sequential(nn.Conv1d(49,40,1),nn.SiLU(),nn.Conv1d(40,36,1))
    def forward(self,a,o):
        h=self.body(a.transpose(1,2)); logits=self.role(h)
        level,rise=self.fields(torch.cat((h,logits.sigmoid()),1)).transpose(1,2).chunk(2,-1)
        role=logits.transpose(1,2);energy,flux=o.chunk(2,-1)
        physical=energy*torch.sigmoid(level+role[...,:1])
        attack=physical*torch.sigmoid(rise+torch.logit(((flux+1e-5)/(energy+2e-5)).clamp(.04,.96)))
        return role,torch.cat((physical,attack),-1)

def relative_event_loss(out,clean):
    # Normalize every physical event by its own clean peak, not by the
    # nuisance-dominated mixed energy. This makes quiet events contribute.
    # Loss uses only clean supervision in training, not inference.
    peak=clean.amax((1,2),keepdim=True).clamp_min(.0003)
    active=(clean.amax(-1,keepdim=True)>.02*peak)
    e=(out-clean).abs()/peak
    w=active.float()
    return (e*w).sum((1,2))/(w.sum((1,2))*e.shape[-1]).clamp_min(1)

def train(manifest,out):
    rows=checked(manifest)
    torch.manual_seed(SEED);rng=np.random.default_rng(SEED)
    m.encode=encode
    out.mkdir(exist_ok=False)
    start=time.monotonic()
    with TemporaryDirectory(dir=out) as scratch:
        data,used=triples(rows,rng,Path(scratch))
    net=Fine();opt=torch.optim.AdamW(net.parameters(),lr=.0012)
    report=dict(audit=AUDIT,seed=SEED,parameters=sum(p.numel() for p in net.parameters()),steps=STEPS,curve=[],qualified=False)
    for step in range(1,STEPS+1):
        ix=rng.choice(data[0].shape[1],12,replace=False)
        a,o,y=[v[:,ix].flatten(0,1) for v in data]
        _,fx,bg=o.chunk(3); target=torch.cat((fx,fx,torch.zeros_like(bg)))
        if step<=250:
            a,o,y,target=[v.chunk(3)[1:] for v in (a,o,y,target)]
            a,o,y,target=[torch.cat(v) for v in (a,o,y,target)]
            logits,p=net(a,o);solo,null=p.chunk(2)
            task,_=m.objective(logits,p,o,target,y)
            anchor=relative_event_loss(solo,fx).mean()
            contrast=anchor*0
        else:
            logits,p=net(a,o);mix,solo,null=p.chunk(3)
            task,_=m.objective(logits,p,o,target,y)
            anchor=relative_event_loss(solo,fx).mean()
            contrast=relative_event_loss(mix-null,fx).mean()
        loss=task+2*anchor+2*contrast
        opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),2,error_if_nonfinite=True);opt.step()
        if step in (1,100,250,500,750,STEPS):
            report['curve'].append(dict(step=step,loss=float(loss.detach()),anchor=float(anchor.detach()),contrast=float(contrast.detach()),seconds=time.monotonic()-start))
            temp=out/'checkpoint.new'
            with temp.open('wb') as f:
                torch.save(dict(net=net.state_dict(),optimizer=opt.state_dict(),audit=AUDIT,step=step,rng=rng.bit_generator.state),f);f.flush();os.fsync(f.fileno())
            temp.replace(out/'checkpoint.pt')
            report['checkpoint']=digest(out/'checkpoint.pt');atomic(out/'train.json',report);print(report['curve'][-1],flush=True)

def infer(folder,out,tag):
    cp=out/'checkpoint.pt';state=torch.load(cp,weights_only=True,map_location='cpu')
    if state['audit']!=AUDIT or digest(cp)!=m.read(out/'train.json')['checkpoint']:raise ValueError('checkpoint corrupted')
    net=Fine().eval();net.load_state_dict(state['net'])
    m.encode=encode
    obs=np.fromfile(folder/'observed.ev','<f8').reshape(-1,m.FRAMES,128)
    audio=np.fromfile(folder/'mixed.pcm','<i2').reshape(len(obs),3*m.N,2)
    direct=[]
    for i in range(0,len(obs),24):direct.append(m.infer(net,audio[i:i+24],obs[i:i+24])[1])
    e=folder/(tag+'.ev');raw=folder/(tag+'.raw');np.concatenate(direct).tofile(e)
    m.lab.run('semantic-render',e,folder/'observed.ev',raw,m.lab.PROFILE)
    from final_mixture_eval import assess
    result=assess(folder,raw);result['checkpoint']=digest(cp)
    atomic(folder/(tag+'.json'),result);print(result['summary'],flush=True)

def isolated(base,out):
    cp=out/'checkpoint.pt';state=torch.load(cp,weights_only=True,map_location='cpu')
    if state['audit']!=AUDIT or digest(cp)!=m.read(out/'train.json')['checkpoint']:raise ValueError('checkpoint changed')
    net=Fine().eval();net.load_state_dict(state['net']);m.encode=encode
    val=[(r,m.decode(r)) for r in m.sources(base) if r['split']=='validation']
    result=dict(checkpoint=digest(cp),qualified=False)
    with TemporaryDirectory(dir=out) as scratch:
        for panel,scale,name in [('matched',1.,'normal'),('matched',.1,'quiet'),('varied',1.,'varied')]:
            result[name]=m.isolated(net,val,panel,scale,Path(scratch))
            print(name,{k:v['summary'] for k,v in result[name]['reports'].items()},flush=True)
            atomic(out/'isolated.json',result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('train','infer','isolated'));p.add_argument('path',type=Path);p.add_argument('out',type=Path);p.add_argument('--tag',default='fine-direct');a=p.parse_args()
    torch.set_num_threads(1)
    if a.action=='train':train(a.path.resolve(),a.out.resolve())
    elif a.action=='infer':infer(a.path.resolve(),a.out.resolve(),a.tag)
    else:isolated(a.path.resolve(),a.out.resolve())
