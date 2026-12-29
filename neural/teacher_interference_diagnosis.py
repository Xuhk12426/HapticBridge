"""Paired source-role interference ablation. Diagnostic, NOT qualification.
Same fixed physical window and native stereo in every condition; only nuisance
role/strength changes. No model-conditioned case selection or new model.
"""
import argparse, collections
from pathlib import Path
import numpy as np
import soundfile as sf
from teacher_source_conditioned import CONTEXT, CLIP, CENTER, RATE, infer, candidates, pcm
from teacher_source_adapter import field, bounded, render
from semantic_render import run, PROFILE
from final_mixture_eval import assess
from local_guard import atomic, digest, read
from teacher_learning_gate import summarize


def freeze(captures, out, count):
    out.mkdir(parents=True, exist_ok=False)
    ctx=[];clean=[];cases=[]
    for path in captures:
        info=read(path/'capture.json');p=path/'stems.flac'
        if digest(p)!=info['sha256']:raise ValueError('capture integrity')
        a,sr=sf.read(p,dtype='float32',always_2d=True)
        if sr!=RATE or a.shape[1]!=8:raise ValueError('capture layout')
        a=a.reshape(-1,4,2)
        # Fixed nonoverlapping windows, one selection rule independent of model.
        eligible=[]
        for offset in range(11*RATE,len(a)-CONTEXT,CONTEXT):
            if any(offset<end+480 and start-480<offset+CONTEXT for start,end in info.get('invalid_intervals',[])):continue
            b=a[offset:offset+CONTEXT,:3];r=np.sqrt(np.mean(b[CENTER:CENTER+CLIP]**2,axis=(0,2)))
            if r[0]<.002 or min(r[1:])<.00015:continue
            eligible.append((offset,b,r))
        # Evenly spaced through eligible windows; do not choose easy cases.
        if not eligible:raise ValueError('capture has no all-role windows')
        picks=np.linspace(0,len(eligible)-1,min(count,len(eligible)),dtype=int)
        for i in picks:
            offset,b,r=eligible[i];f,d,m=b.transpose(1,0,2)
            side=int(np.mean(f[CENTER:CENTER+CLIP]**2,axis=0).argmax())
            # Fix physical amplitude INCLUDING clipping safety across every
            # condition; SNR is defined over the scored center, across grips.
            tests=[('isolated',0,np.zeros_like(f))]
            for name,n in [('dialogue',d),('music',m),('both',d+m)]:
                rms=np.sqrt(np.mean(n[CENTER:CENTER+CLIP]**2))
                for db in [0,-12]:tests.append((name,db,n*(r[0]/rms)*10**(-db/20)))
            peak=max(float(np.abs(v).max()) for _,_,n in tests for v in (f,n,f+n))
            scale=min(1.,.94/max(peak,.001))
            for role,db,n in tests:
                mix,control,ref=map(pcm,[(f+n)*scale,n*scale,f*scale]);zero=np.zeros_like(ref)
                ctx.extend([mix,control]);clean.extend([ref[CENTER:CENTER+CLIP],zero[CENTER:CENTER+CLIP]])
                cases.append(dict(side=side,level=.1 if db<0 else .5,band='varied',game=info['game'],capture=info['sha256'],offset=int(offset),role=role,snr_db=db,physical_rms=float(r[0]*scale)))
    x=np.stack(ctx);x.tofile(out/'context.pcm');x[:,CENTER:CENTER+CLIP].copy().tofile(out/'mixed.pcm');np.stack(clean).tofile(out/'clean.pcm')
    atomic(out/'cases.json',dict(diagnostic=True,context=digest(out/'context.pcm'),mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),cases=cases))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:run('semantic-reference',out/(src+'.pcm'),out/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:run('semantic-observe',out/(src+'.pcm'),out/(dst+'.ev'),PROFILE)
    run('semantic-render',out/'clean.ev',out/'observed.ev',out/'oracle.raw',PROFILE)
    for tag in ('oracle','v2'):atomic(out/(tag+'.json'),assess(out,out/(tag+'.raw')))
    print('frozen',len(cases),'paired diagnostic cases',flush=True)


def speech_residual(root, enhanced, out, binary):
    """One diagnostic control: subtract an existing full-band speech enhancer.
    No model adaptation or per-condition threshold. Original mix untouched.
    The CLI's compensated output may omit tail padding, but must cover the
    identical scored center. Check alignment on separate known speech controls.
    """
    from scipy.signal import correlate, correlation_lags
    from teacher_source_conditioned import score_wave
    x=np.fromfile(root/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    rows=read(root/'cases.json')['cases'];pred=[];alignment=[]
    for i,c in enumerate(x):
        y,sr=sf.read(enhanced/f'{i:03}.wav',dtype='float32',always_2d=True)
        if sr!=RATE or len(y)<CENTER+CLIP or y.shape[1]!=2:raise ValueError('enhanced audio layout')
        a=c[CENTER:CENTER+CLIP];b=y[CENTER:CENTER+CLIP]
        if i%2 and rows[i//2]['role']=='dialogue':
            # Nuisance-only inputs are independent scorer controls, never used
            # to alter or align the actual inference output.
            u=a.mean(1);v=b.mean(1);cross=correlate(u,v,method='fft');lags=correlation_lags(len(u),len(v));keep=abs(lags)<=int(.05*RATE)
            alignment.append(dict(case=i//2,lag_samples=int(lags[keep][np.argmax(abs(cross[keep]))]),cosine=float(np.dot(u,v)/max(1e-9,np.linalg.norm(u)*np.linalg.norm(v)))))
        pred.append(a-b)
    out.mkdir(exist_ok=True,parents=True)
    stats=score_wave(root,out,'speech-residual',np.stack(pred));r=read(out/'speech-residual.json')
    truth=np.fromfile(root/'clean.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    pred=np.stack(pred);errors=[]
    for i in range(len(rows)):
        ref=truth[2*i];den=max(float(np.linalg.norm(ref)),1e-9)
        errors.append(dict(waveform_relative_error=float(np.linalg.norm(pred[2*i]-ref)/den),rms_ratio=float(np.linalg.norm(pred[2*i])/den),control_ratio=float(np.linalg.norm(pred[2*i+1])/den)))
    atomic(out/'speech-residual-diagnosis.json',dict(binary=digest(binary),alignment=alignment,summary=stats,rows=r['rows'],waveform=errors,diagnostic=True))
    print(stats,alignment,flush=True)


def repetition_residual(root,captures,out,seconds=36):
    """Frozen music-only diagnostic of repeated-background structure. Uses
    mixture-only future/past context, not the role labels at inference. Inspired
    by Rafii/Pardo REPET-SIM; not a general music classifier or production path.
    It may remove repeated engines too. Role-isolated capture stems are used
    solely to construct controlled, exactly paired inputs.
    """
    import torch
    from teacher_source_conditioned import score_wave
    torch.set_num_threads(2)
    rows=read(root/'cases.json')['cases'];panel=np.fromfile(root/'mixed.pcm','<i2').reshape(-1,CLIP,2)
    lookup={read(p/'capture.json')['sha256']:p for p in captures};result=panel.astype('f')/32768
    selected=[];started=__import__('time').monotonic()
    def residual(long,center):
        # FFT preserving original 48kHz signal; use nearest nonlocal spectral
        # repeats instead of assuming that all sustained sounds are music.
        nfft=2048;hop=480;win=torch.hann_window(nfft)
        a=torch.from_numpy(long.T.copy());z=torch.stft(a,nfft,hop,window=win,return_complex=True)
        magnitude=z.abs().square().mean(0).sqrt();desc=torch.nn.functional.adaptive_avg_pool1d(magnitude.T[:,None,:],96)[:,0]
        desc=torch.nn.functional.normalize(desc.sqrt(),dim=-1)
        first=max(0,(center-nfft)//hop);last=min(z.shape[-1],(center+CLIP+nfft)//hop+2)
        ids=torch.arange(first,last);sim=desc[ids]@desc.T;dist=abs(ids[:,None]-torch.arange(len(desc))[None,:]);sim[dist<round(RATE/hop)]=-1
        best=sim.topk(min(20,sim.shape[1]),dim=1).indices
        med=magnitude[:,best].median(-1).values
        # Paired central STFT only; use the common stereo magnitude ratio
        # so the filter cannot invent a grip or change interchannel phase.
        m=magnitude[:,ids];bg=torch.minimum(med,m);fg=(m-bg).clamp_min(0)
        mask=fg.square()/(fg.square()+bg.square()+1e-12)
        y=z.clone();y[...,ids]*=mask[None]
        rec=torch.istft(y,nfft,hop,window=win,length=a.shape[-1]).T
        return rec[center:center+CLIP].numpy()
    for i,c in enumerate(rows):
        if c['role']!='music':continue
        a,sr=sf.read(lookup[c['capture']]/'stems.flac',dtype='float32',always_2d=True)
        a=a.reshape(-1,4,2);off=c['offset'];center=off+CENTER
        r=np.sqrt(np.mean(a[center:center+CLIP,:3]**2,axis=(0,2)))
        scale=c['physical_rms']/r[0];gain=r[0]/r[2]*10**(-c['snr_db']/20)
        start=max(0,center-seconds*RATE//2);end=min(len(a),start+seconds*RATE)
        f=a[start:end,0]*scale;n=a[start:end,2]*(scale*gain);at=center-start
        for j,long in enumerate((f+n,n)):
            # Check identical scored samples before inference (small rounding
            # differences allowed in float32 multiplication ordering).
            expected=panel[2*i+j];actual=pcm(long[at:at+CLIP])
            if np.max(np.abs(expected.astype('i4')-actual.astype('i4')))>1:raise ValueError('controlled center mismatch')
            norm=max(1.,float(np.abs(long).max())/.94)
            result[2*i+j]=residual(long/norm,at)*norm
        selected.append(i)
    out.mkdir(exist_ok=True,parents=True);stats=score_wave(root,out,'repetition-music',result);r=read(out/'repetition-music.json')
    subset=[x for x in r['rows'] if x['role']=='music'];atomic(out/'repetition-diagnosis.json',dict(selected=selected,summary=summarize(dict(rows=subset)),rows=subset,seconds=seconds,wall_seconds=__import__('time').monotonic()-started,diagnostic=True));print(summarize(dict(rows=subset)),flush=True)


def strengthen_dialogue(train,cache,out,new_cache):
    """Fix a measured curriculum coverage defect without adding a model:
    original dialogue-only training spans substantially easier SNRs than the
    mixed-source goal. Reuse exact training pairs, cross-match training-only
    speech at matched bandwidth and −4/−12 dB, and retain all original isolated
    and speech examples. Reuse only byte-identical latent cached contexts.
    """
    import hashlib
    from teacher_mvsep_latent import load,FEATS,FR
    meta=read(train/'cases.json');old=np.fromfile(train/'context.pcm','<i2').reshape(-1,CONTEXT,2)
    if meta['context']!=digest(train/'context.pcm'):raise ValueError('original input identity')
    oldclean=np.fromfile(train/'clean.pcm','<i2').reshape(-1,CLIP,2);rows=meta['cases'];easy=[i for i,c in enumerate(rows) if c.get('difficulty') in (0,1)];speech=[i for i,c in enumerate(rows) if c.get('difficulty')==1]
    if len(speech)<2 or meta.get('split')!='train':raise ValueError('not training-only source pairs')
    out.mkdir(exist_ok=False,parents=True);new_cache.mkdir(exist_ok=False,parents=True)
    contexts=[];clean=[];cases=[];reused=[]
    for i in easy:
        contexts.extend(old[2*i:2*i+2]);clean.extend(oldclean[2*i:2*i+2]);cases.append(rows[i]);reused.extend([2*i,2*i+1])
    rng=np.random.default_rng(12029)
    for i in speech:
        c=rows[i];side=c['side'];f=(old[2*i,:,side].astype('f')-old[2*i+1,:,side].astype('f'))/32768
        f[CENTER:CENTER+CLIP]=oldclean[2*i,:,side].astype('f')/32768
        # Cross-match whole source families, not adjacent copies, using the
        # existing bandwidth-tier metadata. Same-side overlap kept mandatory.
        tier=c.get('original_bandwidth_hz',[8001,8001])[0]>8000
        pool=[j for j in speech if j!=i and rows[j]['speech_group']!=c['speech_group'] and (rows[j].get('original_bandwidth_hz',[8001,8001])[1]>8000)==tier]
        if not pool:raise ValueError('no matched independent training speech')
        choices=rng.choice(pool,2,replace=len(pool)<2)
        for db,j in zip((-4,-12),choices):
            donor=rows[int(j)];n=old[2*j+1,:,donor['side']].astype('f')/32768
            fr=float(np.linalg.norm(f[CENTER:CENTER+CLIP]));nr=float(np.linalg.norm(n[CENTER:CENTER+CLIP]));n*=fr/max(nr,1e-9)*10**(-db/20)
            gain=min(1.,.94/max(.001,float(max(np.abs(x).max() for x in (f,n,f+n)))))
            def stereo(v):
                z=np.zeros((CONTEXT,2),'<i2');z[:,side]=pcm(v*gain);return z
            a,b,t=map(stereo,(f+n,n,f));contexts.extend((a,b));clean.extend((t[CENTER:CENTER+CLIP],np.zeros((CLIP,2),'<i2')))
            cases.append(dict(c,difficulty=1,role='dialogue',snr_db=db,speech=donor['speech'],speech_group=donor['speech_group'],music=None,music_group=None,original_bandwidth_hz=[c['original_bandwidth_hz'][0],donor['original_bandwidth_hz'][1],None],remixed=True))
    x=np.stack(contexts);x.tofile(out/'context.pcm');x[:,CENTER:CENTER+CLIP].copy().tofile(out/'mixed.pcm');np.stack(clean).tofile(out/'clean.pcm')
    atomic(out/'cases.json',dict(split='train',training_origin=digest(train/'cases.json'),context=digest(out/'context.pcm'),mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),cases=cases,seed=12029))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:run('semantic-reference',out/(src+'.pcm'),out/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:run('semantic-observe',out/(src+'.pcm'),out/(dst+'.ev'),PROFILE)
    run('semantic-render',out/'clean.ev',out/'observed.ev',out/'oracle.raw',PROFILE)
    for tag in ('oracle','v2'):atomic(out/(tag+'.json'),assess(out,out/(tag+'.raw')))
    z,_=load(train,cache);info=read(cache/'complete.json');a=np.lib.format.open_memmap(new_cache/'latent.partial.npy',mode='w+',dtype='float16',shape=(len(x),FR,18,FEATS));hashes=[]
    for k,j in enumerate(reused):
        if not np.array_equal(x[k],old[j]):raise ValueError('reused input changed')
        a[k]=z[j];hashes.append(hashlib.sha256(a[k].tobytes()).hexdigest())
    a.flush();del a
    atomic(new_cache/'progress.json',dict(identity=dict(panel=digest(out/'cases.json'),weights=info['identity']['weights'],features=FEATS),hashes=hashes))
    print('strengthened dialogue training',len(cases),'pairs; reused',len(hashes),'exact latent rows',flush=True)


def score(root, cache):
    import torch
    meta=read(root/'cases.json');r=read(cache/'inference.json')
    if r['panel']!=digest(root/'cases.json') or r['stems']!=digest(cache/'stems.npy'):raise ValueError('cache identity')
    x=np.fromfile(root/'mixed.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    truth=np.fromfile(root/'clean.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    observed=field(root/'observed.ev');target=field(root/'clean.ev');cap=bounded(target,observed)
    groups=collections.defaultdict(list)
    for i,c in enumerate(meta['cases']):groups[f"{c['role']}/{c['snr_db']}"] .append(i)
    results={};case_rows={}
    def summary(r):
        return {k:summarize(dict(rows=[row for row in r['rows'] if f"{row['role']}/{row['snr_db']}"==k])) for k in groups}
    for tag in ('v2','oracle'):results[tag]=summary(read(root/(tag+'.json')))
    def stage(a,b,i):
        # Both-grip clean evidence; normalized squared energy and temporal
        # contrast between exact paired mixture and nuisance-only estimate.
        t=b[2*i].ravel();v=np.maximum(0,a[2*i]-a[2*i+1]).ravel()
        den=max(float(np.linalg.norm(t)),1e-9);vn=float(np.linalg.norm(v))
        return dict(norm_ratio=vn/den,cosine=float(np.dot(v,t)/(max(vn,1e-9)*den)))
    # Clean-informed bound establishes how much is lost before renderer.
    case_rows['mixture_field']=[stage(observed.numpy()[...,0],target.numpy()[...,0],i) for i in range(len(meta['cases']))]
    case_rows['bounded_clean_field']=[stage(cap.numpy()[...,0],target.numpy()[...,0],i) for i in range(len(meta['cases']))]
    for name,y in candidates(x,np.load(cache/'stems.npy')).items():
        p=cache/(name+'.pcm');ev=cache/(name+'.ev');raw=cache/(name+'.raw');pcm(y).tofile(p)
        run('semantic-observe',p,ev,PROFILE);run('semantic-render',ev,root/'observed.ev',raw,PROFILE)
        r=assess(root,raw);atomic(cache/(name+'.json'),r);results[name]=summary(r)
        e=field(ev);eb=bounded(e,observed)
        case_rows[name]=[dict(waveform_relative_error=float(np.linalg.norm(y[2*i]-truth[2*i])/max(float(np.linalg.norm(truth[2*i])),1e-9)),field=stage(e.numpy()[...,0],target.numpy()[...,0],i),bounded_field=stage(eb.numpy()[...,0],target.numpy()[...,0],i)) for i in range(len(meta['cases']))]
    atomic(cache/'interference.json',dict(diagnostic=True,cases=meta['cases'],results=results,stages=case_rows));print(results,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('freeze');q.add_argument('out',type=Path);q.add_argument('captures',nargs='+',type=Path);q.add_argument('--count',type=int,default=1)
    q=s.add_parser('speech-residual');q.add_argument('panel',type=Path);q.add_argument('enhanced',type=Path);q.add_argument('out',type=Path);q.add_argument('binary',type=Path)
    q=s.add_parser('repetition');q.add_argument('panel',type=Path);q.add_argument('out',type=Path);q.add_argument('captures',nargs='+',type=Path)
    q=s.add_parser('strengthen-dialogue');q.add_argument('train',type=Path);q.add_argument('cache',type=Path);q.add_argument('out',type=Path);q.add_argument('new_cache',type=Path)
    q=s.add_parser('score');q.add_argument('panel',type=Path);q.add_argument('cache',type=Path)
    q=s.add_parser('run');q.add_argument('panel',type=Path);q.add_argument('cache',type=Path);q.add_argument('weights',type=Path);q.add_argument('--threads',type=int,default=3)
    a=p.parse_args()
    if a.action=='freeze':freeze([b.resolve() for b in a.captures],a.out.resolve(),a.count)
    elif a.action=='repetition':repetition_residual(a.panel.resolve(),[p.resolve() for p in a.captures],a.out.resolve())
    elif a.action=='strengthen-dialogue':strengthen_dialogue(a.train.resolve(),a.cache.resolve(),a.out.resolve(),a.new_cache.resolve())
    elif a.action=='score':score(a.panel.resolve(),a.cache.resolve())
    elif a.action=='speech-residual':speech_residual(a.panel.resolve(),a.enhanced.resolve(),a.out.resolve(),a.binary.resolve())
    else:
        infer(a.panel.resolve(),a.cache.resolve(),'mvsep',a.weights.resolve(),2.4,a.threads,batch=4,native_stereo=True)
        score(a.panel.resolve(),a.cache.resolve())
