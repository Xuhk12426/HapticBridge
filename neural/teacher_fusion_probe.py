"""Bounded, predeclared complementary-feature hypothesis.

Early encoder preserves native physical perturbation pattern while terminal
decoder offers speech discrimination. Fuse aligned *mixture-only* features
before tactile prediction, versus an equal-capacity duplicate-early control.
No waveform reconstruction, no privileged inputs, no production/student use.
"""
import argparse,shutil
from pathlib import Path
import numpy as np
import torch
from torch import nn
from local_guard import atomic,atomic_torch,digest,read
from fixture_integrity import panel_sources,require_disjoint_sources
from teacher_mvsep_latent import load,cache as build_cache,FEATS
from teacher_source_adapter import exact_renderer_target,balanced_loss,render,key,bounded_gain_output,RISE_POLICIES,AGGREGATE_POLICIES,aggregate_policy_for,CONTRAST_POLICIES,contrast_policy_for
from teacher_learning_gate import summarize,compare

MODES=('dual-stage','duplicate-early')
SEED=291215

def bundle(panel,cache):
    a,o=load(panel,cache/'early');b,v=load(panel,cache/'terminal')
    ae=read(cache/'early'/'complete.json');be=read(cache/'terminal'/'complete.json')
    ai=ae['identity'];bi=be['identity']
    if ai.get('stage')!='early' or bi.get('stage')!='terminal' or any(ai.get(k)!=bi.get(k) for k in
            ('panel','geometry','decoder_geometry','weights','channel_policy','scale_schema','context','observer')):
        raise ValueError('incompatible stage caches')
    if ae.get('scales_sha256')!=be.get('scales_sha256') or not torch.equal(o,v):
        raise ValueError('incompatible mixture evidence/scales')
    s=np.load(cache/'early'/'scales.npy',allow_pickle=False)
    # Explicit mixture-derived clip normalization context; no reference scale.
    s=torch.from_numpy(np.log(np.maximum(s,1e-6)).astype('f'))
    return a,b,o,s

def extractor_signature(cache):
    a=read(cache/'early'/'complete.json')['identity'];b=read(cache/'terminal'/'complete.json')['identity']
    fields=('weights','geometry','decoder_geometry','channel_policy','scale_schema','features')
    sig={k:a.get(k) for k in fields}
    if a.get('stage')!='early' or b.get('stage')!='terminal' or sig!={k:b.get(k) for k in fields}:
        raise ValueError('fusion extractor signature mismatch')
    return sig


def identity(panel,cache):
    return dict(panel=digest(panel/'cases.json'),early=digest(cache/'early'/'complete.json'),
                terminal=digest(cache/'terminal'/'complete.json'),clean=digest(panel/'clean.ev'),
                observer=digest(panel/'observed.ev'),baseline=digest(panel/'v2.json'))

def stats(a):
    sums=np.zeros(FEATS,'d');sq=sums.copy();n=0
    for i in range(0,len(a),8):
        b=np.asarray(a[i:i+8],dtype='float32').reshape(-1,FEATS)
        sums+=b.sum(0,dtype='float64');sq+=(b*b).sum(0,dtype='float64');n+=len(b)
    mean=sums/n;std=np.sqrt(np.maximum(.0025,sq/n-mean**2))
    return torch.from_numpy(mean.astype('f')),torch.from_numpy(std.astype('f'))

class FusionHead(nn.Module):
    def __init__(self):
        super().__init__()
        self.early=nn.Linear(FEATS,64)
        self.terminal=nn.Linear(FEATS,64)
        self.local=nn.Sequential(nn.Linear(134,96),nn.SiLU())
        self.context=nn.Sequential(nn.Conv1d(96,96,5,padding=2,groups=96),nn.SiLU(),nn.Conv1d(96,96,1),nn.SiLU())
        self.out=nn.Sequential(nn.Linear(192,64),nn.SiLU(),nn.Linear(64,2))
    def forward(self,e,l,o,s,norm,mode,rise_policy=RISE_POLICIES[0]):
        em,es,lm,ls,sm,ss=norm
        e=(e-em)/es
        l=e if mode=='duplicate-early' else (l-lm)/ls
        e=torch.nn.functional.silu(self.early(e))
        l=torch.nn.functional.silu(self.terminal(l))
        z=torch.cat((e,l),-1)[:,None].expand(-1,2,-1,-1,-1)
        band=torch.arange(18,dtype=o.dtype,device=o.device).reshape(1,1,1,18,1).expand(*o.shape[:-1],1)
        scale=((s-sm)/ss)[:,None,None,None,:].expand(*o.shape[:-1],2)
        v=self.local(torch.cat((z,torch.log1p(o*1800),band/17,(band<4).float(),scale),-1))
        # Offline teacher only: +/-2 frames of context, plus cross-band
        # evidence. No exact source identity, clean target, or paired control.
        x=v.mean(-2).reshape(-1,v.shape[2],96).transpose(1,2)
        ctx=self.context(x).transpose(1,2).reshape(*v.shape[:3],96).unsqueeze(-2).expand_as(v)
        return bounded_gain_output(self.out(torch.cat((v,ctx),-1)),o,rise_policy)

def source_union(panels):
    ids=[panel_sources(read(p/'cases.json')) for p in panels]
    return {k:sorted(set().union(*(set(x[k]) for x in ids))) for k in ('groups','hashes')}

def fit_group(train_pairs,dev_pair,out,steps,threads,mode,resume=False,rise_policy=RISE_POLICIES[0],aggregate_policy=None,contrast_policy=None):
    torch.set_num_threads(threads);torch.manual_seed(SEED);rng=np.random.default_rng(SEED)
    if mode not in MODES or steps<1 or rise_policy not in RISE_POLICIES:raise ValueError('invalid fusion research config')
    aggregate_policy=aggregate_policy_for(rise_policy,aggregate_policy)
    contrast_policy=contrast_policy_for(rise_policy,contrast_policy)
    train_sources=source_union([p for p,c in train_pairs])
    dev_sources=source_union([dev_pair[0]])
    require_disjoint_sources(train_sources,dev_sources)
    signature=extractor_signature(dev_pair[1])
    if any(extractor_signature(c)!=signature for p,c in train_pairs):raise ValueError('training/development extractor mismatch')
    items=[bundle(p,c) for p,c in train_pairs]
    sizes=[len(it[0]) for it in items]
    if any(n%2 or n==0 for n in sizes):raise ValueError('invalid paired training clip count')
    early=np.concatenate([it[0] for it in items]);late=np.concatenate([it[1] for it in items]);obs=torch.cat([it[2] for it in items]);scale=torch.cat([it[3] for it in items])
    target=torch.cat([exact_renderer_target(p) for p,c in train_pairs])
    del items
    dev=bundle(*dev_pair)
    norm=(*stats(early),*stats(late),scale.mean(0),scale.std(0,unbiased=False).clamp_min(.05))
    model=FusionHead();opt=torch.optim.Adam(model.parameters(),lr=.001)
    config=dict(version=1,mode=mode,steps=steps,threads=threads,train=[identity(p,c) for p,c in train_pairs],dev=identity(*dev_pair),extractor=signature)
    if rise_policy!=RISE_POLICIES[1]:config.update(version=2,rise_policy=rise_policy)
    if aggregate_policy!=AGGREGATE_POLICIES[0]:config.update(version=3,aggregate_policy=aggregate_policy)
    if contrast_policy!=CONTRAST_POLICIES[0]:config.update(version=4,contrast_policy=contrast_policy)
    base=summarize(read(dev_pair[0]/'v2.json'));best=(-1,);best_step=None;curve=[];first=0
    out.mkdir(exist_ok=resume,parents=True)
    if resume:
        files=sorted(out.glob('step-*.pt'))
        if not files:raise ValueError('missing fusion checkpoint')
        ck=torch.load(files[-1],weights_only=True,map_location='cpu')
        if ck['config']!=config or any(not torch.equal(a,b) for a,b in zip(ck['norm'],norm)):
            raise ValueError('fusion resume identity mismatch')
        model.load_state_dict(ck['model']);opt.load_state_dict(ck['optimizer'])
        rng.bit_generator.state=ck['numpy_rng'];torch.set_rng_state(ck['torch_rng'])
        curve=ck['curve'];best=tuple(ck['best']);best_step=ck['best_step'];first=ck['step']
        best_file=out/f'step-{best_step:04d}.pt'
        if not (out/'best.pt').exists() or digest(out/'best.pt')!=digest(best_file):
            tmp=out/'best.partial';shutil.copyfile(best_file,tmp);tmp.replace(out/'best.pt')
    def infer(E,L,O,S):
        with torch.no_grad():
            return torch.cat([model(torch.from_numpy(np.array(E[i:i+8],dtype='f')),
                    torch.from_numpy(np.array(L[i:i+8],dtype='f')),O[i:i+8],S[i:i+8],norm,mode,rise_policy)
                    for i in range(0,len(O),8)])
    for i in range(first,steps+1):
        phase=0 if i<steps//3 else 1 if i<2*steps//3 else 2
        if (i%100==0 or i==steps) and not (resume and i==first):
            model.eval();pred=infer(*dev);dv=render(dev_pair[0],out,f'dev-{i}',pred,aggregate_policy)
            tr=infer(early,late,obs,scale);offset=0;trs=[]
            for j,((p,c),size) in enumerate(zip(train_pairs,sizes)):
                render(p,out,f'train-{i}-{j}',tr[offset:offset+size],aggregate_policy);offset+=size
                trs.extend(read(out/f'train-{i}-{j}.json')['rows'])
            tt=summarize(dict(rows=trs))
            k=key(dv,base);g=compare(read(dev_pair[0]/'v2.json'),read(out/f'dev-{i}.json'))['credible_learnability']
            k=(int(g),*k[1:])
            if k>best:best=k;best_step=i
            row=dict(step=i,dev=dv,train=tt,loss=float(balanced_loss(tr,target,phase,contrast_policy)),score=k);curve.append(row)
            ck=dict(model=model.state_dict(),optimizer=opt.state_dict(),norm=norm,config=config,
                   train_sources=train_sources,dev_sources=dev_sources,step=i,best=best,best_step=best_step,
                   curve=curve,numpy_rng=rng.bit_generator.state,torch_rng=torch.get_rng_state())
            atomic_torch(out/f'step-{i:04d}.pt',ck)
            if best_step==i:
                tmp=out/'best.partial';shutil.copyfile(out/f'step-{i:04d}.pt',tmp);tmp.replace(out/'best.pt')
            atomic(out/'train.json',dict(curve=curve,best_step=best_step,selected=best,completed=i==steps,qualified=False,
                   parameters=sum(p.numel() for p in model.parameters())))
            print(mode,row,flush=True)
        if i==steps:break
        model.train()
        ids=np.array([[k*2,k*2+1] for k in rng.choice(len(obs)//2,min(8,len(obs)//2),replace=False)]).flatten()
        pred=model(torch.from_numpy(np.array(early[ids],dtype='f')),torch.from_numpy(np.array(late[ids],dtype='f')),obs[ids],scale[ids],norm,mode,rise_policy)
        l=balanced_loss(pred,target[ids],phase,contrast_policy)
        if not torch.isfinite(l):raise ValueError('nonfinite fusion objective')
        opt.zero_grad();l.backward();g=torch.nn.utils.clip_grad_norm_(model.parameters(),3)
        if not torch.isfinite(g):raise ValueError('nonfinite fusion gradient')
        opt.step()
    return read(out/'train.json')

def test(panel,cache,checkpoint,out,threads):
    torch.set_num_threads(threads);p=torch.load(checkpoint,weights_only=True,map_location='cpu')
    if p['config']['extractor']!=extractor_signature(cache):raise ValueError('held-out extractor mismatch')
    source=source_union([panel]);require_disjoint_sources(p['train_sources'],source);require_disjoint_sources(p['dev_sources'],source)
    e,l,o,s=bundle(panel,cache);m=FusionHead();m.load_state_dict(p['model']);m.eval()
    out.mkdir(exist_ok=False,parents=True)
    with torch.no_grad():
        y=torch.cat([m(torch.from_numpy(np.array(e[i:i+8],dtype='f')),torch.from_numpy(np.array(l[i:i+8],dtype='f')),o[i:i+8],s[i:i+8],p['norm'],p['config']['mode'],p['config'].get('rise_policy',RISE_POLICIES[1])) for i in range(0,len(o),8)])
    result=render(panel,out,'fusion',y,p['config'].get('aggregate_policy',AGGREGATE_POLICIES[0]))
    metric=compare(read(panel/'v2.json'),read(out/'fusion.json'))
    atomic(out/'result.json',dict(candidate=result,v2=metric['v2'],gate=metric['credible_learnability'],
        checkpoint=digest(checkpoint),production_qualified=False))
    print(p['config']['mode'],result,metric['credible_learnability'],flush=True)

def run(train_pairs,dev_pair,test_pair,weights,out,steps,threads,rise_policy=RISE_POLICIES[0],aggregate_policy=None,contrast_policy=None):
    sources=[source_union([p for p,c in train_pairs]),source_union([dev_pair[0]]),source_union([test_pair[0]])]
    for a,b in ((0,1),(0,2),(1,2)):require_disjoint_sources(sources[a],sources[b])
    plan=dict(train=[digest(p/'cases.json') for p,c in train_pairs],dev=digest(dev_pair[0]/'cases.json'),
        test=digest(test_pair[0]/'cases.json'),weights=digest(weights),steps=steps,modes=list(MODES),
        target='exact-renderer-per-band',feature_scale='train-only normalized + explicit input-derived mixture std',
        qualification='hypothesis probe only; no student/production training',direction_gate='strict + observable amplitude-qualified direction non-regression')
    if rise_policy not in RISE_POLICIES:raise ValueError('unknown fusion gain rise policy')
    aggregate_policy=aggregate_policy_for(rise_policy,aggregate_policy)
    contrast_policy=contrast_policy_for(rise_policy,contrast_policy)
    if rise_policy!=RISE_POLICIES[1]:plan['rise_policy']=rise_policy
    if aggregate_policy!=AGGREGATE_POLICIES[0]:plan['aggregate_policy']=aggregate_policy
    if contrast_policy!=CONTRAST_POLICIES[0]:plan['contrast_policy']=contrast_policy
    if any(extractor_signature(c).get('weights')!=plan['weights'] for _,c in [*train_pairs,dev_pair]):raise ValueError('predeclared foundation differs from cache')
    out.mkdir(exist_ok=True,parents=True);p=out/'plan.json'
    if p.exists() and read(p)!=plan:raise ValueError('fusion plan changed')
    atomic(p,plan)
    choices={}
    for mode in MODES:
        d=out/mode;r=read(d/'train.json')
        if not r or not r['completed']:r=fit_group(train_pairs,dev_pair,d,steps,threads,mode,resume=d.exists(),rise_policy=rise_policy,aggregate_policy=aggregate_policy,contrast_policy=contrast_policy)
        step=r['best_step'];f=d/'best.pt';why='development selection'
        if step==0:step=steps;f=d/f'step-{step:04d}.pt';why='final changed diagnostic; step zero selected'
        choices[mode]=dict(step=step,file=f.name,sha256=digest(f),why=why)
    frozen=out/'frozen-choices.json'
    if frozen.exists() and read(frozen)!=choices:raise ValueError('fusion held-out selection changed')
    atomic(frozen,choices)
    build_cache(test_pair[0],weights,test_pair[1],threads,4,'aligned-v1','both','duplicate-silent')
    results={}
    for mode in MODES:
        cp=out/mode/choices[mode]['file'];dst=out/(mode+'-reserved')
        if digest(cp)!=choices[mode]['sha256']:raise ValueError('selected model changed')
        if not (dst/'result.json').exists():test(test_pair[0],test_pair[1],cp,dst,threads)
        results[mode]=dict(selection=choices[mode],result=read(dst/'result.json'))
        atomic(out/'results.json',dict(arms=results,production_qualified=False))
    return results

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('train','train_cache','extension','extension_cache','dev','dev_cache','test','test_cache','weights','out'):p.add_argument(k,type=Path)
    p.add_argument('--steps',type=int,default=200);p.add_argument('--threads',type=int,default=4);p.add_argument('--rise-policy',choices=RISE_POLICIES,default=RISE_POLICIES[0]);p.add_argument('--aggregate-policy',choices=AGGREGATE_POLICIES);p.add_argument('--contrast-policy',choices=CONTRAST_POLICIES)
    a=p.parse_args();run([(a.train,a.train_cache),(a.extension,a.extension_cache)],(a.dev,a.dev_cache),(a.test,a.test_cache),a.weights,a.out,a.steps,a.threads,a.rise_policy,a.aggregate_policy,a.contrast_policy)
