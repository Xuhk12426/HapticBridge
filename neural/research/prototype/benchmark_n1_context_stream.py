"""Measured single-thread actual context-head streaming on frozen train PCM.

No real-time claim: offline block service/renderer IPC, fixed causal
lookahead separate. Run each variant in its own process, no concurrent work.
"""
import argparse
from pathlib import Path
import resource
import subprocess
import time
import tempfile
import gc
import statistics
import numpy as np
import torch

from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest
from train_n1_moderate_diversity import source_manifest
from n1_moderate_renderer import verify_descendant
from n1_context_renderer import load_final
from train_n1_context_branch import extended
from train_preliminary import decode,renderer_identity
from causal_separator import Stream,pcm16_checked,MAX_LOOKAHEAD_SAMPLES
from n1_n2_poc import SoloStage
from digital_replay import Renderer


def stat(v):
    a=np.asarray(v,dtype=np.float64)
    return {'n':len(v),'p50_ms':float(np.quantile(a,.5)),'p95_ms':float(np.quantile(a,.95)),
        'p99_ms':float(np.quantile(a,.99)),'max_ms':float(a.max()),'over_5ms':int((a>5).sum())}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('moderate-preflight','moderate-parent','context-preflight','new-root','new-manifest','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('moderate-preflight-sha256','moderate-parent-sha256','context-preflight-sha256','new-manifest-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    p.add_argument('--variant',choices=('parent','d1','d16'),required=True);p.add_argument('--candidate',type=Path);p.add_argument('--candidate-sha256')
    p.add_argument('--threads',type=int,choices=(1,4),default=1)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh benchmark output')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    pf=unique_json(exact_bytes(a.moderate_preflight,expected_sha=a.moderate_preflight_sha256))
    ready=unique_json(exact_bytes(a.context_preflight,expected_sha=a.context_preflight_sha256))
    parent,_=verify_descendant(a.moderate_parent,a.moderate_parent_sha256,pf,a.moderate_preflight_sha256,'diverse')
    if a.variant=='parent':h=parent;sha=a.moderate_parent_sha256
    else:h,r=load_final(a.candidate,a.candidate_sha256,ready,a.context_preflight_sha256,int(a.variant[1:]));sha=a.candidate_sha256
    c=ready['plan']['new_fixed'][0];ids={c[k]['id'] for k in ('primary','donor')};bank={}
    for row in source_manifest(exact_bytes(a.new_manifest,expected_sha=a.new_manifest_sha256)):
        if row['id'] not in ids:continue
        w,rc=decode(a.new_root,row)
        if rc!=pf['decoded_train_receipts'][row['id']]:raise ValueError('Exact benchmark source changed')
        bank[row['id']]=(row,w)
    q=extended(bank,c)
    if digest(q.tobytes())!=c['long_target_sha256']:raise ValueError('Benchmark case mismatch')
    x=torch.from_numpy(q.sum(0)[None]);s=SoloStage(h.eval(),'n1')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if renderer_identity(renderer)!=pf['config']['renderer_identity']:raise ValueError('Renderer identity mismatch')
    del parent;gc.collect();rss_before=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    times=[];renderer_times=[];invalid=0;out_count=0;flush_times=[]
    with torch.inference_mode(),subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        # One warm epoch then five measured epochs; each genuine chronological
        # input reset, no padding/repeat hidden as an acoustic source.
        for epoch in range(6):
            stream=Stream(s);offset=0;pending=torch.empty(1,2,0);r_first=True
            def render(r):
                nonlocal pending,r_first,out_count,invalid
                v=r.samples[:,1]
                pending=torch.cat((pending,v),-1)
                while pending.shape[-1]>=240:
                    block=pending[:,:,:240];pending=pending[:,:,240:]
                    if bool((block<-1).any() or (block>32767/32768).any() or not torch.isfinite(block).all()):
                        invalid+=1;continue
                    pcm=pcm16_checked(block)[0].T.contiguous().numpy().astype('<i2').tobytes()
                    t=time.perf_counter_ns();pipe.exchange(pcm,r_first);end=time.perf_counter_ns()
                    r_first=False
                    if epoch:renderer_times.append((end-t)*1e-6);out_count+=1
            for i in range(0,x.shape[-1],240):
                t=time.perf_counter_ns();r=stream.push(x[...,i:i+240]);end=time.perf_counter_ns()
                if r.start!=offset:raise ValueError('Stream indexing mismatch')
                offset+=r.samples.shape[-1]
                if epoch:times.append((end-t)*1e-6)
                render(r)
            t=time.perf_counter_ns();r=stream.flush();end=time.perf_counter_ns()
            if r.start!=offset or offset+r.samples.shape[-1]!=x.shape[-1]:raise ValueError('Flush indexing mismatch')
            if epoch:flush_times.append((end-t)*1e-6)
            render(r)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Renderer pipe failed')
    rss_after=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report={'scope':'actual frozen training PCM, offline service time and reference IPC; not physical output or paced deadline proof',
        'variant':a.variant,'checkpoint_sha256':sha,'input_target_sha256':c['long_target_sha256'],'threads':a.threads,
        'architecture_parameters':sum(p.numel() for p in h.parameters()),'sample_rate':48000,'block':240,'measured_epochs':5,
        'model_service':stat(times),'reference_ipc':stat(renderer_times),'flush':stat(flush_times),
        'renderer_output_blocks':out_count,'invalid_pcm_blocks_including_warmup':invalid,
        'fixed_lookahead_samples':MAX_LOOKAHEAD_SAMPLES,'fixed_lookahead_ms':MAX_LOOKAHEAD_SAMPLES/48,
        'process_max_rss_kib_before_benchmark':rss_before,'process_max_rss_kib_after_benchmark':rss_after,
        'test_audio_accessed':0,'optimizer_updates':0,'renderer':renderer_identity(renderer)}
    with a.output.open('xb') as f:f.write(canonical(report))

if __name__=='__main__':main()
