"""Bounded CPU mechanics measurements: untrained models, numeric input only.

No external acquisition, no audio files, no saved weights or product inference.
Optional eight-step algebraic gradient diagnostic has no semantic interpretation.
"""
import argparse
import json
import platform
import resource
import statistics
import time
from pathlib import Path

import torch

from causal_separator import Cascade, Direct, FRAME, FREQ, HOP, RATE, Stream, full_sequence


def pcm(length):
    generator=torch.Generator().manual_seed(20271230)
    value=(torch.rand(1,2,length,generator=generator)-.5)*.5
    value[0,0,0]=.1
    value[0,1,0]=-.1
    return value


def percentile(values, p):
    s=sorted(values)
    i=(len(s)-1)*p
    lo=int(i)
    return s[lo]+(s[min(lo+1,len(s)-1)]-s[lo])*(i-lo)


def stats(times):
    return {"count":len(times), "median_ms":statistics.median(times),
            "p95_ms":percentile(times,.95), "p99_ms":percentile(times,.99),
            "worst_ms":max(times)}


def memory():
    info={}
    try:
        for line in Path('/proc/self/status').read_text().splitlines():
            if line.startswith(('VmRSS:','VmHWM:')):
                name,amount,unit=line.split()
                if unit=='kB':
                    info[name.rstrip(':')+'_bytes']=int(amount)*1024
    except OSError:
        pass
    if platform.system()=='Linux':
        info['process_peak_rss_bytes']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
    return info


def streaming(model,x,chunk,warmup):
    stream=Stream(model)
    times=[]
    count=0
    emitted=0
    max_state=0
    total=0.0
    cpu_total=0.0
    deadline_exceeded=0
    for offset in range(0,x.shape[-1],chunk):
        cpu0=time.process_time_ns()
        a=time.perf_counter_ns()
        block=stream.push(x[...,offset:offset+chunk])
        elapsed=(time.perf_counter_ns()-a)/1e6
        cpu_elapsed=(time.process_time_ns()-cpu0)/1e6
        assert block.start==emitted
        emitted+=block.samples.shape[-1]
        max_state=max(max_state,stream.analysis.numel()*stream.analysis.element_size()
                      +stream.ola.numel()*stream.ola.element_size()
                      +stream.den.numel()*stream.den.element_size()
                      +stream.window.numel()*stream.window.element_size()
                      +_state_bytes(stream.states))
        if offset>=warmup:
            times.append(elapsed)
            total+=elapsed
            cpu_total+=cpu_elapsed
            actual=min(chunk,x.shape[-1]-offset)
            deadline_exceeded+=elapsed>1000*actual/RATE
            count+=actual
    t0=time.perf_counter_ns()
    block=stream.flush()
    flush=(time.perf_counter_ns()-t0)/1e6
    assert block.start==emitted and emitted+block.samples.shape[-1]==x.shape[-1]
    return {**stats(times),"input_chunk_samples":chunk,"input_samples_timed":count,
            "elapsed_timed_cpu_wall_ms":total,"process_cpu_ms":cpu_total,
            "one_core_equivalent_realtime_utilization":cpu_total/(1000*count/RATE),
            "calls_exceed_input_period":int(deadline_exceeded),
            "real_time_factor":total/(1000*count/RATE),
            "input_samples_per_second":count/(total/1000),
            "flush_ms_excluded":flush,"max_explicit_persistent_tensor_bytes":max_state,
            "memory_after":memory()}


def _state_bytes(states):
    if isinstance(states,(tuple,list)):
        return sum(_state_bytes(s) for s in states)
    if isinstance(states,torch.Tensor):
        return states.numel()*states.element_size()
    return 0


def matrix_mac_estimate(hidden,roles):
    # Approximate linear and GRU matrix multiply accumulation count for
    # one hop / batch 1; excludes biases, gates, nonlinearities, FFT/OLA,
    # feature packing, framework overhead and elementwise mask operations.
    return 4*FREQ*hidden+6*hidden*hidden+hidden*roles*2*FREQ


def diagnostic(model):
    x=pcm(1021)
    # Numerical target fractions differ across stereo lanes, not semantic
    # sources. Explicitly use the same small fixed tensor for all eight steps.
    ratios=x.new_tensor([[.65,.12],[.15,.3],[.2,.58]])
    target=x[:,None]*ratios[None,:,:,None]
    optimizer=torch.optim.Adam(model.parameters(),lr=.005)
    losses=[]
    for _ in range(8):
        optimizer.zero_grad()
        pred=full_sequence(model,x)
        loss=(pred-target).square().mean()
        loss.backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all()
                   for p in model.parameters())
        losses.append(float(loss.detach()))
        optimizer.step()
    with torch.no_grad():
        final=float((full_sequence(model,x)-target).square().mean())
    return {"updates":8,"fixed_algebraic_tensor_frames":x.shape[-1],
            "objective":"same-example stereo partition MSE; no semantic supervision",
            "loss_before_each_update":losses,"loss_after_final_update":final}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--threads',type=int,choices=(1,2,4),default=1,help='Bounded intra-op CPU threads')
    ap.add_argument('--diagnostic-steps',action='store_true',
                    help='Run exactly eight controlled algebraic updates per candidate; no weights saved')
    args=ap.parse_args()
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    hidden=16
    length=RATE*2
    warmup=HOP*32
    x=pcm(length)
    results={}
    baseline=memory()
    for family in (Cascade,Direct):
        torch.manual_seed(2027)
        model=family(hidden).eval()
        parameter_count=sum(p.numel() for p in model.parameters())
        memory_before_model_run=memory()
        mac=(2*matrix_mac_estimate(hidden,1) if family==Cascade
             else matrix_mac_estimate(hidden,3))
        # Warm framework FFT kernels before measured runs, not model state.
        with torch.no_grad():
            full_sequence(model,x[...,:2048])
        per_hop=streaming(model,x,HOP,warmup)
        chunks=streaming(model,x,240,warmup)
        durations=[]
        with torch.no_grad():
            for _ in range(5):
                a=time.perf_counter_ns();full_sequence(model,x)
                durations.append((time.perf_counter_ns()-a)/1e6)
        result={"parameters":parameter_count,
                "parameter_storage_bytes":sum(p.numel()*p.element_size() for p in model.parameters()),
                "estimated_matrix_macs_per_hop":mac,
                "estimated_matrix_macs_per_second":mac*RATE/HOP,
                "per_hop_streaming":per_hop,
                "renderer_sized_chunk_streaming":chunks,
                "batched_full_sequence":{**stats(durations),
                   "median_real_time_factor":statistics.median(durations)/2000},
                "memory_before_model_run":memory_before_model_run,"memory_after":memory()}
        if args.diagnostic_steps:
            result["optional_mechanics_updates"]=diagnostic(model)
        results[family.__name__]=result
    print(json.dumps({"scope":"untrained CPU mechanics only; no representative DnR or semantic qualification",
                      "torch_version":torch.__version__,"platform":platform.platform(),
                      "machine":platform.machine(),"threads":torch.get_num_threads(),
                      "interop_threads":torch.get_num_interop_threads(),
                      "frame":FRAME,"hop":HOP,"rate":RATE,
                      "mechanical_lookahead_samples":[FRAME-HOP,FRAME-1],
                      "input_duration_seconds":length/RATE,"pre_model_process_memory":baseline,
                      "memory_note":"whole process RSS inc. torch runtime and previous tests; explicit state tensor count excludes allocator, framework and temporary activations",
                      "results":results},indent=2))


if __name__=='__main__':
    main()
