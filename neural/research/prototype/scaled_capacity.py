"""Matched fixed-set capacity and optimization study for subband heads."""
import argparse, json, time
from pathlib import Path

import torch

from curriculum import decision
from train_preliminary import (decode, evaluate_row, load_bank, mixture, sha,
                               tensors, update, validate_manifest, full_sequence,
                               objective)
from subband import Separator


def synthesis(model, x, frame, hop):
    import torch.nn.functional as F
    prefix=frame-hop
    window=torch.hann_window(frame,periodic=True,device=x.device,dtype=x.dtype).sqrt()
    length=x.shape[-1]
    tail=(-length)%hop+prefix
    padded=F.pad(x,(prefix,tail))
    frames=padded.unfold(-1,frame,hop).transpose(1,2)
    spectrum=torch.fft.rfft(frames*window,n=frame,dim=-1)
    separated,_=model(spectrum)
    weighted=torch.fft.irfft(separated,n=frame,dim=-1)*window
    batch,count,roles,channels,_=weighted.shape
    span=frame+hop*(count-1)
    cols=weighted.permute(0,2,3,4,1).reshape(batch,roles*channels*frame,count)
    combined=F.fold(cols,(1,span),(1,frame),stride=(1,hop)).reshape(batch,roles,channels,span)
    den=F.fold(window.square().reshape(1,frame,1).expand(1,frame,count),
               (1,span),(1,frame),stride=(1,hop)).reshape(span)
    return combined[...,prefix:prefix+length]/den[prefix:prefix+length]


def samples(bank, split, seed, count):
    out=[]
    # Same deterministic isolated crops are passed to every arm.
    for i in range(count):
        out.append(mixture(bank,split,'isolated',i,seed,channel_mode='controlled_stereo'))
    return out


@torch.no_grad()
def evaluate(model, ex, frame=512, hop=128):
    x,_=tensors(ex)
    p=synthesis(model.eval(),x,frame,hop).numpy()
    rows=[evaluate_row(a,y,v,meta) for a,(v,y,meta) in zip(p,ex)]
    return decision('isolated',{'isolated':{'rows':rows}})


def one_arm(name,width,signed,train,val,steps,lr,frame=512):
    torch.manual_seed(17021)
    model=Separator(width=width,phase=True,signed=signed)
    opt=torch.optim.Adam(model.parameters(),lr=lr)
    tx,ty=tensors(train)
    hist=[];start=time.perf_counter()
    for step in range(1,steps+1):
        # A fixed-set fit exposes optimizer and capacity behavior on identical
        # examples. Recognition is measured separately to avoid hiding it in loss.
        model.train();opt.zero_grad(set_to_none=True)
        pred=synthesis(model,tx,frame,frame//4)
        loss,_=objective(pred,ty)
        loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),10.);opt.step()
        if step in (1,10,25,50,100,200,400,600,800,1000,steps):
            tr=evaluate(model,train,frame,frame//4);va=evaluate(model,val,frame,frame//4)
            hist.append({'step':step,'loss':float(loss.detach()),
                         'train_metrics':tr['metrics'],'train_failed':tr['failed'],
                         'heldout_metrics':va['metrics'],'heldout_failed':va['failed'],
                         'elapsed_s':round(time.perf_counter()-start,3)})
    model.eval()
    with torch.no_grad():
        for _ in range(3):synthesis(model,tx,frame,frame//4)
        t0=time.perf_counter()
        for _ in range(10):synthesis(model,tx,frame,frame//4)
        profile=(time.perf_counter()-t0)/10
    return {'name':name,'width':width,'signed':signed,'frame':frame,'hop':frame//4,
            'parameters':sum(p.numel() for p in model.parameters()),
            'profile_batch_seconds':round(profile,6),
            # Throughput is divided by aggregate audio duration across the
            # complete batch. This remains batched offline inference evidence.
            'profile_ms_per_audio_second':round(profile/(tx.shape[0]*tx.shape[-1]/48000)*1000,3),
            'train_examples':len(train),'heldout_examples':len(val),
            'seconds':round(time.perf_counter()-start,3),'curve':hist}


def run(root,manifest,steps,output):
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(17021)
    raw=manifest.read_bytes();bank,_=load_bank(root,raw,decode_splits=('train','val'))
    train=samples(bank,'train',17021,12)
    val=samples(bank,'val',17021,9)
    arms=[]
    for name,width,signed in (('current-width16',16,False),('signed-width16',16,True),
                              ('current-width48',48,False),('signed-width48',48,True)):
        arms.append(one_arm(name,width,signed,train,val,steps,.001,512))
    for frame in (1024,2048):
        arms.append(one_arm(f'signed-width48-frame{frame}',48,True,train,val,
                            min(200,steps),.001,frame))
    result={'scope':'fixed-set optimization and independent validation diagnostics; not representative DnR qualification',
            'manifest_sha256':sha(raw),'seed':17021,'steps':steps,
            'training_ids':[s[2]['sources'][0]['source'] for s in train],
            'heldout_ids':[s[2]['sources'][0]['source'] for s in val],
            'arms':arms}
    data=json.dumps(result,indent=2,allow_nan=False)+'\n'
    if output.exists():raise FileExistsError(output)
    output.write_text(data)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path);p.add_argument('manifest',type=Path)
    p.add_argument('output',type=Path);p.add_argument('--steps',type=int,default=400)
    a=p.parse_args();print(json.dumps(run(a.root,a.manifest,a.steps,a.output),indent=2,allow_nan=False))
