"""One bounded campaign. GPU mode requires supervised Windows and independent audit."""
import argparse
import json
import os
import pickle
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

from local_guard import Guard, Pause, atomic, digest, read
from mix import Scenes, verify
from models import Candidate, KINDS, export


def loss_parts(x, y, truth):
    # Band energy in both channels. Compress amplitude to preserve weak detail.
    e = x.reshape(*x.shape[:2],14,3)[...,:2].flatten(2)
    weight = e/(e+1e-4)
    def tactile(g):
        return torch.log1p(1000*e*g).reshape(*e.shape[:2],14,2)
    diff = tactile(y) - tactile(truth)
    return ((weight*(y-truth).square()).mean(),
            diff.abs().mean(), diff.diff(dim=1).abs().mean(),
            (diff[...,0]-diff[...,1]).abs().mean())


def save(directory, state, name, guard):
    guard.reserve(8_000_000)
    directory.mkdir(exist_ok=True, parents=True)
    dest = directory/(str(name)+'.pt')
    tmp = dest.with_suffix('.new')
    with tmp.open('wb') as f:
        torch.save(state, f)
        f.flush()
        os.fsync(f.fileno())
    check = digest(tmp)
    torch.load(tmp, map_location='cpu', weights_only=True)
    side = dest.with_suffix('.check')
    with side.open('w') as f:
        f.write(check)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(dest)
    side.replace(str(dest)+'.sha256')


def restore(directory, identity, best=False):
    valid = []
    files = list(directory.glob('[012].pt')) + list(directory.glob('best.pt'))
    files += list(directory.glob('best-*.pt'))
    for p in files:
        try:
            if digest(p) != Path(str(p)+'.sha256').read_text().strip():
                continue
            obj = torch.load(p, map_location='cpu', weights_only=True)
        except (OSError, EOFError, RuntimeError, ValueError, pickle.UnpicklingError):
            continue
        if obj['identity'] != identity:
            raise ValueError('dataset/config changed, refusing checkpoint')
        if not best or p.stem.startswith('best') or obj.get('best_step')==obj['step']:
            valid.append(obj)
    if files and not valid:
        raise ValueError('all recovery generations damaged')
    if best:
        return min(valid,key=lambda x:(x['best'],-x['step']),default=None)
    return max(valid,key=lambda x:x['step'],default=None)


def validation(root, split='validation', count=16):
    ds = Scenes(root,split,seed=881)
    batches = {}
    for label in [*ds.groups,'overlap']:
        rows = []
        for i in range(count):
            labels = [label] if label!='overlap' else ['dialogue','effect']
            a,b = ds.scene(i,labels)
            from mix import features,energy,pcm
            x = features(pcm(a)/32768.)
            y = np.minimum(1,energy(features(b))/np.maximum(1e-8,energy(x)))
            rows.append((x,y))
        batches[label] = tuple(torch.from_numpy(np.stack(k)) for k in zip(*rows))
    return batches


@torch.no_grad()
def validate(net, batches, device):
    report = {}
    for label,(x,t) in batches.items():
        x,t = x.to(device),t.to(device)
        y,_ = net(x,net.initial(len(x)).to(device))
        mse,env,delta,pan = loss_parts(x,y,t)
        e = x.reshape(*x.shape[:2],14,3)[...,:2].flatten(2)
        ratio = ((e*y).square().sum()/e.square().sum().clamp_min(1e-10)).sqrt()
        report[label] = dict(rms_gain=float(ratio),error=float(mse+.2*env+.1*delta+.1*pan))
    return report


def fit(root, out, config, guard, kind, steps, batches, interval, budget, warm=None):
    device = config['device']
    seed = 491
    torch.manual_seed(seed)
    random.seed(seed)
    net = Candidate(kind).to(device)
    opt = torch.optim.AdamW(net.parameters(),lr=.002)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt,steps,eta_min=.0001)
    scaler = torch.amp.GradScaler('cuda',enabled=config['amp'],init_scale=256)
    identity = dict(config=config,kind=kind,steps=steps,interval=interval,version=2)
    path = out/'checkpoints'
    old = restore(path,identity)
    if warm and not old:
        net.load_state_dict(warm['model'])
        opt.load_state_dict(warm['optimizer'])
        for group in opt.param_groups:
            group['lr']=.001
    step = generation = stale = 0
    best = float('inf')
    best_step = best_generation = 0
    metrics = validate(net,batches,device)
    focus = None
    if old:
        for k,v in [('model',net),('optimizer',opt),('scheduler',sched),('scaler',scaler)]:
            v.load_state_dict(old[k])
        torch.set_rng_state(old['torch_rng'])
        random.setstate(old['python_rng'])
        if config['amp'] or device.startswith('cuda'):
            torch.cuda.set_rng_state(old['cuda_rng'])
        step,generation,stale,best,metrics,focus = (old[k] for k in
            ('step','generation','stale','best','metrics','focus'))
        if best<float('inf'):
            recovered = restore(path,identity,True)
            best,best_step = recovered['best'],recovered['step']
            best_generation = recovered.get('best_generation',0)
    batch,acc = config['batch_size'],config['accumulation']
    def snapshot():
        return dict(identity=identity,model=net.state_dict(),optimizer=opt.state_dict(),
            scheduler=sched.state_dict(),scaler=scaler.state_dict(),torch_rng=torch.get_rng_state(),
            cuda_rng=torch.cuda.get_rng_state() if device.startswith('cuda') else None,
            python_rng=random.getstate(),step=step,position=step*batch*acc,seed=seed,
            stage=stage,best_step=best_step,best_generation=best_generation,
            generation=generation,stale=stale,best=best,metrics=metrics,focus=focus)
    out.mkdir(exist_ok=True,parents=True)
    stage = 1
    it = None
    last = None
    start = time.monotonic()
    elapsed = read(out/'elapsed.json',0)
    def seconds():
        return elapsed+time.monotonic()-start
    print(kind,'start',step,metrics,flush=True)
    try:
        while step < steps and stale < 8 and seconds()<budget:
            guard.check()
            fraction = step/steps
            stage = [1,2,3,4,8][min(4,int(fraction*7))]
            key = stage,focus
            if key != last:
                ds = Scenes(root,'train',level=stage,focus=focus,seed=seed+int(warm is not None))
                it = iter(DataLoader(ds,batch_size=batch,num_workers=config['workers'],
                    sampler=range(step*batch*acc,steps*batch*acc),
                    pin_memory=device!='cpu',prefetch_factor=config['prefetch'] or None))
                last = key
            opt.zero_grad(set_to_none=True)
            stall = 0
            for _ in range(acc):
                tick = time.monotonic()
                x,t = next(it)
                stall += time.monotonic()-tick
                x,t = x.to(device,non_blocking=True),t.to(device,non_blocking=True)
                with torch.autocast('cuda',enabled=config['amp']):
                    y,_ = net(x,net.initial(len(x)).to(device))
                mse,env,delta,pan = loss_parts(x,y.float(),t)
                loss = (mse+.2*env+.1*delta+.1*pan)/acc
                if device=='cpu' and not torch.isfinite(loss):
                    raise FloatingPointError('invalid loss at step '+str(step))
                scaler.scale(loss).backward()
            scaler.unscale_(opt)
            norm = torch.nn.utils.clip_grad_norm_(net.parameters(),2.)
            if not torch.isfinite(norm) or not torch.isfinite(loss):
                raise FloatingPointError('invalid loss or gradients at step '+str(step))
            scaler.step(opt)
            scaler.update()
            sched.step()
            step += 1
            guard.progress(step,kind=kind,level=stage,load_seconds=stall,elapsed_s=seconds(),
                           validation=metrics,goal=steps)
            if step%interval==0 or step==steps or seconds()>=budget:
                metrics = validate(net,batches,device)
                errors = {k:v['error'] for k,v in metrics.items()}
                score = max(errors.values())+sum(errors.values())/len(errors)
                if not np.isfinite(score):
                    raise FloatingPointError('validation failed')
                if fraction>=.7:
                    focus = max((k for k in errors if k!='overlap'),key=errors.get)
                generation += 1
                if score<best:
                    best,stale = score,0
                    best_step = step
                    best_generation += 1
                    save(path,snapshot(),f'best-{best_generation%2}',guard)
                elif fraction>=.7:
                    stale += 1
                save(path,snapshot(),generation%3,guard)
                atomic(out/'elapsed.json',seconds())
                atomic(out/'last.json',dict(step=step,metrics=metrics,score=score,best=best))
                print(kind,step,score,flush=True)
    except Pause:
        if step and best<float('inf'):
            generation += 1
            save(path,snapshot(),generation%3,guard)
        raise
    finally:
        atomic(out/'elapsed.json',seconds())
    chosen = restore(path,identity,True)
    if chosen is None:
        raise RuntimeError('no candidate within budget')
    net.load_state_dict(chosen['model'])
    guard.reserve(16_000_000)
    guard.check()
    calibration = Scenes(root,'train',seed=7831)
    samples = torch.stack([torch.from_numpy(calibration[i][0]) for i in range(64)])
    bench = export(net,torch.cat([x for x,_ in batches.values()]),out,samples,guard)
    guard.check()
    report = dict(kind=kind,steps=step,best_step=chosen['step'],score=chosen['best'],
                  metrics=chosen['metrics'],parameters=sum(p.numel() for p in net.parameters()),
                  export=bench,elapsed=seconds(),manifest=config['manifest'])
    atomic(out/'report.json',report)
    return report,chosen


def run(root,production,smoke_kinds=KINDS):
    guard = Guard(root)
    guard.check()
    torch.set_num_threads(1)
    if production and (root/'holdout.used').exists():
        raise ValueError('holdout already opened, preserve evidence for independent review')
    if production:
        from production_readiness import require_qualified_production_route
        require_qualified_production_route()
    verify(root,guard)
    identity = digest(root/'manifest.jsonl')
    if production:
        config = read(root/'preflight.json',{})
        if (os.name!='nt' or config.get('manifest')!=identity or
                (root/'corpus.lock').read_text().strip()!=identity):
            raise ValueError('Windows preflight required')
        if config.get('representation')!=digest(root/'fixture-validation-12.json'):
            raise ValueError('missing or changed representation preflight')
        if config['ort_ms_p99']>2:
            raise ValueError('CPU preflight missed p99')
        torch.cuda.set_per_process_memory_fraction(6e9/torch.cuda.get_device_properties(0).total_memory)
        for split in ['train','validation','test']:
            if not {'effect','music','dialogue','environment'} <= Scenes(root,split).groups.keys():
                raise ValueError('missing eligible classes in '+split)
    else:
        config = dict(manifest=identity,device='cpu',batch_size=6,workers=0,
                      accumulation=1,prefetch=0,amp=False)
    batches = validation(root)
    base = root/('qualification' if production else 'balanced')
    for kind in KINDS if production else smoke_kinds:
        fit(root,base/kind,config,guard,kind,2000 if production else 200,batches,
            100 if production else 25,3600 if production else 600)
    if production:
        from evaluate import campaign
        return campaign(root,config,guard,batches,fit)
    return 0


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--production',action='store_true')
    parser.add_argument('--smoke-kind',choices=KINDS)
    args = parser.parse_args()
    try:
        sys.exit(run(args.root.resolve(),args.production,[args.smoke_kind] if args.smoke_kind else KINDS))
    except Pause as exc:
        print(exc)
        sys.exit(75)
    except torch.cuda.OutOfMemoryError as exc:
        atomic(args.root/'failure.json',dict(reason=str(exc),type='CUDA OOM',action='bounded supervisor retry'))
        raise SystemExit(1) from exc
    except (ValueError,FloatingPointError) as exc:
        atomic(args.root/'failure.json',dict(reason=str(exc)))
        raise SystemExit(2) from exc
