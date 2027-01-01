"""Counterbalanced actual-source T1 versus available T1/T2 CPU research audit."""
import argparse
import hashlib
import io
from pathlib import Path
import time
import resource

import torch
from causal_separator import Stream,full_sequence,FRAME,HOP,MAX_LOOKAHEAD_SAMPLES
from n1_n2_poc import SoloStage
from subband import Head
from traced_hop import TracedHop
from traced_available_hops import TracedAvailableHops,AvailableHopStream
from audit_actual_streaming import PARENT_SHA,CHUNK,RATE,stats_ns
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig,canonical,digest

def run_pair(a,b,x,reference):
    samples={m:[] for m in ('t1','available')}
    metrics={m:[] for m in samples}
    offsets={m:0 for m in samples}
    streams={'t1':a,'available':b}
    pair_max=0.
    for i,start in enumerate(range(0,x.shape[-1],CHUNK)):
        wave=x[...,start:start+CHUNK]
        out={}
        # Counterbalance current callback order, not separate cores or jobs.
        order=('t1','available') if i%2==0 else ('available','t1')
        for name in order:
            t=time.perf_counter_ns();y=streams[name].push(wave);elapsed=time.perf_counter_ns()-t
            assert y.start==offsets[name]
            offsets[name]+=y.samples.shape[-1]
            samples[name].append(y.samples)
            metrics[name].append(elapsed)
            out[name]=y
        assert (out['t1'].start,out['t1'].samples.shape)==(out['available'].start,out['available'].samples.shape)
        if out['t1'].samples.numel():
            pair_max=max(pair_max,(out['t1'].samples-out['available'].samples).abs().max().item())
    errors={}
    flush={}
    for name in streams:
        t=time.perf_counter_ns();y=streams[name].flush();flush[name]=time.perf_counter_ns()-t
        assert y.start==offsets[name]
        samples[name].append(y.samples)
        complete=torch.cat(samples[name],-1)
        assert complete.shape==reference.shape
        errors[name]=(complete-reference).abs().max().item()
        assert errors[name]<3e-5
    assert pair_max<3e-5
    return dict(max_full_sequence_error=errors,max_live_pair_error=pair_max,flush_ns=flush,
        service={m:stats_ns(v) for m,v in metrics.items()},per_callback_service_ns=metrics,
        available_calls=b.calls,max_analysis_samples=b.max_analysis_samples,
        old_input_buffer_bound_samples=FRAME-1,new_input_staging_bound_samples=FRAME+HOP,
        full_recorded_audio_seconds=x.shape[-1]/RATE)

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
    sample=OnDemandGenerator(bank,seed=17021,config=GeneratorConfig(context_seconds=(.64,.64),
        score_seconds=(1.5,1.5))).sample(2,'train',2,roles=('speech','effects'))
    x=torch.from_numpy(sample.mixture.copy()[None])
    with torch.inference_mode():
        full=full_sequence(model,x)
        t=time.perf_counter_ns();graph1=TracedHop(model).eval();compile1=time.perf_counter_ns()-t
        t=time.perf_counter_ns();graph2=TracedAvailableHops(model).eval();compile2=time.perf_counter_ns()-t
        streams=[Stream(graph1),AvailableHopStream(graph2)]
        for st in streams:
            for i in range(16): st.push(x[...,i*CHUNK:(i+1)*CHUNK])
            st.flush();st.reset()
        measured=run_pair(*streams,x,full)
    receipt=dict(scope='actual train-only N1 T1/T2 counterbalanced callback service, not paced or production',
        checkpoint_sha256=PARENT_SHA,torch=str(torch.__version__),stream_rate=RATE,renderer_samples=CHUNK,
        wola_lookahead_samples=MAX_LOOKAHEAD_SAMPLES,source_indexes=bank.indexes,sample=sample.metadata,
        compile_ns={'t1':compile1,'available':compile2},process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        measured=measured)
    with a.receipt.open('xb') as f:f.write(canonical(receipt))
    print('Receipt',digest(a.receipt.read_bytes()),'metrics',measured['service'],'calls',measured['available_calls'],
          'max error',measured['max_full_sequence_error'],measured['max_live_pair_error'])
if __name__=='__main__': main()
