"""Dev-only offline FX core comparator. Requires reviewed local TIGER source."""
import argparse
import contextlib
import sys
import json
import time
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import torch
from safetensors.torch import load
from train_preliminary import load_bank, mixture, evaluate_row, sha
from curriculum import decision


@torch.inference_mode()
def main(args):
    from tiger_dnr import TIGERDNR
    torch.set_num_threads(1)
    data=args.weights.read_bytes()
    if sha(data)!='dd1c696e72f6adea0085ef1af640882a8260519ad666422835e387a5b4abdd2a':
        raise ValueError('TIGER-DnR checkpoint mismatch')
    with contextlib.redirect_stdout(sys.stderr):
        model=TIGERDNR().eval()
    model.load_state_dict(load(data),strict=True)
    raw=args.manifest.read_bytes()
    bank,_=load_bank(args.root,raw,('val',))
    rows=[]
    elapsed=0
    for i in range(36):
        x,y,meta=mixture(bank,'val','isolated',i,17021,replay=False,
                         channel_mode='controlled_stereo')
        start=time.perf_counter()
        inputs=resample_poly(x,147,160,axis=-1)
        # Released effect model index 1. The wrapper's long-context overlap
        # is deliberately excluded: evaluate only the same short PCM crops.
        fx=model.effect(torch.from_numpy(np.ascontiguousarray(inputs)))[:,1]
        out=np.zeros_like(y)
        out[2]=resample_poly(fx.numpy(),160,147,axis=-1)[:,:x.shape[-1]]
        elapsed+=time.perf_counter()-start
        rows.append(evaluate_row(out,y,x,meta))
    print(json.dumps(dict(scope='TIGER-DnR offline effect core only, channels independent',
                          manifest=sha(raw),weights=sha(data),seconds=elapsed,
                          examples=len(rows),gate=decision('isolated',{'isolated':dict(rows=rows)})),
                     indent=2,allow_nan=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('root','manifest','weights'):
        parser.add_argument(key,type=Path)
    main(parser.parse_args())
