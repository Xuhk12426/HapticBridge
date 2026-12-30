"""Private nonmusical numerical PCM16 compatibility fixtures for actual NeuralLab.

No audio playback, external acquisition, model weight persistence or learned
quality claim. Writes only explicitly requested NEW directory; never commit
the generated arrays. Inputs are controlled signed noise bursts, not music.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

import torch

from causal_separator import Cascade, Direct, Stream, full_sequence, pcm16_checked

RATE=48000
BLOCK=240
LENGTH=BLOCK*240  # 1.2 seconds, 240 fixed existing renderer blocks
EVENTS=((4800,7200,.13,0.),(16800,4800,0.,.11),
        (26400,2400,.0012,0.),(36000,7200,.08,-.04))


def fixture():
    g=torch.Generator().manual_seed(5227)
    pcm=torch.zeros(1,2,LENGTH)
    for start,dur,left,right in EVENTS:
        # Signed deterministic broadband nonmusical bursts, identical
        # temporal waveform applied to known channel strengths/polarities.
        # No musical tones and no generated source identity labels.
        noise=2*torch.rand(dur,generator=g)-1
        ramp=torch.arange(dur,dtype=pcm.dtype)
        envelope=torch.minimum(torch.minimum(ramp/80,(dur-1-ramp)/240),torch.ones_like(ramp))
        effect=noise*envelope
        pcm[0,0,start:start+dur]=left*effect
        pcm[0,1,start:start+dur]=right*effect
    return pcm16_checked(pcm)


def store(path,tensor):
    import numpy as np
    assert tensor.shape==(1,2,LENGTH) and tensor.dtype==torch.int16
    # Bypass no renderer code; raw numeric format is the existing NeuralLab
    # reference input (little-endian interleaved signed PCM16).
    b=tensor[0].transpose(0,1).contiguous().numpy().astype('<i2',copy=False).tobytes()
    assert len(b)==LENGTH*4
    path.write_bytes(b)
    return hashlib.sha256(b).hexdigest()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private_new_dir',type=Path)
    args=ap.parse_args()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    args.private_new_dir.mkdir(mode=0o700,parents=False,exist_ok=False)
    source=fixture()
    x=source.float()/32768
    hashes={}
    elapsed={}
    for name,data in [('baseline',source),('silence',torch.zeros_like(source))]:
        hashes[name]=store(args.private_new_dir/(name+'.pcm'),data)
    class IdentityOracle(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.anchor=torch.nn.Parameter(torch.tensor(0.0))
        def forward(self,spectrum,state=None):
            zero=torch.zeros_like(spectrum)
            return torch.stack((zero,zero,spectrum),2),state

    for family in (IdentityOracle,Cascade,Direct):
        torch.manual_seed(2027)
        model=(family() if family==IdentityOracle else family(16)).eval()
        stream=Stream(model)
        received=0
        rendered_count=0
        parts=[]
        pending=x.new_empty(1,2,0)
        start=time.perf_counter_ns()
        for offset in range(0,LENGTH,BLOCK):
            result=stream.push(x[...,offset:offset+BLOCK])
            assert result.start==received
            received+=result.samples.shape[-1]
            pending=torch.cat((pending,result.samples[:,2]),-1)
            while pending.shape[-1]>=BLOCK:
                parts.append(pcm16_checked(pending[...,:BLOCK]))
                rendered_count+=BLOCK
                pending=pending[...,BLOCK:]
        result=stream.flush()
        assert result.start==received
        received+=result.samples.shape[-1]
        pending=torch.cat((pending,result.samples[:,2]),-1)
        while pending.shape[-1]>=BLOCK:
            parts.append(pcm16_checked(pending[...,:BLOCK]))
            rendered_count+=BLOCK
            pending=pending[...,BLOCK:]
        assert received==rendered_count==LENGTH and pending.shape[-1]==0
        quantized=torch.cat(parts,-1)
        elapsed[family.__name__]=int(time.perf_counter_ns()-start)/1e6
        with torch.no_grad():
            unchunked=pcm16_checked(full_sequence(model,x)[:,2])
        error=int((unchunked.int()-quantized.int()).abs().max())
        assert error<=1
        name='identity' if family==IdentityOracle else family.__name__
        if family==IdentityOracle:
            assert torch.equal(quantized,source)
        hashes[name]=store(args.private_new_dir/(name+'.pcm'),quantized)
        elapsed[family.__name__+'_batch_parity_max_pcm16_lsb']=error
    receipt={"scope":"nonmusical numerical reference fixture; untrained, no source quality or physical test",
             "rate":RATE,"block_frames":BLOCK,"frames":LENGTH,
             "each_file_bytes":LENGTH*4,"events":[{"start_frame":a,"duration":b,
             "left_gain":c,"right_gain":d} for a,b,c,d in EVENTS],
             "alignment":"all output starts sample 0 after timestamp-compensated stream flush; real buffering delay separately reported",
             "sha256":hashes,"stream_plus_checked_pcm16_wall_ms":elapsed,
             "torch_version":torch.__version__}
    (args.private_new_dir/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':
    main()
