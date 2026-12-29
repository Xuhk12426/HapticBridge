"""Diagnostic only: determine whether suppression gains come solely from a
different probability scale. Fixed thresholds, same existing causal outputs
and held-out recordings. Do not select a deployment threshold here.
"""
import argparse, os
from pathlib import Path
import numpy as np,torch
from semantic_render import run, measure, PROFILE
from semantic_train import corpus, decode, sample, select_features, Semantic, SEED, FRAMES, ROLES
from local_guard import atomic, digest, read
from evaluate import envelope

def probe(root):
    torch.set_num_threads(1)
    folder=root/'semantic'
    c=torch.load(folder/'isolated.pt',weights_only=True,map_location='cpu')
    if c['manifest']!=digest(root/'manifest.jsonl'):raise ValueError('manifest changed')
    net=Semantic();net.load_state_dict(c['model']);net.eval()
    f=select_features(c['feature_mode']); out={}
    for name,scale in [('render',1.),('render-quiet',.1)]:
        previous=read(folder/(name+'.json')); data=folder/name
        byid={x['sha256']:x for x in corpus(root) if x['split']=='validation'}
        waves=[]
        for id in previous['ids']:
            x,a,e,cut=sample(decode(byid[id]),np.random.default_rng([SEED,int(id[:8],16),0]),'matched')
            waves.append(x*scale)
        with torch.no_grad():
            logits=torch.cat([net(x) for x in torch.from_numpy(np.stack([f(x) for x in waves])).split(64)]).numpy()
        p=1/(1+np.exp(-np.clip(logits[:,:,0],-40,40)))
        n=len(waves);evidence=np.fromfile(data/'observed.ev','<f8').reshape(n,FRAMES,128)
        ref=envelope(data/'baseline.raw',n*FRAMES).reshape(n,FRAMES,2)
        rows={}
        for threshold in (.25,.35,.5,.65):
            v=evidence.copy();g=(p>=threshold).astype(float);bands=v[...,:126].reshape(n,FRAMES,18,7)
            for k in (0,1,2,3,6):bands[...,k]*=g[...,None]
            v.tofile(data/'probe.ev')
            run('semantic-render',data/'probe.ev',data/'observed.ev',data/'probe.raw',PROFILE)
            y=envelope(data/'probe.raw',n*FRAMES).reshape(n,FRAMES,2)
            rows[str(threshold)]=measure(y,ref,previous['roles'])['summary']
        out[name]=rows
    atomic(folder/'threshold-probe.json',dict(checkpoint=digest(folder/'isolated.pt'),thresholds=out,deployment_threshold=None))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args();probe(a.root.resolve())
