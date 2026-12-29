"""Isolate the existing separator sample-rate conversion from its estimator.

No model inference. Full-context rational roundtrip matches the established
MVSEP/AudioSep wrappers. Clean context is reconstructed only for diagnostic
reference using the exact paired inputs and exact original clean scored center.
"""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from root_cause_audit import CENTER,CLIP,check_fixture,pcm,run,envelope,strict,ratio_metric,alignment,sha


def audit(panel,out):
    panel=Path(panel).resolve();out=Path(out).resolve();out.mkdir(exist_ok=False,parents=True)
    meta=json.loads((panel/'cases.json').read_text());rows=meta['cases'];n=2*len(rows)
    selected=[i for i,c in enumerate(rows) if c.get('role')=='dialogue'];x,f,context,_=check_fixture(panel,meta,n)
    a=context.astype(np.float64)/32768
    clean=np.zeros_like(a);clean[::2]=a[::2]-a[1::2];clean[:,CENTER:CENTER+CLIP]=f
    ref=envelope(panel/'clean-reference.raw',n);v2=envelope(panel/'v2.raw',n)
    result=dict(fixture=sha(panel/'cases.json'),diagnostic_only=True,rates={})
    for name,(up,down) in [('44100',(147,160)),('32000',(2,3)),('16000',(1,3))]:
        def rt(v):
            z=resample_poly(resample_poly(v,up,down,axis=1),down,up,axis=1)
            if z.shape[1]<a.shape[1]:raise ValueError('roundtrip truncated')
            return z[:,CENTER:CENTER+CLIP]
        yc=rt(clean);ym=rt(a);data={}
        for tag,v in [('clean',yc),('mixed',ym)]:
            p=out/(name+'-'+tag+'.pcm');r=out/(name+'-'+tag+'.raw');pcm(v).tofile(p);run('semantic-reference',p,r)
            data[tag]=envelope(r,n)
        res={}
        for i in selected:
            j=2*i;c=rows[i];side=c['side'];
            res[str(i)]=dict(case=c,clean_wave=ratio_metric(yc[j],f[j]),mixture_wave=ratio_metric(ym[j],x[j]),
                             clean_alignment=alignment(yc[j],f[j]), clean_retention=strict(ref[j],data['clean'][j],data['clean'][j+1],side),
                             v2_roundtrip=strict(ref[j],data['mixed'][j],data['mixed'][j+1],side),v2=strict(ref[j],v2[j],v2[j+1],side))
        result['rates'][name]=res
        for key in ('clean_retention','v2_roundtrip','v2'):
            v=[c[key] for c in res.values() if c[key] is not None];print(name,key,sum(x['kept'] for x in v),'/',len(v),flush=True)
    (out/'resample.json').write_text(json.dumps(result,indent=2,allow_nan=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel');p.add_argument('output');a=p.parse_args();audit(a.panel,a.output)
