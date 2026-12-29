"""Same frozen pretrained TIGER acoustic teacher, direct tactile output head.
Two identical paired fits: clean-source supervision with and without the eight
saved Astra clip-level role annotations. No role annotations are used at test.
No re-training of the 25k models, no audible reconstruction, no deployment.
"""
import argparse,hashlib,json,os,time
from pathlib import Path
import numpy as np,torch
from torch import nn
from torch.nn import functional as F
from scipy.signal import resample_poly
import soundfile as sf
from local_guard import atomic,digest,read
from teacher_probe import load_model
from teacher_transfer import extract,RATE,LEN
from semantic_render import run,PROFILE
from final_mixture_eval import assess
import mixed as m
SEED=762101;FRAMES=160;CLIP=38400

def obs(folder,wave,tag):
    x=resample_poly(wave,160,147,axis=1)[:,:CLIP]
    data=np.zeros((len(x),CLIP,2),dtype='<i2')
    data[:,:,0]=np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')
    p=folder/(tag+'.pcm');ev=folder/(tag+'.ev');data.tofile(p)
    run('semantic-observe',p,ev,PROFILE)
    e=np.fromfile(ev,'<f8').reshape(len(x),FRAMES,128)
    return m.side_state(e,0)

class Decoder(nn.Module):
    def __init__(self):
        super().__init__()
        # Retain time-varying spectral structure from all 57 pretrained bands.
        self.project=nn.Conv2d(132,24,1)
        self.temporal=nn.Sequential(nn.Conv1d(57*24,192,1),nn.GroupNorm(1,192),nn.SiLU(),
                                    nn.Conv1d(192,192,5,padding=2),nn.SiLU())
        self.role=nn.Sequential(nn.Linear(192,96),nn.SiLU(),nn.Linear(96,3))
        self.mix=nn.Sequential(nn.Conv1d(192+72+3,160,1),nn.SiLU(),nn.Conv1d(160,160,5,padding=2),nn.SiLU(),nn.Conv1d(160,36,1))
    def embed(self,z):
        # z = B,band,features,frames, from official frozen separator
        a=self.project(z.transpose(1,2)).flatten(1,2)
        return self.temporal(a)
    def roles(self,z):
        return self.role(self.embed(z).mean(-1))
    def forward(self,z,o):
        a=self.embed(z);role=self.role(a.mean(-1))
        a=F.interpolate(a,size=o.shape[1],mode='linear',align_corners=False)
        log=torch.log1p(o*1000);delta=log-F.pad(log[:,:-1],(0,0,1,0))
        v=torch.cat((a,log.transpose(1,2)/5,delta.transpose(1,2)/5,role.sigmoid()[:,:,None].expand(-1,-1,FRAMES)),1)
        out=self.mix(v).transpose(1,2)
        return role, o*torch.sigmoid(out)

def truth(meta):return torch.tensor([[float(k in r['sources']) for k in ('physical','dialogue','music')] for r in meta],dtype=torch.float32)

def paired_cache(cache,weights,folder,threads,blind):
    folder.mkdir(exist_ok=True,parents=True);torch.set_num_threads(threads)
    base=torch.load(cache,weights_only=True,map_location='cpu')
    model,_=load_model(weights,'tiger')
    train=base['train'];dev=base['dev']
    # Re-use the already encoded parent training mixtures, generate nuisance-only
    # counterfactuals from exact supplied stems. No reread of held-out audio.
    tz,_,ty,tx,tm=train;dz,_,dy,dx,dm=dev
    mo=obs(folder,tx.numpy(),'train-mix');yo=obs(folder,ty.numpy(),'train-clean')
    do=obs(folder,dx.numpy(),'dev-mix');dyobs=obs(folder,dy.numpy(),'dev-clean')
    bg=tx-ty
    bo=obs(folder,bg.numpy(),'train-null')
    zz=[]
    for i in range(len(bg)):
        v=bg[i:i+1];z,_,_=extract(model,v);zz.append(z.half())
        if (i+1)%12==0:print('counterfactual cache',i+1,'/',len(bg),flush=True)
    # Astra annotations are coarse clip labels only, never source waveforms
    # or onset/strength targets. Verify known file hash before consuming labels.
    key=read(blind/'key.json');ann=read(blind/'prediction.json');az=[];al=[]
    for i,p in enumerate(ann,1):
        f=blind/f'{i}.wav'
        if digest(f)!=key[i-1]['sha']:raise ValueError('annotation waveform changed')
        x,rate=sf.read(f,always_2d=False,dtype='float32')
        from math import gcd
        d=gcd(rate,RATE);a=resample_poly(x,RATE//d,rate//d).astype('f')
        peak=max(1e-8,float(abs(a).max()));a=a*.94/peak
        z,_,_=extract(model,torch.tensor(a[None,:]));az.append(z.half())
        al.append([float(k in p) for k in ('physical','dialogue','music')])
    state=dict(manifest=base['manifest'],teacher=base['teacher'],train_z=tz,train_o=torch.tensor(mo),train_y=torch.tensor(yo),
               train_roles=truth(tm),null_z=torch.cat(zz),null_o=torch.tensor(bo),dev_z=dz,dev_o=torch.tensor(do),dev_y=torch.tensor(dyobs),dev_roles=truth(dm),
               astra_z=torch.cat(az),astra_roles=torch.tensor(al),astra_annotation_sha=digest(blind/'prediction.json'),astra_key_sha=digest(blind/'key.json'),
               train_meta=tm,dev_meta=dm)
    torch.save(state,folder/'direct-cache.pt')
    print('frozen training cache',len(tz),'annotations',len(al),flush=True)

def loss_field(pred,target,observed):
    # Event-normalized 5 ms magnitude/flux target. Both a normalized
    # nonzero loss and negative-only energy loss prevent silent collapse.
    pos=(target.amax((1,2))>1e-6)
    den=torch.where(pos,target.square().mean((1,2)).sqrt().clamp_min(.00005),
                    observed.square().mean((1,2)).sqrt().clamp_min(.00005))
    e=(pred-target).abs().mean((1,2))/den
    log=(torch.log1p(pred*1000)-torch.log1p(target*1000)).abs().mean((1,2))
    return e.mean()+.25*log.mean()
def score(net,d):
    with torch.no_grad():
        p=[];roles=[]
        for i in range(0,len(d['dev_z']),8):
            q,z=net(d['dev_z'][i:i+8].float(),d['dev_o'][i:i+8]);p.append(z);roles.append(q)
        p=torch.cat(p);t=d['dev_y'];o=d['dev_o'];positive=t.amax((1,2))>1e-6
        amp=p.square().sum((1,2)).sqrt()/t.square().sum((1,2)).sqrt().clamp_min(1e-7)
        rk=torch.cat(roles).sigmoid()>=.5
        return dict(loss=float(loss_field(p,t,o)),role_accuracy=float((rk==d['dev_roles'].bool()).float().mean()),
                    median_amplitude=float(amp[positive].median()),negative_db=float(10*torch.log10(o[~positive].square().sum().clamp_min(1e-12)/p[~positive].square().sum().clamp_min(1e-12))))

def fit(cache,out,steps,threads,with_astra):
    torch.set_num_threads(threads);torch.manual_seed(SEED);rng=np.random.default_rng(SEED)
    d=torch.load(cache,weights_only=True,map_location='cpu');net=Decoder();out.mkdir(exist_ok=False,parents=True)
    opt=torch.optim.AdamW(net.parameters(),lr=.0007)
    report=dict(seed=SEED,steps=steps,with_astra=with_astra,cache=digest(cache),teacher=d['teacher'],manifest=d['manifest'],
                parameters=sum(p.numel() for p in net.parameters()),curve=[],qualified=False)
    if with_astra:report['annotation']=d['astra_annotation_sha']
    for step in range(steps+1):
        if step%100==0 or step==steps:
            q=score(net,d);report['curve'].append(dict(step=step,**q));print(with_astra,report['curve'][-1],flush=True)
            tmp=out/'decoder.new'
            with tmp.open('wb') as f:
                torch.save(dict(model=net.state_dict(),optimizer=opt.state_dict(),step=step,cache=report['cache'],teacher=report['teacher'],rng=rng.bit_generator.state),f);f.flush();os.fsync(f.fileno())
            tmp.replace(out/'decoder.pt');report['checkpoint']=digest(out/'decoder.pt');atomic(out/'train.json',report)
        if step==steps:break
        ix=rng.choice(len(d['train_z']),8,replace=False)
        z,o,t,rz,ro,y=[d[k][ix] for k in ('train_z','train_o','train_y','null_z','null_o','train_roles')]
        role,p=net(z.float(),o);rnull,n=net(rz.float(),ro);zero=torch.zeros_like(n)
        # Direct matched physical target + paired background contrast. Both
        # arms use identical primary source-derived role labels and targets.
        null_y=y.clone();null_y[:,0]=0
        pos=loss_field(p,t,o);negloss=loss_field(n,zero,ro)
        scale=t.square().mean((1,2)).sqrt().clamp_min(.00005)
        contrast=((p-n-t).abs().mean((1,2))/scale).mean()
        roles=F.binary_cross_entropy_with_logits(role,y)+F.binary_cross_entropy_with_logits(rnull,null_y)
        # Avoid extra RNG draws in only one arm. Same index order and init.
        j=rng.choice(len(d['astra_z']),4,replace=False)
        aux=F.binary_cross_entropy_with_logits(net.roles(d['astra_z'][j].float()),d['astra_roles'][j]) if with_astra else 0.
        loss=pos+.6*negloss+.6*contrast+.25*roles+.15*aux
        opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),2,error_if_nonfinite=True);opt.step()

def panel_cache(folder,weights,threads,short=False):
    torch.set_num_threads(threads);teacher,_=load_model(weights,'tiger')
    source=folder/('mixed.pcm' if short else 'context.pcm');x=np.fromfile(source,'<i2').reshape(-1,38400 if short else 144000,2).astype('f')/32768.
    data=[];ids=[];start_time=time.monotonic()
    with torch.inference_mode():
        for i,clip in enumerate(x):
            for side in range(2):
                if abs(clip[:,side]).max()==0:continue
                y=resample_poly(clip[:,side],147,160)
                peak=max(1e-8,float(abs(y).max()));y=y*.94/peak
                z,_,_=extract(teacher,torch.tensor(y[None,:],dtype=torch.float32))
                if not short:
                    start=52800/48000*RATE/teacher.stride
                    count=int(.8*RATE)//teacher.stride+1
                    idx=torch.arange(count,dtype=torch.float32)+start
                    left=idx.floor().long();frac=idx-left
                    z=z[...,left]*(1-frac)+z[...,left+1]*frac
                data.append(z.half());ids.append((i,side))
            if (i+1)%8==0:print('context encoder',i+1,'/',len(x),round(time.monotonic()-start_time,1),flush=True)
    f=folder/('short-teacher.pt' if short else 'context-teacher.pt')
    torch.save(dict(features=torch.cat(data),ids=ids,context=digest(source),teacher=digest(weights/'model.safetensors'),seconds=time.monotonic()-start_time),f)
    atomic(folder/('short-teacher-identity.json' if short else 'context-teacher-identity.json'),dict(sha256=digest(f),context=digest(source),teacher=digest(weights/'model.safetensors')))
def evaluate(folder,weights,out,threads,tag,short=False):
    torch.set_num_threads(threads)
    r=read(out/'train.json');cp=out/'decoder.pt'
    if digest(cp)!=r['checkpoint']:raise ValueError('checkpoint changed')
    net=Decoder().eval();state=torch.load(cp,weights_only=True,map_location='cpu')
    if state['teacher']!=digest(weights/'model.safetensors'):raise ValueError('teacher changed')
    net.load_state_dict(state['model'])
    f=folder/('short-teacher.pt' if short else 'context-teacher.pt');identity=read(folder/('short-teacher-identity.json' if short else 'context-teacher-identity.json'))
    if digest(f)!=identity['sha256'] or digest(folder/('mixed.pcm' if short else 'context.pcm'))!=identity['context'] or state['teacher']!=identity['teacher']:
        raise ValueError('panel features changed')
    d=torch.load(f,weights_only=True,map_location='cpu')
    obs=np.fromfile(folder/'observed.ev','<f8').reshape(-1,FRAMES,128);out_ev=obs.copy()
    with torch.inference_mode():
        for j in range(0,len(d['ids']),8):
            ids=d['ids'][j:j+8]
            o=torch.from_numpy(np.concatenate([m.side_state(obs[i:i+1],side) for i,side in ids]))
            _,pred=net(d['features'][j:j+len(ids),...,:69].float(),o)
            for z,(i,side) in zip(pred.numpy(),ids):
                for k,a in enumerate(np.split(z,2,axis=-1)):m.bands(out_ev[i:i+1])[...,side+2*k]=a
    b=m.bands(out_ev);b[...,6]=np.hypot(b[...,2],b[...,3])
    ev=folder/(tag+'.ev');raw=folder/(tag+'.raw');out_ev.tofile(ev)
    run('semantic-render',ev,folder/'observed.ev',raw,PROFILE)
    result=assess(folder,raw);result.update(checkpoint=digest(cp),with_astra=r['with_astra'],context_encoder=identity['sha256'])
    atomic(folder/(tag+'.json'),result);print(result['summary'],flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('cache');q.add_argument('cache',type=Path);q.add_argument('weights',type=Path);q.add_argument('folder',type=Path);q.add_argument('blind',type=Path);q.add_argument('--threads',type=int,default=4)
    q=s.add_parser('fit');q.add_argument('cache',type=Path);q.add_argument('out',type=Path);q.add_argument('--steps',type=int,default=600);q.add_argument('--threads',type=int,default=4);q.add_argument('--with-astra',action='store_true')
    q=s.add_parser('encode-panel');q.add_argument('folder',type=Path);q.add_argument('weights',type=Path);q.add_argument('--threads',type=int,default=4);q.add_argument('--short',action='store_true')
    q=s.add_parser('evaluate');q.add_argument('folder',type=Path);q.add_argument('weights',type=Path);q.add_argument('out',type=Path);q.add_argument('--threads',type=int,default=4);q.add_argument('--tag',default='teacher-direct');q.add_argument('--short',action='store_true')
    a=p.parse_args()
    if a.action=='cache':paired_cache(a.cache.resolve(),a.weights.resolve(),a.folder.resolve(),a.threads,a.blind.resolve())
    elif a.action=='fit':fit(a.cache.resolve(),a.out.resolve(),a.steps,a.threads,a.with_astra)
    elif a.action=='encode-panel':panel_cache(a.folder.resolve(),a.weights.resolve(),a.threads,a.short)
    else:evaluate(a.folder.resolve(),a.weights.resolve(),a.out.resolve(),a.threads,a.tag,a.short)
