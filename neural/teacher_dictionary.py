"""Independent learned acoustic dictionary for source-conditioned correction.

Use every audited training recording (not just 128 paired scenes). Learn
nonnegative spectro-temporal role atoms on shared bandwidth augmentations.
Infer role activations from observed mixture only, with optional cinematic
separator prior. Preserve original phase and apply the production observer and
direct evidence guard, never produce listening audio or physical claims.
"""
import argparse,collections,time
from pathlib import Path
import numpy as np
import torch
from scipy.signal import resample_poly
from sklearn.cluster import MiniBatchKMeans
from threadpoolctl import threadpool_limits
import soundfile as sf
from local_guard import atomic,digest,read
from semantic_train import corpus
from teacher_source_conditioned import CLIP,CONTEXT,CENTER,RATE,score_wave
from teacher_basic_fit import DEV_GROUPS
from teacher_learning_gate import summarize

NFFT=1024;HOP=240;BINS=96;ROLES=('physical','dialogue','music');EPS=1e-9
FREQ=np.arange(NFFT//2+1)*RATE/NFFT
# Include bins from DC through Nyquist; fine lower-frequency resolution.
EDGES=np.r_[0,np.geomspace(47,24001,BINS)]
MAP=np.minimum(BINS-1,np.searchsorted(EDGES[1:],FREQ,side='right'))
MATRIX=np.zeros((BINS,len(FREQ)),'f')
MATRIX[MAP,np.arange(len(FREQ))]=1
# Some log-spaced bins below FFT resolution are empty. Keep fixed map and
# explicitly avoid pretending these are independently resolvable.
MATRIX/=np.maximum(1,MATRIX.sum(1,keepdims=True))

def stft(x):
    return torch.stft(torch.from_numpy(np.ascontiguousarray(x,dtype='float32')),NFFT,HOP,window=torch.hann_window(NFFT),return_complex=True)
def spectrum(z):
    return torch.from_numpy(MATRIX)@z.abs().square()
def patches(p):
    # [channel, band, time] -> [channel,time,3*band]. Five-ms timing is
    # preserved, neighboring frames add 20ms past/future context.
    index=torch.arange(p.shape[-1])
    return torch.cat([p[..., (index+k).clamp(0,p.shape[-1]-1)] for k in (-4,0,4)],dim=-2).transpose(-1,-2)
def normalize(z):
    return z/z.sum(-1,keepdim=True).clamp_min(EPS)

def fit(root,out,seed,atoms):
    torch.set_num_threads(2);rng=np.random.default_rng(seed)
    records=[r for r in corpus(root) if r['split']=='train' and r['group'] not in DEV_GROUPS]
    out.mkdir(exist_ok=False,parents=True);bank={k:[] for k in ROLES};used=collections.Counter();ids=[]
    for i,r in enumerate(records):
        try:
            with sf.SoundFile(r['path']) as f:
                sr=f.samplerate;start=int(rng.integers(max(1,len(f)-sr*5+1)));f.seek(start)
                x=f.read(min(len(f)-start,int(sr*5)),always_2d=True,dtype='float32')
            if len(x)<256:continue
            import math
            d=math.gcd(RATE,sr);x=resample_poly(x,RATE//d,sr//d,axis=0).T
            p=spectrum(stft(x));v=patches(p)
            active=v.sum(-1)>max(EPS,float(v.sum(-1).max())*.001)
            a=v[active]
            if not len(a):continue
            k=min(36,len(a));a=a[torch.from_numpy(rng.choice(len(a),size=k,replace=False))]
            # Bandwidth and spectral tilt augmentations apply identically to
            # every role. Source originals remain untouched.
            rows=[]
            for upper in (24000,8000,4000):
                z=a.clone();keep=torch.from_numpy(np.tile(EDGES[:-1]<upper,3))
                z[:,~keep]=0
                tilt=torch.from_numpy(np.tile((np.maximum(50,EDGES[:-1])/1000)**rng.uniform(-.35,.35),3)).float()
                z*=tilt;rows.append(normalize(z).numpy())
            bank[r['label']].append(np.concatenate(rows));used[r['label']]+=1;ids.append(r['sha256'])
        except Exception as e:print('skip',r['sha256'],str(e),flush=True)
        if i%250==0:print('dictionary sources',i,len(records),dict(used),flush=True)
    result=[];role_ids=[];stats={}
    with threadpool_limits(limits=4):
        for tag,role in enumerate(ROLES):
            data=np.concatenate(bank[role]);n=min(atoms[tag],len(data))
            # Sqrt embedding makes weak-frequency shape important, while the
            # resulting atom remains nonnegative power, suitable for NMF.
            k=MiniBatchKMeans(n_clusters=n,random_state=seed,batch_size=1024,max_iter=30,n_init=2,reassignment_ratio=.004)
            k.fit(np.sqrt(data))
            basis=k.cluster_centers_**2;basis/=basis.sum(1,keepdims=True).clip(EPS)
            result.append(basis.astype('f'));role_ids.extend([tag]*n)
            stats[role]=dict(recordings=used[role],patches=len(data),atoms=n,inertia=float(k.inertia_))
    np.savez_compressed(out/'dictionary.npz',basis=np.concatenate(result),roles=np.array(role_ids))
    atomic(out/'training.json',dict(seed=seed,manifest=digest(root/'manifest.jsonl'),recordings=ids,stats=stats,sha256=digest(out/'dictionary.npz'),production_qualified=False))
    print(stats,flush=True)

@torch.no_grad()
def role_power(p,basis,roles,prior=None,steps=36):
    v=patches(p);shape=v.shape
    # Multiplicative nonnegative KL updates with sparse activations. Scale
    # normalized patches only; reconstruct relative role powers, not gain.
    v=normalize(v.reshape(-1,3*BINS)).T.contiguous()
    W=basis.T.contiguous()
    H=torch.full((len(basis),v.shape[1]),1/len(basis))
    if prior is not None:
        # A prior from pretrained separation is soft, not a hard gate.
        # Mismatch can restore a quiet physical atom despite weak initial SFX.
        q=prior.transpose(-1,-2).reshape(-1,3).T.clamp_min(.04)
        H*=q[roles]
    for _ in range(steps):
        wh=(W@H).clamp_min(EPS)
        H*= (W.T@(v/wh))/(1.025)
        H=H.clamp_min(EPS)
    center=W[BINS:2*BINS]
    contrib=torch.stack([center[:,roles==r]@H[roles==r] for r in range(3)])
    contrib=contrib.transpose(-1,-2).contiguous().reshape(3,*shape[:-1],BINS).permute(1,0,3,2)
    return contrib/contrib.sum(1,keepdim=True).clamp_min(EPS)

@torch.no_grad()
def infer(root,cache,model,out,threads,standalone=False):
    torch.set_num_threads(threads);out.mkdir(exist_ok=False,parents=True)
    state=read(model/'training.json');path=model/'dictionary.npz'
    if state['sha256']!=digest(path):raise ValueError('dictionary changed')
    d=np.load(path);basis=torch.from_numpy(d['basis']);roles=torch.from_numpy(d['roles'])
    if not standalone and read(cache/'inference.json')['panel']!=digest(root/'cases.json'):raise ValueError('wrong separation cache')
    x=np.fromfile(root/'mixed.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    stems=None if standalone else np.load(cache/'stems.npy',allow_pickle=False);results={}
    outputs={k:np.zeros_like(x) for k in (['dictionary'] if standalone else ['dictionary','prior-hybrid','conservative-union'])}
    start=time.monotonic()
    for i in range(0,len(x),4):
        a=x[i:i+4]
        z=stft(a.transpose(0,2,1).reshape(-1,CLIP))
        p=spectrum(z);post=role_power(p,basis,roles)
        masks={'dictionary':post[:,0]}
        if not standalone:
            s=stems[i:i+4]
            sz=stft(s.transpose(0,3,1,2).reshape(-1,CLIP)).reshape(len(z),3,*z.shape[1:])
            sp=spectrum(sz.flatten(0,1)).reshape(len(z),3,BINS,-1)
            den=sp.sum((1,2));prior=sp.sum(2)/den[:,None,:].clamp_min(EPS)
            hy=role_power(p,basis,roles,prior)
            prev=sp[:,0]/sp.sum(1).clamp_min(EPS)
            masks.update({'prior-hybrid':hy[:,0],'conservative-union':torch.maximum(hy[:,0],prev)})
        for name,m in masks.items():
            mask=torch.sqrt(m[:,MAP].clamp(0,1))
            y=torch.istft(z*mask,NFFT,HOP,window=torch.hann_window(NFFT),length=CLIP)
            outputs[name][i:i+len(a)]=y.reshape(len(a),2,CLIP).transpose(1,2).numpy()
        if i%16==0:print('dictionary inference',i,len(x),flush=True)
    for name,y in outputs.items():results[name]=score_wave(root,out,name,y);print(name,results[name],flush=True)
    atomic(out/'comparison.json',dict(dictionary=state['sha256'],panel=digest(root/'cases.json'),v2=summarize(read(root/'v2.json')),oracle=summarize(read(root/'oracle.json')),results=results,elapsed_seconds=time.monotonic()-start,production_qualified=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='action',required=True)
    q=sp.add_parser('fit');q.add_argument('corpus',type=Path);q.add_argument('out',type=Path);q.add_argument('--seed',type=int,default=922054);q.add_argument('--atoms',nargs=3,type=int,default=[128,96,96])
    q=sp.add_parser('infer')
    for k in ('panel','cache','model','out'):q.add_argument(k,type=Path)
    q.add_argument('--threads',type=int,default=3);q.add_argument('--standalone',action='store_true');a=p.parse_args()
    if a.action=='fit':fit(a.corpus.resolve(),a.out.resolve(),a.seed,a.atoms)
    else:infer(a.panel.resolve(),a.cache.resolve(),a.model.resolve(),a.out.resolve(),a.threads,a.standalone)
