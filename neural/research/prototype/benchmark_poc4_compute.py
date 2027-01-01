"""Numerical CPU throughput only; never retains model or scores learning."""
import argparse, json, os, resource, time
import torch
import numpy as np
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_n1_n2_binary import objective, spectrum
from n1_n2_poc import TwoStageCascade
from train_preliminary import SPAN
p=argparse.ArgumentParser();p.add_argument('--variant',choices=['baseline','multiscale'],required=True);p.add_argument('--threads',type=int,required=True);p.add_argument('--micro',type=int,choices=[2,4],default=2);p.add_argument('--steps',type=int,default=4);a=p.parse_args()
torch.set_num_threads(a.threads); torch.set_num_interop_threads(1); torch.use_deterministic_algorithms(True); torch.manual_seed(1042)
# Pure random numerical tensor for throughput; neither music nor training evidence.
wave=np.random.default_rng(1042).normal(0,0.025,size=(4,2,SPAN)).astype(np.float32)
z=torch.cat([spectrum(x) for x in wave],dim=0); labels=[0,1,0,1]
model=TwoStageCascade(48 if a.variant=='baseline' else 40,multiscale=a.variant=='multiscale',frequency_layout='ordered')
opts=[torch.optim.Adam(head.parameters(),lr=.001) for head in (model.n1,model.n2)]
def step():
    for head,opt in zip((model.n1,model.n2),opts):
        opt.zero_grad(set_to_none=True)
        for j in range(0,4,a.micro):
            loss=objective(head,z[j:j+a.micro],labels[j:j+a.micro])*(a.micro/4)
            loss.backward()
        torch.nn.utils.clip_grad_norm_(head.parameters(),5,error_if_nonfinite=True);opt.step()
step(); wall=time.perf_counter();cpu=time.process_time();dur=[]
for _ in range(a.steps):
    t=time.perf_counter();step();dur.append(time.perf_counter()-t)
elapsed=time.perf_counter()-wall
print(json.dumps(dict(variant=a.variant,threads=a.threads,interop=1,microbatch=a.micro,batch=4,paired_updates=a.steps,spectrum_shape=list(z.shape),params_per_head=sum(x.numel() for x in model.n1.parameters()),torch=torch.__version__,elapsed_s=elapsed,paired_updates_per_s=a.steps/elapsed,cpu_seconds_per_wall_s=(time.process_time()-cpu)/elapsed,per_update_s=dur,peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,fixture='deterministic numeric only; no persisted model or learned-quality score')),flush=True)
