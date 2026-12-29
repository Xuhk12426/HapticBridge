"""Read-only forensic audit of already exposed dialogue panels.

No learned parameters, no tuning a threshold on the reserved sources, no product
changes. Paired nuisance-only estimates are privileged *diagnostics*, never
inference candidates. Reproduce the strict scorer independently, then compare
raw waveform/observer/guard/render stages. Only metrics and source IDs are saved
in the repository; all waveform files stay in the private working directory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import wave

import numpy as np
from scipy.signal import correlate, correlation_lags
from fixture_integrity import snr_db

RATE, CONTEXT, CLIP, CENTER, HOP, FRAMES = 48000, 115200, 38400, 38400, 240, 160
LAB = Path(__file__).resolve().parents[1] / 'tests' / 'NeuralLab'
DF_SHA = '70775e251eee44c0f2451a1e833326cf8bcbbe304d3e7cd12851e6fce72ef7da'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(*args):
    subprocess.run([os.environ.get('HB_DOTNET', 'dotnet'), str(LAB/'bin/Release/net10.0/NeuralLab.dll'),
                    *map(str,args), str(LAB/'static.json')], check=True, timeout=240)


def pcm(a):
    return np.rint(np.clip(a,-1,32767/32768)*32768).astype('<i2')


def waveform(path,n):
    return np.fromfile(path,'<i2').reshape(n,CLIP,2).astype(np.float64)/32768


def obs(path,n):
    data=np.fromfile(path,'<f8').reshape(n,FRAMES,128)
    return data[...,:126].reshape(n,FRAMES,18,7)[...,:2]


def envelope(path,n):
    a=np.fromfile(path,'<i2').reshape(n,FRAMES,HOP,2).astype(np.float64)
    return np.sqrt(np.mean(a*a,axis=2))


def norm(x): return float(np.linalg.norm(x))


def strict(ref, output, control, side):
    """Independent arithmetic of unchanged final_mixture_eval.assess metrics."""
    t=ref[:,side]; s=np.maximum(0,output[:,side]-control[:,side]); threshold=max(1,.2*float(t.max()))
    active=t>=threshold
    if not active.any():return None
    amp=norm(s[active])/max(1e-12,norm(t[active])); cosine=float(np.dot(s,t))/max(1e-12,norm(s)*norm(t))
    hits=np.flatnonzero(s>=threshold); onset=np.flatnonzero(active)[0]
    lag=None if not len(hits) else int(hits[0]-onset)*5
    leak=norm(np.maximum(0,s[~active]-t[~active]))/max(1e-12,norm(t))
    flags=dict(amplitude=.9<=amp<=1.1,shape=cosine>=.8,timing=lag is not None and abs(lag)<=5,off_event=leak<=.5)
    # Non-gating extra: missed lateral leakage in strict dominant-grip scalar.
    full=np.maximum(0,output-control)
    opposite_error=norm(full[:,1-side]-ref[:,1-side])/max(1e-12,norm(ref))
    return dict(amp=amp,cosine=cosine,lag_ms=lag,off_ratio=leak,kept=all(flags.values()),checks=flags,
                opposite_grip_error_relative=opposite_error,background_energy=float(np.sum(control**2)))


def ratio_metric(m,t):
    return dict(norm_ratio=norm(m)/max(1e-12,norm(t)),relative_error=norm(m-t)/max(1e-12,norm(t)),
                cosine=float(np.sum(m*t))/max(1e-12,norm(m)*norm(t)))


def estimator_error(mix_est,control_est,f,n):
    delta=mix_est-control_est
    return dict(nuisance_only=ratio_metric(control_est,n),mixed_nuisance=ratio_metric(mix_est,n),
        contamination_projection=float(np.sum(delta*f))/max(1e-12,norm(f)**2),
        contamination_relative=norm(delta)/max(1e-12,norm(f)),
        nuisance_control_error_relative_to_effect=norm(control_est-n)/max(1e-12,norm(f)))


def alignment(est,n):
    # Use each grip independently (mid-channel averaging can hide polarity or
    # cancel anti-phase stereo). No lag correction is applied to model output.
    result=[]
    for ch in range(2):
        x=n[:,ch];y=est[:,ch]
        if norm(x)<1e-7 or norm(y)<1e-7:result.append(None);continue
        sc=correlate(x,y,method='fft');l=correlation_lags(len(x),len(y));mask=abs(l)<=2400
        result.append(dict(lag_samples=int(l[mask][np.argmax(abs(sc[mask]))]),cosine=float(np.dot(x,y))/(norm(x)*norm(y)),
                           gain_projection=float(np.dot(x,y))/(norm(x)**2)))
    return result


def check_fixture(root,meta,n):
    for k in ('mixed','clean','context'):
        if sha(root/(k+'.pcm'))!=meta[k]:raise ValueError(f'{k} fixture changed')
    x=waveform(root/'mixed.pcm',n);f=waveform(root/'clean.pcm',n)
    ctxt=np.fromfile(root/'context.pcm','<i2').reshape(n,CONTEXT,2)
    if not np.array_equal(ctxt[:,CENTER:CENTER+CLIP],pcm(x)):raise ValueError('wrong center mapping')
    if np.any(f[1::2]):raise ValueError('clean controls not silent')
    closure=float(np.max(np.abs(x[::2]-x[1::2]-f[::2]))*32768)
    if closure>1.000001:raise ValueError(f'PCM mixture closure error {closure}')
    return x,f,ctxt,closure


def deepfilter(binary,ctxt,selected,out):
    if sha(binary)!=DF_SHA:raise ValueError('unexpected DeepFilterNet binary')
    inp=out/'speech-input';dest=out/'speech-estimate';inp.mkdir();dest.mkdir()
    ids=[j for i in selected for j in (2*i,2*i+1)]
    files=[]
    for j in ids:
        p=inp/f'{j:03}.wav';files.append(p)
        with wave.open(str(p),'wb') as w:w.setparams((2,2,RATE,CONTEXT,'NONE','not compressed'));w.writeframes(ctxt[j].tobytes())
    subprocess.run([str(binary),'-D','-o',str(dest),*map(str,files)],check=True,timeout=300)
    y=np.zeros((len(ctxt),CLIP,2),np.float64)
    for j in ids:
        with wave.open(str(dest/f'{j:03}.wav'),'rb') as r:
            if (r.getsampwidth(),r.getnchannels(),r.getframerate())!=(2,2,RATE):raise ValueError('unexpected enhanced WAV layout')
            a=np.frombuffer(r.readframes(r.getnframes()),'<i2').reshape(-1,2)
        if len(a)<CENTER+CLIP:raise ValueError('enhanced center truncated')
        y[j]=a[CENTER:CENTER+CLIP]/32768
    return y


def audit(root,out,binary=None,stems=None):
    root=Path(root).resolve();out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    meta=json.loads((root/'cases.json').read_text());rows=meta['cases'];n=2*len(rows)
    selected=[i for i,c in enumerate(rows) if c.get('role')=='dialogue']
    if not selected:raise ValueError('no dialogue-only pairs')
    x,f,ctxt,closure=check_fixture(root,meta,n)
    # Re-export original evidence and V2 through actual renderer; compare bytes
    # before assuming a cached profile or path is the same.
    run('semantic-observe',root/'mixed.pcm',out/'observed.ev')
    run('semantic-observe',root/'clean.pcm',out/'clean.ev')
    run('semantic-reference',root/'mixed.pcm',out/'v2.raw')
    run('semantic-reference',root/'clean.pcm',out/'clean-reference.raw')
    equality={name:sha(root/name)==sha(out/name) for name in ('observed.ev','clean.ev','v2.raw','clean-reference.raw')}
    if not all(equality.values()):raise ValueError('frozen renderer replay differs')
    ref=envelope(out/'clean-reference.raw',n);v2=envelope(out/'v2.raw',n)
    old=json.loads((root/'v2.json').read_text())['rows'];checks=[]
    for i,c in enumerate(rows):
        d=strict(ref[2*i],v2[2*i],v2[2*i+1],c['side'])
        if d is not None:checks.append(d)
    if len(checks)!=len(old):raise ValueError('measurability mismatch')
    for a,b in zip(checks,old):
        for k in ('kept','lag_ms'):
            if a[k]!=b[k]:raise ValueError('strict check mismatch: '+k)
        for k in ('amp','cosine','off_ratio','background_energy'):
            if not np.isclose(a[k],b[k],rtol=1e-10,atol=1e-10):raise ValueError('strict metric mismatch: '+k)
    obs_ref=obs(out/'clean.ev',n);obs_mix=obs(out/'observed.ev',n)
    methods={};label_results={};first={}
    def measure(tag,source_ev,guard):
        raw=out/(tag+'.raw');run('semantic-render',source_ev,out/'observed.ev' if guard else '-',raw)
        y=envelope(raw,n);z=np.fromfile(raw,'<i2').astype(np.int32)-np.fromfile(out/'v2.raw','<i2').astype(np.int32)
        metrics={str(i):strict(ref[2*i],y[2*i],y[2*i+1],rows[i]['side']) for i in selected}
        methods[tag]=dict(rows=metrics,max_abs_v2_pcm_count_diff=int(np.max(abs(z))))
        return y
    measure('identity_unbounded',out/'observed.ev',False)
    measure('identity_bounded',out/'observed.ev',True)
    measure('clean_bounded',out/'clean.ev',True)
    methods['v2']=dict(rows={str(i):strict(ref[2*i],v2[2*i],v2[2*i+1],rows[i]['side']) for i in selected})
    def estimate(tag,n_est):
        negative=x-n_est;paired=negative.copy();data={}
        for i in selected:
            j=2*i;paired[j]=x[j]-n_est[j+1]
            data[str(i)]=dict(estimator=estimator_error(n_est[j],n_est[j+1],f[j],x[j+1]),
                              waveform=ratio_metric(negative[j],f[j]),
                              speech_control_alignment=alignment(n_est[j+1],x[j+1]))
        for name,values in [(tag,negative),(tag+'_control_estimate_diagnostic',paired)]:
            p=out/(name+'.pcm');ev=out/(name+'.ev');pcm(values).tofile(p);run('semantic-observe',p,ev)
            e=obs(ev,n)
            for i in selected:
                j=2*i
                data[str(i)][name+'_observer']=ratio_metric(np.maximum(0,e[j]-e[j+1]),obs_ref[j])
                data[str(i)]['mixed_observer']=ratio_metric(np.maximum(0,obs_mix[j]-obs_mix[j+1]),obs_ref[j])
            measure(name+'_unbounded',ev,False);measure(name+'_bounded',ev,True)
        label_results[tag]=data
    if stems:
        sp=Path(stems).resolve();inf=json.loads((sp.parent/'inference.json').read_text());
        if inf['panel']!=sha(root/'cases.json') or inf['stems']!=sha(sp):raise ValueError('stems identity changed')
        a=np.load(sp,allow_pickle=False)
        if a.shape!=(n,3,CLIP,2):raise ValueError('wrong stems shape')
        estimate('mvsep_negative',a[:,1].astype(float)+a[:,2].astype(float))
    if binary:estimate('deepfilter_negative',deepfilter(Path(binary).resolve(),ctxt,selected,out))
    for i in selected:
        j=str(i);first[j]=dict(case=rows[i],measured_center_snr_db=snr_db(f[2*i],x[2*i+1]),
                              clean_bounded=methods['clean_bounded']['rows'][j],v2=methods['v2']['rows'][j],
                              identity_bounded=methods['identity_bounded']['rows'][j])
    result=dict(fixture=sha(root/'cases.json'),replayed_bytes=equality,strict_scorer_reproduced=len(checks),
                mixture_closure_pcm_counts=closure,cases=first,methods=methods,estimator_trace=label_results,
                diagnostic_only=True,privileged_control_estimates_not_inference=True)
    (out/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    for k,m in methods.items():
        ms=[x for x in m['rows'].values() if x];print(k,'kept',sum(x['kept'] for x in ms),'/',len(ms),flush=True)
    print('verified frozen fixture and strict scorer',len(checks), 'closure',closure,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel');p.add_argument('output');p.add_argument('--speech-binary');p.add_argument('--stems');a=p.parse_args()
    audit(a.panel,a.output,a.speech_binary,a.stems)
