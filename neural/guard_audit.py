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

if __name__=='__main__':
    a=argparse.ArgumentParser();s=a.add_subparsers(dest='action',required=True)
    p=s.add_parser('random');p.add_argument('out',type=Path)
    p=s.add_parser('panel');p.add_argument('root',type=Path);p.add_argument('out',type=Path)
    x=a.parse_args()
    if x.action=='random':adversarial(x.out)
    else:panel(x.root,x.out)
