"""Bounded, CPU-only, shared-grip feasibility study on the pinned public pilot."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from grip import EVIDENCE, FIXTURE, HISTORY, HOP, power, replay, split, target
from grip_control import narrow
from local_guard import Guard, atomic, digest, read
from mix import Scenes, pcm, verify
from train import restore, save

SEED = 8041
STEPS = 200
BATCH = 8
BINS = [*range(17),18,20,24,28,36,48,64,90]



def describe(wave):
    # 200 Hz bin spacing. Keep individual low bins and pool upper bands.
    blocks = wave.reshape(-1,HOP,2)
    fft = np.fft.rfft(blocks*np.hanning(HOP)[None,:,None],axis=1)
    bands = np.sqrt(np.add.reduceat(abs(fft)**2,BINS,axis=1)).transpose(2,0,1)
    shape = np.log1p(1000*bands/(np.linalg.norm(bands,axis=2,keepdims=True)+.001))
    level = np.log1p(1000*np.sqrt(power(blocks)/HOP)).T[:,:,None]
    return np.concatenate((shape,level),axis=2).astype('f')


class Grip(nn.Module):
    """Both rows use the same parameters. Never infer grip from row order."""
    def __init__(self):
        super().__init__()
        self.embed = nn.Sequential(nn.Linear(len(BINS)+1,64),nn.SiLU())
        self.rnn = nn.GRU(64,96,batch_first=True)
        self.gains = nn.Linear(96+64,2)

    def forward(self,x):
        local = self.embed(x)
        state,_ = self.rnn(local)
        return self.gains(torch.cat((local,state),-1))


class Window(nn.Module):
    def __init__(self,model):
        super().__init__()
        self.model = model

    def forward(self,x):
        return self.model(x)[:,-1].sigmoid()


def example(ds,i):
    rng = np.random.default_rng([SEED,i])
    role = i%8
    keep = 'effect' if rng.random()<.75 else 'environment'
    if role<4:
        wave,clean = ds.scene(i,[keep if role<2 else 'dialogue'])
    elif role<6:
        side = int(rng.integers(2))
        clean,_ = ds.stem(rng,keep,2*side-1)
        voice,_ = ds.stem(rng,'dialogue',1-2*side)
        clean[:,1-side] = 0
        voice[:,side] = 0
        clean *= rng.uniform(.04,.36)/max(1e-6,float(abs(clean).max()))
        voice *= rng.uniform(.4,.94)/max(1e-6,float(abs(voice).max()))
        wave = clean+voice
    else:
        wave,clean = ds.scene(i,[keep,'dialogue']*(role-5))
    if rng.random()<.4:
        wave,clean = narrow(wave),narrow(clean)
    x,t = [pcm(a)/32768. for a in (wave,clean)]
    bands = split(x)
    truth = target(bands,split(t))
    energy = np.sqrt(power(bands)/HOP)
    return (describe(x),truth.transpose(1,0,2).astype('f'),energy.transpose(1,0,2).astype('f'))


def pilot_identity(path):
    # Pin metadata, eligibility, partitions and order while allowing relocation.
    checksum = hashlib.sha256()
    with path.open(encoding='utf8') as stream:
        for row in map(json.loads,stream):
            del row['path']
            checksum.update((json.dumps(row,sort_keys=True)+'\n').encode())
    return checksum.hexdigest()


def fit(root,guard):
    folder = root/'grip'
    manifest = digest(root/'manifest.jsonl')
    if pilot_identity(root/'manifest.jsonl')!=read(EVIDENCE/'pins.json')['manifest_no_path']:
        raise ValueError('this bounded run requires the verified pilot')
    verify(root)
    identity = dict(seed=SEED,manifest=manifest,steps=STEPS,batch=BATCH,version=1)
    torch.manual_seed(SEED)
    net = Grip()
    opt = torch.optim.AdamW(net.parameters(),lr=.003)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt,STEPS,eta_min=.0002)
    ds = Scenes(root,'train',seed=SEED,frames=HISTORY)
    state = restore(folder/'checkpoints',identity)
    start,curve = 0,[]
    if state:
        net.load_state_dict(state['net'])
        opt.load_state_dict(state['optimizer'])
        sched.load_state_dict(state['scheduler'])
        torch.set_rng_state(state['rng'])
        start,curve = state['step'],state['curve']
    for step in range(start,STEPS):
        guard.check()
        items = [example(ds,step*BATCH+i) for i in range(BATCH)]
        x,t,e = [torch.from_numpy(np.concatenate(v)) for v in zip(*items)]
        opt.zero_grad(set_to_none=True)
        logits = net(x)
        # Give weak but measurable components weight, discount silence.
        w = e/(e+.0003)
        bce = F.binary_cross_entropy_with_logits(logits,t,reduction='none')
        d = torch.log1p(1000*e*logits.sigmoid())-torch.log1p(1000*e*t)
        loss = (w*bce).sum()/w.sum().clamp_min(1)+.12*d.abs().mean()+.06*d.diff(dim=1).abs().mean()
        if not torch.isfinite(loss):
            raise FloatingPointError('invalid training loss')
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(),2.,error_if_nonfinite=True)
        opt.step()
        sched.step()
        curve.append(float(loss.detach()))
        if (step+1)%25==0:
            save(folder/'checkpoints',dict(identity=identity,step=step+1,curve=curve,
                net=net.state_dict(),optimizer=opt.state_dict(),scheduler=sched.state_dict(),
                rng=torch.get_rng_state()),((step+1)//25)%3,guard)
            print(step+1,np.mean(curve[-25:]),flush=True)
    model = Window(net.eval())
    path = folder/'experiment.onnx'
    x = torch.from_numpy(example(ds,STEPS*BATCH)[0])
    torch.onnx.export(model,x,str(path),opset_version=17,input_names=['spectrum'],
                      output_names=['grips'],dynamo=False)
    runner = runtime(path)
    errors = []
    with torch.no_grad():
        for i in range(STEPS*BATCH,STEPS*BATCH+16):
            x = example(ds,i)[0]
            errors.append(float(np.max(abs(runner(x)-model(torch.from_numpy(x)).numpy()))))
    if not np.isfinite(errors).all() or max(errors)>1e-5:
        raise ValueError('FP32 parity failure')
    atomic(folder/'experiment.json',dict(identity=identity,parameters=sum(p.numel() for p in net.parameters()),
        sha256=digest(path),qualified=False,max_error=max(errors),
        mean_losses=np.mean(np.reshape(curve,(-1,25)),axis=1).tolist()))


def runtime(path):
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(path),options,providers=['CPUExecutionProvider'])
    return lambda frame: session.run(['grips'],{'spectrum':frame})[0]


def evaluate(root,guard):
    folder = root/'grip'
    path = folder/'experiment.onnx'
    if digest(path)!=read(folder/'experiment.json')['sha256']:
        raise ValueError('model changed')
    infer = runtime(path)
    for name in ('original','matched','same'):
        guard.check()
        out = folder/name
        src = root/'balanced/gru/render' if name=='original' else out
        fixture = read(FIXTURE if name=='original' else EVIDENCE/name/'fixture.json')
        times = []
        def predict(wave):
            frames = describe(wave)
            history = np.zeros((2,HISTORY,frames.shape[2]),dtype='f')
            gains = []
            for frame in frames.transpose(1,0,2):
                history[:,:-1] = history[:,1:]
                history[:,-1] = frame
                start = time.perf_counter_ns()
                gains.append(infer(history))
                times.append((time.perf_counter_ns()-start)*1e-6)
            return np.stack(gains)
        print(name,flush=True)
        replay(src,fixture,out,'learned',predict)
        atomic(out/'timing.json',dict(n=len(times),p50_p95_p99_ms=np.percentile(times,[50,95,99]).tolist()))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('action',choices=('fit','evaluate'))
    args = p.parse_args()
    guard = Guard(args.root)
    guard.check()
    guard.reserve(200_000_000)
    torch.set_num_threads(1)
    (fit if args.action=='fit' else evaluate)(args.root,guard)
