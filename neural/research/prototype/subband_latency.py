"""Single-thread paced 48kHz inference probe, no device or transport."""
import json
import resource
import time
import numpy as np
import torch
from subband import Separator


def stats(values):
    return dict(zip(('median','p95','p99','max'),np.percentile(values,[50,95,99,100]).tolist()))


@torch.inference_mode()
def probe(size, count=1000):
    torch.manual_seed(17021)
    model=Separator().eval()
    hop=size//4
    window=torch.hann_window(size).sqrt()
    pcm=torch.randn(1,2,size+count*hop)*.01
    states=None
    ola=torch.zeros(1,3,2,size)
    timings=[]
    first=None
    period=hop/48000
    cpu=time.process_time()
    start=time.perf_counter()
    for i in range(count):
        due=start+i*period
        time.sleep(max(0,due-time.perf_counter()))
        a=time.perf_counter()
        z=torch.fft.rfft(pcm[...,i*hop:i*hop+size]*window)[:,None]
        s1,s2=states or (None,None)
        b=time.perf_counter()
        dx,s1=model.dialogue(z,s1)
        residual=z-dx[:,:,0]
        c=time.perf_counter()
        mx,s2=model.music(residual,s2)
        states=s1,s2
        out=torch.cat([dx,mx,(residual-mx[:,:,0]).unsqueeze(2)],2)
        d=time.perf_counter()
        ola+=torch.fft.irfft(out[:,0])*window
        block=ola[...,:hop]/2
        ola=torch.nn.functional.pad(ola[...,hop:],(0,hop))
        end=time.perf_counter()
        if i==3:
            first=(end-start+period)*1000
        timings.append([a-due,c-b,d-c,end-a,end-due])
    m=np.asarray(timings)*1000
    return dict(window=size,hop=hop,lookahead_samples=size-1,first_ms=first,
                count=count,cpu_seconds=time.process_time()-cpu,
                max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                misses=int((m[:,4]>period*1000).sum()),compute_rtf=m[:,3].mean()/(period*1000),
                ms={name:stats(v) for name,v in zip(('wake_lag','n1','n2','compute','completion'),m.T)})


if __name__=='__main__':
    torch.set_num_threads(1)
    print(json.dumps([probe(n) for n in (512,1024,2048)],indent=2))
