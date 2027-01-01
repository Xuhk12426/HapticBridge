"""One-thread actual-local-source N1 streaming benchmark; no training or deployment."""
import argparse
import hashlib
import io
import json
import multiprocessing as mp
import os
from pathlib import Path
import resource
import time

import numpy as np
import torch
from causal_separator import Stream,full_sequence,MAX_LOOKAHEAD_SAMPLES,HOP,FRAME
from n1_n2_poc import SoloStage
from subband import Head
from traced_hop import TracedHop
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig,canonical,digest

PARENT_SHA='71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8'
CHUNK=240
RATE=48000
PERIOD_NS=5_000_000

def stats_ns(values):
    x=np.asarray(values,dtype=np.float64)/1e6
    return dict(count=len(x),min_ms=float(x.min()),median_ms=float(np.median(x)),
                p95_ms=float(np.quantile(x,.95)),p99_ms=float(np.quantile(x,.99)),
                max_ms=float(x.max()),mean_ms=float(x.mean()),over_5ms=int((x>5).sum()))

def run(model,x,reference,*,paced=False):
    stream=Stream(model);records=[];parts=[];received=emitted=0
    t0=time.perf_counter_ns()
    for i,start in enumerate(range(0,x.shape[-1],CHUNK)):
        due=t0+i*PERIOD_NS
        if paced:
            remain=due-time.perf_counter_ns()
            if remain>0: time.sleep(remain/1e9)
        t=time.perf_counter_ns()
        b=stream.push(x[...,start:start+CHUNK]); end=time.perf_counter_ns()
        received+=x[...,start:start+CHUNK].shape[-1]
        n=b.samples.shape[-1]
        assert b.start==emitted
        if n: parts.append(b.samples)
        emitted+=n
        records.append(dict(index=i,input_end=received,output_start=b.start,output_samples=n,
            elapsed_ns=end-t,start_offset_ns=t-t0,end_offset_ns=end-t0,
            scheduled_ns=i*PERIOD_NS,algorithmic_ahead_latest=received-emitted if n else None,
            algorithmic_ahead_oldest=received-b.start if n else None))
    t=time.perf_counter_ns();b=stream.flush();flush_ns=time.perf_counter_ns()-t
    assert b.start==emitted
    parts.append(b.samples); y=torch.cat(parts,-1)
    assert y.shape==reference.shape
    err=(reference-y).abs().max().item()
    assert err<3e-5,err
    summary=dict(max_abs_error=err,flush_ns=flush_ns,service=stats_ns([r['elapsed_ns'] for r in records]),
        throughput_audio_over_service=sum(min(CHUNK,x.shape[-1]-r['index']*CHUNK) for r in records)
            /RATE/(sum(r['elapsed_ns'] for r in records)/1e9),
        recorded_algorithmic_oldest_ms=max(r['algorithmic_ahead_oldest'] or 0 for r in records)/RATE*1000,
        recorded_algorithmic_latest_ms=max(r['algorithmic_ahead_latest'] or 0 for r in records)/RATE*1000,
        pop_records=records)
    if paced:
        summary.update(arrival_lateness=stats_ns([max(0,r['start_offset_ns']-r['scheduled_ns']) for r in records]),
            completion_from_due=stats_ns([r['end_offset_ns']-r['scheduled_ns'] for r in records]),
            completed_past_next_due=sum(r['end_offset_ns']>r['scheduled_ns']+PERIOD_NS for r in records))
    return summary

def echo(conn,n):
    # Explicit loopback byte transport overhead, NOT production adapter/IPC.
    for _ in range(n):
        data=conn.recv_bytes(); assert len(data)==CHUNK*2*4
        conn.send_bytes(data)
    conn.close()

def loopback(x):
    ctx=mp.get_context('spawn');a,b=ctx.Pipe()
    n=80
    p=ctx.Process(target=echo,args=(b,n+1));p.start();b.close()
    raw=x[0,:,:CHUNK].contiguous().numpy().tobytes()
    a.send_bytes(raw);assert a.recv_bytes()==raw # warm process start
    costs=[]
    for _ in range(n):
        t=time.perf_counter_ns();a.send_bytes(raw);got=a.recv_bytes();costs.append(time.perf_counter_ns()-t)
        assert got==raw
    a.close();p.join(10);assert p.exitcode==0
    return stats_ns(costs)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index',type=Path,action='append',required=True)
    p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    raw=a.checkpoint.read_bytes();assert hashlib.sha256(raw).hexdigest()==PARENT_SHA
    state=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True)
    assert state['global_step']==720
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    head.load_state_dict(state['model'],strict=True)
    model=SoloStage(head,'n1').eval()
    bank=SourceBank.from_indexes(a.index)
    s=OnDemandGenerator(bank,seed=17021,config=GeneratorConfig(context_seconds=(.64,.64),
        score_seconds=(1.5,1.5))).sample(2,'train',2,roles=('speech','effects'))
    x=torch.from_numpy(s.mixture.copy()[None]);assert x.shape[-1]%CHUNK==0
    with torch.inference_mode():
        t=time.perf_counter_ns();full=full_sequence(model,x);full_ns=time.perf_counter_ns()-t
        t=time.perf_counter_ns();traced=TracedHop(model).eval();compile_ns=time.perf_counter_ns()-t
        # Short untimed same actual-source session warms both graphs; discard
        # state before timed run, not the real source context/callback startup.
        for m in (model,traced):
            st=Stream(m)
            for i in range(16): st.push(x[...,i*CHUNK:(i+1)*CHUNK])
            st.flush()
        eager=run(model,x,full)
        compiled=run(traced,x,full)
        paced=run(traced,x,full,paced=True)
        for first,other in zip(eager['pop_records'],compiled['pop_records']):
            assert (first['output_start'],first['output_samples'])==(other['output_start'],other['output_samples'])
    receipt=dict(scope='actual train-source N1 only, CPU research stream; no actual renderer/provider, N2/N3, Windows IPC or physical qualification',
        checkpoint_sha256=PARENT_SHA,checkpoint_global_step=720,model_params=sum(k.numel() for k in head.parameters()),
        torch_version=str(torch.__version__),cpu_threads=1,cgroup_cpu=Path('/proc/self/cgroup').read_text().strip(),cpu_affinity_count=len(os.sched_getaffinity(0)),
        source_indexes=bank.indexes,sample=s.metadata,audio_seconds=x.shape[-1]/RATE,
        scheduled_period_ms=PERIOD_NS/1e6,wola_max_lookahead_samples=MAX_LOOKAHEAD_SAMPLES,
        wola_max_lookahead_ms=MAX_LOOKAHEAD_SAMPLES/RATE*1000,stft_hop=HOP,stft_frame=FRAME,
        full_sequence_ns=full_ns,compile_ns=compile_ns,eager=eager,traced=compiled,paced_traced=paced,
        loopback_ipc=loopback(x),process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    with a.receipt.open('xb') as f:f.write(canonical(receipt))
    print('Receipt',digest(a.receipt.read_bytes()))
    for k in ('eager','traced','paced_traced'):
        print(k, receipt[k]['service'],receipt[k]['max_abs_error'],receipt[k].get('completed_past_next_due'))
    print('IPC loopback',receipt['loopback_ipc'])
if __name__=='__main__': main()
