"""Train a bounded tactile calibration over actual pretrained separated roles.
Never infer from identities, reference labels, paired companions or clip IDs.
No arbitrary boost: each band chooses among the original observation and
positive/negative/hybrid estimates plus zero. Train on precise clean-source
level/rise targets, stage nuisance losses independently. Actual NeuralLab
renderer and unchanged strict scorer select/verify candidates.
"""
import argparse,time,tempfile
from pathlib import Path
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
from local_guard import atomic,digest,read
from semantic_render import run,PROFILE
from final_mixture_eval import assess
from teacher_learning_gate import summarize,compare,credible_summary
from teacher_source_conditioned import CLIP,pcm
from teacher_basic_fit import FR

TINY=1e-6
def field(path):
    e=np.fromfile(path,'<f8').reshape(-1,FR,128)
    b=e[...,:126].reshape(-1,FR,18,7)
    # clip, side, frame, band, (level,rise)
    return torch.from_numpy(np.stack([b[...,0:4:2],b[...,1:4:2]],1).astype('f'))

def bounded(p,o):
    level=torch.minimum(p[...,0].clamp_min(0),o[...,0].clamp_min(0))
    rise=torch.minimum(p[...,1].clamp_min(0)*level/p[...,0].clamp_min(1e-12),level)
    return torch.stack((level,rise),-1)

RISE_POLICIES=('predicted-level-v1','observed-rise-legacy')


def bounded_gain_output(logits,o,policy='predicted-level-v1'):
    """Match the production guard: a predicted transient may exceed the
    mixed observer's rise, but never its own bounded predicted level.
    A quiet impact can occur under a loud sustained interferer. Keep old
    checkpoint behavior explicitly selectable for frozen comparisons."""
    if policy not in RISE_POLICIES:raise ValueError('unknown gain rise policy')
    gains=logits.sigmoid()
    if policy=='observed-rise-legacy':
        p=gains*o
        return torch.stack((p[...,0],torch.minimum(p[...,1],p[...,0])),-1)
    level=gains[...,0]*o[...,0]
    return torch.stack((level,gains[...,1]*level),-1)


def nuisance_evidence(root,folder):
    stems=np.load(folder/'stems.npy',allow_pickle=False)
    for role,k in [('speech',1),('music',2)]:
        path=folder/(role+'.ev')
        if path.exists():continue
        tmp=folder/(role+'.pcm');pcm(stems[:,k]).tofile(tmp)
        run('semantic-observe',tmp,path,PROFILE);tmp.unlink()

def prepare(root,folder,training=False,contextual=False):
    info=read(folder/'inference.json')
    if info['panel']!=digest(root/'cases.json') or info['stems']!=digest(folder/'stems.npy'):raise ValueError('role cache mismatch')
    nuisance_evidence(root,folder)
    o=field(root/'observed.ev')
    # candidates are individually bounded by actual mixture amplitude before blending.
    sources=[bounded(field(folder/(r+'.ev')),o) for r in ('positive','negative','hybrid')]
    candidates=torch.stack([o]+sources+[torch.zeros_like(o)],-2)
    nuisance=[field(folder/(r+'.ev')) for r in ('speech','music')]
    level=o[...,0].clamp_min(TINY)
    obs_lvl=level[...,None]
    p=torch.cat([torch.log1p(o*1800),candidates[...,:4,0]/obs_lvl,candidates[...,:4,1]/obs_lvl,
      torch.stack([z[...,0] for z in nuisance],-1)/obs_lvl,
      torch.stack([z[...,1] for z in nuisance],-1)/obs_lvl],-1).clamp(0,12)
    # Local and longer context, same for every role/source family. Offline
    # teacher may look ahead; candidate student must not.
    def shift(k):return p[:,:,(torch.arange(FR)+k).clamp(0,FR-1)]
    avg=F.avg_pool1d(p.permute(0,1,3,4,2).flatten(0,3)[:,None,:],21,1,10,count_include_pad=False)
    avg=avg.reshape(*p.shape[:2],18,p.shape[-1],FR).permute(0,1,4,2,3)
    band=torch.arange(18,dtype=p.dtype).reshape(1,1,1,18,1).expand(*p.shape[:-1],1)
    x=torch.cat((p,shift(-2),shift(2),avg,band/17,(band<4).float()),-1)
    if contextual:
        # Diagnosed failure: local per-band source ratios discard cross-band
        # context when quiet impacts and speech share a frequency. Supply the
        # full-spectrum role-energy distribution across six ordered groups.
        # Pooling is deterministic, data-independent and offline-only.
        # All quantities are observable from the mixture and separated roles.
        # Use log energies to maintain weak-signal resolution.
        group_energy=[]
        for k in range(0,18,3):
            z=torch.cat((o[...,0,None],candidates[...,:4,0],
                torch.stack([v[...,0] for v in nuisance],-1)),-1)[...,k:k+3,:]
            group_energy.append(torch.log1p(z.square().mean(-2).sqrt()*1800))
        global_context=torch.cat(group_energy,-1).unsqueeze(-2).expand(*p.shape[:-1],42)
        # 50–150ms future/past context is legitimate only for offline teacher.
        x=torch.cat((x,global_context,shift(-10),shift(10),shift(-30),shift(30)),-1)
    # Only training/evaluation targets read clean observations, never feed to x.
    target=exact_renderer_target(root) if training else None
    return x,candidates,o,target

class SourceAdapter(nn.Module):
    def __init__(self,dim,width=48):
        super().__init__()
        self.net=nn.Sequential(nn.Linear(dim,width),nn.SiLU(),nn.Linear(width,width),nn.SiLU(),nn.Linear(width,10))
        nn.init.zeros_(self.net[-1].weight);nn.init.constant_(self.net[-1].bias,-1)
        # Prefer pretrained negative/hybrid evidence at start, not V2 leakage.
        with torch.no_grad():self.net[-1].bias.reshape(2,5)[:,2:4]=1
    def forward(self,x,c):
        w=self.net(x).reshape(*x.shape[:-1],2,5).softmax(-1)
        level=(w[...,0,:]*c[...,0]).sum(-1)
        rise=torch.minimum((w[...,1,:]*c[...,1]).sum(-1),level)
        return torch.stack((level,rise),-1)

AGGREGATE_POLICIES=('per-grip-legacy','level-history-v1')


def aggregate_policy_for(rise_policy,requested=None):
    policy=requested if requested is not None else AGGREGATE_POLICIES[0 if rise_policy==RISE_POLICIES[1] else 1]
    if policy not in AGGREGATE_POLICIES:raise ValueError('unknown aggregate flux policy')
    return policy


def aggregate_flux(levels):
    """Exact Router.Band.Flux recurrence for aggregate per-band energy.
    Each clip begins with a fresh renderer; never share EMA state across
    independent clips. A future streaming deployment must carry this state.
    Input is (clip, frame, band, grip), no source identities or lookahead."""
    level=np.asarray(levels,dtype=np.float64)
    if level.ndim!=4 or level.shape[-1]!=2 or not np.isfinite(level).all() or np.any(level<0):
        raise ValueError('invalid aggregate level sequence')
    energy=np.linalg.norm(level,axis=-1)
    avg=np.zeros((energy.shape[0],energy.shape[2]),dtype=np.float64)
    out=np.empty_like(energy)
    for i in range(energy.shape[1]):
        d=energy[:,i]-avg
        out[:,i]=np.maximum(0,d)
        avg+=np.where(d>0,.6,.08)*d
    return out


def evidence_with_prediction(root,pred,aggregate_policy=AGGREGATE_POLICIES[0]):
    """One construction path for actual replay and exact target derivation.
    The learned level/rise fields never replace observable pan or timing.
    Reject broadcastable but wrong-shaped predictions instead of silently
    replaying a single clip over the whole benchmark.
    """
    e=np.fromfile(root/'observed.ev','<f8').reshape(-1,FR,128)
    b=e[...,:126].reshape(-1,FR,18,7)
    p=pred.detach().cpu().numpy()
    if p.shape!=(len(e),2,FR,18,2) or not np.isfinite(p).all():
        raise ValueError('invalid direct tactile prediction shape or value')
    if np.any(p<0) or np.any(p>2) or np.any(p[...,1]>p[...,0]+1e-7):
        raise ValueError('invalid direct tactile level/rise evidence')
    for side in (0,1):b[...,side]=p[:,side,...,0];b[...,side+2]=p[:,side,...,1]
    if aggregate_policy=='per-grip-legacy':
        b[...,6]=np.sqrt(b[...,2]**2+b[...,3]**2)
    elif aggregate_policy=='level-history-v1':
        b[...,6]=aggregate_flux(b[...,:2])
    else:raise ValueError('unknown aggregate flux policy')
    return e


def exact_renderer_target(root):
    """Feasible clean-informed training target under the unchanged actual
    guard and the same mix spatial evidence used at inference.
    This is supervision only, never an input to a realistic inference.
    """
    clean=field(root/'clean.ev')
    # The raw observer rise can be greater than level; the C# guard caps it.
    clean=torch.stack((clean[...,0],torch.minimum(clean[...,1],clean[...,0])),-1)
    proposal=evidence_with_prediction(root,clean)
    with tempfile.TemporaryDirectory() as tmp:
        a=Path(tmp)/'proposal.ev';b=Path(tmp)/'guarded.ev'
        proposal.tofile(a)
        run('tactile-bound',a,root/'observed.ev',b,'per-band')
        return field(b)


def render(root,out,tag,pred,aggregate_policy=AGGREGATE_POLICIES[0]):
    e=evidence_with_prediction(root,pred,aggregate_policy)
    ev=out/(tag+'.ev');raw=out/(tag+'.raw');e.tofile(ev)
    run('semantic-render',ev,root/'observed.ev',raw,PROFILE)
    r=assess(root,raw);atomic(out/(tag+'.json'),r);ev.unlink();raw.unlink()
    return summarize(r)

def diagnose(root,folder):
    x,c,o,t=prepare(root,folder,True)
    levels=t[::2,...,0];rises=t[::2,...,1]
    stats={}
    for i,name in enumerate(['v2','positive','negative','hybrid']):
        z=c[::2,...,i,:]
        # Source-conditioned fields may miss actual detector threshold even
        # when energy is present elsewhere. Analyze exact production observer.
        def ratio(a,b,threshold):
            active=b>threshold
            return float(((a<threshold)&active).sum()/active.sum().clamp_min(1))
        stats[name]=dict(field_relative_error=float((z-t[::2]).norm()/t[::2].norm().clamp_min(1e-9)),
          missed_level_008=ratio(z[...,0],levels,.008),missed_rise_012=ratio(z[...,1],rises,.012),
          quiet_level_ratio=float(z[1::2,...,0].norm()/levels[1::2].norm().clamp_min(1e-9)))
    atomic(folder/'field-diagnosis.json',stats);print(stats,flush=True)

def loss(p,t,phase,event_context=False):
    pos=p[::2];ref=t[::2];null=p[1::2]
    peak=ref.amax((1,2,3,4),keepdim=True).clamp_min(2e-5)
    r=ref/peak;u=pos/peak;v=null/peak
    w=.03+r.sqrt()
    err=(u-r)
    def weighted(v):return (v*w).sum((1,2,3,4))/w.sum((1,2,3,4)).clamp_min(1e-8)
    physical=(weighted(err.square())+1.5*weighted((-err).clamp_min(0).square())).mean()
    envelope=(u[...,0].square().sum((-1,-3))+1e-12).sqrt()
    expected=(r[...,0].square().sum((-1,-3))+1e-12).sqrt()
    physical+=.2*(envelope-expected).abs().mean()
    if event_context:
        # Explicit recovery of relative event timing and intensity. Normalize
        # per independent event rather than allowing loud events to dominate.
        active=expected>=.2*expected.amax(-1,keepdim=True).clamp_min(1e-5)
        denom=expected.clamp_min(.025)
        relative=(envelope-expected)/denom
        event=((relative.square()+relative.clamp_max(0).square()*2)*active).sum(-1)/active.sum(-1).clamp_min(1)
        physical+=.15*event.mean()
    if phase==0:return physical
    paired=(u-v).clamp_min(0)
    contrast=weighted((paired-r).square()).mean()
    # Separate explicit control penalty, normalized by corresponding physical
    # event scale; never use the paired control during inference.
    control=v.square().mean()
    if event_context:
        co=(paired[...,0].square().sum((-1,-3))+1e-12).sqrt()
        miss=(((co-expected)/expected.clamp_min(.025)).clamp_max(0).square()*active).sum(-1)/active.sum(-1).clamp_min(1)
        physical+=.25*miss.mean()
    return physical+(.5 if phase==1 else 1.)*contrast+(.025 if phase==1 else .10)*control

CONTRAST_POLICIES=('legacy-clamped','signed-v1')


def contrast_policy_for(rise_policy,requested=None):
    policy=requested if requested is not None else CONTRAST_POLICIES[0 if rise_policy==RISE_POLICIES[1] else 1]
    if policy not in CONTRAST_POLICIES:raise ValueError('unknown paired contrast policy')
    return policy


def paired_recovery_contrast(u,v,policy):
    """A negative mixture-minus-control estimate is a miss, not a zero-gradient
    region. Use signed contrast in the field recovery surrogate; keep clamped
    nonnegative contrast for energy/envelope scoring. Training only."""
    if policy not in CONTRAST_POLICIES:raise ValueError('unknown paired contrast policy')
    signed=u-v
    return signed.clamp_min(0) if policy=='legacy-clamped' else signed


def balanced_loss(p,t,phase,contrast_policy='legacy-clamped'):
    """Active-event-first objective. The old squared loss averaged thousands
    of inactive cells, whose large nuisance energy overwhelmed quiet events.
    Normalize positive-active and negative/inactive groups separately; bound
    the influence of overshoots without excusing them, and prioritize missing
    relative intensity and onset before the nuisance-only penalty.
    """
    if contrast_policy not in CONTRAST_POLICIES:raise ValueError('unknown paired contrast policy')
    pos=p[::2];ref=t[::2];null=p[1::2]
    peak=ref.amax((1,2,3,4),keepdim=True).clamp_min(2e-5)
    r=ref/peak;u=pos/peak;v=null/peak
    active=r>=.035;inactive=~active
    def group(e,mask):
        w=mask.to(e.dtype);return ((e*w).sum((1,2,3,4))/w.sum((1,2,3,4)).clamp_min(1)).mean()
    def robust(e):return torch.sqrt(e.square()+.01)-.1
    def recovery(z):
        delta=(z-r)/r.clamp_min(.035)
        # Relative fidelity, equal weight for each event, not every silent cell.
        return group(robust(delta)+2.0*robust(delta.clamp_max(0)),active)
    physical=recovery(u)
    # Silence / irrelevant-band errors stay explicit rather than dominating
    # active recovery; bounded-influence relative loss avoids runaway gain.
    inactive_loss=group(robust(u-r),inactive)
    physical+=.04*inactive_loss
    if phase==0:return physical
    contrast=(u-v).clamp_min(0)
    physical+=.65*recovery(paired_recovery_contrast(u,v,contrast_policy))
    # Guard complete event envelope, not isolated threshold crossings.
    env=(contrast[...,0].square().sum((-1,-3))+1e-12).sqrt()
    truth=(r[...,0].square().sum((-1,-3))+1e-12).sqrt()
    mask=truth>=.2*truth.amax(-1,keepdim=True).clamp_min(.01)
    d=(env-truth)/truth.clamp_min(.025)
    physical+=.3*((robust(d)+2*robust(d.clamp_max(0)))*mask).sum(-1).div(mask.sum(-1).clamp_min(1)).mean()
    physical+=(.01 if phase==1 else .07)*robust(v).mean()
    return physical

def key(stats,v2):
    a=stats['all'];q=stats['quiet'];b=v2['all'];bq=v2['quiet']
    gate=credible_summary(v2,stats)
    return (int(gate),min(q['strict'],a['strict']),a['strict'],a['relaxed'],min(a['attenuation_db'],15))

def fit(train,tfold,dev,dfold,out,steps=600,threads=4,extra=None,event_context=False,balanced=False):
    torch.set_num_threads(threads);torch.manual_seed(601028)
    x,c,o,t=prepare(train,tfold,True,event_context);vx,vc,vo,_=prepare(dev,dfold,False,event_context)
    base_count=len(x);extra_ids=[]
    for root,cache in extra or []:
        if read(cache/'inference.json')['weights']!=read(tfold/'inference.json')['weights']:raise ValueError('incompatible additional basis')
        xx,cc,oo,tt=prepare(root,cache,True,event_context)
        x=torch.cat((x,xx));c=torch.cat((c,cc));o=torch.cat((o,oo));t=torch.cat((t,tt))
        extra_ids.append(digest(root/'cases.json'))
    # Standardize input features only, no target-based normalizers at inference.
    dims=(0,1,2,3);mean=x.mean(dims);std=x.std(dims).clamp_min(.05)
    x=(x-mean)/std;vx=(vx-mean)/std
    measure=(balanced_loss if balanced else lambda p,t,phase:loss(p,t,phase,event_context))
    model=SourceAdapter(x.shape[-1]);opt=torch.optim.Adam(model.parameters(),lr=.002)
    out.mkdir(exist_ok=False,parents=True);v2=summarize(read(dev/'v2.json'));best=(-1,);curve=[]
    rng=np.random.default_rng(601028);n=len(x)//2
    for i in range(steps+1):
        phase=0 if i<steps//3 else 1 if i<2*steps//3 else 2
        if i%100==0 or i==steps:
            model.eval()
            with torch.no_grad():pred=model(vx,vc);tr=model(x,c)
            metrics=render(dev,out,f'dev-{i}',pred);training=render(train,out,f'train-{i}',tr[:base_count])
            k=key(metrics,v2);row=dict(step=i,phase=phase,dev=metrics,train=training,loss=float(measure(tr,t,phase)),score=k)
            curve.append(row)
            cp=dict(model=model.state_dict(),optimizer=opt.state_dict(),mean=mean,std=std,step=i,dim=x.shape[-1],foundation=read(tfold/'inference.json')['weights'],training=digest(train/'cases.json'),development=digest(dev/'cases.json'),extra_training=extra_ids,event_context=event_context,balanced=balanced)
            torch.save(cp,out/f'step-{i:04d}.pt')
            if k>best:best=k;torch.save(cp,out/'best.pt')
            atomic(out/'train.json',dict(curve=curve,best_score=best,best_checkpoint=digest(out/'best.pt'),qualified=False))
            print(row,flush=True)
        if i==steps:break
        model.train();ids=np.array([[j*2,j*2+1] for j in rng.choice(n,min(n,8),replace=False)]).flatten()
        p=model(x[ids],c[ids]);l=measure(p,t[ids],phase);opt.zero_grad();l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),10.);opt.step()

def evaluate(root,folder,checkpoint,out,threads=4):
    torch.set_num_threads(threads);s=torch.load(checkpoint,weights_only=True,map_location='cpu')
    if read(folder/'inference.json')['weights']!=s['foundation']:raise ValueError('pretrained basis mismatch')
    if digest(root/'cases.json') in [s['training'],s['development'],*s.get('extra_training',[])]:raise ValueError('not an independent panel')
    x,c,o,_=prepare(root,folder,False,s.get('event_context',False));m=SourceAdapter(s['dim']);m.load_state_dict(s['model']);m.eval()
    out.mkdir(exist_ok=False,parents=True)
    with torch.no_grad():p=m((x-s['mean'])/s['std'],c)
    result=render(root,out,'adapted',p);v2=summarize(read(root/'v2.json'))
    early=bool(key(result,v2)[0]);original=compare(read(root/'v2.json'),read(out/'adapted.json'))
    credible=early and original['credible_learnability']
    atomic(out/'result.json',dict(candidate=result,v2=v2,selection_gate=early,original_learnability=original['credible_learnability'],gate=credible,production_qualified=False,checkpoint=digest(checkpoint)))
    print(result,'selection gate',early,'credible gate',credible,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True)
    q=sp.add_parser('diagnose');q.add_argument('panel',type=Path);q.add_argument('cache',type=Path)
    q=sp.add_parser('fit')
    for k in ('train','train_cache','dev','dev_cache','out'):q.add_argument(k,type=Path)
    q.add_argument('--steps',type=int,default=600);q.add_argument('--threads',type=int,default=4);q.add_argument('--extra',nargs=2,action='append',type=Path,default=[]);q.add_argument('--event-context',action='store_true');q.add_argument('--balanced',action='store_true')
    q=sp.add_parser('evaluate')
    for k in ('panel','cache','checkpoint','out'):q.add_argument(k,type=Path)
    a=p.parse_args()
    if a.cmd=='diagnose':diagnose(a.panel.resolve(),a.cache.resolve())
    elif a.cmd=='fit':fit(a.train.resolve(),a.train_cache.resolve(),a.dev.resolve(),a.dev_cache.resolve(),a.out.resolve(),a.steps,a.threads,[(r.resolve(),c.resolve()) for r,c in a.extra],a.event_context,a.balanced)
    else:evaluate(a.panel.resolve(),a.cache.resolve(),a.checkpoint.resolve(),a.out.resolve())
