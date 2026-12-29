"""Fit-to-own-mixtures and encoder ablation. Research only.
Partially adapted last pretrained attention and normalization, not just projection.
"""
import argparse,copy,time
from pathlib import Path
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
from scipy.signal import resample_poly
from teacher_probe import load_model
from teacher_tactile import Decoder
from teacher_transfer import stft
from teacher_curriculum import Direct,acoustic,decode,objective,PAD,CLIP,output_render
from semantic_render import run,PROFILE
from final_mixture_eval import assess
from teacher_learning_gate import summarize
from local_guard import atomic,digest
import mixed as m

def make_panel(cache,out,ids):
    out.mkdir(exist_ok=False)
    d=torch.load(cache/'direct-cache.pt',weights_only=True,map_location='cpu')
    xs={k:np.fromfile(cache/f'train-{k}.pcm','<i2').reshape(-1,CLIP,2)[ids] for k in ('mix','null','clean')}
    np.stack((xs['mix'],xs['null']),1).reshape(-1,CLIP,2).tofile(out/'mixed.pcm')
    np.stack((xs['clean'],np.zeros_like(xs['clean'])),1).reshape(-1,CLIP,2).tofile(out/'clean.pcm')
    cases=[]
    for i in ids:
        v=d['train_meta'][i];src=v['sources']
        cases.append(dict(side=0,level=.1 if v['mode']==1 else .5,band='common' if v['common_band'] else 'varied',effect=src['physical'],speech=src.get('dialogue',''),music=src.get('music','')))
    atomic(out/'cases.json',dict(cases=cases,mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),manifest=d['manifest'],indices=ids.tolist()))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:run('semantic-reference',out/(src+'.pcm'),out/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:run('semantic-observe',out/(src+'.pcm'),out/(dst+'.ev'),PROFILE)
    run('semantic-render',out/'clean.ev',out/'observed.ev',out/'oracle.raw',PROFILE)
    for tag in ('v2','oracle'):atomic(out/(tag+'.json'),assess(out,out/(tag+'.raw')))
    ev=np.fromfile(out/'observed.ev','<f8').reshape(-1,160,128)
    target=np.fromfile(out/'clean.ev','<f8').reshape(-1,160,128)
    # Use exact production PCM observer target, independent of cached prediction.
    y=torch.tensor(m.side_state(target[::2],0));o=torch.tensor(m.side_state(ev[::2],0));no=torch.tensor(m.side_state(ev[1::2],0))
    return d,xs,y,o,no

class Corrected(Decoder):
    def forward(self,z,o):
        a=self.embed(z);role=self.role(a.mean(-1))
        a=F.interpolate(a,size=o.shape[1],mode='linear',align_corners=False)
        log=torch.log1p(o*1000);delta=log-F.pad(log[:,:-1],(0,0,1,0))
        v=torch.cat((a,log.transpose(1,2)/5,delta.transpose(1,2)/5,role.sigmoid()[:,:,None].expand(-1,-1,160)),1)
        q=self.mix(v).transpose(1,2)
        return decode(q,o)

@torch.no_grad()
def prelast(model,x):
    spec=stft(x,model);v=torch.stack([spec.real,spec.imag],1);off=0;features=[]
    for i,bw in enumerate(model.band_width):
        f=v[:,:,off:off+bw].contiguous().view(len(x),bw*2,-1);features.append(model.BN[i](f));off+=bw
    z=torch.stack(features,1);B,K,N,T=z.shape
    sep=model.separator;z=z.permute(0,2,1,3).contiguous();mixture=z.clone()
    for i in range(sep.iter):
        if i:z=sep.concat_block(mixture+z)
        if i<sep.iter-1:
            z=sep.freq_time_process(z,B,K,N,T);continue
        res=z.clone();q=z.permute(0,3,1,2).contiguous()
        q=sep.freq_path[0](q.view(B*T,N,K)).view(B,T,N,K).permute(0,2,1,3).contiguous()
        q=sep.freq_path[2](sep.freq_path[1](q)).permute(0,1,3,2).contiguous()
        residual=q+res
        q=residual.permute(0,2,1,3).contiguous()
        q=sep.frame_path[0](q.view(B*K,N,T)).view(B,K,N,T).permute(0,2,1,3).contiguous()
        return q,residual
class Adapted(nn.Module):
    def __init__(self,model,head):
        super().__init__();self.last=nn.Sequential(copy.deepcopy(model.separator.frame_path[1]),copy.deepcopy(model.separator.frame_path[2]));self.head=head
    def forward(self,z,o):
        x,res=z;return self.head((self.last(x)+res).permute(0,2,1,3).contiguous(),o)
def select(z,ids):return tuple(v[ids] for v in z) if isinstance(z,tuple) else z[ids]
def fit(net,px,nx,o,no,y,root,tag,steps,seed,fit_ids):
    rng=np.random.default_rng(seed);opt=torch.optim.AdamW(net.parameters(),lr=.0007)
    report=dict(parameters=sum(p.numel() for p in net.parameters()),train_ids=fit_ids.tolist(),curve=[])
    for step in range(steps+1):
        if step in (0,steps) or step%40==0:
            net.eval()
            with torch.no_grad():
                pp=[];nnn=[]
                for i in range(0,len(y),4):
                    ids=np.arange(i,min(i+4,len(y)));pp.append(net(select(px,ids),o[ids]));nnn.append(net(select(nx,ids),no[ids]))
                p=torch.cat(pp);n=torch.cat(nnn);mask=torch.arange(len(y))
                row=dict(step=step,fit_loss=float(objective(p[fit_ids],y[fit_ids],o[fit_ids],n[fit_ids],no[fit_ids])),all_metrics=output_render(root,p,n,tag+'-'+str(step)))
                report['curve'].append(row);print(tag,row,flush=True)
            net.train()
        if step==steps:break
        ids=rng.choice(fit_ids,4,replace=False)
        p=net(select(px,ids),o[ids]);n=net(select(nx,ids),no[ids])
        loss=objective(p,y[ids],o[ids],n,no[ids],phase=1)
        opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),3,error_if_nonfinite=True);opt.step()
    cp=root/(tag+'.pt');torch.save(dict(model=net.state_dict(),optimizer=opt.state_dict(),step=steps),cp);report['checkpoint']=digest(cp);atomic(root/(tag+'-fit.json'),report)
class WrapDirect(nn.Module):
    def __init__(self):super().__init__();self.model=Direct()
    def forward(self,x,o):return self.model(x,o)[0]
def main(cache,prior,weights,out,threads,steps):
    torch.set_num_threads(threads);torch.manual_seed(1061)
    d=torch.load(cache/'direct-cache.pt',weights_only=True,map_location='cpu')
    ids=np.flatnonzero((d['train_roles'][:,0]>0).numpy() & (d['train_roles'][:,1:].sum(1)>0).numpy())
    d,xs,y,o,no=make_panel(cache,out,ids)
    # Existing candidate on every mixed scene from its original training set.
    net=Decoder().eval();net.load_state_dict(torch.load(prior/'decoder.pt',weights_only=True)['model'])
    zz=d['train_z'][ids].float();nnz=d['null_z'][ids].float()
    with torch.no_grad():
        p=torch.cat([net(a,b)[1] for a,b in zip(zz.split(8),o.split(8))])
        n=torch.cat([net(a,b)[1] for a,b in zip(nnz.split(8),no.split(8))])
    original=output_render(out,p,n,'old-trained');print('old training renderer',original,flush=True)
    active=(y[...,18:]>5e-5)
    atomic(out/'constraint-audit.json',dict(old_training=original,flux_target_above_mix_flux=float(((y[...,18:]>o[...,18:])&active).sum()/active.sum()),flux_target_supported_by_mix_level=float(((y[...,18:]<=o[...,:18])&active).sum()/active.sum())))
    # Twelve balanced hard/normal same-side training scenes; no test examples.
    quiet=np.flatnonzero([d['train_meta'][i]['mode']==1 for i in ids])
    normal=np.flatnonzero([d['train_meta'][i]['mode']!=1 for i in ids])
    sub=np.r_[quiet[:6],normal[:6]]
    # All ablations use identical 12 examples and matched objective. Re-render
    # only these examples to assess memorization independently of all-48 scores.
    small=out/'fit12';d2,xx,y,o,no=make_panel(cache,small,ids[sub])
    zx=d2['train_z'][ids[sub]].float();zb=d2['null_z'][ids[sub]].float()
    fit_ids=np.arange(len(y))
    start=torch.load(prior/'decoder.pt',weights_only=True)['model']
    head=Corrected();head.load_state_dict(start)
    fit(head,zx,zb,o,no,y,small,'frozen-corrected',steps,1061,fit_ids)
    # Actual partially fine-tuned original encoder's final attention/normalization.
    model,_=load_model(weights,'tiger')
    def batch_prelast(w):
        data=w[:,:,0].astype('f')/32768.;ret=[]
        for x in data:
            x=resample_poly(x,147,160);x=x*.94/max(1e-8,float(abs(x).max()))
            ret.append(prelast(model,torch.tensor(x[None,:])))
        return tuple(torch.cat([a[j] for a in ret]) for j in range(2))
    pz=batch_prelast(xx['mix']);nz=batch_prelast(xx['null'])
    head=Corrected();head.load_state_dict(start);adapt=Adapted(model,head)
    with torch.no_grad():
        recovered=(adapt.last(pz[0])+pz[1]).permute(0,2,1,3)
        error=(recovered-zx).abs().mean().item()
        # phase/resampling from PCM may differ from old float feature caches.
    atomic(small/'adapted-input-check.json',dict(mean_old_float_cache_difference=error,partial_encoder_parameters=sum(p.numel() for p in adapt.last.parameters())))
    fit(adapt,pz,nz,o,no,y,small,'partial-encoder',steps,1061,fit_ids)
    torch.manual_seed(1061)
    px=acoustic(np.pad(xx['mix'][:,:,0].astype('f')/32768,((0,0),(PAD,PAD))))
    nx=acoustic(np.pad(xx['null'][:,:,0].astype('f')/32768,((0,0),(PAD,PAD))))
    fit(WrapDirect(),px,nx,o,no,y,small,'direct-spectrum',steps,1061,fit_ids)

def exact_partial(cache,source_cache,prior,weights,out,threads,steps):
    """Strictly matched ablation: reuse original float waveforms before PCM
    rounding and before any independent normalization; last-layer parity."""
    from local_guard import read
    torch.set_num_threads(threads);torch.manual_seed(1061)
    ids=np.array(read(out/'cases.json')['indices'])
    d=torch.load(cache/'direct-cache.pt',weights_only=True,map_location='cpu')
    original=torch.load(source_cache,weights_only=True,map_location='cpu')
    if original['manifest']!=d['manifest'] or original['teacher']!=d['teacher']:raise ValueError('source cache mismatch')
    x=original['train'][3][ids];ywave=original['train'][2][ids]
    obs=np.fromfile(out/'observed.ev','<f8').reshape(-1,160,128)
    target=np.fromfile(out/'clean.ev','<f8').reshape(-1,160,128)
    y=torch.tensor(m.side_state(target[::2],0));o=torch.tensor(m.side_state(obs[::2],0));no=torch.tensor(m.side_state(obs[1::2],0))
    model,_=load_model(weights,'tiger')
    def pre(x):
        ret=[prelast(model,a[None]) for a in x]
        return tuple(torch.cat([a[j] for a in ret]) for j in range(2))
    pz,nz=pre(x),pre(x-ywave)
    head=Corrected();head.load_state_dict(torch.load(prior/'decoder.pt',weights_only=True)['model']);adapt=Adapted(model,head)
    with torch.no_grad():
        p=(adapt.last(pz[0])+pz[1]).permute(0,2,1,3).half()
        n=(adapt.last(nz[0])+nz[1]).permute(0,2,1,3).half()
        err=max(float((p-d['train_z'][ids]).abs().max()),float((n-d['null_z'][ids]).abs().max()))
    atomic(out/'exact-encoder-parity.json',dict(max_fp16_cache_diff=err,parameters=sum(p.numel() for p in adapt.last.parameters()),source_cache=digest(source_cache)))
    # Allow tiny ordinary CPU rounding, never an altered normalization.
    if err>.02:raise ValueError(f'encoder pre-split parity failed {err}')
    fit(adapt,pz,nz,o,no,y,out,'partial-encoder-exact',steps,1061,np.arange(len(y)))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache',type=Path);p.add_argument('prior',type=Path);p.add_argument('weights',type=Path);p.add_argument('out',type=Path);p.add_argument('--threads',type=int,default=3);p.add_argument('--steps',type=int,default=120)
    p.add_argument('--exact-source-cache',type=Path);a=p.parse_args()
    if a.exact_source_cache:exact_partial(a.cache.resolve(),a.exact_source_cache.resolve(),a.prior.resolve(),a.weights.resolve(),a.out.resolve(),a.threads,a.steps)
    else:main(a.cache.resolve(),a.prior.resolve(),a.weights.resolve(),a.out.resolve(),a.threads,a.steps)
