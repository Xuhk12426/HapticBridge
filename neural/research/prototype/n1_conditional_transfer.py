"""Corrective source-transfer experiment, original base terms and one training-only aux."""
import math,statistics
from copy import deepcopy
import numpy as np
import torch
import train_expanded_curriculum as old
from on_demand_curriculum import Sample,digest

SCHEMA='HB-N1-ALIGNED-CONDITIONAL-TRANSFER-1'
ABS_FLOOR=10**(-70/10)
REL_FLOOR=.01

def split_replay(s):
    t=s.targets;lo,hi=s.score_start,s.score_stop
    if not np.isfinite(t).all() or not np.isfinite(s.mixture).all():raise ValueError('invalid aligned source')
    keep=[i for i in (1,2) if t[i].any()]
    if len(keep)!=1 or not t[0,:,lo:hi].any() or not t[keep[0],:,lo:hi].any():raise ValueError('aligned DX+one retained source with real scored support required')
    if not np.array_equal(t.sum(axis=0),s.mixture):raise ValueError('exact original source sum')
    if not all(old.valid_pcm(w) for w in (s.mixture,t[0],t[keep[0]])):raise ValueError('invalid PCM; no clamp/scale')
    replays=[]
    for i in (0,keep[0]):
        q=np.zeros_like(t);q[i]=t[i];x=q.sum(axis=0)
        m=deepcopy(s.metadata);m['conditional_replay_role']=('speech','music','effects')[i]
        m['mixture_sha256']=digest(x.tobytes());m['target_sha256']=digest(q.tobytes())
        replays.append(Sample(x,q,lo,hi,m))
    return replays[0],replays[1],keep[0]

def terms_and_residual(head,s):
    x=torch.from_numpy(s.mixture[None]);t=old.make_targets(s,'n1');start,stop=s.score_start,s.score_stop
    if start%240 or stop%240 or x.shape[-1]-stop<511 or not start<stop:raise ValueError('aligned true scene geometry')
    if not torch.allclose(x,t.sum(1),rtol=0,atol=1e-7):raise ValueError('targets do not sum')
    z,sp,w=old.predict(head,x)
    tz=torch.stack([old.analyse(t[:,i]) for i in (0,1)],2)
    frame_start=torch.arange(z.shape[1])*old.HOP-old.PREFIX
    overlap=(torch.minimum(frame_start+old.FRAME,torch.tensor(stop))-torch.maximum(frame_start,torch.tensor(start))).clamp(0,old.FRAME)
    use=(overlap>0)&(frame_start>=0)&(frame_start+old.FRAME<=x.shape[-1])
    if not bool(use.any()):raise ValueError('no scored real frames')
    weights=(overlap[use].to(z.real.dtype)/old.FRAME).sqrt()
    a=sp[:,use]*weights[None,:,None,None,None];b=tz[:,use]*weights[None,:,None,None,None]
    mz=z[:,use]*weights[None,:,None,None]
    spec=old.clean_mean_role_errors(a.transpose(1,2),b.transpose(1,2),mz.abs().square().sum((1,2,3)),(2,3,4)).mean()
    wave=old.clean_mean_role_errors(w[...,start:stop],t[...,start:stop],x[...,start:stop].square().sum((1,2)),(2,3)).mean()
    over=(old.F.relu(w[:,1,:,:stop]-old.PCM_MAX)+old.F.relu(old.PCM_MIN-w[:,1,:,:stop])).square().flatten(1)
    pcm=(over.amax(1)+over.topk(min(64,over.shape[1]),dim=1).values.mean(1)+over.mean(1)).mean()
    return (spec,wave,pcm),w[:,1]

def base_terms(z):return z[0]+z[1]+20*z[2]

def bounded_transfer(rm,rd,target,dialogue):
    p2=target.square().mean()
    floor=((dialogue.square().mean()+p2)*REL_FLOOR).clamp_min(ABS_FLOOR)
    # Bound relative weight for weak p to 20 dB vs the combined clean energy,
    # not normalization of media or per-hop output gain.
    den=torch.maximum(p2,floor)
    loss=(rm-rd-target).square().mean()/den
    return loss,den,p2

def conditional_terms(head,pair):
    d,p,i=split_replay(pair)
    bp,rm=terms_and_residual(head,pair);bd,rd=terms_and_residual(head,d);bk,rp=terms_and_residual(head,p)
    base=(base_terms(bp)+base_terms(bd)+base_terms(bk))/3
    lo,hi=pair.score_start,pair.score_stop
    target=torch.from_numpy(p.mixture[None,:,lo:hi]);dialogue=torch.from_numpy(d.mixture[None,:,lo:hi])
    aux,den,energy=bounded_transfer(rm[:,:,lo:hi],rd[:,:,lo:hi],target,dialogue)
    if not torch.isfinite(base) or not torch.isfinite(aux):raise ValueError('nonfinite aligned loss')
    r2=lambda x:np.mean(x.astype(np.float64).reshape(2,-1,240)**2,axis=(0,2))
    de,pe=r2(d.mixture[:,lo:hi]),r2(p.mixture[:,lo:hi])
    # Numeric activity, not semantic VAD. Fixed actual 5ms gate.
    da,pa=de>=ABS_FLOOR,pe>=ABS_FLOOR;overlap=da&pa;quiet=pa&(pe<=old.QUIET_RMS**2)
    return base,aux,{'pair':bp,'speech':bd,'retained':bk,'retained_role':('speech','music','effects')[i],
        'target_energy':float(den.detach()),'true_target_energy':float(energy.detach()),
        'floor_active':bool(den>energy),'pair_sha256':digest(pair.mixture.tobytes()),
        'dx_sha256':digest(d.mixture.tobytes()),'retained_sha256':digest(p.mixture.tobytes()),
        'active_dx':int(da.sum()),'active_p':int(pa.sum()),'active_overlap':int(overlap.sum()),
        'quiet_p':int(quiet.sum()),'quiet_overlap':int((quiet&da).sum()),
        'p_energy_overlap_fraction':float(pe[overlap].sum()/max(pe.sum(),1e-30)),
        'p_over_dx_db':10*math.log10(max(float(pe.sum()),1e-30)/max(float(de.sum()),1e-30)),
        'residual_calls':(rm,rd,rp)}

def norm(g):return math.sqrt(sum(float(x.detach().double().square().sum()) for x in g if x is not None))

def gradient_calibration(head,pairs):
    params=tuple(head.parameters());rows=[]
    for slot,s,source_cohort in pairs:
        b,c,m=conditional_terms(head,s)
        rm,rd,rp=m.pop('residual_calls')
        branch=torch.autograd.grad(c,(rm,rd),retain_graph=True,allow_unused=False)
        bg=torch.autograd.grad(b,params,retain_graph=True,allow_unused=False)
        cg=torch.autograd.grad(c,params,allow_unused=False)
        rows.append({'slot':slot,'role':m['retained_role'],'speech_cohort':source_cohort,'base_norm':norm(bg),'aux_norm':norm(cg),
          'aux_branch_norms':[norm([v]) for v in branch],'base':float(b.detach()),'aux':float(c.detach()),
          **{k:v for k,v in m.items() if k not in ('pair','speech','retained','retained_role')}})
    groups={'all':rows}
    for key in ('role','speech_cohort'):
        for val in sorted({r[key] for r in rows}):groups[key+':'+str(val)]=[r for r in rows if r[key]==val]
    med={k:{'base':statistics.median(r['base_norm'] for r in v),'aux':statistics.median(r['aux_norm'] for r in v)} for k,v in groups.items()}
    if any(not math.isfinite(q['base']) or not math.isfinite(q['aux']) or min(q['base'],q['aux'])<=0 for q in med.values()):raise ValueError('unsupported calibration; no substitute lambda')
    coefficient=min(1.,min(.25*q['base']/q['aux'] for q in med.values()))
    if any(any(not math.isfinite(v) or v<=0 for v in r['aux_branch_norms']) for r in rows):raise ValueError('conditional branch gradient unsupported')
    return {'rows':rows,'group_medians':med,'coefficient':coefficient,
            'scaled_median_ratios':{k:coefficient*q['aux']/q['base'] for k,q in med.items()},
            'scaled_per_draw_ratios':[coefficient*r['aux_norm']/max(r['base_norm'],1e-30) for r in rows], 'optimizer_updates':0}
