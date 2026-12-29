"""Offline source-role extraction experiments. No listening-audio changes.
Fixed categories: physical sound effects, speech/dialogue, background music.
Positive = physical head; negative = mixture minus nuisance heads; hybrid =
mixture-phase soft source power mask plus mixture-consistency correction.

Training and selection use source-family-disjoint development data. Test
panels are frozen before inference. The unchanged C# observer, evidence
guard, renderer, and strict paired scorer are authoritative.
"""
import argparse, collections, math, time
from pathlib import Path
import numpy as np
import torch
from scipy.signal import resample_poly, butter, sosfilt
from torch.nn import functional as F
from local_guard import digest, atomic, read
from semantic_train import corpus
from semantic_render import run,PROFILE
from final_mixture_eval import assess,render_frozen_panel
from teacher_learning_gate import summarize,compare
from teacher_basic_fit import crop48,pcm,DEV_GROUPS
from teacher_probe import load_model
from fixture_integrity import snr_db,eligible_groups,feasible_tiers,cross_role_assignment,zero_shift,fade_discontinuous_splice

RATE=48000;CLIP=38400;CONTEXT=115200;CENTER=(CONTEXT-CLIP)//2
MVSEP_SHA='dbb4db154df7e45a5cb72d1659c48937e757f6d6b0eef8ca4199e6e38f8d8f37'

def physical_placement(row,rng,index,policy):
    """Source-aware time support for new fixtures. Do not create sustained
    audio by looping short effects. Balance temporal formats independently
    of class and label; preserve the original 0.187–0.375 s legacy policy.
    """
    if policy=='legacy-short':
        n=int(rng.integers(9000,18000))
        return n,int(rng.integers(3000,CLIP-n-1200)),'legacy-short'
    if policy!='balanced-v1':raise ValueError('unknown physical duration policy')
    available=max(1,min(CONTEXT,int(math.floor(row['duration']*RATE))))
    requested=((2400,12000),(12000,28800),(28800,76800))[index%3]
    hi=min(available,requested[1]);lo=min(hi,requested[0])
    n=int(rng.integers(lo,hi+1)) if hi>lo else hi
    if n<1:raise ValueError('empty effect')
    # Even long effects must overlap the scored center substantially;
    # preexisting sustained activity as well as in-window onsets are valid.
    overlap=max(1,min(n//2,CLIP//2))
    lowest=max(-CENTER,-n+overlap)
    highest=min(CLIP-overlap,CONTEXT-CENTER-n)
    if n<CLIP//2:
        lowest=max(lowest,0);highest=min(highest,CLIP-n)
    if lowest>highest:raise ValueError('physical interval cannot intersect center')
    onset=int(rng.integers(lowest,highest+1))
    bucket='short' if n<12000 else 'medium' if n<28800 else 'sustained'
    return n,onset,bucket


def short_dialogue(row,rng,physical_onset,physical_duration,splice_policy="legacy-none"):
    """Original short spoken fragment overlaps the physical interval, without
    circular wrapping or looping. No semantic claim from duration alone."""
    available=max(1,min(CONTEXT,int(math.floor(row['duration']*RATE))))
    hi=min(available,36000);lo=min(hi,4800)
    length=int(rng.integers(lo,hi+1)) if hi>lo else hi
    # Choose center of the speech fragment within the actual scored
    # physical interval; preserve the source's waveform and level.
    begin=max(0,physical_onset);end=min(CLIP,physical_onset+physical_duration)
    if begin>=end:raise ValueError('no physical overlap for dialogue')
    target=int(rng.integers(begin,end))
    start=max(0,min(CONTEXT-length,CENTER+target-length//2))
    v=crop48(row,length,rng)
    if splice_policy=='bounded-fade-v1':v,_=fade_discontinuous_splice(v)
    x=np.zeros(CONTEXT,'f');x[start:start+length]=v
    return x,length,start-CENTER


def normalize_activity(v,target,start,end):
    """Normalize true active scored support instead of including zero padding.
    Duration and level must not be mechanically coupled. This is a private
    fixture level, not a claimed physical actuator intensity."""
    lo=max(CENTER,CENTER+start);hi=min(CENTER+CLIP,CENTER+end)
    if lo>=hi:raise ValueError('empty scored activity')
    rms=float(np.sqrt(np.mean(np.square(v[lo:hi],dtype=np.float64))))
    if not np.isfinite(rms) or rms<1e-7:raise ValueError('silent source')
    return v*(target/rms)


def panel(root,out,count,split,seed,diverse=False,expanded=False,music_group=None,matched_bandwidth=False,nuisance_role="both",unique_families=False,family_policy="global",legacy_center=False,duration_policy="legacy-short",splice_policy=None):
    if nuisance_role not in ("both","dialogue","music"):raise ValueError("unknown nuisance role")
    if splice_policy is None:splice_policy='legacy-none' if duration_policy=='legacy-short' else 'bounded-fade-v1'
    if splice_policy not in ('legacy-none','bounded-fade-v1'):raise ValueError('unknown splice policy')
    out.mkdir(exist_ok=False,parents=True)
    rows=corpus(root) if nuisance_role=='both' else corpus(root,required_splits=('validation',) if split=='validation' else ('train',),required_roles=('physical',nuisance_role))
    if split=='train':rows=[r for r in rows if r['split']=='train' and r['group'] not in DEV_GROUPS]
    elif split=='dev':rows=[r for r in rows if r['split']=='train' and r['group'] in DEV_GROUPS]
    else:rows=[r for r in rows if r['split']=='validation']
    if music_group:rows=[r for r in rows if r['label']!='music' or r['group']==music_group]
    by=collections.defaultdict(lambda:collections.defaultdict(list))
    for r in sorted(rows,key=lambda r:r['sha256']):by[r['label']][r['group']].append(r)
    rng=np.random.default_rng(seed);cases=[];context=[];clean=[];isolated=[];true_stems=[]
    # Original fixed panels stay reproducible. Expanded acquisition balances
    # established data against game assets rather than letting uploader-count
    # overwhelm the latter. Independently randomize each role; the old modulo
    # sampling correlated effect and music group in the 4-by-4 training panel.
    wanted=None;used=collections.defaultdict(set);global_used=set();assigned={}
    roles=tuple(r for r in ('physical','dialogue','music') if r=='physical' or nuisance_role=='both' or r==nuisance_role)
    def choose(role,i):
        if unique_families:
            if family_policy=='global':
                group=assigned[role];pool=eligible_groups(by[role],(),wanted)
                return pool[group][int(rng.integers(len(pool[group])))]
            pool=eligible_groups(by[role],used[role],wanted)
            if not pool:raise ValueError('insufficient unused source families for: '+role)
            gg=sorted(pool);group=gg[int(rng.integers(len(gg)))];used[role].add(group)
            return pool[group][int(rng.integers(len(pool[group])))]
        pool=by[role]
        if wanted is not None:
            pool={g:[r for r in rows if (r['bandwidth_hz']>8000)==wanted] for g,rows in pool.items()}
            pool={g:rows for g,rows in pool.items() if rows}
            if not pool:raise ValueError('no sources for matched bandwidth tier: '+role)
        gg=sorted(pool)
        if expanded:
            established=[g for g in gg if g.startswith(('FSD50K:','MLS:'))]
            original=[g for g in gg if g not in established]
            gg=(established if rng.random()<.55 else original) if established and original else gg
            group=gg[int(rng.integers(len(gg)))]
        else:group=gg[i%len(gg)]
        return pool[group][int(rng.integers(len(pool[group])))]
    def center_crop(row):
        z=crop48(row,CONTEXT,rng)
        if splice_policy=='bounded-fade-v1':z,_=fade_discontinuous_splice(z)
        # If a short original recording was padded, center its active event
        # instead of selecting silent context. No artificial dialogue/music.
        if np.sqrt(np.mean(z[CENTER:CENTER+CLIP]**2))<1e-5:
            k=int(np.argmax(np.abs(z)));offset=CENTER+CLIP//2-k
            z=np.roll(z,offset) if legacy_center else zero_shift(z,offset)
        return z
    def norm(v,target,center=True):
        a=v[CENTER:CENTER+CLIP] if center else v
        den=np.sqrt(np.mean(a*a))
        if den<1e-7:raise ValueError('silent source')
        return v*(target/den)
    for i in range(count):
        if unique_families and family_policy=='global':
            tiers=[wide for wide in ((False,True) if matched_bandwidth else (None,))
                   if cross_role_assignment(by,roles,global_used,wide) is not None]
            if not tiers:raise ValueError('insufficient globally unused matched source families')
            wanted=tiers[int(rng.integers(len(tiers)))]
            assigned=cross_role_assignment(by,roles,global_used,wanted,rng)
            global_used.update(assigned.values())
        elif unique_families and matched_bandwidth:
            tiers=feasible_tiers(by,roles,used)
            if not tiers:raise ValueError('insufficient unused matched-bandwidth families')
            wanted=tiers[int(rng.integers(len(tiers)))]
        else:wanted=bool(rng.integers(2)) if matched_bandwidth else None
        f=choose('physical',i);d=choose('dialogue',i) if nuisance_role!='music' else None;m=choose('music',i) if nuisance_role!='dialogue' else None
        duration,onset,bucket=physical_placement(f,rng,i,duration_policy)
        v=crop48(f,duration,rng);splice=(False,False)
        if splice_policy=='bounded-fade-v1':v,splice=fade_discontinuous_splice(v)
        a=np.zeros(CONTEXT,'f');a[CENTER+onset:CENTER+onset+duration]=v
        speech_duration=None;speech_offset=None
        if duration_policy=='balanced-v1' and d is not None and i%4 in (1,2):
            dx,speech_duration,speech_offset=short_dialogue(d,rng,onset,duration,splice_policy)
        else:
            dx=center_crop(d) if d is not None else np.zeros(CONTEXT,'f')
        mx=center_crop(m) if m is not None else np.zeros(CONTEXT,'f')
        common=(i//2)%2==0;quiet=i%2==1
        if common:
            sos=butter(3,[250,2500],btype='bandpass',fs=RATE,output='sos')
            a,dx,mx=[sosfilt(sos,v).astype('f') for v in (a,dx,mx)]
        target=(float(np.exp(rng.uniform(np.log(.003 if quiet else .015),np.log(.012 if quiet else .055)))) if diverse else (.006 if quiet else .025))
        difficulty=min(2,0 if i%5==0 else 1 if i%5==1 else 2) if diverse else 2
        a=normalize_activity(a,target,onset,onset+duration) if duration_policy=='balanced-v1' else norm(a,target)
        if difficulty and d is not None:
            speech_target=float(rng.uniform(.002,.012) if difficulty==1 else rng.uniform(.02,.065)) if diverse else .04
            dx=normalize_activity(dx,speech_target,speech_offset,speech_offset+speech_duration) if speech_duration is not None else norm(dx,speech_target)
        else:dx=np.zeros_like(a)
        mx=norm(mx,float(rng.uniform(.015,.06)) if diverse else .035) if difficulty==2 and m is not None else np.zeros_like(a)
        nuisance=dx+mx;mixture=nuisance+a
        scale=min(1.,.94/max(.001,float(max(np.abs(v).max() for v in (a,dx,mx,nuisance,mixture)))))
        # Equal hard-pan coverage, all interfering sources share target side.
        side=(i//4)%2
        def stereo(v):
            z=np.zeros((CONTEXT,2),dtype='<i2');z[:,side]=pcm(v*scale);return z
        fpcm,dpcm,mpcm=map(stereo,(a,dx,mx))
        fzero=np.zeros_like(fpcm)
        context.extend([stereo(mixture),stereo(nuisance)])
        clean.extend([fpcm[CENTER:CENTER+CLIP],fzero[CENTER:CENTER+CLIP]])
        isolated.extend([fpcm,fzero])
        true_stems.extend([np.stack((fpcm,dpcm,mpcm)),np.stack((fzero,dpcm,mpcm))])
        cases.append(dict(side=side,level=.1 if quiet else .5,band='common' if common else 'varied',
            effect=f['sha256'],speech=d['sha256'] if d else None,music=m['sha256'] if m else None,effect_group=f['group'],speech_group=d['group'] if d else None,music_group=m['group'] if m else None,onset=onset,duration=duration,difficulty=difficulty))
        if duration_policy!='legacy-short':
            lo=max(CENTER,CENTER+onset);hi=min(CENTER+CLIP,CENTER+onset+duration)
            dialogue_active=bool(d is not None and difficulty)
            music_active=bool(m is not None and difficulty==2)
            cases[-1].update(effect_duration_bin=bucket,dialogue_active=dialogue_active,music_active=music_active,
                dialogue_fragment_samples=speech_duration if dialogue_active else None,
                dialogue_fragment_offset=speech_offset if dialogue_active else None,
                effect_active_rms=float(np.sqrt(np.mean(np.square(fpcm[lo:hi,side].astype('f')/32768)))),
                effect_center_rms=float(np.sqrt(np.mean(np.square(fpcm[CENTER:CENTER+CLIP,side].astype('f')/32768)))),
                effect_active_target_rms=target,common_safety_scale=scale,effect_splice_taper=list(splice))
        if matched_bandwidth:cases[-1]['original_bandwidth_hz']=[r['bandwidth_hz'] if r else None for r in (f,d,m)]
        if nuisance_role!='both':
            # The historical field measured full-context energy, not the actual
            # scored PCM center. Retain both explicitly on NEW panels only.
            cases[-1].update(role=nuisance_role,
                snr_db=snr_db(fpcm[CENTER:CENTER+CLIP],context[-1][CENTER:CENTER+CLIP]),
                context_snr_db=snr_db(fpcm,context[-1]))
    x=np.stack(context);x.tofile(out/'context.pcm');x[:,CENTER:CENTER+CLIP].copy().tofile(out/'mixed.pcm')
    np.stack(clean).tofile(out/'clean.pcm');np.stack(isolated).tofile(out/'isolated-context.pcm');np.stack(true_stems).tofile(out/'true-stems.pcm')
    identity=dict(seed=seed,split=split,diverse=diverse,manifest=digest(root/'manifest.jsonl'),center=CENTER,context=digest(out/'context.pcm'),mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),cases=cases)
    if expanded or music_group:identity['expanded']=expanded
    if music_group:identity['music_group']=music_group
    if matched_bandwidth:identity['matched_bandwidth']=True
    if unique_families:identity['unique_families']=True
    if unique_families and family_policy=='global':identity['family_policy']='global'
    if not legacy_center:identity['center_policy']='finite-zero-shift'
    if duration_policy!='legacy-short':identity['duration_policy']=duration_policy
    if splice_policy!='legacy-none':identity['splice_policy']=splice_policy
    if nuisance_role!='both':identity['nuisance_role']=nuisance_role
    atomic(out/'cases.json',identity)
    render_frozen_panel(out)
    print('fixed',split,count,'oracle',summarize(read(out/'oracle.json')),'V2',summarize(read(out/'v2.json')),flush=True)

def load_dbs(weights):
    model,_=load_model(weights,'dbs')
    return model

def load_mvsep(weights):
    if digest(weights)!=MVSEP_SHA:raise ValueError('MVSEP checksum mismatch')
    from demucs.htdemucs import HTDemucs
    from fractions import Fraction
    # Pinned release, restrictive weights-only deserialization. No arbitrary
    # pickle execution, no dropped architecture parameters.
    with torch.serialization.safe_globals([HTDemucs,Fraction]):
        package=torch.load(weights,map_location='cpu',weights_only=True)
    if package['klass'] is not HTDemucs:raise ValueError('unexpected architecture')
    model=HTDemucs(*package['args'],**package['kwargs'])
    model.load_state_dict(package['state'],strict=True);model.eval()
    print('MVSEP model',model.sources,model.samplerate,model.audio_channels,flush=True)
    return model

@torch.inference_mode()
def separate(model,kind,wave):
    # Pretrained DnR model inputs are 44.1 kHz. Restore original scale.
    a=resample_poly(wave,147,160).astype('f');scale=max(1e-8,float(np.abs(a).max()))
    if kind=='dbs':
        q=model(torch.from_numpy(a/scale)[None])[0].cpu().numpy()
        # Official DnR data order: music, sfx, speech.
        q=q[[1,2,0]]*scale
    elif kind=='mvsep':
        from demucs.apply import apply_model
        x=torch.from_numpy(a)[None,None].repeat(1,2,1)
        q=apply_model(model,x,shifts=0,split=False,progress=False)[0].mean(1).numpy()
        # Published inference wrapper uses source order music, effect, dialog.
        q=q[[1,2,0]]
    elif kind=='audiosep':
        net,prompts=model
        a32=resample_poly(wave,2,3).astype('f')
        batch=torch.from_numpy(a32)[None,None].expand(len(prompts),1,-1).contiguous()
        pred=net(dict(mixture=batch,condition=prompts))['waveform'][:,0].cpu().numpy()
        y=resample_poly(pred,3,2,axis=-1)[...,:len(wave)]
        if y.shape!=(3,len(wave)) or not np.isfinite(y).all():raise ValueError('invalid AudioSep result')
        return y.astype('f')
    else:raise ValueError(kind)
    y=resample_poly(q,160,147,axis=-1)[...,:len(wave)]
    if y.shape!=(3,len(wave)) or not np.isfinite(y).all():raise ValueError('invalid separated result')
    return y.astype('f')

@torch.inference_mode()
def separate_mvsep_batch(model,waves):
    from demucs.apply import apply_model
    a=resample_poly(np.stack(waves),147,160,axis=-1).astype('f')
    x=torch.from_numpy(a)[:,None].repeat(1,2,1)
    q=apply_model(model,x,shifts=0,split=False,progress=False).mean(2).numpy()[:,[1,2,0]]
    y=resample_poly(q,160,147,axis=-1)[...,:waves[0].shape[-1]]
    if not np.isfinite(y).all():raise ValueError('invalid batched result')
    return y.astype('f')

@torch.inference_mode()
def separate_mvsep_stereo(model,waves):
    """Native stereo model input when the original capture is stereo; no
    downmix or guessed spatial metadata. Convert output back sample-aligned."""
    from demucs.apply import apply_model
    a=resample_poly(np.stack(waves),147,160,axis=1).astype('f')
    x=torch.from_numpy(a.transpose(0,2,1).copy())
    q=apply_model(model,x,shifts=0,split=False,progress=False).numpy()[:,[1,2,0]]
    y=resample_poly(q,160,147,axis=-1)[...,:waves[0].shape[0]].transpose(0,1,3,2)
    if not np.isfinite(y).all():raise ValueError('invalid native stereo result')
    return y.astype('f')

def infer(root,out,kind,weights,seconds,threads,isolated=False,batch=1,native_stereo=False):
    torch.set_num_threads(threads);torch.manual_seed(772202)
    info=read(root/'cases.json')
    if info['context']!=digest(root/'context.pcm'):raise ValueError('changed panel')
    if kind=='dbs':model=load_dbs(weights);weight_file=weights/'model.safetensors'
    elif kind=='mvsep':model=load_mvsep(weights);weight_file=weights
    else:
        from teacher_audiosep import load
        model=load(weights);weight_file=weights/'pytorch_model.bin'
    out.mkdir(exist_ok=True,parents=True)
    raw=np.fromfile(root/('isolated-context.pcm' if isolated else 'context.pcm'),'<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    n=min(CONTEXT,max(CLIP,int(seconds*RATE)));start=(CONTEXT-n)//2
    begin=CENTER-start
    identity=dict(kind=kind,weights=digest(weight_file),context_seconds=n/RATE,panel=digest(root/'cases.json'),isolated=isolated,batch=batch)
    if native_stereo:
        if kind!='mvsep':raise ValueError('native stereo only available for MVSEP')
        identity['native_stereo']=True
    if (out/'inference.json').exists():
        old=read(out/'inference.json')
        if any(old.get(k)!=v for k,v in identity.items()) or old['stems']!=digest(out/'stems.npy'):raise ValueError('completed inference identity changed')
        print('already complete',out,flush=True);return
    progress_path=out/'progress.json';partial=out/'stems.partial.npy'
    if progress_path.exists():
        progress=read(progress_path)
        if progress['identity']!=identity:raise ValueError('resume identity mismatch')
        y=np.load(partial,mmap_mode='r+')
        if y.shape!=(len(raw),3,CLIP,2):raise ValueError('resume array mismatch')
        import hashlib
        for i,h in enumerate(progress['hashes']):
            if hashlib.sha256(y[i].tobytes()).hexdigest()!=h:raise ValueError('cached row changed')
    else:
        if partial.exists():raise ValueError('unrecorded cache')
        progress=dict(identity=identity,hashes=[],timing=[]);y=np.lib.format.open_memmap(partial,mode='w+',dtype='float32',shape=(len(raw),3,CLIP,2))
    start_all=time.monotonic()
    for i in range(len(progress['hashes']),len(raw),batch):
        t=time.monotonic();end=min(len(raw),i+batch);y[i:end]=0
        ids=[(j,ch) for j in range(i,end) for ch in range(2) if np.max(np.abs(raw[j,:,ch]))>1e-7]
        waves=[raw[j,start:start+n,ch] for j,ch in ids]
        if native_stereo:
            z=separate_mvsep_stereo(model,raw[i:end,start:start+n])
            y[i:end]=z[:,:,begin:begin+CLIP,:]
        else:
            if kind=='mvsep' and waves and batch>1:
                z=separate_mvsep_batch(model,waves)
            else:z=[separate(model,kind,w) for w in waves]
            for (j,ch),w in zip(ids,z):y[j,:,:,ch]=w[:,begin:begin+CLIP]
        y.flush()
        import hashlib
        progress['hashes'].extend(hashlib.sha256(y[j].tobytes()).hexdigest() for j in range(i,end))
        progress['timing'].append(time.monotonic()-t);atomic(progress_path,progress)
        if i%(max(8,batch))==0:print('separation',kind,seconds,end,len(raw),round(time.monotonic()-start_all,1),flush=True)
    del y;partial.replace(out/'stems.npy')
    atomic(out/'inference.json',dict(identity,parameters=sum(p.numel() for p in (model[0] if kind=='audiosep' else model).parameters()),threads=threads,seconds=sum(progress['timing']),p50_batch=float(np.median(progress['timing'])),stems=digest(out/'stems.npy')))

def hybrid(x,stems,nfft=1024,hop=240):
    """Mixture-phase, soft role posterior, no signal above mixture TF energy.
    Unexplained residual is treated as uncertain rather than automatically
    suppressed; final original observation bound is still mandatory.
    """
    a=torch.from_numpy(x.transpose(0,2,1).reshape(-1,CLIP))
    s=torch.from_numpy(stems.transpose(0,3,1,2).reshape(-1,3,CLIP))
    w=torch.hann_window(nfft)
    X=torch.stft(a,nfft,hop,window=w,return_complex=True)
    S=torch.stft(s.flatten(0,1),nfft,hop,window=w,return_complex=True).reshape(len(a),3,*X.shape[1:])
    residual=X-S.sum(1)
    en=S.abs().square();u=residual.abs().square()
    # Allocate unassigned energy neutrally across the three role hypotheses.
    gain=((en[:,0]+u/3)/(en.sum(1)+u+1e-12)).clamp(0,1).sqrt()
    z=torch.istft(X*gain,nfft,hop,window=w,length=CLIP)
    return z.numpy().reshape(len(x),2,CLIP).transpose(0,2,1)

def candidates(x,stems):
    positive=stems[:,0];negative=x-stems[:,1]-stems[:,2]
    return dict(positive=positive,negative=negative,hybrid=np.concatenate([hybrid(x[i:i+16],stems[i:i+16]) for i in range(0,len(x),16)]))

def candidate_pcm_diagnostics(y):
    a=np.asarray(y)
    if a.ndim!=3 or a.shape[1:]!=(CLIP,2) or not np.isfinite(a).all():
        raise ValueError('invalid candidate waveform')
    counts=int(np.count_nonzero((a<-1)|(a>32767/32768)))
    return dict(samples=int(a.size),clipped_samples=counts,peak=float(np.abs(a).max()))


def score_wave(root,out,name,y):
    diagnostics=candidate_pcm_diagnostics(y)
    if len(y)!=2*len(read(root/'cases.json')['cases']):raise ValueError('candidate clip count changed')
    path=out/(name+'.pcm');ev=out/(name+'.ev');raw=out/(name+'.raw')
    pcm(y).tofile(path);run('semantic-observe',path,ev,PROFILE)
    run('semantic-render',ev,root/'observed.ev',raw,PROFILE)
    result=assess(root,raw);result['candidate_pcm']=diagnostics;atomic(out/(name+'.json'),result)
    return summarize(result)

def score(root,out):
    inf=read(out/'inference.json')
    if inf['panel']!=digest(root/'cases.json') or inf['stems']!=digest(out/'stems.npy'):raise ValueError('inference cache mismatch')
    stems=np.load(out/'stems.npy',allow_pickle=False)
    x=np.fromfile(root/'mixed.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    if inf['isolated']:x=np.fromfile(root/'clean.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    ref=np.fromfile(root/'clean.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    den=np.linalg.norm(ref[::2],axis=(1,2)).clip(1e-8)
    values=candidates(x,stems);stats={}
    for name,y in values.items():
        r=score_wave(root,out,name,y)
        err=np.linalg.norm(y[::2]-ref[::2],axis=(1,2))/den
        stats[name]=dict(renderer=r,relative_physical_wave_error=err.tolist(),
          positive_rms_ratio=(np.linalg.norm(y[::2],axis=(1,2))/den).tolist(),
          control_rms_relative_to_target=(np.linalg.norm(y[1::2],axis=(1,2))/den).tolist())
        print(name,r,flush=True)
    atomic(out/'comparison.json',dict(inference=inf,oracle=summarize(read(root/'oracle.json')),
      v2=summarize(read(root/'v2.json')),max_mixture_consistency_error=float(np.max(np.abs(x-stems.sum(1)))),candidates=stats))
if __name__=='__main__':
    p=argparse.ArgumentParser();sp=p.add_subparsers(dest='cmd',required=True)
    q=sp.add_parser('panel');q.add_argument('corpus',type=Path);q.add_argument('out',type=Path);q.add_argument('--count',type=int,default=24);q.add_argument('--split',choices=('train','dev','validation'),required=True);q.add_argument('--seed',type=int,required=True);q.add_argument('--diverse',action='store_true');q.add_argument('--expanded',action='store_true');q.add_argument('--music-group');q.add_argument('--matched-bandwidth',action='store_true');q.add_argument('--unique-families',action='store_true');q.add_argument('--family-policy',choices=('global','legacy-per-role'),default='global');q.add_argument('--legacy-center',action='store_true');q.add_argument('--duration-policy',choices=('legacy-short','balanced-v1'),default='legacy-short');q.add_argument('--splice-policy',choices=('legacy-none','bounded-fade-v1'));q.add_argument('--nuisance-role',choices=('both','dialogue','music'),default='both')
    q=sp.add_parser('infer');q.add_argument('panel',type=Path);q.add_argument('out',type=Path);q.add_argument('weights',type=Path);q.add_argument('--kind',choices=('dbs','mvsep','audiosep'),required=True);q.add_argument('--seconds',type=float,default=.8);q.add_argument('--threads',type=int,default=4);q.add_argument('--isolated',action='store_true');q.add_argument('--batch',type=int,default=1);q.add_argument('--native-stereo',action='store_true')
    q=sp.add_parser('score');q.add_argument('panel',type=Path);q.add_argument('out',type=Path)
    a=p.parse_args()
    if a.cmd=='panel':panel(a.corpus.resolve(),a.out.resolve(),a.count,a.split,a.seed,a.diverse,a.expanded,a.music_group,a.matched_bandwidth,a.nuisance_role,a.unique_families,a.family_policy,a.legacy_center,a.duration_policy,a.splice_policy)
    elif a.cmd=='infer':infer(a.panel.resolve(),a.out.resolve(),a.kind,a.weights.resolve(),a.seconds,a.threads,a.isolated,a.batch,a.native_stereo)
    else:score(a.panel.resolve(),a.out.resolve())
