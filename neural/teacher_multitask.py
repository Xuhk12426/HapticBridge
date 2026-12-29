"""Rich clean-spectrum and nuisance supervision for direct tactile estimation.
Full-waveform fidelity is not optimized. Both spectral heads are private
latent targets; actual device output still comes from bounded tactile ABI.
"""
import argparse,time,os,shutil
from pathlib import Path
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
from teacher_curriculum import (Mixer,DEV_GROUPS,SEED,FR,CLIP,PAD,LENGTH,acoustic,
                                  Absolute,absolute_decode,absolute_loss,paired_retention,roles,
                                  bounds,load_cache,output_render)
from semantic_train import corpus
from teacher_learning_gate import summarize
from semantic_render import run,PROFILE
from final_mixture_eval import assess
from local_guard import atomic,digest,read
import mixed as m

def magnitude(x):return torch.cat((x[...,:100],x[...,200:248]),-1)
def cache(root,old,out,threads):
    torch.set_num_threads(threads);out.mkdir(exist_ok=False)
    info=read(old/'cache.json')
    if info['manifest']!=digest(root/'manifest.jsonl'):raise ValueError('dataset changed')
    rows=[r for r in corpus(root) if r['split']=='train']
    report=dict(source_cache=digest(old/'cache.json'),parts={})
    for split,seed in [('train',SEED),('validation',SEED+7)]:
        total=info['counts'][split]['scenes'];maker=Mixer([r for r in rows if (r['group'] in DEV_GROUPS)==(split=='validation')],seed)
        for chunk,start in enumerate(range(0,total,64)):
            items=[maker.one(min(2,(3*i)//total) if split=='train' else 2) for i in range(start,min(total,start+64))]
            if [v for _,v in items]!=info['records'][split][start:start+len(items)]:raise ValueError('mixture replay differs')
            y=np.stack([w[2] for w,_ in items]);x=np.stack([w[0] for w,_ in items])
            with torch.no_grad():
                f=magnitude(acoustic(y.astype('f')/32768)).half().numpy()
                # Verify the rendered mixture source identity against existing
                # cached full-spectrum representation (FP16 only).
                a=magnitude(acoustic(x[:2].astype('f')/32768)).half()
            with np.load(old/f'{split}-{chunk:03d}.npz') as p:
                err=float((a-magnitude(torch.from_numpy(p['x'][:2]))).abs().max())
                if err>.02:raise ValueError('spectral target alignment mismatch')
            part=out/f'{split}-{chunk:03d}.npy';np.save(part,f);report['parts'][part.name]=digest(part)
            if (chunk+1)%4==0 or start+len(items)==total:print(split,start+len(items),'/',total,'parity',err,flush=True)
        atomic(out/'features.json',report)
class Rich(Absolute):
    def __init__(self,dim=296,width=160):
        super().__init__(dim,width)
        self.clean=nn.Sequential(nn.Conv1d(width,width,3,padding=1),nn.SiLU(),nn.Conv1d(width,148,1))
        self.background=nn.Sequential(nn.Conv1d(width,width,3,padding=1),nn.SiLU(),nn.Conv1d(width,148,1))
        self.correction=nn.Sequential(nn.Conv1d(width+296,128,1),nn.SiLU(),nn.Conv1d(128,36,1))
        nn.init.zeros_(self.correction[-1].weight);nn.init.zeros_(self.correction[-1].bias)
    def rich(self,x,o):
        h=self.layers(self.inp(x.transpose(1,2)));phys=F.softplus(self.clean(h));bg=F.softplus(self.background(h))
        start=(h.shape[-1]-FR)//2;cut=slice(start,start+FR);v=torch.log1p(o*2000)/5;dv=v-F.pad(v[:,:-1],(0,0,1,0))
        q=self.head(torch.cat((h[...,cut],v.transpose(1,2),dv.transpose(1,2)),1))
        q=q+self.correction(torch.cat((h[...,cut],phys[...,cut],bg[...,cut]),1))
        return q.transpose(1,2),self.role(h[...,cut]).transpose(1,2),phys.transpose(1,2),bg.transpose(1,2)
    def forward(self,x,o):
        q,r,_,_=self.rich(x,o);return absolute_decode(q,o),r
def spectral_loss(p,n,b,nb,t,target_bg,stage):
    # Per-clip spectral activity weighting; do not let nuisance or silence
    # outvote target effect. Source spectra are normalized log magnitudes.
    peak=t.amax((1,2),keepdim=True).clamp_min(.01);w=(t/peak).sqrt()
    def weighted(v,w):return ((v*w).sum((1,2))/w.sum((1,2)).clamp_min(1e-8)).mean()
    physical=weighted((p-t).abs(),w)
    silence=weighted(p,(t<.015).float())
    null=n.mean()
    pair=weighted((t-(p-n)).clamp_min(0),w)
    background=F.l1_loss(b,target_bg)+F.l1_loss(nb,target_bg)
    return physical+.15*silence+[.1,.2,.3][stage]*null+.8*pair+.45*background
def arrays(old,source,split):
    d=load_cache(old,split);info=read(source/'features.json');files=sorted(source.glob(split+'-*.npy'))
    if any(digest(f)!=info['parts'].get(f.name) for f in files):raise ValueError('clean spectrum cache changed')
    lst=[np.load(f) for f in files]
    d['physical_spectrum']=torch.from_numpy(np.concatenate(lst))
    if len(d['physical_spectrum'])!=len(d['x']):raise ValueError('wrong target length')
    return d
def pred(net,d):
    pp=[];nnn=[]
    with torch.no_grad():
        for i in range(0,len(d['x']),16):
            p,_=net(d['x'][i:i+16].float(),d['o'][i:i+16]);n,_=net(d['b'][i:i+16].float(),d['no'][i:i+16]);pp.append(p);nnn.append(n)
    return torch.cat(pp),torch.cat(nnn)
def fit(old,source,parent,out,steps,threads):
    torch.set_num_threads(threads);torch.manual_seed(228701);rng=np.random.default_rng(228701);out.mkdir(exist_ok=False)
    if read(source/'features.json')['source_cache']!=digest(old/'cache.json'):raise ValueError('source target mismatch')
    d=arrays(old,source,'train');dev=arrays(old,source,'validation')
    state=torch.load(parent,weights_only=True,map_location='cpu');net=Rich(state['dim'],state['width'])
    missing,unexpected=net.load_state_dict(state['model'],strict=False)
    if unexpected or any(not k.startswith(('clean.','background.','correction.')) for k in missing):raise ValueError('transfer graph changed')
    opt=torch.optim.AdamW(net.parameters(),lr=.00045)
    report=dict(parent=digest(parent),steps=steps,parameters=sum(p.numel() for p in net.parameters()),training_cache=digest(old/'cache.json'),spectral_cache=digest(source/'features.json'),curve=[],qualified=False)
    for step in range(steps+1):
        stage=min(2,3*step//max(1,steps))
        if step in (0,steps) or step%150==0:
            net.eval();p,n=pred(net,dev);q=output_render(old,p,n,'rich-'+str(step))
            row=dict(step=step,stage=stage,validation=q)
            report['curve'].append(row);print(row,flush=True)
            cp=out/f'step-{step:04d}.pt';torch.save(dict(model=net.state_dict(),optimizer=opt.state_dict(),step=step,rng=rng.bit_generator.state,dim=state['dim'],width=state['width']),cp);report['checkpoint']=digest(cp);atomic(out/'train.json',report);net.train()
        if step==steps:break
        cur=np.flatnonzero(d['stage'].numpy()==stage);pre=np.flatnonzero(d['stage'].numpy()<=stage)
        ids=np.r_[rng.choice(cur,8),rng.choice(pre,4)]
        x,b,o,no,y,r,t=[d[k][ids].float() for k in ('x','b','o','no','y','role','physical_spectrum')]
        q,l,ps,bs=net.rich(x,o);nq,nl,ns,nbs=net.rich(b,no);p=absolute_decode(q,o);n=absolute_decode(nq,no)
        # Genuine background-only target available solely during training.
        spec=spectral_loss(ps,ns,bs,nbs,t,magnitude(b),stage)
        a=roles(y,r)[...,:1]; pos=F.softplus(-l[...,:1]);neg=F.softplus(nl[...,:1])
        role=((pos*a).sum((1,2))/a.sum((1,2)).clamp_min(1)).mean()+.3*neg.mean()
        loss=absolute_loss(q,y,o)+.9*paired_retention(p,n,y,o)+[.03,.06,.1][stage]*absolute_loss(nq,torch.zeros_like(y),no,True)+1.6*spec+.35*role
        opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),3,error_if_nonfinite=True);opt.step()
def evaluate(root,cp,tag,threads):
    torch.set_num_threads(threads);s=torch.load(cp,weights_only=True,map_location='cpu');net=Rich(s['dim'],s['width']).eval();net.load_state_dict(s['model'])
    info=read(root/'cases.json')
    if digest(root/'context.pcm')!=info['context']:raise ValueError('fixture changed')
    x=np.fromfile(root/'context.pcm','<i2').reshape(-1,144000,2)
    center=info['center'];x=x[:,center-PAD:center+CLIP+PAD]
    obs=np.fromfile(root/'observed.ev','<f8').reshape(-1,FR,128);e=obs.copy();q=m.bands(e)
    with torch.no_grad():
        for side in (0,1):
            for i in range(0,len(x),16):
                o=torch.from_numpy(m.side_state(obs[i:i+16],side));f=acoustic(x[i:i+16,:,side].astype('f')/32768);p,_=net(f,o)
                a,b=np.split(p.numpy(),2,-1);q[i:i+16,...,side]=a;q[i:i+16,...,side+2]=b
    q[...,6]=np.hypot(q[...,2],q[...,3]);ev=root/(tag+'.ev');raw=root/(tag+'.raw');e.tofile(ev)
    run('semantic-render',ev,root/'observed.ev',raw,PROFILE)
    rep=assess(root,raw);atomic(root/(tag+'.json'),rep);print(summarize(rep));ev.unlink();raw.unlink()
def audit(old,source,out,threads):
    torch.set_num_threads(threads);d=arrays(old,source,'validation')
    a=roles(d['y'],d['role'])[...,:1].bool();result=[]
    for cp in sorted(out.glob('step-*.pt')):
        s=torch.load(cp,weights_only=True,map_location='cpu');net=Rich(s['dim'],s['width']).eval();net.load_state_dict(s['model'])
        pp=[];nnn=[];sr=[];br=[];ss=[]
        with torch.no_grad():
            for i in range(0,len(d['x']),16):
                x=d['x'][i:i+16].float();b=d['b'][i:i+16].float();t=d['physical_spectrum'][i:i+16].float()
                _,r,p,bg=net.rich(x,d['o'][i:i+16]);_,nr,n,nbg=net.rich(b,d['no'][i:i+16])
                pp.append(r[...,:1].sigmoid());nnn.append(nr[...,:1].sigmoid())
                ss.append(float(spectral_loss(p,n,bg,nbg,t,magnitude(b),2)))
                sr.append(float((p-t).abs().mean()));br.append(float((bg-magnitude(b)).abs().mean()))
        p=torch.cat(pp);n=torch.cat(nnn)
        result.append(dict(step=s['step'],source_objective=sum(ss)/len(ss),physical_mae=sum(sr)/len(sr),background_mae=sum(br)/len(br),physical_recall=float((p[a]>=.5).float().mean()),control_false_positive=float((n[a]>=.5).float().mean()),checkpoint=digest(cp)))
    atomic(out/'source-audit.json',result);print(result)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('cache');q.add_argument('root',type=Path);q.add_argument('old',type=Path);q.add_argument('out',type=Path);q.add_argument('--threads',type=int,default=4)
    q=s.add_parser('fit');q.add_argument('old',type=Path);q.add_argument('source',type=Path);q.add_argument('parent',type=Path);q.add_argument('out',type=Path);q.add_argument('--steps',type=int,default=900);q.add_argument('--threads',type=int,default=4)
    q=s.add_parser('evaluate');q.add_argument('root',type=Path);q.add_argument('checkpoint',type=Path);q.add_argument('--tag',default='rich');q.add_argument('--threads',type=int,default=4)
    q=s.add_parser('audit');q.add_argument('old',type=Path);q.add_argument('source',type=Path);q.add_argument('out',type=Path);q.add_argument('--threads',type=int,default=2)
    a=p.parse_args()
    if a.action=='audit':audit(a.old.resolve(),a.source.resolve(),a.out.resolve(),a.threads)
    elif a.action=='cache':cache(a.root.resolve(),a.old.resolve(),a.out.resolve(),a.threads)
    elif a.action=='fit':fit(a.old.resolve(),a.source.resolve(),a.parent.resolve(),a.out.resolve(),a.steps,a.threads)
    else:evaluate(a.root.resolve(),a.checkpoint.resolve(),a.tag,a.threads)
