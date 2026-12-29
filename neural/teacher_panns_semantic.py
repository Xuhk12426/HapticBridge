"""Research conditioning with the published PANNs AudioSet event detector.
Reference: Kong et al., PANNs (2020), official Cnn14_DecisionLevelMax
checkpoint https://zenodo.org/records/3987831 ; upstream source revision
d2f4b8c18eab44737fcc0de1248ae21eb43f6aa4. Inference-only tensor graph using
the published weights. No vendor weights or audio are redistributed.
"""
import argparse,time
from pathlib import Path
import torch
import numpy as np
from torch.nn import functional as F
from scipy.signal import resample_poly
from local_guard import atomic,digest
from teacher_basic_fit import CLIP,FR

SHA='dd3b4043a87d4ec13df8082c0fcfee3fb5084151808e47e060987a95eabdd142'
@torch.no_grad()
def infer(x,w):
    # Same saved STFT kernels, 32 kHz, 1024 samples/320 hop, reflect
    # padding. The original magnitude-squared mel frontend is preserved.
    v=F.pad(x[:,None],(512,512),mode='reflect')
    r=F.conv1d(v,w['spectrogram_extractor.stft.conv_real.weight'],stride=320)
    i=F.conv1d(v,w['spectrogram_extractor.stft.conv_imag.weight'],stride=320)
    v=10*torch.log10(((r.square()+i.square()).transpose(1,2)@w['logmel_extractor.melW']).clamp_min(1e-10))
    def bn(z,key):
        return F.batch_norm(z,w[key+'.running_mean'],w[key+'.running_var'],w[key+'.weight'],w[key+'.bias'],training=False)
    v=bn(v.transpose(1,2)[:,:,:,None],'bn0').transpose(1,3)
    for k in range(1,7):
        prefix=f'conv_block{k}'
        for j in (1,2):
            v=F.relu(bn(F.conv2d(v,w[f'{prefix}.conv{j}.weight'],padding=1),f'{prefix}.bn{j}'))
        if k<6:v=F.avg_pool2d(v,2)
    v=v.mean(-1)
    v=(F.max_pool1d(v,3,1,padding=1)+F.avg_pool1d(v,3,1,padding=1)).transpose(1,2)
    v=F.relu(F.linear(v,w['fc1.weight'],w['fc1.bias']))
    logits=F.linear(v,w['fc_audioset.weight'],w['fc_audioset.bias'])
    # Original PANN decision-level segments are ~320 ms; do NOT represent
    # these repetitions as precise 5 ms source labels.
    z=logits.repeat_interleave(64,1)
    if z.shape[1]<FR:z=torch.cat((z,z[:,-1:].expand(-1,FR-z.shape[1],-1)),1)
    return z[:,:FR].clamp(-12,12)

def cache(panel,weights,out,threads=4):
    torch.set_num_threads(threads)
    if digest(weights)!=SHA:raise ValueError('unexpected PANN weight hash')
    w=torch.load(weights,weights_only=True,map_location='cpu')['model']
    wave=np.fromfile(panel/'mixed.pcm','<i2').reshape(-1,CLIP,2)[:,:,0].astype('f')/32768
    # Semantic branch gets common peak normalization to avoid loudness
    # shortcuts; production observer amplitude remains untouched.
    x=resample_poly(wave,2,3,axis=1).astype('f')
    x=x*(.9/np.maximum(np.abs(x).max(1,keepdims=True),.0001))
    x=torch.from_numpy(x);rows=[];start=time.monotonic()
    for i,v in enumerate(x.split(8)):
        rows.append(infer(v,w).half())
        if i%8==0:print('semantic clips',min(len(x),(i+1)*8),'seconds',time.monotonic()-start,flush=True)
    z=torch.cat(rows)
    torch.save(dict(features=z,panel=digest(panel/'cases.json'),teacher=SHA),out)
    atomic(out.with_suffix('.json'),dict(panel=digest(panel/'cases.json'),teacher=SHA,clips=len(z),seconds=time.monotonic()-start,shape=list(z.shape),checkpoint=digest(out)))
    print('semantic cache complete',len(z),time.monotonic()-start,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('panel',type=Path);p.add_argument('weights',type=Path);p.add_argument('out',type=Path);p.add_argument('--threads',type=int,default=4);a=p.parse_args();cache(a.panel.resolve(),a.weights.resolve(),a.out.resolve(),a.threads)
