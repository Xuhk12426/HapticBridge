"""Isolated, controlled-bandwidth renderer qualification. No mixture training.
A semantic probability modulates directly observed physical evidence; no
waveform reconstruction, no audible listening changes, no production enablement."""
import argparse,hashlib,math,os,subprocess
from pathlib import Path
import numpy as np
import torch
from scipy.signal import resample_poly
from semantic_train import corpus,decode,sample,select_features,Semantic,ROLES,FRAMES,HOP,RATE,SEED
from local_guard import atomic,digest,read
from evaluate import envelope,attacks

LAB=Path(__file__).resolve().parents[1]/'tests'/'NeuralLab'
DLL=LAB/'bin/Release/net10.0/NeuralLab.dll'
PROFILE=LAB/'static.json'
DOTNET=os.environ.get('HB_DOTNET','dotnet')

def run(*args):
    subprocess.run([DOTNET,DLL,*args],check=True,timeout=600)

def measure(env,reference,roles):
    rows=[]
    for i,role in enumerate(roles):
        ref=reference[i];out=env[i]
        rms=lambda x:float(np.sqrt(np.mean(x*x)))
        if rms(ref)<=1:continue
        threshold,e=attacks(ref)
        level=out.max(1)
        candidates=np.flatnonzero((level>=threshold)&~np.r_[False,level[:-1]>=threshold])
        # Measurable physical event per clean isolated clip. Pairwise amplitude
        # and temporal shape are required in addition to onset alignment.
        first=e[0] if e else None
        lag=None if not len(candidates) or first is None else int(candidates[0]-first)*5
        retention=rms(out)/rms(ref);shape=float(np.dot(out.ravel(),ref.ravel())/(max(1e-12,np.linalg.norm(out)*np.linalg.norm(ref))))
        rows.append(dict(role=role,index=i,ref_energy=float(np.sum(ref*ref)),energy=float(np.sum(out*out)),
           retention=retention,lag=lag,shape=shape,retained=role==0 and .9<=retention<=1.1 and shape>=.8 and lag is not None and abs(lag)<=5))
    result={}
    for role,name in enumerate(ROLES):
        q=[r for r in rows if r['role']==role]
        result[name]=dict(n=len(q),excluded=roles.count(role)-len(q),
          mean_retention=float(np.mean([r['retention'] for r in q])) if q else None,
          min_retention=min((r['retention'] for r in q),default=None),
          kept=sum(r['retained'] for r in q),
          attenuation_db=float(10*np.log10(sum(r['ref_energy'] for r in q)/max(1e-18,sum(r['energy'] for r in q)))) if q else None)
    return dict(summary=result,rows=rows)

def test(root,scale=1.,checkpoint=None,report_path=None,mode=None,tag="render"):
    torch.set_num_threads(1)
    checkpoint=checkpoint or root/'semantic/isolated.pt';report_path=report_path or root/'semantic/isolated.json'
    r=read(report_path);c=torch.load(checkpoint,weights_only=True,map_location='cpu')
    if c['manifest']!=digest(root/'manifest.jsonl') or r['manifest']!=c['manifest'] or r['curve'][-1]['step']!=c['step']:raise ValueError('checkpoint or corpus changed')
    model=Semantic();model.load_state_dict(c['model']);model.eval()
    feature_fn=select_features(mode or c.get('feature_mode','original'))
    validation=[x for x in corpus(root) if x['split']=='validation']
    waves=[];roles=[];ids=[]
    # One independently held-out fixed matched-bandwidth clip per recording,
    # same deterministic preprocessing used in the matched classifier panel.
    for row in validation:
        x,a,e,cut=sample(decode(row),np.random.default_rng([SEED,int(row['sha256'][:8],16),0]),'matched')
        if a.sum()<3:continue
        waves.append(x*scale);roles.append(ROLES.index(row['label']));ids.append(row['sha256'])
    x=np.stack(waves)
    with torch.no_grad():
        logits=torch.cat([model(v) for v in torch.from_numpy(np.stack([feature_fn(a) for a in x])).split(64)]).numpy()
    confidence=1/(1+np.exp(-np.clip(logits[...,0],-40,40)))
    tag=tag+('' if scale==1 else '-quiet')
    folder=root/'semantic'/tag;folder.mkdir(exist_ok=True)
    audio=np.repeat(resample_poly(x,3,1,axis=1)[:,:,None],2,axis=2)
    np.clip(np.rint(audio*32768),-32768,32767).astype('<i2').tofile(folder/'controlled.pcm')
    run('semantic-observe',folder/'controlled.pcm',folder/'observed.ev',PROFILE)
    run('semantic-reference',folder/'controlled.pcm',folder/'baseline.raw',PROFILE)
    evidence=np.fromfile(folder/'observed.ev','<f8').reshape(len(x),FRAMES,128)
    ref=envelope(folder/'baseline.raw',len(x)*FRAMES).reshape(len(x),FRAMES,2)
    reports={'v2':measure(ref,ref,roles)}
    for key,g in [('hard',(confidence>=.5).astype(float)),('soft',confidence)]:
        v=evidence.copy()
        bands=v[...,:126].reshape(len(x),FRAMES,18,7)
        for k in (0,1,2,3,6):bands[...,k]*=g[...,None]
        # No model-created direction; isolated audio deliberately centered.
        v.tofile(folder/(key+'.ev'))
        run('semantic-render',folder/(key+'.ev'),folder/'observed.ev',folder/(key+'.raw'),PROFILE)
        y=envelope(folder/(key+'.raw'),len(x)*FRAMES).reshape(len(x),FRAMES,2)
        reports[key]=measure(y,ref,roles)
    report=dict(manifest=c['manifest'],step=c['step'],checkpoint=digest(checkpoint),ids=ids,roles=roles,
        inputs=digest(folder/'controlled.pcm'),scale=scale,reports=reports,qualified=False)
    atomic(root/'semantic'/(tag+'.json'),report)
    for key,g in reports.items():print(key,g['summary'])
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--quiet',action='store_true');p.add_argument('--checkpoint',type=Path);p.add_argument('--report',type=Path);p.add_argument('--features',choices=('original','texture'));p.add_argument('--tag',choices=('render','alternative-render'),default='render');a=p.parse_args();test(a.root.resolve(),.1 if a.quiet else 1.,a.checkpoint,a.report,a.features,a.tag)
