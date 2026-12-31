"""Predict measured texture spectrum and its change from completed contact audio.
Sensor timing ambiguity precludes a 5 ms target. No grip or drive inference.
"""
import argparse
import contextlib
import sys
import json
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq
import torch
from texture_experiment import prepare, decode, RATE, log

BANDS = [(20,80),(80,200),(200,400)]
N = RATE//10


def features(samples, rate, bands):
    freq = np.fft.rfftfreq(len(samples),1/rate)
    power = abs(np.fft.rfft(samples*np.hanning(len(samples))[:,None],axis=0))**2
    return [log(power[(freq>=lo)&(freq<hi)].sum()/len(samples)**2) for lo,hi in bands]


def trial(root,row,shift):
    audio=decode(root/row['files']['audio'],RATE)
    tab=pq.read_table(root/row['files']['accel'])
    t=tab['time_ns'].to_numpy()
    a=np.stack([tab[c].to_numpy() for c in 'XYZ'],1)
    gaps=np.diff(t)
    if not (gaps>0).all():
        raise ValueError('sensor timestamps are not strictly increasing')
    x,y=[],[]
    for i in range(2,len(audio)//N-2):
        grid=i*100_000_000+shift+np.arange(800)*125_000
        if grid[0]<t[0] or grid[-1]>t[-1]:
            raise ValueError('sensor coverage')
        lo=max(0,int(np.searchsorted(t,grid[0],side='right')-1))
        hi=min(len(t)-1,int(np.searchsorted(t,grid[-1],side='left')))
        if gaps[lo:hi].max(initial=0)>2_000_000:
            continue
        z=np.stack([np.interp(grid,t,c) for c in a.T],1)
        y.append(features(z-z.mean(0),8000,BANDS))
        v=audio[(i-1)*N:i*N,None]
        x.append(features(v,RATE,BANDS+[(400,2000),(2000,10000)])+
                 [log(np.mean(v**2)),log(np.max(v**2))])
    return np.array(x),np.array(y)


def main(root, independent=False):
    torch.manual_seed(41)
    torch.set_num_threads(1)
    with contextlib.redirect_stdout(sys.stderr):
        if independent:
            from independent_texture import extension
            rows=extension(root,False)
        else:
            rows=prepare(root)['scenes']
    train=[trial(root,r,0) for r in rows if r['split']=='development']
    x,y=map(np.concatenate,zip(*train))
    mu,sd=x.mean(0),x.std(0).clip(1e-6)
    def predict(v):
        return net(torch.tensor((v-mu)/sd,dtype=torch.float32))
    net=torch.nn.Sequential(torch.nn.Linear(7,16),torch.nn.Tanh(),torch.nn.Linear(16,3))
    opt=torch.optim.Adam(net.parameters(),lr=.01)
    center=y.mean(0)
    linear=np.linalg.lstsq((x-mu)/sd,y-center,rcond=None)[0]
    losses=[]
    for _ in range(100):
        opt.zero_grad()
        errors=[predict(v)-torch.tensor(w-center,dtype=torch.float32) for v,w in train]
        loss=torch.cat(errors).square().mean()+torch.cat([e.diff(dim=0) for e in errors]).square().mean()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),10,error_if_nonfinite=True)
        opt.step()
        losses.append(loss.item())
    result=[]
    for r in rows:
        if r['split']!='holdout':
            continue
        for shift in (-100,0,100):
            v,w=trial(root,r,shift*1_000_000)
            row=dict(material=r['texture_id'],shift_ms=shift,windows=len(v))
            for name,p in [('linear',(v-mu)/sd@linear),('learned',predict(v).detach().numpy())]:
                err=p+center-w
                row[name]=dict(rmse=np.sqrt(np.mean(err**2,0)).tolist(),
                               change_rmse=np.sqrt(np.mean(np.diff(err,axis=0)**2,0)).tolist())
            result.append(row)
    print(json.dumps(dict(loss=[losses[0],losses[-1]],bands=BANDS,rows=result),indent=2,allow_nan=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--independent',action='store_true')
    main(**vars(parser.parse_args()))
