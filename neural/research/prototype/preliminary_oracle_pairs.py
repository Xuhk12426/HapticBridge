"""Frozen DEV-only pair-panel completion and privileged mask representability.
No inference model ever receives clean targets. Real/complex oracle signals
are analytical diagnostics, not deployable inference or strict waveform upper
bounds (per-bin projection is spectral optimum, overlap-add changes waveform).
Actual renderer caches clean/baseline once per pair in memory; temporary PCM
removed. No heldout final test, training or model activation.
"""
import argparse,hashlib,io,json,math,subprocess,tempfile
from collections import defaultdict
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from causal_separator import _analyse,_window,FRAME,HOP,PREFIX,full_sequence,pcm16_checked
from train_preliminary import (load_bank,make_model,tensors,rms,CONTEXT,SCORE)
from preliminary_tactile_active_pairs import fixed_fx_pair,LEVELS


def oracle(x,target):
    length=x.shape[-1]
    def spec(v):
        tail=(-length)%HOP+PREFIX
        frames=F.pad(v,(PREFIX,tail)).unfold(-1,FRAME,HOP).transpose(1,2)
        return _analyse(frames,_window(x))
    X=spec(x);Y=spec(target)
    den=X.abs().square()
    observed=den>1e-20
    ratio=torch.where(observed,Y*X.conj()/den.clamp_min(1e-20),torch.zeros_like(X))
    real=ratio.real.clamp(0,1)
    # Per-bin constrained real least-squares projection. Zero observed bin
    # cannot create signal. Comparator allows one feasible signed complex
    # correction with rho=.5, square bounds as existing bounded_split head;
    # MX=0, all residual correction assigned DX/FX. Not global optimum.
    base=X*real
    rho=.5/math.sqrt(2.)
    delta=ratio-real
    imag=delta.imag.clamp(-rho,rho).clone();imag[...,0]=0;imag[...,-1]=0
    complex_=(real+torch.complex(delta.real.clamp(-rho,rho),imag))*X
    def synth(z):
        weighted=torch.fft.irfft(z,n=FRAME,dim=-1)*_window(x)
        batch,count,channels,_=weighted.shape;span=FRAME+HOP*(count-1)
        columns=weighted.permute(0,2,3,1).reshape(batch,channels*FRAME,count)
        num=F.fold(columns,(1,span),(1,FRAME),stride=(1,HOP)).reshape(batch,channels,span)
        d=F.fold(_window(x).square().reshape(1,FRAME,1).expand(1,FRAME,count),(1,span),(1,FRAME),stride=(1,HOP)).reshape(span)
        return num[...,PREFIX:PREFIX+length]/d[PREFIX:PREFIX+length]
    return synth(base),synth(complex_)


def render(v,renderer,parent):
    dll,profile,dotnet=renderer
    a=v[...,:CONTEXT+SCORE];x=torch.from_numpy(a[None])
    pcm=pcm16_checked(x).numpy().transpose(0,2,1).astype('<i2').tobytes()
    with tempfile.TemporaryDirectory(dir=parent) as d:
        p=Path(d)/'in.pcm';q=Path(d)/'out.pcm';p.write_bytes(pcm)
        subprocess.run([dotnet,str(dll),'reference',str(p),str(q),str(profile)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=120)
        data=q.read_bytes()
    if len(data)!=len(pcm):raise ValueError('Renderer length mismatch')
    raw=np.frombuffer(data,'<i2').reshape(-1,2)[CONTEXT:].reshape(-1,240,2).astype(np.float64)
    return np.sqrt(np.mean(raw*raw,axis=1))


def digital_metrics(v,clean,quiet):
    nonzero=clean.max(1)>0
    active=clean.max(1)>=max(1.,float(clean.max())*.05)
    den=np.linalg.norm(clean,axis=1)
    strict=active&(np.linalg.norm(v-clean,axis=1)/np.maximum(den,1e-9)<=.1)
    return {'strict_active':int(strict.sum()),'strict_quiet':int((strict&quiet).sum()),
        'quiet_energy':float(np.sum(v[quiet]**2)),'quiet_abs_error':float(np.sum(np.abs(v[quiet]-clean[quiet]))),
        'all_abs_error':float(np.sum(np.abs(v-clean))),
        'inactive_false_energy':float(np.sum(v[~nonzero]**2)),
        'inactive_false_nonzero':int(np.sum(v[~nonzero].max(1)>0))}


def acoustic_metrics(v,clean,nuisance):
    v=v[:,CONTEXT:CONTEXT+SCORE];ref=clean[:,CONTEXT:CONTEXT+SCORE]
    def env(a):return np.sqrt(np.mean(a.reshape(2,-1,960).astype(np.float64)**2,axis=(0,2)))
    e=env(ref);p=env(v);n=env(nuisance[:,CONTEXT:CONTEXT+SCORE])
    quiet=(e>=10**(-70/20))&(n>=.001)&(e<=n*10**(-6/20))
    return {'relative_wave_error':rms(v-ref)/max(rms(ref),1e-12),'output_rms_ratio':rms(v)/max(rms(ref),1e-12),
        'quiet_bins':int(quiet.sum()),'strict_quiet':int(np.sum(quiet&(np.abs(p-e)<=.1*e))),
        'quiet_relative_envelope_error_sum':float(np.sum(np.abs(p[quiet]-e[quiet])/np.maximum(e[quiet],1e-12)))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','before','after','prior-receipt','renderer-dll','renderer-profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--before-sha',required=True);p.add_argument('--after-sha',required=True);p.add_argument('--dotnet',default='dotnet')
    a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh immutable dev completion required')
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    raw=a.manifest.read_bytes();bank,_=load_bank(a.root,raw,decode_splits=('train','val'))
    previous=json.loads(a.prior_receipt.read_text());keys={}
    for r in previous['rows']:keys[(r['index'],r['snr'])]=r
    for r in previous['excluded']:keys[(r['index'],r['snr'])]=r
    if len(keys)!=72:raise ValueError('Previous fixed panel not complete')
    models={}
    for name,path,h in [('before',a.before,a.before_sha),('after',a.after,a.after_sha)]:
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=h:raise ValueError('Checkpoint hash mismatch')
        state=torch.load(io.BytesIO(data),weights_only=True,map_location='cpu')
        m=make_model(state['kind'],16);m.load_state_dict(state['model']);m.eval();models[name]=m
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    rows=[];excluded=[]
    with torch.no_grad():
        for snr in LEVELS:
            for index in range(24):
                old=keys[(index,snr)];ex,fail=fixed_fx_pair(bank,index,snr)
                if fail is not None:
                    if old.get('reason')!='nuisance_gain_out_of_range':raise ValueError('Frozen gain feasibility changed')
                    excluded.append({'index':index,'snr':snr,**fail});continue
                if old.get('metadata')!=ex[2]:raise ValueError('Frozen source mixture evidence changed')
                x,_=tensors([ex]);clean_wave=ex[1][2];dx=ex[1][0]
                ref=render(clean_wave,renderer,a.output.parent);base=render(ex[0],renderer,a.output.parent)
                active=ref.max(1)>=max(1.,float(ref.max())*.05)
                def ar(v):return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
                f,d=ar(clean_wave),ar(dx);quiet=active&(f>=10**(-70/20))&(d>=.001)&(f<=d*10**(-6/20))
                if int(quiet.sum())!=old['clean_reference']['quiet_clean_active_blocks']:raise ValueError('Clean quiet support changed')
                real,complex_=oracle(x,torch.from_numpy(clean_wave[None]))
                signals={'baseline':ex[0],'silence':np.zeros_like(clean_wave),'oracle_real':real[0].numpy(),'oracle_bounded_complex':complex_[0].numpy()}
                for side,m in models.items():
                    pred=full_sequence(m,x)[0].numpy();signals[side+'_full']=pred[2];signals[side+'_n1_only']=pred[1]+pred[2]
                row={'index':index,'snr':snr,'metadata':ex[2],'clean_active_nonzero':int((ref.max(1)>0).sum()),
                    'clean_threshold_active':int(active.sum()),'quiet_clean_active':int(quiet.sum()),
                    'quiet_clean_energy':float(np.sum(ref[quiet]**2)),
                    'clean_inactive_blocks':int((ref.max(1)==0).sum()),'acoustic':{},'digital':{}}
                for name,v in signals.items():
                    row['acoustic'][name]=acoustic_metrics(v,clean_wave,dx)
                    try:
                        rendered=base if name=='baseline' else np.zeros_like(ref) if name=='silence' else render(v,renderer,a.output.parent)
                        row['digital'][name]=digital_metrics(rendered,ref,quiet)
                    except ValueError as e:
                        row['digital'][name]={'unavailable':str(e)}
                rows.append(row);print('scored',snr,index,'quiet',int(quiet.sum()),flush=True)
    summary={}
    for snr in LEVELS:
        rr=[r for r in rows if r['snr']==snr];v={'requested':24,'gain_feasible':len(rr),
            'source_families':len({r['metadata']['sources'][1]['source'] for r in rr}),
            'quiet_clean_active_pairs':sum(r['quiet_clean_active']>0 for r in rr),
            'quiet_clean_active_blocks':sum(r['quiet_clean_active'] for r in rr),
            'quiet_clean_energy':sum(r['quiet_clean_energy'] for r in rr),
            'clean_inactive_blocks':sum(r['clean_inactive_blocks'] for r in rr)}
        for name in rr[0]['acoustic'] if rr else []:
            ac=[r['acoustic'][name] for r in rr];dig=[r['digital'][name] for r in rr if 'unavailable' not in r['digital'][name]]
            v[name]={'acoustic_count':len(ac),'mean_relative_wave_error':float(np.mean([q['relative_wave_error'] for q in ac])),
                'mean_rms_ratio':float(np.mean([q['output_rms_ratio'] for q in ac])),
                'acoustic_quiet_bins':sum(q['quiet_bins'] for q in ac),
                'acoustic_strict_quiet_bins':sum(q['strict_quiet'] for q in ac),
                'renderer_count':len(dig),'renderer_unavailable_count':len(rr)-len(dig)}
            if dig:v[name].update({k:sum(m[k] for m in dig) for k in dig[0]})
        summary[str(snr)]=v
    report={'scope':__doc__,'prior_receipt_sha256':hashlib.sha256(a.prior_receipt.read_bytes()).hexdigest(),
        'manifest_sha256':hashlib.sha256(raw).hexdigest(),'before_sha256':a.before_sha,'after_sha256':a.after_sha,
        'renderer_sha256':hashlib.sha256(renderer[0].read_bytes()).hexdigest(),'profile_sha256':hashlib.sha256(renderer[1].read_bytes()).hexdigest(),
        'rows':rows,'excluded':excluded,'summary':summary}
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');a.output.chmod(0o600)
    print(json.dumps(summary,allow_nan=False),flush=True)
if __name__=='__main__':main()
