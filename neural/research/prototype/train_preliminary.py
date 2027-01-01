"""Cloud CPU preliminary learning, not representative DnR qualification.
Local authorized sources only. Never modifies or bypasses representative launcher.
Score on real context + real suffix (not artificial flush padding).
"""
import argparse, hashlib, io, json, math, os, random, subprocess, time
from pathlib import Path
import numpy as np
from curriculum import current, decision, stage_decision, ORDER
import torch
from causal_separator import Cascade, Direct, Stream, full_sequence, MAX_LOOKAHEAD_SAMPLES, pcm16_checked
from bounded_complex import BoundedComplex
from train_dnr_prototype import exact_bytes, scoped_path, unique_json

ROLES=('dx','mx','fx')
SPLITS=('train','val','test')
STAGES=('isolated','pairs','full')
CONTEXT,SCORE,RIGHT=4800,9600,640
SPAN=CONTEXT+SCORE+RIGHT
RATE=48000
PATTERNS=((0,),(1,),(2,),(0,2),(1,2),(0,1,2))
SCHEMA='HB-PRELIMINARY-CURRICULUM-1'


def sha(s): return hashlib.sha256(s).hexdigest()
def canonical(v): return (json.dumps(v,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def families(row): return row.get('families',[row.get('family')])


def validate_manifest(raw):
    obj=unique_json(raw)
    if obj.get('schema')!=SCHEMA or not isinstance(obj.get('sources'),list):
        raise ValueError('Invalid preliminary manifest')
    ids,hashes,groups=set(),set(),{}
    buckets={(s,r):[] for s in SPLITS for r in ROLES}
    for row in obj['sources']:
        split,role=row['split'],row['role']
        fam=families(row); h=row['sha256']
        if (split,role) not in buckets or not isinstance(row['id'],str) or not row['id']:
            raise ValueError('Invalid source identity, split or role')
        if not isinstance(fam,list) or not fam or any(not isinstance(f,str) or not f.strip() for f in fam):
            raise ValueError('Each source needs declared recording family evidence')
        if len(h)!=64 or any(c not in '0123456789abcdef' for c in h):
            raise ValueError('Invalid SHA256')
        if row['id'] in ids or h in hashes:raise ValueError('Duplicate source')
        if not isinstance(row.get('provenance'),str) or not row['provenance'].strip():
            raise ValueError('Missing rights/provenance description')
        for f in fam:
            if f in groups and groups[f]!=split:raise ValueError('Source family split leakage')
            groups[f]=split
        ids.add(row['id']);hashes.add(h);buckets[(split,role)].append(row)
    if any(not v for v in buckets.values()):raise ValueError('Each split needs all three roles')
    return buckets


def decode(root,row):
    path=scoped_path(root,row['path']);fmt=path.suffix.lower()[1:]
    if fmt not in ('wav','flac'):raise ValueError('Local WAV/FLAC only')
    raw=exact_bytes(path,expected_sha=row['sha256'],cap=128*1024**2)
    info=subprocess.run(['ffprobe','-v','error','-protocol_whitelist','pipe','-f',fmt,'-i','pipe:0',
        '-show_streams','-of','json'],input=raw,capture_output=True,check=True,timeout=40)
    streams=json.loads(info.stdout)['streams']
    if len(streams)!=1 or streams[0].get('codec_type')!='audio':raise ValueError('Expected one audio stream')
    s=streams[0];ch=int(s['channels']);rate=int(s['sample_rate'])
    if ch not in (1,2) or not 8000<=rate<=192000 or not s['codec_name'].startswith(('pcm_','flac')):
        raise ValueError('Unsupported native PCM layout')
    b=subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','pipe','-threads','1','-f',fmt,
        '-i','pipe:0','-map','0:a:0','-ar',str(RATE),'-c:a','pcm_f32le','-f','f32le','pipe:1'],
        input=raw,capture_output=True,check=True,timeout=60).stdout
    a=np.frombuffer(b,'<f4').reshape(-1,ch).T.copy()
    if a.shape[-1]<SPAN or not np.isfinite(a).all() or np.max(np.abs(a))>2:
        raise ValueError('Too short/nonfinite/resample overshoot')
    if ch==1:a=np.repeat(a,2,axis=0)
    return a,{'decoded_sha256':sha(a.tobytes()),'original_channels':ch,'original_rate':rate,'frames':a.shape[-1],'resampled_peak':float(np.max(np.abs(a)))}


def load_bank(root,raw,decode_splits=SPLITS):
    bank,receipts={},{}
    for key,rows in validate_manifest(raw).items():
        bank[key]=[]
        for row in rows:
            if key[0] not in decode_splits:
                exact_bytes(scoped_path(root,row['path']),expected_sha=row['sha256'],cap=128*1024**2)
                receipts[row['id']]={'verified_sha256':row['sha256'],'decode_deferred':True}
                continue
            a,r=decode(root,row)
            if r['decoded_sha256'] in {v.get('decoded_sha256') for v in receipts.values()}:
                raise ValueError('Identical decoded source PCM')
            receipts[row['id']]=r;bank[key].append((row,a))
    return bank,receipts


def pattern(stage,index,replay=True):
    if stage=='isolated':return PATTERNS[index%3]
    if stage=='pairs':return PATTERNS[index//2%3] if replay and index%2==0 else PATTERNS[3+(index//2 if replay else index)%2]
    if stage=='full':return PATTERNS[(index//3)%5] if replay and index%3==0 else PATTERNS[5]
    raise ValueError('Unknown stage')


def rms(a):return float(np.sqrt(np.mean(a.astype(np.float64)**2)))


def mixture(bank,split,stage,index,seed,replay=True,channel_mode='native',quiet_design=True,comparable=False):
    key=f'{seed}/{split}/{stage}/{index}'.encode()
    r=random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8],'big'))
    active=pattern(stage,index,replay);target=np.zeros((3,2,SPAN),np.float32);details=[]
    for i in active:
        pool=bank[(split,ROLES[i])]
        row,a=r.choice(pool) if replay else pool[(index//{'isolated':3,'pairs':2,'full':1}[stage])%len(pool)]
        valid=row.get('scored_valid_starts')
        if valid is not None:
            # Explicit source-local activity windows are allowed for train
            # only, never heldout tuning or inference. Independently verify
            # selected actual scored PCM energy and exact bounds.
            if split!='train' or not isinstance(valid,list) or not valid or len(valid)>4096 or any(type(v) is not int or not 0<=v<=a.shape[-1]-SPAN for v in valid):
                raise ValueError('Invalid training activity-window evidence')
            start=r.choice(valid);v=a[:,start:start+SPAN]
            if rms(v[:,CONTEXT:CONTEXT+SCORE])<10**(-65/20):raise ValueError('Activity-window PCM evidence mismatch')
        else:
            for _ in range(64):
                start=r.randrange(a.shape[-1]-SPAN+1); v=a[:,start:start+SPAN]
                if rms(v[:,CONTEXT:CONTEXT+SCORE])>=10**(-65/20):break
            else:raise ValueError(f"Insufficient non-silent windows in {row['id']}")
        # Matched channel condition is explicit diagnostic only. Original PCM
        # and native channel provenance are preserved; do not use this for
        # genuine stereo acceptance. Same pan distribution for every role.
        pan=None
        if channel_mode in ('matched_mono','controlled_stereo'):
            v=np.repeat(v.mean(axis=0,keepdims=True),2,axis=0)
            if channel_mode=='controlled_stereo':
                pan=r.uniform(-.85,.85)
                v=v*np.sqrt(np.array([1-pan,1+pan],dtype=np.float32))[:,None]
        elif channel_mode!='native':raise ValueError('Unknown channel condition')
        gain=10**(r.uniform(-12,0)/20);target[i]=gain*v
        details.append({'role':ROLES[i],'source':row['id'],'families':families(row),'source_start':start,'gain':gain,'controlled_pan':pan})
    # Scale one physical source only downwards for controlled quieter cases;
    # no per-channel leveling, no labels as model inputs, no clipping.
    if comparable and len(active)>1:
        # Training/evaluation design only. Match levels within 3 dB, with one
        # scalar per source preserving its unmodified inter-channel ratio.
        levels=[rms(target[i,:,CONTEXT:CONTEXT+SCORE]) for i in active]
        reference=min(levels)
        for i,level,source in zip(active,levels,details):
            gain=reference*10**(r.uniform(-3,0)/20)/max(level,1e-12)
            target[i]*=gain
            source['gain']*=gain
    quiet=not comparable and quiet_design and len(active)>1 and 2 in active and (index//2)%2==1
    if quiet:
        view=target[:,:,CONTEXT:CONTEXT+SCORE]
        n=math.hypot(rms(view[0]),rms(view[1]));e=rms(view[2])
        gain=min(1.,n*10**(-r.uniform(8,20)/20)/max(e,1e-12));target[2]*=gain
        for d in details:
            if d['role']=='fx':d['gain']*=gain
    peak=max(float(np.max(np.abs(target.sum(0)))),float(np.max(np.abs(target))))
    scale=min(1.,.95/max(peak,1e-12));target*=scale
    x=target.sum(0)
    if np.max(np.abs(x))>1 or not np.isfinite(x).all():raise ValueError('Mixture overrange')
    return x,target,{'active':[ROLES[i] for i in active],'sources':details,'scale':scale,'quiet_requested':quiet}


def objective(pred,target,balanced=True):
    pred,target=pred[...,CONTEXT:CONTEXT+SCORE],target[...,CONTEXT:CONTEXT+SCORE]
    energy=target.abs().mean(dim=(-1,-2));scale=energy.sum(1,keepdim=True).clamp_min(.0001)
    # Absence uses shared source scale, not an unrelated tiny denominator.
    den=torch.where(energy>0,torch.maximum(energy,.03*scale),scale).clamp_min(.0001)
    wave=(pred-target).abs().mean(dim=(-1,-2))/den
    pr=(pred.reshape(*pred.shape[:-1],-1,960).square().mean(-1)+1e-12).sqrt()
    tr=(target.reshape(*target.shape[:-1],-1,960).square().mean(-1)+1e-12).sqrt()
    errors=wave+.5*(pr-tr).abs().mean(dim=(-1,-2))/den
    err=errors.mean(0)
    if not balanced:return (err*err.new_tensor([1.,1.,2.])).sum()/4,err
    active=energy>0;absent=~active
    # Average active and absent roles separately per example. In isolated
    # one-role balanced examples, constant allocations no longer systematically
    # favor moving energy away from the FX output simply due to FX weighting.
    w=active*errors.new_tensor([1.,1.,2.])
    active_loss=(errors*w).sum(1)/w.sum(1).clamp_min(1)
    absent_loss=(errors*absent).sum(1)/absent.sum(1).clamp_min(1)
    return (active_loss+.5*absent_loss).mean(),err


def tensors(ex):
    return torch.from_numpy(np.stack([v[0] for v in ex])),torch.from_numpy(np.stack([v[1] for v in ex]))


def make_model(kind,h):
    if kind in ('subband_context','subband','subband_real','subband_direct','subband_signed','subband_multiscale','subband_ordered'):
        if kind in ('subband_multiscale','subband_ordered'):
            from n1_n2_poc import TwoStageCascade
            return TwoStageCascade(h,multiscale=kind=='subband_multiscale',
                                   frequency_layout='ordered')
        from subband import Separator
        return Separator(h, recurrent=kind=='subband_context', direct=kind=='subband_direct',
                         phase=kind!='subband_real', signed=kind in ('subband_signed','subband_multiscale'),
                         frequency_layout='packed')
    if kind in ('cascade_asinh','cascade_asinh_magnitude'):
        from preliminary_conditioning import ConditionedCascade
        return ConditionedCascade(h,magnitude=kind.endswith('magnitude'))
    return {'cascade':Cascade,'direct':Direct,'complex':BoundedComplex}[kind](h)


def update(model,opt,samples,balanced=True,recognition=False):
    model.train();x,y=tensors(samples);opt.zero_grad(set_to_none=True)
    pred=full_sequence(model,x);pred.retain_grad();loss,role=objective(pred,y,balanced)
    if recognition:
        from preliminary_isolated_diagnostic import isolated_ce
        loss=loss+isolated_ce(model,x,y)
    if not bool(torch.isfinite(loss)):raise ValueError('Nonfinite loss')
    loss.backward();grad={}
    for name,p in model.named_parameters():
        if p.grad is None or not bool(torch.isfinite(p.grad).all()):raise ValueError('Missing/nonfinite gradient '+name)
        grad[name]=float(p.grad.norm())
    old={k:p.detach().clone() for k,p in model.named_parameters()}
    torch.nn.utils.clip_grad_norm_(model.parameters(),10.);opt.step()
    delta={k:float((p.detach()-old[k]).norm()) for k,p in model.named_parameters()}
    if not any(v>0 for v in delta.values()):raise ValueError('Optimizer did not update')
    return {'loss':float(loss.detach()),'role_losses':role.detach().tolist(),'output_gradient_mean_abs':pred.grad.abs().mean(dim=(0,2,3)).tolist(),'grad':grad,'update':delta}


def stateful(model,x,chunks):
    stream=Stream(model);result=[];pos=emitted=j=0
    while pos<x.shape[-1]:
        n=chunks[j%len(chunks)];b=stream.push(x[...,pos:pos+n])
        if b.start!=emitted:raise ValueError('Streaming discontinuity')
        result.append(b.samples);emitted+=b.samples.shape[-1];pos+=n;j+=1
    b=stream.flush()
    if b.start!=emitted:raise ValueError('Flush discontinuity')
    result.append(b.samples);out=torch.cat(result,dim=-1)
    if out.shape[-1]!=x.shape[-1]:raise ValueError('Streaming length mismatch')
    return out


@torch.no_grad()
def parity(model,ex):
    model.eval();x,_=tensors([ex]);whole=full_sequence(model,x)
    a=stateful(model,x,[240]);b=stateful(model,x,[17,641,240,1003,43])
    err=max(float((a-whole).abs().max()),float((b-whole).abs().max()))
    cutoff=CONTEXT+SCORE//2;future=x.clone()
    future[...,cutoff+MAX_LOOKAHEAD_SAMPLES:]*=-.713
    f_err=float((whole[...,:cutoff]-full_sequence(model,future)[...,:cutoff]).abs().max())
    if max(err,f_err)>2e-6:raise ValueError('Trained inference parity/causality failed')
    return {'stream_chunk_max_abs':err,'future_prefix_max_abs':f_err,'lookahead_samples':MAX_LOOKAHEAD_SAMPLES,'right_guard':RIGHT}


def evaluate_row(p,t,x,meta):
    p=p[...,CONTEXT:CONTEXT+SCORE];t=t[...,CONTEXT:CONTEXT+SCORE];x=x[...,CONTEXT:CONTEXT+SCORE]
    out=dict(meta);r=[rms(v) for v in t];err=[rms(a-b) for a,b in zip(p,t)]
    out.update(target_rms=r,relative_role_error=[e/max(v,1e-12) if v>0 else None for e,v in zip(err,r)],
        fx_relative_error=err[2]/r[2] if r[2]>0 else None,fx_pass_through_relative_error=rms(x-t[2])/r[2] if r[2]>0 else None,
        fx_output_rms=rms(p[2]),mix_rms=rms(x),fx_output_ratio=rms(p[2])/r[2] if r[2]>0 else None)
    def env(v):return np.sqrt(np.mean(v.reshape(2,-1,960).astype(np.float64)**2,axis=(0,2)))
    clean,cand,baseline=env(t[2]),env(p[2]),env(x);nuisance=np.hypot(env(t[0]),env(t[1]))
    physical=clean>=10**(-70/20);quiet=physical&(nuisance>=.001)&(clean<=nuisance*10**(-6/20))
    absent=(clean<=.0001)&(nuisance>=.001)
    def stats(mask):
        den=np.maximum(clean[mask],1e-12)
        return {'count':int(mask.sum()),'candidate_error_sum':float(np.sum(np.abs(cand[mask]-clean[mask])/den)),
            'passthrough_error_sum':float(np.sum(np.abs(baseline[mask]-clean[mask])/den)),
            'silence_error_sum':int(mask.sum()),'strict_retained_bins':int(np.sum(np.abs(cand[mask]-clean[mask])<=.1*den))}
    out['physical']=stats(physical);out['quiet']=stats(quiet)
    out['nuisance_only']={'count':int(absent.sum()),'pred_energy':float(np.sum(cand[absent]**2)),
        'baseline_energy':float(np.sum(baseline[absent]**2))}
    return out


def actual_renderer(p,t,x,folder,key,renderer):
    # Preserve real left context (renderer has state) and score same interior.
    # No protected audio leaves private output folder. No physical claim.
    import tempfile
    from pathlib import Path
    dll,profile,dotnet=renderer
    outputs={}
    for name,v in [('candidate',p[2]),('baseline',x),('clean',t[2])]:
        # Guard length is not a multiple of 240. Renderer only needs all
        # scoring samples + context and rightward causal model input already used.
        v=v[:,:CONTEXT+SCORE]
        pcm=pcm16_checked(torch.from_numpy(v[None])).numpy().transpose(0,2,1).astype('<i2').tobytes()
        with tempfile.TemporaryDirectory(dir=folder) as d:
            a=Path(d)/'in.pcm';b=Path(d)/'out.pcm';a.write_bytes(pcm)
            subprocess.run([dotnet,str(dll),'reference',str(a),str(b),str(profile)],
                check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=120)
            raw=b.read_bytes()
        if len(raw)!=len(pcm):raise ValueError('Renderer changed sample length')
        z=np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)
        z=z[CONTEXT:].reshape(-1,240,2)
        outputs[name]=np.sqrt(np.mean(z*z,axis=1))
    ref=outputs['clean'];vals={'scored_blocks':len(ref),'clean_active_blocks':int(np.sum(ref.max(1)>0))}
    for name in ('candidate','baseline'):
        vals[name+'_abs_error_sum']=float(np.sum(np.abs(outputs[name]-ref)))
        vals[name+'_energy']=float(np.sum(outputs[name]**2))
    vals['clean_energy']=float(np.sum(ref**2));vals['clean_amplitude_sum']=float(np.sum(ref))
    def direction(a):return (a[:,1]-a[:,0])/np.maximum(a.sum(1),1e-9)
    active=ref.max(1)>=max(1.,float(ref.max())*.05)
    vals['clean_threshold_active_blocks']=int(active.sum())
    direction_ref=direction(ref);directional=active&(np.abs(direction_ref)>.1)
    vals['directional_blocks']=int(directional.sum())
    def acoustic_block_rms(v):
        return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
    clean_fx=acoustic_block_rms(t[2]);nuisance=np.hypot(acoustic_block_rms(t[0]),acoustic_block_rms(t[1]))
    quiet=active&(clean_fx>=10**(-70/20))&(nuisance>=.001)&(clean_fx<=nuisance*10**(-6/20))
    vals['quiet_clean_active_blocks']=int(quiet.sum());vals['quiet_clean_energy']=float(np.sum(ref[quiet]**2))
    # Diagnostic onset only: event may begin before crop, so count
    # visible rising onsets after a genuinely inactive reference block.
    reference_onset=np.flatnonzero(active[1:]&~active[:-1])+1
    vals['visible_onsets']=len(reference_onset)
    for name in ('candidate','baseline'):
        y=outputs[name]
        dr=direction(y);vals[name+'_direction_error_sum']=float(np.sum(np.abs(dr[directional]-direction_ref[directional])))
        vals[name+'_reversed_direction_blocks']=int(np.sum(dr[directional]*direction_ref[directional]<0))
        scale=np.linalg.norm(ref,axis=1)
        relative=np.linalg.norm(y-ref,axis=1)/np.maximum(scale,1e-9)
        retained=active&(relative<=.1)
        vals[name+'_strict_retained_active_blocks']=int(retained.sum())
        vals[name+'_strict_retained_quiet_blocks']=int(np.sum(retained&quiet))
        vals[name+'_quiet_energy']=float(np.sum(y[quiet]**2))
        # Never credit silence as spatial success: require actual amplitude
        # preservation and directional error <= .1 on clean directional blocks.
        vals[name+'_strict_retained_directional_blocks']=int(np.sum(retained&directional&(np.abs(dr-direction_ref)<=.1)))
        on=outputs[name].max(1)>=max(1.,float(ref.max())*.05)
        observed=np.flatnonzero(on[1:]&~on[:-1])+1
        vals[name+'_onset_within_5ms']=sum(int(np.any(np.abs(observed-i)<=1)) for i in reference_onset)
    return vals


@torch.no_grad()
def evaluate(model,bank,split,seed,count,stage,stream=False,renderer=None,folder=None,channel_mode='matched_mono'):
    model.eval();rows=[];count=max(count,max(len(bank[(split,r)]) for r in ROLES));total=count*{'isolated':3,'pairs':2,'full':1}[stage]
    for i in range(total):
        ex=mixture(bank,split,stage,i,seed,replay=False,channel_mode=channel_mode,comparable=stage=='pairs');x,_=tensors([ex])
        p=stateful(model,x,[240]) if stream else full_sequence(model,x);p=p[0].numpy()
        row=evaluate_row(p,ex[1],ex[0],ex[2])
        if renderer is not None:row['actual_renderer']=actual_renderer(p,ex[1],ex[0],folder,i,renderer)
        rows.append(row)
    def combine(key):return {k:sum(v[key][k] for v in rows) for k in rows[0][key]}
    summary={k:combine(k) for k in ('physical','quiet','nuisance_only')}
    for k in ('physical','quiet'):
        v=summary[k]
        for n in ('candidate','passthrough','silence'):
            v[n+'_mean_relative_envelope_error']=v[n+'_error_sum']/v['count'] if v['count'] else None
    v=summary['nuisance_only']
    v['attenuation_db']=10*math.log10(max(v['baseline_energy'],1e-30)/max(v['pred_energy'],1e-30)) if v['baseline_energy'] else None
    if renderer is not None:summary['actual_renderer']=combine('actual_renderer')
    return {'rows':rows,'summary':summary,'evaluated_examples':len(rows)}


def atomic(path,data):
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('wb') as f:
        os.chmod(tmp,0o600);f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)


def checkpoint_bytes(model,opt,cursor,history,config):
    buf=io.BytesIO();torch.save({'model':model.state_dict(),'optimizer':opt.state_dict(),'cursor':cursor,
        'history':history,'config_sha256':sha(canonical(config)),'torch_rng':torch.get_rng_state()},buf)
    return buf.getvalue()


def restore(model,opt,data,config):
    v=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
    if v['config_sha256']!=sha(canonical(config)):raise ValueError('Checkpoint provenance mismatch')
    model.load_state_dict(v['model']);opt.load_state_dict(v['optimizer']);torch.set_rng_state(v['torch_rng'])
    return v['cursor'],v['history']


def resume_equivalence(model,opt,sample,config,cursor,history):
    # Truly uninterrupted vs rehydrated Adam next update, on duplicated
    # state; compare all optimizer buffers as well as parameters.
    import copy
    a,oa=copy.deepcopy((model,opt))
    b=make_model(config['model'],config['hidden']);ob=torch.optim.Adam(b.parameters(),lr=config['lr'])
    cp=checkpoint_bytes(model,opt,cursor,history,config)
    restore(b,ob,cp,config)
    ra=update(a,oa,sample,config.get('loss','balanced')=='balanced');rb=update(b,ob,sample,config.get('loss','balanced')=='balanced')
    diff=max(float((pa.detach()-pb.detach()).abs().max()) for pa,pb in zip(a.parameters(),b.parameters()))
    if diff!=0 or ra!=rb:raise ValueError('Resumed optimizer step differs')
    for aa,bb in zip(oa.state.values(),ob.state.values()):
        for k in aa:
            if not torch.equal(aa[k],bb[k]):raise ValueError('Optimizer state differs')
    return {'next_update_max_abs':diff,'same_next_optimizer_state':True}


def renderer_identity(renderer):
    dll, profile, _ = renderer
    # NeuralLab delegates rendering to Core. Pin both assemblies on resume.
    return {'dll':sha(exact_bytes(dll)), 'profile':sha(exact_bytes(profile)),
            'core':sha(exact_bytes(dll.with_name('HapticBridge.Core.dll')))}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','output'):parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--model',choices=('subband_context','subband','subband_real','subband_direct','subband_signed','subband_ordered','subband_multiscale','cascade','direct','complex','cascade_asinh','cascade_asinh_magnitude'),default='cascade')
    parser.add_argument('--channel-mode',choices=('matched_mono','controlled_stereo','native'),default='matched_mono')
    parser.add_argument('--loss',choices=('balanced','legacy'),default='balanced')
    parser.add_argument('--steps-per-stage',type=int,default=30)
    parser.add_argument('--batch',type=int,default=2)
    parser.add_argument('--hidden',type=int,default=16)
    parser.add_argument('--threads',type=int,default=2)
    parser.add_argument('--seed',type=int,default=17021)
    parser.add_argument('--lr',type=float,default=.001)
    parser.add_argument('--eval-repeats',type=int,default=6)
    parser.add_argument('--stop-after',type=int)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--renderer-dll',type=Path,required=True)
    parser.add_argument('--renderer-profile',type=Path,required=True)
    parser.add_argument('--dotnet',default='dotnet')
    args=parser.parse_args()
    if not 1<=args.steps_per_stage<=600 or not 1<=args.batch<=4 or not 4<=args.hidden<=96 or not 1<=args.threads<=4 or not 1<=args.eval_repeats<=30 or not 0<args.lr<=.01:
        raise ValueError('Bounded CPU preliminary configuration required (hidden width up to 96 and 600-update stage limit)')
    torch.set_num_threads(args.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.manual_seed(args.seed);raw=exact_bytes(args.manifest);bank,receipts=load_bank(args.root,raw,decode_splits=('train','val'))
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    renderer_pin=renderer_identity(renderer)
    config={'schema':SCHEMA,'scope':'preliminary source crops only; not representative POC or deployment',
        'manifest_sha256':sha(raw),'decoded_receipts':receipts,'model':args.model,'hidden':args.hidden,'lr':args.lr,
        'steps_per_stage':args.steps_per_stage,'batch':args.batch,'threads':args.threads,'seed':args.seed,
        'eval_repeats':args.eval_repeats,'loss':args.loss,'channel_mode':args.channel_mode,'renderer_pin':renderer_pin,'context':CONTEXT,'score':SCORE,'right':RIGHT,
        'torch':str(torch.__version__),'numpy':np.__version__,
        'source_sha256':{n:sha((Path(__file__).parent/n).read_bytes()) for n in ('curriculum.py','subband.py','n1_n2_poc.py','preliminary_isolated_diagnostic.py','train_preliminary.py','causal_separator.py','bounded_complex.py','train_dnr_prototype.py','preliminary_conditioning.py')}}
    output=args.output;model=make_model(args.model,args.hidden);optimizer=torch.optim.Adam(model.parameters(),lr=args.lr)
    cursor=0;history=[]
    if args.resume:
        if unique_json(exact_bytes(output/'run.json'))!=config or (output/'result.json').exists():
            raise ValueError('Invalid resume or already frozen result')
        ptr=unique_json(exact_bytes(output/'current.json'));leaf=ptr['file']
        if Path(leaf).name!=leaf or not leaf.startswith('checkpoint-'):raise ValueError('Invalid checkpoint pointer')
        cp=exact_bytes(output/leaf,expected_sha=ptr['sha256'],cap=128*1024**2)
        cursor,history=restore(model,optimizer,cp,config)
        if cursor!=ptr['cursor'] or leaf!=f'checkpoint-{cursor}.pt' or not 0<cursor<=len(ORDER)*args.steps_per_stage or len(history)!=cursor or [r['step'] for r in history]!=list(range(1,cursor+1)):
            raise ValueError('Checkpoint pointer or history cursor mismatch')
    else:
        output.mkdir(mode=0o700,exist_ok=False);atomic(output/'run.json',canonical(config))
    start=time.perf_counter();limit=len(ORDER)*args.steps_per_stage
    stage=current(history,args.steps_per_stage)
    if cursor==0:
        # Retain the exact initialization for rollback even if isolation fails.
        atomic(output/'initial.pt',checkpoint_bytes(model,optimizer,0,[],config))
    while stage and cursor<limit and (args.stop_after is None or cursor<args.stop_after):
        step_start=time.perf_counter();idx=cursor*args.batch
        ex=[mixture(bank,'train',stage,idx+j,args.seed,channel_mode=args.channel_mode,comparable=stage=='pairs') for j in range(args.batch)]
        if stage=='isolated':
            from preliminary_isolated_diagnostic import augment_isolated
            ex=[augment_isolated(v,(idx+j)//3,v[2]['active'][0]) for j,v in enumerate(ex)]
        row=update(model,optimizer,ex,args.loss=='balanced',recognition=stage=='isolated');row.update(step=cursor+1,stage=stage,sources=[v[2] for v in ex])
        history.append(row);cursor+=1
        if cursor%args.steps_per_stage==0:
            if renderer_identity(renderer)!=renderer_pin:
                raise ValueError('Renderer pin changed before development')
            row['development']={s:evaluate(model,bank,'val',args.seed,args.eval_repeats,s,
                                          stream=True,renderer=renderer,folder=output,
                                          channel_mode=args.channel_mode)
                                for s in ORDER[:ORDER.index(stage)+1]}
            if renderer_identity(renderer)!=renderer_pin:
                raise ValueError('Renderer pin changed during development')
            row["decision"]=stage_decision(stage,row["development"])
            print(json.dumps({'stage':stage,'step':cursor,'loss':row['loss'],'dev':{k:v['summary'] for k,v in row['development'].items()}},allow_nan=False),flush=True)
        # Immutable checkpoint name; crash before pointer keeps prior checkpoint.
        row['measured_step_and_dev_wall_seconds']=time.perf_counter()-step_start
        cp=checkpoint_bytes(model,optimizer,cursor,history,config);leaf=f'checkpoint-{cursor}.pt';atomic(output/leaf,cp)
        atomic(output/'current.json',canonical({'sha256':sha(cp),'cursor':cursor,'file':leaf}))
        for old in output.glob('checkpoint-*.pt'):
            if old.name!=leaf and old.name!=f'checkpoint-{cursor-1}.pt' and int(old.stem.rsplit('-',1)[1])%args.steps_per_stage!=0:old.unlink()
        if 'decision' in row:stage=row['decision']['advance']
    if stage is None:
        verdict=history[-1]['decision']
        atomic(output/'development.json',canonical(verdict))
        print(json.dumps(verdict))
        if verdict['failed']:
            return
    if cursor!=limit:
        print(json.dumps({'status':'interrupted_at_explicit_boundary','cursor':cursor}),flush=True);return
    sample=mixture(bank,'val','pairs',19,args.seed,channel_mode=args.channel_mode);parity_result=parity(model,sample)
    resume=resume_equivalence(model,optimizer,[sample],config,cursor,history)
    ptr=unique_json(exact_bytes(output/'current.json'));dk=exact_bytes(output/ptr['file'],expected_sha=ptr['sha256'],cap=128*1024**2)
    if (output/'test-started.json').exists():raise ValueError('Test already started; no fresh holdout retry')
    atomic(output/'test-started.json',canonical({'checkpoint_sha256':sha(dk)}))
    # Test PCM remains undecoded until checkpoint freeze. All file hashes and
    # declared split independence were checked before training.
    test_bank,full_receipts=load_bank(args.root,raw)
    if any(not receipt.get('decode_deferred') and full_receipts[id]!=receipt for id,receipt in receipts.items()):
        raise ValueError('Prior decoded source differed before test')
    results={s:evaluate(model,test_bank,'test',args.seed,args.eval_repeats,s,True,renderer,output,args.channel_mode) for s in ORDER}
    torch.manual_seed(args.seed);untrained=make_model(args.model,args.hidden)
    initial={s:evaluate(untrained,test_bank,'test',args.seed,args.eval_repeats,s,False,channel_mode=args.channel_mode) for s in ORDER}
    controlled_spatial=evaluate(model,test_bank,'test',args.seed,args.eval_repeats,'pairs',True,renderer,output,'controlled_stereo') if args.channel_mode=='matched_mono' else None
    report={'scope':config['scope'],'checkpoint_sha256':sha(dk),'steps':cursor,'training_history':history,
        'elapsed_this_invocation_s':time.perf_counter()-start,'cumulative_measured_update_and_dev_s':sum(r['measured_step_and_dev_wall_seconds'] for r in history),'streaming':parity_result,'resume':resume,'heldout':results,'untrained_heldout_baseline':initial,'heldout_controlled_spatial_not_native':controlled_spatial,'frozen_test_decoded_receipts':full_receipts}
    atomic(output/'result.json',canonical(report))
    print(json.dumps({'status':'preliminary_only','steps':cursor,'streaming':parity_result,
        'resume':resume,'test':{k:v['summary'] for k,v in results.items()}},allow_nan=False),flush=True)


if __name__=='__main__':main()
