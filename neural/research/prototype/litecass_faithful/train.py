"""Research-only LiteCASS K8/DnR baseline runner. No alternative dataset or tactile loss."""
from __future__ import annotations
import argparse, hashlib, importlib.metadata, json, math, os, random, sys, time
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from torch.utils.data import DataLoader, Subset
from model import LiteCASSK8, waveform_loss, RATE, FFT, HOP, SEGMENT_SAMPLES

TOTAL_PAPER_EPOCHS=200; WARMUP_EPOCHS=2; PEAK_LR=1e-4; END_LR=1e-6; PAPER_BATCH=64

# Disclosed implementation assumption: linear update-wise warmup with positive first LR,
# then cosine over remaining actual epoch batches; no rescaling a bounded POC to 200 epochs.
def paper_lr(update:int,steps_per_epoch:int)->float:
    if not 0<=update<TOTAL_PAPER_EPOCHS*steps_per_epoch or steps_per_epoch<=0: raise ValueError('invalid logical update')
    warm=WARMUP_EPOCHS*steps_per_epoch; total=TOTAL_PAPER_EPOCHS*steps_per_epoch
    if update<warm:return PEAK_LR*(update+1)/warm
    frac=(update-warm)/max(1,total-warm-1)
    return END_LR+(PEAK_LR-END_LR)*.5*(1+math.cos(math.pi*frac))

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
def config_digest(x):return hashlib.sha256(canonical(x)).hexdigest()
LEGACY_TRAIN_SHA="b62000a6ddc4d8b25bf96f1df560a28014fe0e9c9f81bc2ed6baa0e96d3b3d8e"
FIRST_VALIDATED_SHA="93fa417a76080248e68d9e8f7ced9392bf9a444d78943c02e63ae482c7f12b00"
def validation_due(cursor,steps,interval):
    if cursor==0:return True
    if interval!=100:return cursor%interval==0
    # Prospectively avoid near-duplicate full validation at a pending epoch end.
    return cursor%steps==0 or (cursor%interval==0 and steps-cursor%steps>50)
def validate_cadence_migration(old,new_config,old_sha):
    """Permit exactly one reviewed operational migration, not scientific changes."""
    previous=old['config']; cursor=old['cursor']; records=old['validation']
    if (old_sha!=FIRST_VALIDATED_SHA or cursor!=25 or old['pending_validation']
        or len(old['history'])!=cursor or [r['update'] for r in records]!=[0,25]
        or old.get('migrations') or previous['validate_every']!=25 or new_config['validate_every']!=100
        or previous['code_pins']['train.py']!=LEGACY_TRAIN_SHA):
        raise ValueError('Cadence migration requires the exact completed first validation checkpoint')
    expected=json.loads(json.dumps(previous))
    expected['validate_every']=100
    expected['validation_policy']=new_config['validation_policy']
    expected['code_pins']['train.py']=new_config['code_pins']['train.py']
    if expected!=new_config:raise ValueError('Cadence migration would change unrelated configuration')
    return {'scope':'validation frequency only; no change to learning or acceptance',
            'cursor':cursor,'source_checkpoint_sha256':old_sha,'old_config_sha256':config_digest(previous),
            'new_config_sha256':config_digest(new_config),'old_train_sha256':LEGACY_TRAIN_SHA,
            'new_train_sha256':new_config['code_pins']['train.py'],'old_validate_every':25,
            'new_validation_policy':new_config['validation_policy']}

def atomic_json(path,x):
    q=path.with_suffix('.partial');q.write_bytes(canonical(x)+b'\n');q.chmod(0o600);os.replace(q,path)
def atomic_pt(path,x):
    q=path.with_suffix('.partial');torch.save(x,q);q.chmod(0o600);os.replace(q,path)
def seed_all(seed):random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
def epoch_indices(n,seed,epoch):return torch.randperm(n,generator=torch.Generator().manual_seed(seed+epoch)).tolist()
def itd_us(z, max_delay_ms=12.0):
    """Local metric convention: peak absolute normalized cross-correlation, signed lag.
    The paper gives ITD error units but not an estimator. No training objective.
    """
    z=z-z.mean(-1,keepdim=True);n=z.shape[-1];nfft=1<<(2*n-1).bit_length()
    a=torch.fft.rfft(z[...,0,:],n=nfft);b=torch.fft.rfft(z[...,1,:],n=nfft)
    c=torch.fft.irfft(a.conj()*b,n=nfft);k=round(RATE*max_delay_ms/1000.)
    k=min(k,n-1)
    if k<1:raise ValueError('ITD metric needs at least two samples')
    q=torch.cat((c[...,-k:],c[...,:k+1]),dim=-1);return (q.abs().argmax(-1)-k).to(torch.float64)*(1e6/RATE)

def metrics(x,y,mix):
    # channel-preserving mean across both channels and waveform samples; mean reference
    # subtraction for scale-invariant evaluation; silent targets excluded from ratios.
    def si(e,t):
        e=e-e.mean(-1,keepdim=True);t=t-t.mean(-1,keepdim=True)
        dot=(e*t).sum((-1,-2),keepdim=True);g=(t*t).sum((-1,-2),keepdim=True)
        s=dot/g.clamp_min(1e-12)*t;err=e-s
        return 10*torch.log10(((s*s).sum((-1,-2))+1e-12)/((err*err).sum((-1,-2))+1e-12))
    e=x.double();t=y.double();m=mix[:,None].expand_as(y).double();support=(t*t).sum((-1,-2))>1e-10
    sdr=10*torch.log10(((t*t).sum((-1,-2))+1e-12)/(((e-t)**2).sum((-1,-2))+1e-12))
    si_sdr=si(e,t);si_i=si_sdr-si(m,t)
    def ild(z):
        v=(z*z).sum(-1);return 10*torch.log10((v[...,0]+1e-12)/(v[...,1]+1e-12))
    def icc(z):
        lr=z[...,0,:]*z[...,1,:];power=(z*z).sum(-1)
        return lr.sum(-1)/(power[...,0]*power[...,1]).clamp_min(1e-24).sqrt()
    values={'sdr':sdr,'si_sdr':si_sdr,'si_sdr_i':si_i,'ild_absolute_error_db':(ild(e)-ild(t)).abs(),'icc_absolute_error':(icc(e)-icc(t)).abs(),'itd_absolute_error_us':(itd_us(e)-itd_us(t)).abs()}
    # ITD on zero/uninformative left or right is undefined, not an arbitrary argmax.
    e0=e-e.mean(-1,keepdim=True);t0=t-t.mean(-1,keepdim=True)
    itd_support=support & ((e0*e0).sum(-1).min(-1).values>1e-12) & ((t0*t0).sum(-1).min(-1).values>1e-12)
    masks={k:(itd_support if k=='itd_absolute_error_us' else support) for k in values}
    return values,masks

def load_speech_metrics(mode):
    if mode=='off':return None,{'status':'disabled'}
    local=Path(__file__).with_name('metric-deps')
    if local.is_dir() and str(local) not in sys.path:sys.path.insert(0,str(local))
    try:
        from pesq import pesq, PesqError
        from pystoi import stoi
        from scipy.signal import resample_poly
    except ImportError as e:
        if mode=='required':raise RuntimeError('Speech metrics dependency missing; no silent substitution') from e
        return None,{'status':'missing dependency','detail':str(e)}
    versions={p:importlib.metadata.version(p) for p in ('pesq','pystoi')}
    return (pesq,PesqError,stoi,resample_poly),{'status':'enabled','versions':versions,'convention':'per stereo channel, wideband PESQ 16k via common 3:1 resample; standard STOI at native input; paper does not specify estimator/aggregation'}

def speech_scores(estimate,reference,backend):
    pesq,PesqError,stoi,resample_poly=backend;rows={'pesq':[],'stoi':[],'silent_reference_channels':0,'pesq_unavailable_channels':0,'stoi_unavailable_channels':0}
    for e,r in zip(estimate.detach().cpu().numpy().reshape(-1,estimate.shape[-1]),reference.detach().cpu().numpy().reshape(-1,reference.shape[-1])):
        if float(np.dot(r.astype('float64'),r.astype('float64')))<1e-10:rows['silent_reference_channels']+=1;continue
        try:
            q=float(pesq(16000,resample_poly(r,1,3),resample_poly(e,1,3),'wb'))
            if np.isfinite(q):rows['pesq'].append(q)
            else:rows['pesq_unavailable_channels']+=1
        except PesqError:rows['pesq_unavailable_channels']+=1
        try:
            q=float(stoi(r,e,RATE,extended=False))
            if np.isfinite(q):rows['stoi'].append(q)
            else:rows['stoi_unavailable_channels']+=1
        except (ValueError,AssertionError,FloatingPointError):rows['stoi_unavailable_channels']+=1
    return rows

@torch.no_grad()
def validate(model,dataset,batch_size,speech_backend=None):
    model.eval(); sums={};counts={};scene_rows={};waves=0;weighted=0.;start=time.monotonic(); speech={k:[] for k in ('pesq','stoi')};speech_counts={k:0 for k in ('silent_reference_channels','pesq_unavailable_channels','stoi_unavailable_channels')}
    per_scene=len(dataset)//len(dataset.scenes);assert per_scene*len(dataset.scenes)==len(dataset)
    for mix,stems in DataLoader(dataset,batch_size=batch_size,shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(20270101)):
        verify_batch(mix,stems);est=model(mix);loss,_=waveform_loss(est,stems);weighted+=float(loss)*len(mix)
        vals,masks=metrics(est.stems,stems,mix)
        if speech_backend:
            ss=speech_scores(est.speech,stems[:,0],speech_backend)
            for k in speech:speech[k].extend(ss[k])
            for k in speech_counts:speech_counts[k]+=ss[k]
        for k,v in vals.items():
            support=masks[k];counts[k]=counts.get(k,torch.zeros(3,dtype=torch.float64))+support.sum(0)
            sums[k]=sums.get(k,torch.zeros(3,dtype=torch.float64))+(v.masked_fill(~support,0)).sum(0)
            for j in range(len(mix)):
                sid=(waves+j)//per_scene;row=scene_rows.setdefault(sid,{})
                total,n=row.setdefault(k,(torch.zeros(3,dtype=torch.float64),torch.zeros(3,dtype=torch.float64)));total+=v[j].masked_fill(~support[j],0);n+=support[j]
        waves+=len(mix)
    if waves!=len(dataset) or waves==0:raise RuntimeError('incomplete independent validation')
    def macro(k,i):
        v=[float(t[i]/n[i]) for row in scene_rows.values() for t,n in [row[k]] if n[i]>0];return sum(v)/len(v) if v else None
    return {'scope':'entire frozen validation; scene-macro and segment-weighted; correlated scenes may share source families, not independent statistical claims; metrics use explicit local conventions; speech scores availability separately reported','segments':waves,'scenes':len(scene_rows),'role_metric_support':{k:n.tolist() for k,n in counts.items()},'itd_undefined_including_silent':(waves-counts['itd_absolute_error_us']).tolist(),'waveform_loss':weighted/waves,'role_metrics':{k:[float(v[i]/counts[k][i]) if counts[k][i]>0 else None for i in range(3)] for k,v in sums.items()},'scene_macro_role_metrics':{k:[macro(k,i) for i in range(3)] for k in sums},'speech_perceptual':({'status':'computed','score':{k:sum(v)/len(v) if v else None for k,v in speech.items()},'scored_channels':{k:len(v) for k,v in speech.items()},**speech_counts} if speech_backend else {'status':'not computed'}),'seconds':time.monotonic()-start}

def verify_batch(mix,stems):
    if mix.ndim!=3 or mix.shape[1:]!=(2,SEGMENT_SAMPLES) or stems.shape!=(len(mix),3,2,SEGMENT_SAMPLES):raise ValueError('paper segment/role geometry mismatch')
    if not torch.isfinite(mix).all() or not torch.isfinite(stems).all():raise ValueError('nonfinite source')
    if (mix-stems.sum(1)).abs().max()>2e-6 or mix.abs().max()>1.00001 or stems.abs().max()>1.00001:raise ValueError('mix consistency or shared peak guard')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root-flac',type=Path,required=True);ap.add_argument('--manifest',type=Path,required=True);ap.add_argument('--netflix-metadata',type=Path,required=True);ap.add_argument('--hf-metadata',type=Path,required=True);ap.add_argument('--review-evidence',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--batch-size',type=int,required=True);ap.add_argument('--max-additional-updates',type=int,required=True);ap.add_argument('--validate-every',type=int,default=25);ap.add_argument('--seed',type=int,default=20270101);ap.add_argument('--threads',type=int,default=1);ap.add_argument('--scene-cache-mib',type=int,default=512);ap.add_argument('--speech-metrics',choices=['auto','required','off'],default='auto');ap.add_argument('--resume-sha256');ap.add_argument('--migrate-validation-cadence',action='store_true');ap.add_argument('--gate-only',action='store_true');args=ap.parse_args()
    if not(1<=args.batch_size<=64 and args.max_additional_updates>=1 and args.validate_every>=1 and args.threads>=1 and 0<=args.scene_cache_mib<=2048):raise SystemExit('invalid bounded research settings')
    # No model or optimizer allocated until ALL original role files for fixed panel are present and reviewed.
    from data import PaperDNrDataset
    common=(args.root_flac,args.manifest,args.netflix_metadata,args.hf_metadata,args.review_evidence)
    train=PaperDNrDataset(*common,split='train',epoch=0,master_seed=args.seed,scene_cache_bytes=args.scene_cache_mib*1024*1024)
    dev=PaperDNrDataset(*common,split='val',epoch=0,master_seed=args.seed,scene_cache_bytes=args.scene_cache_mib*1024*1024)
    # Strict official test-role integrity gate, without reading/decoding held test audio.
    # Data module must supply a gate result checking exact role files for every split, not just train/val.
    gate=getattr(train,'gate_receipt',None)
    if not isinstance(gate,dict) or not gate.get('ready') or not gate.get('all_splits_verified'):raise SystemExit('complete exact DnR role gate unavailable; no training')
    if len(train)==0 or len(dev)==0:raise SystemExit('no complete train/val segments')
    speech_backend,speech_config=load_speech_metrics(args.speech_metrics)
    config={'speech_perceptual_metrics':speech_config,'scope':'fresh cloud research-only LiteCASS K8, DnR v3 role stems only; no release/activation; no tactile loss','architecture':'K8 independent masks joint','paper_epochs':200,'paper_batch':64,'actual_batch':args.batch_size,'actual_batch_deviation':args.batch_size!=64,'gradient_accumulation':False,'bn_microbatch_not_equivalent_to_paper':args.batch_size!=64,'train_segments_per_epoch':len(train),'dev_segments':len(dev),'lr':'update-linear warmup 2 logical epochs 1e-4 peak, cosine1e-6 at 200th epoch; no schedule compression','loss':'waveform mean L1 speech .3/music1/sfx1/non-speech1','segment_samples':SEGMENT_SAMPLES,'sample_rate':RATE,'fft':FFT,'hop':HOP,'seed':args.seed,'threads':args.threads,'validate_every':args.validate_every,'scene_cache_mib':args.scene_cache_mib,'versions':{'torch':str(torch.__version__),'numpy':np.__version__,'soundfile':sf.__version__},'input_pins':{name:sha(getattr(args,name)) for name in ('manifest','netflix_metadata','hf_metadata','review_evidence')},'code_pins':{name:sha(Path(__file__).with_name(name)) for name in ('model.py','data.py','train.py')},'role_gate':gate}
    config['validation_policy']={'interval':args.validate_every,'epoch_boundaries':args.validate_every==100,'skip_periodic_when_epoch_within':50 if args.validate_every==100 else 0,'bounded_end':True,'recovery_checkpoint_every':25}
    if args.gate_only:print(json.dumps(config,indent=2));return
    torch.set_num_threads(args.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);seed_all(args.seed)
    model=LiteCASSK8();opt=torch.optim.Adam(model.parameters(),lr=PEAK_LR,betas=(.9,.999),eps=1e-8,weight_decay=0.)
    output=args.output;output.mkdir(mode=0o700,parents=True,exist_ok=True);cp=output/'current.pt';steps=math.ceil(len(train)/args.batch_size);cursor=0;records=[];history=[];pending=False;migrations=[]
    def checkpoint():atomic_pt(cp,{'config':config,'cursor':cursor,'history':history,'validation':records,'pending_validation':pending,'model':model.state_dict(),'optimizer':opt.state_dict(),'torch_rng':torch.get_rng_state(),'migrations':migrations})
    def write_receipt():atomic_json(output/'receipt.json',{'configuration':config,'actual_updates':cursor,'logical_epochs':cursor/steps,'actual_examples':sum(v['batch_examples'] for v in history),'checkpoint_sha256':sha(cp),'pending_validation':pending,'validations':records,'migrations':migrations,'scene_cache_stats':{'train':train.scene_cache_stats,'validation':dev.scene_cache_stats}})
    def finish_validation():
        nonlocal pending
        records.append({'update':cursor,'epoch':cursor/steps,'metrics':validate(model,dev,args.batch_size,speech_backend)});pending=False;checkpoint();write_receipt();model.train()
    if args.resume_sha256:
        if not cp.is_file() or sha(cp)!=args.resume_sha256:raise SystemExit('resume exact checkpoint mismatch')
        old=torch.load(cp,map_location='cpu',weights_only=True)
        migrations=list(old.get('migrations',[]))
        if args.migrate_validation_cadence:
            migrations.append(validate_cadence_migration(old,config,args.resume_sha256))
        elif old['config']!=config:raise SystemExit('resume config differs')
        cursor=old['cursor'];history=old['history'];records=old['validation'];pending=bool(old['pending_validation'])
        if len(history)!=cursor:raise SystemExit('resume history cursor mismatch')
        model.load_state_dict(old['model']);opt.load_state_dict(old['optimizer']);torch.set_rng_state(old['torch_rng'])
        if (cursor and {int(v['step']) for v in opt.state.values()}!={cursor}) or (not cursor and opt.state):raise SystemExit('resume optimizer step mismatch')
        if pending and records and records[-1]['update']>=cursor:raise SystemExit('inconsistent pending validation ledger')
        if not pending and (not records or records[-1]['update']>cursor or (validation_due(cursor,steps,args.validate_every) and records[-1]['update']!=cursor)):raise SystemExit('required validation receipt missing')
        if args.migrate_validation_cadence:
            checkpoint();atomic_json(output/'cadence-migration-25.json',migrations[-1]);write_receipt()
            print(json.dumps({'migration_only':True,'actual_updates':cursor,'checkpoint_sha256':sha(cp)}),flush=True);return
        elif pending:finish_validation()
        else:write_receipt()
    elif args.migrate_validation_cadence:raise SystemExit('migration requires exact --resume-sha256')
    elif cp.exists():raise SystemExit('existing checkpoint requires exact --resume-sha256')
    else:
        pending=True;checkpoint();finish_validation()
    target=min(cursor+args.max_additional_updates,200*steps);started=time.monotonic()
    while cursor<target:
        epoch=cursor//steps;within=cursor%steps;train.set_epoch(epoch);order=epoch_indices(len(train),args.seed,epoch)
        remaining=order[within*args.batch_size:];model.train()
        for mix,stems in DataLoader(Subset(train,remaining),batch_size=args.batch_size,shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(args.seed+epoch)):
            verify_batch(mix,stems);lr=paper_lr(cursor,steps)
            for g in opt.param_groups:g['lr']=lr
            opt.zero_grad(set_to_none=True);est=model(mix);loss,terms=waveform_loss(est,stems)
            if not torch.isfinite(loss):raise RuntimeError('nonfinite loss')
            loss.backward()
            if any(p.grad is None or not torch.isfinite(p.grad).all() for p in model.parameters()):raise RuntimeError('gradient missing/nonfinite')
            opt.step();cursor+=1;history.append({'update':cursor,'logical_epoch':cursor/steps,'batch_examples':len(mix),'learning_rate':lr,'loss':float(loss.detach()),'terms':{k:float(v.detach()) for k,v in terms.items()}})
            pending=(validation_due(cursor,steps,args.validate_every) or cursor==target)
            if cursor%25==0 or pending:checkpoint();print('checkpoint',cursor,'epoch',cursor/steps,'sha',sha(cp),'seconds',time.monotonic()-started,flush=True)
            if pending:finish_validation()
            if cursor>=target:break
    print(json.dumps({'actual_updates':cursor,'logical_epochs':cursor/steps,'checkpoint_sha256':sha(cp),'scope':'bounded cloud baseline, no convergence or product GO claim'}),flush=True)
if __name__=='__main__':main()
