"""Offline validation only. Reuse ABI 1 to estimate private per-grip hop gains."""
import argparse
from pathlib import Path
import subprocess

import numpy as np
import onnxruntime as ort

from evaluate import DLL, LAB, envelope, metrics, summarize
from local_guard import atomic, digest, read
from mix import HOP, features, pcm


def estimate(mixed,model):
    if digest(model)!=read(model.with_suffix('.onnx.json'))['sha256']:
        raise ValueError('model changed')
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model),opts,providers=['CPUExecutionProvider'])
    history = np.zeros((1,40,42),dtype=np.float32)
    gains = []
    for frame in features(mixed):
        history[0,:-1] = history[0,1:]
        history[0,-1] = frame
        mask = session.run(['mask'],{'features':history})[0].reshape(14,2)
        if not ((mask>=0)&(mask<=1)).all():
            raise ValueError('invalid mask')
        e = frame.reshape(14,3)[:,:2].astype(float)
        power = (e*e).sum(0)
        attenuated = ((mask*e)**2).sum(0)
        gains.append(np.sqrt(np.divide(attenuated,power,out=np.ones(2),where=power>1e-18)))
    gains = np.stack(gains)
    blocks = mixed.reshape(-1,HOP,2)
    # Link ambiguous and coherent blocks before reducing the private input.
    power = np.einsum('ijk,ijk->ik',blocks,blocks)
    pan = (power[:,1]-power[:,0])/np.maximum(power.sum(1),1e-18)
    cross = (blocks[:,:,0]*blocks[:,:,1]).sum(1)
    corr = cross/np.sqrt(power.prod(1)+1e-18)
    direct = np.sqrt(pan**2+(1-pan**2)*np.maximum(0,corr)**2)
    tie = (abs(corr)>.9)|(direct<.32)
    gains[tie] = gains[tie].max(1,keepdims=True)
    return pcm(blocks*gains[:,None,:])


def run(folder,fixture,model):
    if fixture['split']!='validation' or fixture['profile']!=digest(LAB/'static.json'):
        raise ValueError('validation only')
    source = folder/'mixed-input.pcm'
    if digest(source)!=fixture['pcm'][0] or digest(folder/'clean.raw')!=fixture['reference']:
        raise ValueError('input or reference changed')
    out = folder/'probes'
    out.mkdir(exist_ok=True)
    filtered = estimate(np.fromfile(source,'<i2').reshape(-1,2)/32768.,model)
    src,dst = out/'estimated.pcm',out/'estimated.raw'
    filtered.tofile(src)
    subprocess.run(['dotnet',DLL,'reference',src,dst,LAB/'static.json'],check=True,timeout=600)
    env = {k:envelope(folder/(k+'.raw'),len(filtered)) for k in ('v2','clean')}
    env['estimated'] = envelope(dst,len(filtered))
    rows = [r for r in metrics(env,fixture['segments']) if r['path']=='estimated']
    atomic(out/'estimated-rows.json',rows)
    atomic(out/'estimated-summary.json',summarize(rows))
    atomic(out/'estimated-identity.json',dict(model=digest(model),filtered=digest(src),output=digest(dst)))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('fixture',type=Path)
    parser.add_argument('model',type=Path)
    args = parser.parse_args()
    run(args.folder,read(args.fixture),args.model)
