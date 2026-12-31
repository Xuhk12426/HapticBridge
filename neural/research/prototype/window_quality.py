"""Matched trained quality comparison across analysis windows."""
import argparse, json, time
from pathlib import Path

import torch
from scaled_capacity import load_bank, samples, one_arm, sha


def run(root, manifest, output, steps):
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True);torch.manual_seed(17021)
    raw=manifest.read_bytes();bank,_=load_bank(root,raw,decode_splits=('train','val'))
    train=samples(bank,'train',17021,12);val=samples(bank,'val',17021,9)
    arms=[];start=time.perf_counter()
    for frame in (512,1024,2048):
        arms.append(one_arm(f'signed-width48-frame{frame}',48,True,
                            train,val,steps,.001,frame))
    result={'scope':'matched trained-window diagnostic; independent validation crops; no representative DnR claim',
            'manifest_sha256':sha(raw),'seed':17021,'steps_per_window':steps,
            'train_examples':len(train),'heldout_examples':len(val),
            'arms':arms,'total_seconds':round(time.perf_counter()-start,3)}
    data=json.dumps(result,indent=2,allow_nan=False)+'\n'
    if output.exists():raise FileExistsError(output)
    output.write_text(data)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path)
    p.add_argument('manifest',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--steps',type=int,default=100)
    a=p.parse_args();print(json.dumps(run(a.root,a.manifest,a.output,a.steps),indent=2,allow_nan=False))
