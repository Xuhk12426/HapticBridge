"""Direct tactile probe of native cinematic decoder features, before source
estimates can discard quiet game effects. Research only, offline context.
Unlike prior TIGER bottleneck probes, preserve the final frequency and time
decoder activations mapped onto the actual 18-band tactile observer.
"""
import argparse, hashlib,time
from pathlib import Path
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
from scipy.signal import resample_poly
from demucs.apply import apply_model
from local_guard import atomic,digest,read
from teacher_source_conditioned import load_mvsep,CONTEXT,CLIP,CENTER
from teacher_source_adapter import field,bounded,balanced_loss,render,key
from teacher_learning_gate import summarize,compare

CENTERS=torch.tensor([82,310,1300,4800,32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000])
FR=160;FEATS=192
def reduce_hidden(freq,temporal,valid,source_len):
    """Use overlapping, constant-Q pools at production band centers;
    interpolation is an offline acoustic representation, not exact phase or
    source coordinates. Keep temporal branch information for transients."""
    B,C,Fr,T=freq.shape
    if C!=48 or temporal.shape[1]!=48:raise ValueError('unexpected decoder structure')
    hz=torch.linspace(0,22050,Fr,device=freq.device)
    centers=CENTERS.to(hz.device).float()
    q=torch.tensor([1.]*4+[2.4]*14,device=hz.device)
    weight=torch.exp(-.5*((hz[None,:]-centers[:,None])/(centers[:,None]/q[:,None]).clamp_min(30)).square())
    weight/=weight.sum(1,keepdim=True).clamp_min(1e-9)
    # Pool spectral mean/energy rather than discard signed features.
    signed=torch.einsum('kf,bcft->bckt',weight,freq)
    rms=torch.einsum('kf,bcft->bckt',weight,freq.square()).clamp_min(1e-12).sqrt()
    v=torch.cat((signed,rms),1).reshape(B,96*18,T)
    # Map central scored 0.8s onto decoder timeline using actual centered pad.
    start=(valid-source_len)/2+CENTER*44100/48000
    at=(torch.arange(FR,device=freq.device)+.5)*44100*.005+start
    def gather(a):
        u=(at/valid*a.shape[-1]-.5).clamp(0,a.shape[-1]-1)
        left=u.floor().long();frac=u-left
        return a[...,left]*(1-frac)+a[...,(left+1).clamp_max(a.shape[-1]-1)]*frac
    f=gather(v).reshape(B,96,18,FR).permute(0,3,2,1)
    # Time-domain hidden branch capture is pooled at 5ms resolution; its
    # signed and RMS values distinguish waveform transients with no invented
    # direction. Mirror-padding boundaries remain outside scored center.
    t=torch.cat((F.adaptive_avg_pool1d(temporal,round(valid/220.5)),
                 F.adaptive_avg_pool1d(temporal.square(),round(valid/220.5)).clamp_min(1e-12).sqrt()),1)
    t=gather(t).transpose(1,2).unsqueeze(2).expand(B,FR,18,96)
    return torch.cat((f,t),-1)

@torch.inference_mode()
def cache(root,weights,out,threads,batch):
    torch.set_num_threads(threads);m=load_mvsep(weights);m.eval()
    r=read(root/'cases.json');identity=dict(panel=digest(root/'cases.json'),weights=digest(weights),features=FEATS)
    if r['context']!=digest(root/'context.pcm'):raise ValueError('panel changed')
    x=np.fromfile(root/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    out.mkdir(exist_ok=True,parents=True);progress=out/'progress.json';dest=out/'latent.partial.npy'
    if (out/'complete.json').exists():
        if read(out/'complete.json')['identity']!=identity:raise ValueError('cache changed')
        return
    if progress.exists():
        s=read(progress)
        if s['identity']!=identity:raise ValueError('cache identity changed')
        a=np.load(dest,mmap_mode='r+')
        for i,h in enumerate(s['hashes']):
            if hashlib.sha256(a[i].tobytes()).hexdigest()!=h:raise ValueError('cached feature changed')
    else:
        s=dict(identity=identity,hashes=[]);a=np.lib.format.open_memmap(dest,mode='w+',dtype='float16',shape=(len(x),FR,18,FEATS))
    captured={}
    def hook(name):
        def receive(module,inputs):captured[name]=inputs[0].detach()
        return receive
    handles=[m.decoder[-1].conv_tr.register_forward_pre_hook(hook('frequency')),m.tdecoder[-1].conv_tr.register_forward_pre_hook(hook('temporal'))]
    start=time.monotonic()
    try:
        for i in range(len(s['hashes']),len(x),batch):
            end=min(i+batch,len(x));z=resample_poly(x[i:end],147,160,axis=1)
            # Same native stereo channel input as actual game inference.
            # Hard-panned panels duplicate the nonzero grip solely for model
            # input, matching prior baseline; per-grip observer remains original.
            for k in range(len(z)):
                e=(z[k]**2).mean(0)
                if e.min()<1e-12:z[k,:,e.argmin()]=z[k,:,e.argmax()]
            v=torch.from_numpy(z.transpose(0,2,1).copy())
            valid=m.valid_length(v.shape[-1]);captured.clear()
            apply_model(m,v,shifts=0,split=False,progress=False)
            if set(captured)!= {'frequency','temporal'}:raise ValueError('missing actual decoder activations')
            features=reduce_hidden(captured['frequency'],captured['temporal'],valid,v.shape[-1])
            if features.shape!=(len(v),FR,18,FEATS) or not torch.isfinite(features).all():raise ValueError('invalid features')
            a[i:end]=features.cpu().numpy().astype('float16');a.flush()
            s['hashes'].extend(hashlib.sha256(a[j].tobytes()).hexdigest() for j in range(i,end));atomic(progress,s)
            if i%16==0:print('latent',end,len(x),round(time.monotonic()-start,1),flush=True)
    finally:
        for h in handles:h.remove()
    del a;dest.replace(out/'latent.npy')
    atomic(out/'complete.json',dict(identity=identity,sha256=digest(out/'latent.npy'),count=len(x)))

class Head(nn.Module):
    def __init__(self):
        super().__init__();self.net=nn.Sequential(nn.Linear(FEATS+4,96),nn.SiLU(),nn.Linear(96,64),nn.SiLU(),nn.Linear(64,2))
    def forward(self,latent,o,mean,std):
        z=(latent-mean)/std
        z=z[:,None].expand(-1,2,-1,-1,-1)
        band=torch.arange(18,device=o.device,dtype=o.dtype).reshape(1,1,1,18,1).expand(*o.shape[:-1],1)
        features=torch.cat((z,torch.log1p(o*1800),band/17,(band<4).float()),-1)
        p=self.net(features).sigmoid()*o
        return torch.stack((p[...,0],torch.minimum(p[...,1],p[...,0])),-1)
def load(root,cache):
    info=read(cache/'complete.json')
    if info['identity']['panel']!=digest(root/'cases.json') or info['sha256']!=digest(cache/'latent.npy'):raise ValueError('latent cache invalid')
    z=np.load(cache/'latent.npy',mmap_mode='r');o=field(root/'observed.ev')
    if len(z)!=len(o):raise ValueError('cache length mismatch')
    return z,o

def fit(train,cache,dev,dcache,out,steps,threads,train_difficulty=None):
    torch.set_num_threads(threads);torch.manual_seed(922091);rng=np.random.default_rng(922091)
    z,o=load(train,cache);vz,vo=load(dev,dcache);t=bounded(field(train/'clean.ev'),o)
    training_cases=read(train/'cases.json')['cases'];pool=np.arange(len(z)//2)
    if train_difficulty is not None:
        pool=np.array([i for i,c in enumerate(training_cases) if c.get('difficulty') in train_difficulty])
        if not len(pool):raise ValueError('empty progressive training subset')
    training_ids=np.array([[j*2,j*2+1] for j in pool]).flatten()
    # Streaming train-only normalization, actual mixture features.
    sums=np.zeros(FEATS,'d');sq=sums.copy();n=0
    for i in range(0,len(training_ids),16):
        a=np.asarray(z[training_ids[i:i+16]],dtype='float32').reshape(-1,FEATS);sums+=a.sum(0,dtype='float64');sq+=(a*a).sum(0,dtype='float64');n+=len(a)
    mean=torch.from_numpy((sums/n).astype('f'));std=torch.from_numpy(np.sqrt(np.maximum(.0025,sq/n-(sums/n)**2)).astype('f'))
    model=Head();opt=torch.optim.Adam(model.parameters(),lr=.001);out.mkdir(exist_ok=False,parents=True)
    base=summarize(read(dev/'v2.json'));best=(-1,);curve=[]
    def predict_all(zz,oo):
        with torch.no_grad():return torch.cat([model(torch.from_numpy(np.array(zz[i:i+16],dtype='float32')),oo[i:i+16],mean,std) for i in range(0,len(zz),16)])
    for i in range(steps+1):
        phase=0 if i<steps//3 else 1 if i<2*steps//3 else 2
        if i%100==0 or i==steps:
            model.eval();tr=predict_all(z,o);pred=predict_all(vz,vo)
            dv=render(dev,out,f'dev-{i}',pred);tt=render(train,out,f'train-{i}',tr);k=key(dv,base)
            cp=dict(model=model.state_dict(),mean=mean,std=std,step=i,training=digest(train/'cases.json'),development=digest(dev/'cases.json'),foundation=read(cache/'complete.json')['identity']['weights'],train_difficulty=train_difficulty)
            torch.save(cp,out/f'step-{i:04d}.pt')
            if k>best:best=k;torch.save(cp,out/'best.pt')
            row=dict(step=i,dev=dv,train=tt,loss=float(balanced_loss(tr[training_ids],t[training_ids],phase)),score=k);curve.append(row);atomic(out/'train.json',dict(curve=curve,selected=best,qualified=False));print(row,flush=True)
        if i==steps:break
        model.train();ids=np.array([[j*2,j*2+1] for j in rng.choice(pool,min(8,len(pool)),replace=False)]).flatten()
        y=model(torch.from_numpy(np.array(z[ids],dtype='float32')),o[ids],mean,std);l=balanced_loss(y,t[ids],phase);opt.zero_grad();l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),3);opt.step()
def evaluate(root,cache,checkpoint,out,threads):
    torch.set_num_threads(threads);z,o=load(root,cache);cp=torch.load(checkpoint,map_location='cpu',weights_only=True)
    if digest(root/'cases.json') in (cp['training'],cp['development']) or cp['foundation']!=read(cache/'complete.json')['identity']['weights']:raise ValueError('evaluation identity mismatch')
    model=Head();model.load_state_dict(cp['model']);model.eval();out.mkdir(exist_ok=False,parents=True)
    with torch.no_grad():y=torch.cat([model(torch.from_numpy(np.array(z[i:i+16],dtype='float32')),o[i:i+16],cp['mean'],cp['std']) for i in range(0,len(z),16)])
    stats=render(root,out,'latent',y);v2=summarize(read(root/'v2.json'));gate=bool(key(stats,v2)[0]) and compare(read(root/'v2.json'),read(out/'latent.json'))['credible_learnability']
    atomic(out/'result.json',dict(candidate=stats,v2=v2,gate=gate,qualified=False,checkpoint=digest(checkpoint)));print(stats,gate,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='action',required=True)
    q=sp.add_parser('cache')
    for k in ('panel','weights','out'):q.add_argument(k,type=Path)
    q.add_argument('--threads',type=int,default=5);q.add_argument('--batch',type=int,default=4)
    q=sp.add_parser('fit')
    for k in ('train','cache','dev','dev_cache','out'):q.add_argument(k,type=Path)
    q.add_argument('--steps',type=int,default=600);q.add_argument('--threads',type=int,default=4);q.add_argument('--train-difficulty',type=int,nargs='+',choices=(0,1,2))
    q=sp.add_parser('evaluate')
    for k in ('panel','cache','checkpoint','out'):q.add_argument(k,type=Path)
    q.add_argument('--threads',type=int,default=4);a=p.parse_args()
    if a.action=='cache':cache(a.panel.resolve(),a.weights.resolve(),a.out.resolve(),a.threads,a.batch)
    elif a.action=='fit':fit(a.train.resolve(),a.cache.resolve(),a.dev.resolve(),a.dev_cache.resolve(),a.out.resolve(),a.steps,a.threads,a.train_difficulty)
    else:evaluate(a.panel.resolve(),a.cache.resolve(),a.checkpoint.resolve(),a.out.resolve(),a.threads)
