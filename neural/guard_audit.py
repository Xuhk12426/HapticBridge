"""Clean-informed guard feasibility; never an inference qualification.
Compare the unchanged strict per-band guard, previous whole-bank option, and
one-neighbor conservative transport with identical 160-hop renderer resets.
"""
import argparse
from pathlib import Path
import numpy as np
from local_guard import atomic,digest,read
from semantic_render import run,PROFILE
from final_mixture_eval import assess
from teacher_learning_gate import summarize

def direct(p,m,out,mode):
    run('tactile-bound',p,m,out,mode)
    return np.fromfile(out,'<f8').reshape(-1,128)

def assert_invariants(p,m,o):
    p=np.asarray(p).reshape(-1,128);m=np.asarray(m).reshape(-1,128);o=np.asarray(o).reshape(-1,128)
    if p.shape!=m.shape or p.shape!=o.shape or not np.isfinite(o).all():raise AssertionError('invalid guard output')
    b=lambda a:a[:,:126].reshape(-1,18,7)
    pred,obs,v=map(b,(p,m,o))
    assert np.all(v[:,:,:4]>=0)
    assert np.all(v[:,:,:2]<=pred[:,:,:2]+1e-12)
    assert np.all(v[:,:,2:4]<=v[:,:,:2]+1e-12)
    assert np.all(v[:,:,:2][obs[:,:,:2]==0]==0)
    assert np.all(v[:,:,6]<=np.sqrt(np.sum(v[:,:,:2]**2,axis=2))+1e-12)
    for lo,hi in ((0,4),(4,18)):
        used=np.sum(v[:,lo:hi,:2]**2,axis=1)
        available=np.sum(obs[:,lo:hi,:2]**2,axis=1)
        assert np.all(used<=available+1e-10), 'exceeds per-grip bank observer budget'
    # symmetric, opposed and timing invariants
    symmetric=(obs[:,:,5]>.99)&(abs(obs[:,:,4])<.01)&(abs(obs[:,:,0]-obs[:,:,1])<1e-7)
    assert np.all(v[:,:,0][symmetric]==v[:,:,1][symmetric])
    anti=(obs[:,:,5]<-.9)&(abs(obs[:,:,4])<.1)
    assert np.all(v[anti]==0)
    assert np.all(o[:,-1]<=m[:,-1]+1e-12)
    assert np.all(o[:,-1]<=p[:,-1]+1e-12)
    assert np.all((o[:,-2]==0)|(o[:,-2]==m[:,-2]))
    return dict(frames=len(p),maximum_bank_ratio=max(float(np.max(np.sum(v[:,lo:hi,:2]**2,axis=1)/np.maximum(1e-18,np.sum(obs[:,lo:hi,:2]**2,axis=1)))) for lo,hi in ((0,4),(4,18))))

def adversarial(out,frames=10000):
    out.mkdir(exist_ok=False,parents=True);rng=np.random.default_rng(20261229)
    def random():
        a=np.zeros((frames,128),'<f8');b=a[:,:126].reshape(-1,18,7)
        b[:,:,:2]=rng.uniform(0,1.,(frames,18,2))
        b[:,:,2:4]=rng.uniform(0,1.,(frames,18,2))*b[:,:,:2]
        b[:,:,4:6]=rng.uniform(-1,1,(frames,18,2))
        b[:,:,6]=np.sqrt(np.sum(b[:,:,2:4]**2,axis=2))
        a[:,-2]=rng.integers(-32,33,frames);a[:,-1]=rng.random(frames)
        return a
    p=random();m=random();pb=p[:,:126].reshape(-1,18,7);mb=m[:,:126].reshape(-1,18,7)
    mb[::11,:,0]=0 # hard-panned dropout
    mb[::13,:,:2]=0 # zero evidence
    mb[::17,:,0]=mb[::17,:,1];mb[::17,:,4]=0;mb[::17,:,5]=1
    mb[::19,:,4]=0;mb[::19,:,5]=-1
    # Last 3 frames: distant donor, immediate donor, opposite grip only.
    p[-3:]=0;m[-3:]=0
    pb[-3:,4,0]=.4;mb[-3:,4,0]=1e-6
    mb[-3,17,0]=.8;mb[-2,5,0]=.8;mb[-1,5,1]=.8
    pp=out/'pred.ev';mm=out/'obs.ev';p.tofile(pp);m.tofile(mm)
    results={}
    for mode in ('per-band','bank','adjacent'):
        v=direct(pp,mm,out/(mode+'.ev'),mode)
        results[mode]=dict(**assert_invariants(p,m,v),adversarial_level=v[-3:,4*7].tolist())
    atomic(out/'audit.json',results)
    print(results,flush=True)
    return results

def panel(root,out):
    root=Path(root);out.mkdir(exist_ok=False,parents=True)
    meta=read(root/'cases.json')
    for name in ('mixed','clean'):
        if digest(root/(name+'.pcm'))!=meta[name]:raise ValueError('panel changed')
    pred=root/'clean.ev';obs=root/'observed.ev'
    p=np.fromfile(pred,'<f8').reshape(-1,128);m=np.fromfile(obs,'<f8').reshape(-1,128)
    result=dict(panel=digest(root/'cases.json'),diagnostic_only=True,arms={})
    for mode,command in [('per-band','semantic-render'),('bank','semantic-redistribute'),('adjacent','semantic-adjacent')]:
        ev=direct(pred,obs,out/(mode+'.ev'),mode)
        invariants=assert_invariants(p,m,ev)
        path=out/(mode+'.raw')
        run(command,pred,obs,path,PROFILE)
        r=assess(root,path);result['arms'][mode]=dict(invariants=invariants,summary=summarize(r),report=r)
        print(root.name,mode,result['arms'][mode]['summary']['all'],flush=True)
    result['v2']=assess(root,root/'v2.raw')
    atomic(out/'audit.json',result)
    return result

def rise_ceiling(root,out):
    """Diagnostic oracle only: quantify an architecturally unreachable rise
    target, independent of model training or semantic inference."""
    import torch
    from teacher_source_adapter import exact_renderer_target,field,render
    torch.set_num_threads(2)
    out.mkdir(exist_ok=False,parents=True)
    t=exact_renderer_target(root);o=field(root/'observed.ev')
    cap=torch.stack((t[...,0],torch.minimum(t[...,1],o[...,1])),dim=-1)
    w=t[::2,...,1];q=o[::2,...,1];excess=(w-q).clamp_min(0)
    mask=(w>=w.amax((1,2,3),keepdim=True).clamp_min(1e-7)*.035)&(w>1e-6)
    missed=(excess>1e-7)&mask
    r=dict(panel=digest(root/'cases.json'),diagnostic_only=True,active=int(mask.sum()),unreachable=int(missed.sum()),
         unreachable_fraction=float(missed.sum()/mask.sum().clamp_min(1)),rise_energy_loss=float(excess.norm()/w.norm().clamp_min(1e-12)),
         quiet_cases=[dict(index=k,ratio=float(excess[k].norm()/w[k].norm().clamp_min(1e-12)),unreachable=int(missed[k].sum())) for k,c in enumerate(read(root/'cases.json')['cases']) if c['level']==.1],
         exact=render(root,out,'exact',t),observed_rise_ceiling=render(root,out,'legacy-ceiling',cap))
    atomic(out/'rise-ceiling.json',r)
    print(root.name,r['unreachable_fraction'],r['rise_energy_loss'],r['exact']['all']['strict'],r['observed_rise_ceiling']['all']['strict'])
    return r


def stereo_flux(out):
    """Reproduce a global-rise bug with constant-total-energy moving signals.
    All input is original procedural test audio, not a natural-audio claim.
    Compare C# exported aggregate rise and actual renderer output."""
    from teacher_source_adapter import aggregate_flux
    out.mkdir(exist_ok=False,parents=True)
    t=np.arange(38400)/48000;f=.2*np.sin(2*np.pi*145*t);pan=(1+np.sin(2*np.pi*3*t))/2
    x=np.stack([np.stack([f*np.sqrt(1-pan),f*np.sqrt(pan)],axis=1),
                np.stack([f*(pan>.5),f*(pan<=.5)],axis=1),
                np.stack([f/np.sqrt(2),f/np.sqrt(2)],axis=1)])
    np.rint(x*32768).astype('<i2').tofile(out/'input.pcm')
    run('semantic-observe',out/'input.pcm',out/'input.ev',PROFILE)
    e=np.fromfile(out/'input.ev','<f8').reshape(3,160,128)
    b=e[...,:126].reshape(3,160,18,7)
    agg=b[...,6];old=np.linalg.norm(b[...,2:4],axis=-1);new=aggregate_flux(b[...,:2])
    r=dict(diagnostic_only=True,source='three original synthetic 145 Hz constant-power stereo movement cases',
        exact_aggregate_max_error=float(np.abs(new-agg).max()),legacy_aggregate_max_error=float(np.abs(old-agg).max()),
        false_impact_cells=((old>.012)&(agg<=.012)).sum((1,2)).tolist(),
        missing_impact_cells=((old<=.012)&(agg>.012)).sum((1,2)).tolist(),arms={})
    for name,pred in [('original',agg),('legacy',old),('derived',new)]:
        q=e.copy();q[...,:126].reshape(3,160,18,7)[...,6]=pred
        q.tofile(out/(name+'.ev'));run('semantic-render',out/(name+'.ev'),out/'input.ev',out/(name+'.raw'),PROFILE)
    ref=np.fromfile(out/'original.raw','<i2').astype(float)
    for name in ('legacy','derived'):
        y=np.fromfile(out/(name+'.raw'),'<i2').astype(float)
        r['arms'][name]=dict(relative_pcm_delta=float(np.linalg.norm(y-ref)/np.linalg.norm(ref)),max_pcm_delta=float(np.abs(y-ref).max()))
    atomic(out/'audit.json',r);print(r);return r


def fusion_checkpoint_predictions(checkpoint,pairs):
    """Shared forensic replay of one exact CPU fusion checkpoint; no fitting."""
    import torch
    from teacher_fusion_probe import bundle,FusionHead,extractor_signature
    from teacher_source_adapter import exact_renderer_target,RISE_POLICIES
    torch.set_num_threads(4)
    ck=torch.load(checkpoint,weights_only=True,map_location='cpu');m=FusionHead()
    m.load_state_dict(ck['model']);m.eval()
    for root,cache in pairs:
        if ck['config']['extractor']!=extractor_signature(cache):raise ValueError('incompatible checkpoint extractor')
        E,L,O,S=bundle(root,cache)
        with torch.no_grad():
            y=torch.cat([m(torch.from_numpy(np.array(E[i:i+8],dtype='f')),torch.from_numpy(np.array(L[i:i+8],dtype='f')),O[i:i+8],S[i:i+8],ck['norm'],ck['config']['mode'],ck['config'].get('rise_policy',RISE_POLICIES[1])) for i in range(0,len(O),8)])
        yield root,O,y,exact_renderer_target(root)[::2]


def contrast_gradient(checkpoint,pairs,out):
    """Quantify target-active cells with zero clamp gradient in saved fusion
    checkpoints. No training or held-out selection; only train/dev diagnostics."""
    import torch
    results={}
    for root,O,y,target in fusion_checkpoint_predictions(checkpoint,pairs):
        peak=target.amax((1,2,3,4),keepdim=True).clamp_min(2e-5)
        ref=target/peak;u=y[::2]/peak;v=y[1::2]/peak
        mask=ref>=.035;dead=(u-v<0)&mask
        quiet=torch.tensor([c['level']==.1 for c in read(root/'cases.json')['cases']])
        def count(d,m):return dict(dead=int(d.sum()),active=int(m.sum()),fraction=float(d.sum()/m.sum().clamp_min(1)))
        results[root.name]=dict(panel=digest(root/'cases.json'),all=count(dead,mask),quiet=count(dead[quiet],mask[quiet]))
    r=dict(diagnostic_only=True,checkpoint=digest(checkpoint),panels=results);atomic(out,r);return r


def field_stage(checkpoint,pairs,out,replay_aggregate=False):
    """Trace target-active fields through actual predicted and observed
    mixtures/control contrast, optionally replay identical predictions under
    both aggregate policies (development diagnostics, no new inference method).
    """
    import torch
    from teacher_source_adapter import render
    out.mkdir(exist_ok=False,parents=True);results={}
    for root,O,y,T in fusion_checkpoint_predictions(checkpoint,pairs):
        rr=[]
        for i,c in enumerate(read(root/'cases.json')['cases']):
            record=dict(index=i,quiet=c['level']==.1,difficulty=c.get('difficulty'))
            for k,name in enumerate(('level','rise')):
                target=T[i,...,k];active=target>=max(1e-6,float(target.max())*.035)
                if not active.any():continue
                ref=target[active];den=ref.norm().clamp_min(1e-12)
                obs=O[2*i,...,k];ctrl=O[2*i+1,...,k]
                vals=dict(v2_observed=obs,predicted=y[2*i,...,k],
                     v2_pair_contrast=(obs-ctrl).clamp_min(0),predicted_pair_contrast=(y[2*i,...,k]-y[2*i+1,...,k]).clamp_min(0))
                record[name]={}
                for label,v in vals.items():
                    z=v[active]
                    record[name][label]=dict(rms_ratio=float(z.norm()/den),cosine=float(torch.dot(z,ref)/(z.norm().clamp_min(1e-12)*den)),underactive=float((z<.5*ref).float().mean()))
            rr.append(record)
        result=dict(case_sha=digest(root/'cases.json'),rows=rr)
        if replay_aggregate:
            d=out/root.name;d.mkdir()
            result['aggregate']={name:render(root,d,name,y,policy) for name,policy in [('legacy','per-grip-legacy'),('derived','level-history-v1')]}
        results[root.name]=result
    r=dict(checkpoint=digest(checkpoint),diagnostic_only=True,results=results)
    atomic(out/'result.json',r);return r


if __name__=='__main__':
    a=argparse.ArgumentParser();s=a.add_subparsers(dest='action',required=True)
    p=s.add_parser('random');p.add_argument('out',type=Path)
    p=s.add_parser('panel');p.add_argument('root',type=Path);p.add_argument('out',type=Path)
    p=s.add_parser('rise-ceiling');p.add_argument('root',type=Path);p.add_argument('out',type=Path)
    p=s.add_parser('stereo-flux');p.add_argument('out',type=Path)
    p=s.add_parser('contrast-gradient');p.add_argument('checkpoint',type=Path);p.add_argument('out',type=Path);p.add_argument('--pair',action='append',nargs=2,type=Path,required=True)
    p=s.add_parser('field-stage');p.add_argument('checkpoint',type=Path);p.add_argument('out',type=Path);p.add_argument('--pair',action='append',nargs=2,type=Path,required=True);p.add_argument('--replay-aggregate',action='store_true')
    x=a.parse_args()
    if x.action=='random':adversarial(x.out)
    elif x.action=='panel':panel(x.root,x.out)
    elif x.action=='rise-ceiling':rise_ceiling(x.root,x.out)
    elif x.action=='stereo-flux':stereo_flux(x.out)
    elif x.action=='contrast-gradient':contrast_gradient(x.checkpoint,x.pair,x.out)
    else:field_stage(x.checkpoint,x.pair,x.out,x.replay_aggregate)
