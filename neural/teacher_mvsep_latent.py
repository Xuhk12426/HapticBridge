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
from demucs.apply import apply_model,TensorChunk
from local_guard import atomic,digest,read,atomic_torch
from teacher_source_conditioned import load_mvsep,CONTEXT,CLIP,CENTER
from teacher_source_adapter import bounded_gain_output,RISE_POLICIES,AGGREGATE_POLICIES,aggregate_policy_for,CONTRAST_POLICIES,contrast_policy_for,field,bounded,balanced_loss,render,key,exact_renderer_target
from teacher_learning_gate import summarize,compare
from latent_geometry import DecoderGeometry,reduce_aligned
from latent_cache_io import LatentWriter,ScaledView
from fixture_integrity import panel_sources,require_disjoint_sources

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
def cache(root,weights,out,threads,batch,geometry="aligned-v1",stage="terminal",channel_policy="duplicate-silent"):
    torch.set_num_threads(threads);m=load_mvsep(weights);m.eval()
    r=read(root/'cases.json');base=dict(panel=digest(root/'cases.json'),weights=digest(weights),features=FEATS)
    grid=DecoderGeometry.from_model(m)
    aligned=geometry=='aligned-v1'
    if not aligned and (geometry!='legacy' or stage!='terminal' or channel_policy!='duplicate-silent'):
        raise ValueError('legacy geometry requires original terminal/duplicate-silent policy')
    if geometry=='aligned-v1':
        base.update(geometry=geometry,decoder_geometry=grid.dictionary(),
            context=r['context'],observer=digest(root/'observed.ev'),
            channel_policy=channel_policy,scale_schema='mixture-branch-std-v1')
    if r['context']!=digest(root/'context.pcm'):raise ValueError('panel changed')
    x=np.fromfile(root/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    if len(x)!=2*len(r['cases']):raise ValueError('latent panel clip count')
    if stage not in ('early','terminal','both') or channel_policy not in ('duplicate-silent','native'):
        raise ValueError('invalid latent feature mode')
    stages=('early','terminal') if stage=='both' else (stage,)
    writers={}
    for name in stages:
        identity=dict(base)
        if aligned:identity['stage']=name
        dest=out/name if stage=='both' else out
        writers[name]=LatentWriter(dest,identity,(len(x),FR,18,FEATS),aligned)
    if all(w.done for w in writers.values()):return
    captured={}
    def decoder_hook(name):
        def receive(module,inputs):captured[name]=inputs[0].detach()
        return receive
    def encoder_hook(name):
        def receive(module,inputs,value):captured[name]=value.detach()
        return receive
    handles=[]
    if 'terminal' in stages:
        handles.extend([m.decoder[-1].conv_tr.register_forward_pre_hook(decoder_hook('terminal-f')),
                        m.tdecoder[-1].conv_tr.register_forward_pre_hook(decoder_hook('terminal-t'))])
    if 'early' in stages:
        handles.extend([m.encoder[0].register_forward_hook(encoder_hook('early-f')),
                        m.tencoder[0].register_forward_hook(encoder_hook('early-t'))])
    start=time.monotonic()
    try:
        for i in range(min(w.position for w in writers.values()),len(x),batch):
            end=min(i+batch,len(x));z=resample_poly(x[i:end],147,160,axis=1)
            if channel_policy=='duplicate-silent':
                for k in range(len(z)):
                    e=(z[k]**2).mean(0)
                    if e.min()<1e-12:z[k,:,e.argmin()]=z[k,:,e.argmax()]
            v=torch.from_numpy(z.transpose(0,2,1).copy())
            valid=m.valid_length(v.shape[-1]);captured.clear()
            scales=None
            if aligned:
                padded=TensorChunk(v).padded(valid)
                mag=m._magnitude(m._spec(padded))
                scales=torch.stack((mag.std(dim=(1,2,3)),padded.std(dim=(1,2))),-1).cpu().numpy()
                del mag,padded
            apply_model(m,v,shifts=0,split=False,progress=False)
            for name,w in writers.items():
                if w.position>=end:continue
                f,t=captured[name+'-f'],captured[name+'-t']
                features=(reduce_aligned(f,t,valid,v.shape[-1],CENTERS,grid) if aligned else reduce_hidden(f,t,valid,v.shape[-1]))
                if features.shape!=(len(v),FR,18,FEATS) or not torch.isfinite(features).all():raise ValueError('invalid features')
                skip=w.position-i
                if skip<0:raise ValueError('latent writer position')
                w.append(w.position,features[skip:].cpu().numpy(),None if scales is None else scales[skip:])
            if i%16==0:print('latent',end,len(x),round(time.monotonic()-start,1),flush=True)
    finally:
        for h in handles:h.remove()
    for w in writers.values():w.finish()

class Head(nn.Module):
    def __init__(self):
        super().__init__();self.net=nn.Sequential(nn.Linear(FEATS+4,96),nn.SiLU(),nn.Linear(96,64),nn.SiLU(),nn.Linear(64,2))
    def forward(self,latent,o,mean,std,rise_policy=RISE_POLICIES[0]):
        z=(latent-mean)/std
        z=z[:,None].expand(-1,2,-1,-1,-1)
        band=torch.arange(18,device=o.device,dtype=o.dtype).reshape(1,1,1,18,1).expand(*o.shape[:-1],1)
        features=torch.cat((z,torch.log1p(o*1800),band/17,(band<4).float()),-1)
        return bounded_gain_output(self.net(features),o,rise_policy)
def load(root,cache,feature_scale="normalized"):
    info=read(cache/'complete.json')
    if info['identity']['panel']!=digest(root/'cases.json') or info['sha256']!=digest(cache/'latent.npy'):raise ValueError('latent cache invalid')
    ident=info['identity']
    if ident.get('geometry')=='aligned-v1':
        if ident.get('context')!=digest(root/'context.pcm') or ident.get('observer')!=digest(root/'observed.ev'):
            raise ValueError('aligned feature source changed')
    elif 'geometry' in ident:raise ValueError('unknown cache geometry')
    z=np.load(cache/'latent.npy',mmap_mode='r',allow_pickle=False);o=field(root/'observed.ev')
    if z.shape!=(len(o),FR,18,FEATS) or z.dtype!=np.float16 or info.get('count')!=len(o):
        raise ValueError('cache shape or type mismatch')
    for i in range(0,len(z),16):
        if not np.isfinite(z[i:i+16]).all():raise ValueError('invalid cached latent values')
    if not torch.isfinite(o).all():raise ValueError('invalid cached observer')
    if ident.get('scale_schema')=='mixture-branch-std-v1':
        if info.get('scales_sha256')!=digest(cache/'scales.npy'):raise ValueError('normalization cache invalid')
        s=np.load(cache/'scales.npy',mmap_mode='r',allow_pickle=False)
        if s.shape!=(len(z),2) or s.dtype!=np.float32 or not np.isfinite(s).all() or np.any(s<0):raise ValueError('invalid normalization cache')
        if feature_scale=='scale-adjusted':z=ScaledView(z,s)
    elif feature_scale!='normalized':raise ValueError('checkpoint lacks explicit mixture normalization metadata')
    if feature_scale not in ('normalized','scale-adjusted'):raise ValueError('unknown feature scaling')
    return z,o

def fit(train,cache,dev,dcache,out,steps,threads,train_difficulty=None,feature_scale='normalized',resume=False,stop_after=None,rise_policy=RISE_POLICIES[0],aggregate_policy=None,contrast_policy=None):
    if rise_policy not in RISE_POLICIES or steps<1 or (stop_after is not None and not 0<=stop_after<=steps):
        raise ValueError('invalid bounded research step count')
    aggregate_policy=aggregate_policy_for(rise_policy,aggregate_policy)
    contrast_policy=contrast_policy_for(rise_policy,contrast_policy)
    torch.set_num_threads(threads);torch.manual_seed(922091);rng=np.random.default_rng(922091)
    z,o=load(train,cache,feature_scale);vz,vo=load(dev,dcache,feature_scale)
    a_id=read(cache/'complete.json')['identity'];b_id=read(dcache/'complete.json')['identity']
    if any(a_id.get(k)!=b_id.get(k) for k in ('weights','geometry','decoder_geometry','channel_policy','stage','scale_schema')):
        raise ValueError('train/development feature extractor mismatch')
    train_sources=panel_sources(read(train/'cases.json'));dev_sources=panel_sources(read(dev/'cases.json'))
    require_disjoint_sources(train_sources,dev_sources)
    t=exact_renderer_target(train)
    training_cases=read(train/'cases.json')['cases'];pool=np.arange(len(z)//2)
    if train_difficulty is not None:
        pool=np.array([i for i,c in enumerate(training_cases) if c.get('difficulty') in train_difficulty])
        if not len(pool):raise ValueError('empty progressive training subset')
    training_ids=np.array([[j*2,j*2+1] for j in pool]).flatten()
    # Streaming train-only normalization, actual mixture features.
    sums=np.zeros(FEATS,'d');sq=sums.copy();n=0
    for i in range(0,len(training_ids),16):
        a=np.asarray(z[training_ids[i:i+16]],dtype='float32').reshape(-1,FEATS);sums+=a.sum(0,dtype='float64');sq+=(a*a).sum(0,dtype='float64');n+=len(a)
    mean=torch.from_numpy((sums/n).astype('f'))
    var=np.maximum(0,sq/n-(sums/n)**2)
    # Keep historical normalized probe floor; the scale-adjusted control
    # needs a floor in its own units, not arbitrary 0.05 feature amplitude.
    floor=.05 if feature_scale=='normalized' else max(1e-6,float(np.median(np.sqrt(var)))*.001)
    std=torch.from_numpy(np.maximum(floor,np.sqrt(var)).astype('f'))
    model=Head();opt=torch.optim.Adam(model.parameters(),lr=.001);out.mkdir(exist_ok=resume,parents=True)
    base=summarize(read(dev/'v2.json'));best=(-1,);best_step=None;curve=[];first=0
    config=dict(training=digest(train/'cases.json'),development=digest(dev/'cases.json'),
        train_cache=digest(cache/'complete.json'),development_cache=digest(dcache/'complete.json'),
        train_clean=digest(train/'clean.ev'),train_observed=digest(train/'observed.ev'),
        dev_observed=digest(dev/'observed.ev'),train_baseline=digest(train/'v2.json'),
        dev_baseline=digest(dev/'v2.json'),steps=steps,threads=threads,
        train_difficulty=train_difficulty,feature_scale=feature_scale,version=3,target='exact-per-band-renderer-guard')
    if rise_policy!=RISE_POLICIES[1]:config.update(version=4,rise_policy=rise_policy)
    if aggregate_policy!=AGGREGATE_POLICIES[0]:config.update(version=5,aggregate_policy=aggregate_policy)
    if contrast_policy!=CONTRAST_POLICIES[0]:config.update(version=6,contrast_policy=contrast_policy)
    if resume:
        files=sorted(out.glob('step-*.pt'))
        if not files:raise ValueError('no resumable research checkpoint')
        cp=torch.load(files[-1],map_location='cpu',weights_only=True)
        if cp.get('config')!=config:raise ValueError('research resume identity changed')
        if not torch.equal(cp['mean'],mean) or not torch.equal(cp['std'],std):
            raise ValueError('research normalization changed')
        model.load_state_dict(cp['model']);opt.load_state_dict(cp['optimizer'])
        torch.set_rng_state(cp['torch_rng']);rng.bit_generator.state=cp['numpy_rng']
        best=tuple(cp['best']);best_step=cp['best_step'];curve=cp['curve'];first=cp['step']
        if not 0<=first<=steps:raise ValueError('invalid saved research step')
        bp=out/f'step-{best_step:04d}.pt'
        if not bp.exists():raise ValueError('best research checkpoint missing')
        if not (out/'best.pt').exists() or digest(out/'best.pt')!=digest(bp):
            import shutil
            tmp=out/'best.partial';shutil.copyfile(bp,tmp);tmp.replace(out/'best.pt')
    def predict_all(zz,oo):
        with torch.no_grad():return torch.cat([model(torch.from_numpy(np.array(zz[i:i+16],dtype='float32')),oo[i:i+16],mean,std,rise_policy) for i in range(0,len(zz),16)])
    last=steps if stop_after is None else stop_after
    if last<first:raise ValueError('stop step precedes checkpoint')
    for i in range(first,last+1):
        phase=0 if i<steps//3 else 1 if i<2*steps//3 else 2
        if (i%100==0 or i==steps or i==last) and not (resume and i==first):
            model.eval();tr=predict_all(z,o);pred=predict_all(vz,vo)
            dv=render(dev,out,f'dev-{i}',pred,aggregate_policy);tt=render(train,out,f'train-{i}',tr,aggregate_policy);k=key(dv,base)
            actual=compare(read(dev/'v2.json'),read(out/f'dev-{i}.json'))
            k=(int(actual['credible_learnability']),*k[1:])
            if k>best:best=k;best_step=i
            row=dict(step=i,dev=dv,train=tt,loss=float(balanced_loss(tr[training_ids],t[training_ids],phase,contrast_policy)),score=k);curve.append(row)
            cp=dict(model=model.state_dict(),mean=mean,std=std,step=i,training=config['training'],
                development=config['development'],foundation=a_id['weights'],train_difficulty=train_difficulty,
                geometry=a_id.get('geometry','legacy'),decoder_geometry=a_id.get('decoder_geometry'),
                train_sources=train_sources,development_sources=dev_sources,feature_scale=feature_scale,
                stage=a_id.get('stage'),channel_policy=a_id.get('channel_policy'),scale_schema=a_id.get('scale_schema'),
                optimizer=opt.state_dict(),torch_rng=torch.get_rng_state(),numpy_rng=rng.bit_generator.state,
                config=config,best=best,best_step=best_step,curve=curve)
            atomic_torch(out/f'step-{i:04d}.pt',cp)
            if best_step==i:
                import shutil
                tmp=out/'best.partial';shutil.copyfile(out/f'step-{i:04d}.pt',tmp);tmp.replace(out/'best.pt')
            atomic(out/'train.json',dict(curve=curve,selected=best,best_step=best_step,
                   completed=i==steps,qualified=False));print(row,flush=True)
        if i==last:break
        model.train();ids=np.array([[j*2,j*2+1] for j in rng.choice(pool,min(8,len(pool)),replace=False)]).flatten()
        y=model(torch.from_numpy(np.array(z[ids],dtype='float32')),o[ids],mean,std,rise_policy);l=balanced_loss(y,t[ids],phase,contrast_policy)
        if not torch.isfinite(l):raise ValueError('nonfinite research objective')
        opt.zero_grad();l.backward();norm=torch.nn.utils.clip_grad_norm_(model.parameters(),3)
        if not torch.isfinite(norm):raise ValueError('nonfinite research gradient')
        opt.step()
    atomic(out/'train.json',dict(curve=curve,selected=best,best_step=best_step,completed=last==steps,qualified=False))

def evaluate(root,cache,checkpoint,out,threads):
    torch.set_num_threads(threads);cp=torch.load(checkpoint,map_location='cpu',weights_only=True);z,o=load(root,cache,cp.get('feature_scale','normalized'))
    ident=read(cache/'complete.json')['identity']
    if digest(root/'cases.json') in (cp['training'],cp['development']) or cp['foundation']!=ident['weights'] or cp.get('geometry','legacy')!=ident.get('geometry','legacy') or cp.get('decoder_geometry')!=ident.get('decoder_geometry') or any(cp.get(k)!=ident.get(k) for k in ('stage','channel_policy','scale_schema')):
        raise ValueError('evaluation identity mismatch')
    if 'train_sources' in cp and 'development_sources' in cp:
        test_sources=panel_sources(read(root/'cases.json'))
        require_disjoint_sources(cp['train_sources'],test_sources)
        require_disjoint_sources(cp['development_sources'],test_sources)
    elif ident.get('geometry')=='aligned-v1':
        raise ValueError('aligned checkpoint lacks source independence metadata')
    model=Head();model.load_state_dict(cp['model']);model.eval();out.mkdir(exist_ok=False,parents=True)
    with torch.no_grad():y=torch.cat([model(torch.from_numpy(np.array(z[i:i+16],dtype='float32')),o[i:i+16],cp['mean'],cp['std'],cp.get('config',{}).get('rise_policy',RISE_POLICIES[1])) for i in range(0,len(z),16)])
    stats=render(root,out,'latent',y,cp.get('config',{}).get('aggregate_policy',AGGREGATE_POLICIES[0]));v2=summarize(read(root/'v2.json'));gate=bool(key(stats,v2)[0]) and compare(read(root/'v2.json'),read(out/'latent.json'))['credible_learnability']
    atomic(out/'result.json',dict(candidate=stats,v2=v2,gate=gate,qualified=False,checkpoint=digest(checkpoint)));print(stats,gate,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='action',required=True)
    q=sp.add_parser('cache')
    for k in ('panel','weights','out'):q.add_argument(k,type=Path)
    q.add_argument('--threads',type=int,default=5);q.add_argument('--batch',type=int,default=4);q.add_argument('--geometry',choices=('aligned-v1','legacy'),default='aligned-v1');q.add_argument('--stage',choices=('early','terminal','both'),default='terminal');q.add_argument('--channel-policy',choices=('duplicate-silent','native'),default='duplicate-silent')
    q=sp.add_parser('fit')
    for k in ('train','cache','dev','dev_cache','out'):q.add_argument(k,type=Path)
    q.add_argument('--steps',type=int,default=600);q.add_argument('--threads',type=int,default=4);q.add_argument('--train-difficulty',type=int,nargs='+',choices=(0,1,2));q.add_argument('--feature-scale',choices=('normalized','scale-adjusted'),default='normalized');q.add_argument('--resume',action='store_true');q.add_argument('--stop-after',type=int);q.add_argument('--rise-policy',choices=RISE_POLICIES,default=RISE_POLICIES[0]);q.add_argument('--aggregate-policy',choices=AGGREGATE_POLICIES);q.add_argument('--contrast-policy',choices=CONTRAST_POLICIES)
    q=sp.add_parser('evaluate')
    for k in ('panel','cache','checkpoint','out'):q.add_argument(k,type=Path)
    q.add_argument('--threads',type=int,default=4);a=p.parse_args()
    if a.action=='cache':cache(a.panel.resolve(),a.weights.resolve(),a.out.resolve(),a.threads,a.batch,a.geometry,a.stage,a.channel_policy)
    elif a.action=='fit':fit(a.train.resolve(),a.cache.resolve(),a.dev.resolve(),a.dev_cache.resolve(),a.out.resolve(),a.steps,a.threads,a.train_difficulty,a.feature_scale,a.resume,a.stop_after,a.rise_policy,a.aggregate_policy,a.contrast_policy)
    else:evaluate(a.panel.resolve(),a.cache.resolve(),a.checkpoint.resolve(),a.out.resolve(),a.threads)
