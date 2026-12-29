"""Measure registration and paired physical perturbations. No model fitting.
Exact clean and nuisance inputs are diagnostic controls, never inference.
Use historical frozen panels only; report raw stage contrast, not success.
"""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from scipy.signal import resample_poly
from demucs.apply import apply_model,TensorChunk
from local_guard import atomic,digest,read
from teacher_source_conditioned import load_mvsep,CONTEXT,CLIP,CENTER
from teacher_mvsep_latent import CENTERS,reduce_hidden,FR
from latent_geometry import DecoderGeometry,reduce_aligned

def norm(a):return float(np.linalg.norm(np.asarray(a,dtype=np.float64)))

def contrast_metrics(mix,control,physical,silence,active):
    d=(mix-control).astype('float64');i=(physical-silence).astype('float64')
    dn=norm(d);inn=norm(i)
    e=(d*d).sum(axis=tuple(range(1,d.ndim)))
    return dict(mixed_delta_norm=dn,isolated_delta_norm=inn,
        ratio=dn/max(1e-12,inn),cosine=float(np.sum(d*i)/max(1e-12,dn*inn)),
        mixed_delta_energy_in_active=float(e[active].sum()/max(1e-18,e.sum())),
        active_fraction=float(np.mean(active)))

def coordinates(g,valid,source_len,fshape,tshape):
    f,t=fshape[-1],tshape[-1]
    at=g.target_centers(valid,source_len).numpy();old_at=at+(valid-source_len)%2/2
    uold=old_at/valid*f-.5
    actual_freq=(uold+.5)*g.hop
    freq_error=actual_freq-at
    old_hz=np.linspace(0,g.sample_rate/2,fshape[-2])
    hz=g.freq_hz(fshape[-2]).numpy()
    k=round(valid/(g.sample_rate*.005));i=np.arange(k)
    lo=np.floor(i*t/k);hi=np.ceil((i+1)*t/k)
    actual_t=(lo+hi-1)/2*g.temporal_stride+g.temporal_offset
    u=old_at/valid*k-.5
    temporal_error=np.interp(u,i,actual_t)-at
    return dict(input_valid=valid,source_len=source_len,frequency_shape=list(fshape),
        temporal_shape=list(tshape),native_stft_hop_ms=g.hop/g.sample_rate*1000,
        native_stft_window_ms=g.nfft/g.sample_rate*1000,
        old_frequency_center_error_ms=[float(freq_error.min()/g.sample_rate*1000),float(freq_error.max()/g.sample_rate*1000)],
        old_frequency_center_error_hz=[float((old_hz-hz).min()),float((old_hz-hz).max())],
        old_temporal_center_error_ms=[float(temporal_error.min()/g.sample_rate*1000),float(temporal_error.max()/g.sample_rate*1000)],
        old_temporal_pool_native_samples=[int((hi-lo).min()),int((hi-lo).max())])

def run_panel(model,g,root,out,limit):
    root=Path(root);meta=read(root/'cases.json')
    if meta['context']!=digest(root/'context.pcm'):raise ValueError('frozen context mismatch')
    raw=np.fromfile(root/'context.pcm','<i2').reshape(-1,CONTEXT,2).astype('f')/32768
    if len(raw)!=2*len(meta['cases']):raise ValueError('paired clip count')
    ids=[i for i,row in enumerate(meta['cases']) if row.get('role')=='dialogue']
    if limit:ids=ids[:limit]
    if not ids:raise ValueError('no dialogue cases')
    caps={};handles=[a.conv_tr.register_forward_pre_hook(lambda mod,args,n=n:caps.update({n:args[0].detach()}))
        for n,a in [('f',model.decoder[-1]),('t',model.tdecoder[-1])]]
    handles.extend(a.register_forward_hook(lambda mod,args,result,n=n:caps.update({n:result.detach()}))
                   for n,a in [('ef',model.encoder[0]),('et',model.tencoder[0])])
    rows=[];geometry=None
    try:
        for i in ids:
            a,b=raw[2*i:2*i+2]
            clean=a-b
            views=np.stack((a,b,clean,np.zeros_like(a)))
            # Exact prior policy for hard panning. This is not new stereo evidence.
            z=resample_poly(views,147,160,axis=1)
            for k in range(len(z)):
                e=(z[k]**2).mean(0)
                if e.min()<1e-12:z[k,:,e.argmin()]=z[k,:,e.argmax()]
            v=torch.from_numpy(z.transpose(0,2,1).copy())
            valid=model.valid_length(v.shape[-1])
            old=[];new=[];early=[];wav=[];scales=[]
            for group in v.split(2):
                caps.clear()
                with torch.inference_mode():
                    padded=TensorChunk(group).padded(valid)
                    # HTDemucs independently normalizes every clip/branch.
                    # Record its actual scale: raw hidden deltas are not
                    # directly interpretable as physical-energy retention.
                    mag=model._magnitude(model._spec(padded))
                    fs=mag.std(dim=(1,2,3));ts=padded.std(dim=(1,2))
                    scales.append(torch.stack((fs,ts),-1).cpu().numpy())
                    pred=apply_model(model,group,shifts=0,split=False,progress=False)
                    if set(caps)!={'f','t','ef','et'}:raise ValueError('decoder hook missing')
                    f,t=caps['f'],caps['t']
                    if geometry is None:geometry=coordinates(g,valid,v.shape[-1],tuple(f.shape),tuple(t.shape))
                    old.append(reduce_hidden(f,t,valid,v.shape[-1]).cpu().numpy())
                    new.append(reduce_aligned(f,t,valid,v.shape[-1],CENTERS,g).cpu().numpy())
                    early.append(reduce_aligned(caps['ef'],caps['et'],valid,v.shape[-1],CENTERS,g).cpu().numpy())
                    wav.append(pred.cpu().numpy())
            old=np.concatenate(old);new=np.concatenate(new);early=np.concatenate(early);wav=np.concatenate(wav);scales=np.concatenate(scales)
            fclean=clean[CENTER:CENTER+CLIP].reshape(FR,240,2)
            power=np.mean(fclean*fclean,axis=(1,2));active=power>=max(1e-12,.04*power.max())
            row=dict(index=i,case=meta['cases'][i],old_new_relative=norm(old-new)/max(1e-12,norm(old)),metrics={},branch_input_std=scales.tolist())
            for name,arr in [('early_encoder',early),('legacy',old),('aligned',new)]:
                row['metrics'][name]={}
                for branch,slice_ in [('frequency',slice(0,96)),('temporal',slice(96,None))]:
                    view=arr[...,slice_]
                    metric=contrast_metrics(*view,active)
                    # Inverse scale only a diagnostic proxy; hidden nonlinear
                    # activations are not source waveforms or physical units.
                    scale=scales[:,0 if branch=='frequency' else 1]
                    scaled=view*scale[:,None,None,None]
                    row['metrics'][name][branch]=dict(metric,scale_adjusted=contrast_metrics(*scaled,active))
            # Source estimate response is evaluated in the author's native
            # 44.1 kHz domain before any second resampling or rendering.
            beg=CENTER*147//160;end=beg+CLIP*147//160
            p=v[2,:,beg:end].numpy()
            for ri,role in enumerate(model.sources):
                d=wav[0,ri,:,beg:end]-wav[1,ri,:,beg:end]
                row.setdefault('native_role_response',{})[role]=dict(
                  norm_ratio=norm(d)/max(1e-12,norm(p)),
                  projection=float(np.sum(d.astype('d')*p)/max(1e-18,norm(p)**2)))
            role=row['native_role_response']
            row['native_nuisance_projection']=role['speech']['projection']+role['music']['projection']
            rows.append(row)
            atomic(out,dict(panel=digest(root/'cases.json'),geometry=geometry,decoder=g.dictionary(),diagnostic_only=True,rows=rows))
            print(root.name,'case',i,'aligned-vs-legacy',round(row['old_new_relative'],4),flush=True)
    finally:
        for h in handles:h.remove()
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel');p.add_argument('weights');p.add_argument('output',type=Path);p.add_argument('--limit',type=int,default=0);p.add_argument('--threads',type=int,default=4);a=p.parse_args()
    if a.output.exists():raise ValueError('refusing to overwrite audit')
    torch.set_num_threads(a.threads);m=load_mvsep(Path(a.weights));g=DecoderGeometry.from_model(m)
    run_panel(m,g,Path(a.panel),a.output,a.limit)
