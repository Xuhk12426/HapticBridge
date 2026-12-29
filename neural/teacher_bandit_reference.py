"""Offline diagnostic for official BandIt v2 weights. Training and panel scoring are separate."""
import os
import sys
import types
import hashlib
import argparse
import time
import json
from pathlib import Path
import subprocess
import resource

HERE = Path(__file__).resolve().parent
OFFICIAL = HERE/'official'
sys.path[:0] = [str(OFFICIAL),str(HERE/'vendor')]
import numpy as np
import torch
import torchaudio
import yaml

# Neither Lightning training nor the full Librosa stack is used in eval.
# The only Lightning behavior in models/base.py is nn.Module initialization.
# The two equal-temperament scalar conversions define the fixed filterbank.
pl = types.ModuleType('pytorch_lightning')
pl.LightningModule = torch.nn.Module
lib = types.ModuleType('librosa')
lib.hz_to_midi = lambda f: 12.0*(np.log2(f)-np.log2(440.0))+69.0
lib.midi_to_hz = lambda m: 440.0*2.0**((m-69.0)/12.0)
sys.modules.update(pytorch_lightning=pl,librosa=lib)
from src.models.bandit.bandit import Bandit
from src.models.bandit import maskestim,tfmodel,bandsplit

REV = 'd5563d9031e95fdaa3e5a73d5020b9a0df61adb6'
MD5 = 'fea2868787551b0cff36cfcf7c3622a3'
SAMPLES = 38400
SR = 48000
CONFIG = OFFICIAL/'configs/models/bandit-mus64.yaml'


def digest(file, algorithm='sha256'):
    with file.open('rb') as f:
        return hashlib.file_digest(f,algorithm).hexdigest()


def model():
    rev = subprocess.check_output(['git','-C',str(OFFICIAL),'rev-parse','HEAD'],text=True).strip()
    if rev!=REV:
        raise ValueError('wrong source revision')
    subprocess.run(['git','-C',str(OFFICIAL),'diff','--exit-code','HEAD','--','src','configs'],check=True)
    config = yaml.safe_load(CONFIG.read_text())['kwargs']
    return Bandit(fs=SR,stems=['speech','music','sfx'],**config).eval()


def separate(net,x):
    result = net({'mixture':{'audio':x}},mode='test')
    return result['estimates']['sfx']['audio']


def optimize(net):
    # Independent heads branch only after the full shared encoder. Skip the
    # two other decoders and autograd memory-saving checkpoints, no quantization.
    del net.mask_estim['speech'],net.mask_estim['music']
    for mod in (maskestim,tfmodel,bandsplit):
        mod.checkpoint_sequential = lambda seq,segments,x,**kwargs: seq(x)


@torch.inference_mode()
def bench(net):
    x = torch.randn(4,1,SAMPLES)*.05
    ans = separate(net,x[:1])
    optimize(net)
    after = separate(net,x[:1])
    torch.testing.assert_close(ans,after,atol=0,rtol=0)
    for t,b in [(1,1),(2,1),(2,2),(3,2),(4,2),(4,4)]:
        torch.set_num_threads(t)
        start = time.perf_counter()
        y = separate(net,x[:b])
        print(t,b,(time.perf_counter()-start)/b,torch.max(torch.abs(y[:1]-after)).item(),flush=True)


def atomic(path,data):
    tmp = path.with_suffix('.new')
    tmp.write_text(json.dumps(data,allow_nan=False,sort_keys=True))
    tmp.replace(path)


@torch.inference_mode()
def run(source,folder,workers):
    from concurrent.futures import ThreadPoolExecutor
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(9527)
    started = time.monotonic()
    checkpoint = HERE/'checkpoint-multi.ckpt'
    if checkpoint.stat().st_size!=446680129 or digest(checkpoint,'md5')!=MD5:
        raise ValueError('Zenodo checkpoint mismatch')
    net = model()
    ckpt = torch.load(checkpoint,map_location='cpu',weights_only=True,mmap=True)
    weights = {k.removeprefix('model.'):v for k,v in ckpt['state_dict'].items()
               if k.startswith('model.')}
    # This compares the generated band and STFT weights to the authors' buffers.
    for name,b in net.named_buffers():
        torch.testing.assert_close(b,weights[name],atol=0,rtol=0,check_dtype=False)
    net.load_state_dict(weights,strict=True)
    params = sum(p.numel() for p in net.parameters())
    print('loaded',params,'parameters',len(weights),'tensors',flush=True)
    del ckpt,weights
    probe = torch.randn(1,1,SAMPLES)*.04
    full = separate(net,probe)
    optimize(net)
    fast = separate(net,probe)
    torch.testing.assert_close(fast,full,rtol=0,atol=0)
    assert separate(net,torch.zeros_like(probe)).count_nonzero()==0
    print('same SFX output and silent null verified',flush=True)

    inp = np.fromfile(source,'<i2').reshape(-1,SAMPLES,2)
    out = np.zeros_like(inp)
    active = np.any(inp!=0,axis=1)
    ids = np.argwhere(active)
    def work(pair):
        i,k = pair
        with torch.inference_mode():
            start = time.monotonic()
            x = torch.from_numpy(inp[i,:,k].astype('float32')/32768)[None,None,:]
            y = separate(net,x)[0,0].numpy()
            if not np.isfinite(y).all():
                raise ValueError('nonfinite estimate')
            s = np.rint(y*32768)
            out[i,:,k] = s.clip(-32768,32767).astype('<i2')
            return float(time.monotonic()-start),int(((s<-32768)|(s>32767)).sum()),float(abs(y).max())
    folder.mkdir(exist_ok=False)
    t = time.monotonic()
    timing = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for j,it in enumerate(executor.map(work,ids),1):
            timing.append(it)
            if j==4 or j%32==0 or j==len(ids):
                progress = dict(done=j,total=len(ids),seconds=time.monotonic()-t)
                print(progress,flush=True)
                atomic(folder/'progress.json',progress)
    elapsed = time.monotonic()-t
    out.tofile(folder/'sfx.pcm')
    seconds = len(out)*SAMPLES/SR
    report = dict(weights=digest(checkpoint),md5=MD5,revision=REV,config=digest(CONFIG),script=digest(Path(__file__)),
        torch=torch.__version__,torchaudio=torchaudio.__version__,parameters=params,workers=workers,
        verified_zero_and_optimized_head=True,inputs=digest(source),sfx=digest(folder/'sfx.pcm'),
        active_channels=len(ids),clips=len(out),audio_seconds=seconds,wall=elapsed,rtf=elapsed/seconds,
        including_setup=time.monotonic()-started,clip_seconds_p50_p95_p99=np.percentile([q[0] for q in timing],[50,95,99]).tolist(),
        max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        peak=max(q[2] for q in timing),saturated_samples=sum(q[1] for q in timing))
    atomic(folder/'inference.json',report)
    print(report,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--workers',type=int,default=4)
    run(**vars(p.parse_args()))

