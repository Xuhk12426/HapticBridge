"""Falsify the DeepFilterNet v0.5.6 low-estimated-SNR hard-zero gate hypothesis.

The official tag's libDF/src/tract.rs apply_stages explicitly replaces gains
with zeros when lsnr < min_db_thresh. Compare only default -15 to predeclared
-100, leaving model, analysis, denoising and all renderer criteria unchanged.
No tuning, no learning, no privileged reference waveform at inference.
"""
import argparse,json,subprocess,wave,re
from pathlib import Path
import numpy as np
from root_cause_audit import RATE,CONTEXT,CENTER,CLIP,DF_SHA,sha,check_fixture,run,pcm,envelope,strict,ratio_metric,estimator_error,alignment


def estimate(binary,ctxt,selected,out,minimum):
    if sha(binary)!=DF_SHA:raise ValueError('binary identity')
    inp=out/'input';dest=out/'enhanced';inp.mkdir(parents=True);dest.mkdir()
    ids=[j for i in selected for j in (2*i,2*i+1)];files=[]
    for j in ids:
        p=inp/f'{j:03}.wav';files.append(p)
        with wave.open(str(p),'wb') as w:w.setparams((2,2,RATE,CONTEXT,'NONE','not compressed'));w.writeframes(ctxt[j].tobytes())
    with (out/'trace.log').open('w') as log:
        subprocess.run([str(binary),'-D','-vvv',f'--min-db-thresh={minimum}','-o',str(dest),*map(str,files)],check=True,timeout=300,stdout=log,stderr=subprocess.STDOUT)
    y=np.zeros((len(ctxt),CLIP,2),np.float64)
    for j in ids:
        with wave.open(str(dest/f'{j:03}.wav'),'rb') as r:
            if (r.getsampwidth(),r.getnchannels(),r.getframerate())!=(2,2,RATE):raise ValueError('unexpected enhanced WAV layout')
            b=np.frombuffer(r.readframes(r.getnframes()),'<i2').reshape(-1,2)
        if len(b)<CENTER+CLIP:raise ValueError('enhanced center truncated')
        y[j]=b[CENTER:CENTER+CLIP]/32768
    snrs=[float(a) for a in re.findall(r'Enhancing frame with lsnr\s+([-+\d.]+) dB',(out/'trace.log').read_text(errors='replace'))]
    return y,dict(frames=len(snrs),below_default=sum(v < -15 for v in snrs),percentiles=np.percentile(snrs,[0,10,50,90,100]).tolist() if snrs else [])


def audit(panel,out,binary):
    panel=Path(panel).resolve();out=Path(out).resolve();binary=Path(binary).resolve();out.mkdir(exist_ok=False,parents=True)
    meta=json.loads((panel/'cases.json').read_text());cases=meta['cases'];n=2*len(cases)
    selected=[i for i,c in enumerate(cases) if c.get('role')=='dialogue']
    x,f,ctxt,closure=check_fixture(panel,meta,n)
    ref=envelope(panel/'clean-reference.raw',n);v2=envelope(panel/'v2.raw',n)
    result=dict(panel=sha(panel/'cases.json'),binary=sha(binary),closure=closure,diagnostic_only=True,
                cases={str(i):cases[i] for i in selected},arms={})
    for name,minimum in [('default',-15),('forced',-100)]:
        folder=out/name;y,trace=estimate(binary,ctxt,selected,folder,minimum);z=x-y
        p=folder/'residual.pcm';ev=folder/'residual.ev';raw=folder/'residual.raw';pcm(z).tofile(p)
        run('semantic-observe',p,ev);run('semantic-render',ev,panel/'observed.ev',raw)
        v=envelope(raw,n);rows={}
        for i in selected:
            j=2*i;c=cases[i];rows[str(i)]=dict(v2=strict(ref[j],v2[j],v2[j+1],c['side']),candidate=strict(ref[j],v[j],v[j+1],c['side']),
               estimator=estimator_error(y[j],y[j+1],f[j],x[j+1]),control_alignment=alignment(y[j+1],x[j+1]))
        result['arms'][name]=dict(minimum=minimum,trace=trace,rows=rows)
        measured=[r for r in rows.values() if r['candidate'] is not None]
        quiet=[r for i,r in rows.items() if r['candidate'] and cases[int(i)]['level']==.1]
        print(name,'strict',sum(r['candidate']['kept'] for r in measured),'/',len(measured),'quiet',sum(r['candidate']['kept'] for r in quiet),'/',len(quiet),'trace',trace,flush=True)
    (out/'audit.json').write_text(json.dumps(result,allow_nan=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel');p.add_argument('output');p.add_argument('binary');a=p.parse_args();audit(a.panel,a.output,a.binary)
