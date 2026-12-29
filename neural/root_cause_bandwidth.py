"""Controlled speech-only bandwidth challenge for the pinned speech estimator.

An already exposed nuisance control is paired with its filtered version; center
RMS and common headroom are equalized. This tests a hypothesis about acoustic
input domain, not another model training/qualification or physical recovery.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt
from root_cause_audit import CENTER, CLIP, CONTEXT, RATE, check_fixture,deepfilter,pcm,run,envelope,norm,ratio_metric,sha,alignment


def challenge(panel,output,binary):
    panel=Path(panel).resolve();output=Path(output).resolve();binary=Path(binary).resolve()
    output.mkdir(exist_ok=False,parents=True)
    meta=json.loads((panel/'cases.json').read_text());rows=meta['cases'];n=2*len(rows)
    _,_,context,_=check_fixture(panel,meta,n)
    sos=butter(3,[250,2500],btype='bandpass',fs=RATE,output='sos')
    cases=[];waves=[]
    for i,c in enumerate(rows):
        if c.get('role')!='dialogue' or c.get('band')!='varied':continue
        a=context[2*i+1].astype(np.float64)/32768
        b=sosfilt(sos,a,axis=0)
        rms_a=np.sqrt(np.mean(a[CENTER:CENTER+CLIP]**2));rms_b=np.sqrt(np.mean(b[CENTER:CENTER+CLIP]**2))
        if min(rms_a,rms_b)<1e-7:continue
        b*=rms_a/rms_b
        gain=min(1.,.94/max(.001,float(max(np.abs(a).max(),np.abs(b).max()))))
        waves.extend((pcm(a*gain),pcm(b*gain)))
        cases.append(dict(index=i,case=c,center_rms=float(rms_a*gain),relative_gain=float(gain)))
    if not cases:raise ValueError('no varied-band dialogue')
    w=np.stack(waves);y=deepfilter(binary,w,list(range(len(cases))),output)
    x=w[:,CENTER:CENTER+CLIP].astype(np.float64)/32768
    residual=pcm(x-y);pcm(x).tofile(output/'input.pcm');residual.tofile(output/'residual.pcm')
    run('semantic-reference',output/'input.pcm',output/'input.raw');run('semantic-reference',output/'residual.pcm',output/'residual.raw')
    base=envelope(output/'input.raw',len(w));new=envelope(output/'residual.raw',len(w))
    for i,c in enumerate(cases):
        for j,role in enumerate(('original','narrow')):
            k=2*i+j
            c[role]=dict(estimator=ratio_metric(y[k],x[k]),alignment=alignment(y[k],x[k]),
                         renderer_energy_ratio=float(norm(new[k])**2/max(1e-18,norm(base[k])**2)))
    (output/'bandwidth.json').write_text(json.dumps(dict(fixture=sha(panel/'cases.json'),cases=cases,diagnostic_only=True),indent=2,allow_nan=False))
    for role in ('original','narrow'):
        print(role,len(cases), 'median estimate norm ratio',float(np.median([c[role]['estimator']['norm_ratio'] for c in cases])),
              'median waveform residual ratio',float(np.median([c[role]['estimator']['relative_error'] for c in cases])))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel');p.add_argument('output');p.add_argument('binary');a=p.parse_args();challenge(a.panel,a.output,a.binary)
