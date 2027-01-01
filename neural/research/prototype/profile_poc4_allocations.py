"""Actual frozen checkpoint native CPU allocation sample (not latency timing)."""
import argparse
import json
from pathlib import Path
import resource
import torch
from causal_separator import Stream
from stream_model import load_stream_model, VARIANTS
from traced_hop import checked_graph


def sample(model, blocks, traced):
    if traced:
        model, error = checked_graph(model)
    else:
        error = None
    stream=Stream(model)
    with torch.inference_mode():
        for x in blocks[:8]:stream.push(x[None])
        with torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CPU],profile_memory=True) as prof:
            for x in blocks[8:]:stream.push(x[None])
    events=prof.events()
    positives=sum(max(0,int(e.self_cpu_memory_usage)) for e in events)
    negatives=sum(min(0,int(e.self_cpu_memory_usage)) for e in events)
    counts={}
    for e in events:
        cost=max(0,int(e.self_cpu_memory_usage))
        if cost:counts[e.name]=counts.get(e.name,0)+cost
    return {'traced':traced,'graph_max_error':error,'blocks':len(blocks)-8,
            'positive_self_cpu_allocation_bytes_sum':positives,
            'negative_self_cpu_allocation_bytes_sum':negatives,
            'events_with_positive_self_allocation':sum(e.self_cpu_memory_usage>0 for e in events),
            'top_positive_self_allocation_ops':sorted(counts.items(),key=lambda x:x[1],reverse=True)[:10],
            'process_peak_rss_mib_including_profiler':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path)
    p.add_argument('--variant',choices=VARIANTS[1:],required=True);p.add_argument('--checkpoint-sha256',required=True)
    a=p.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1)
    model,digest=load_stream_model(a.folder,a.variant,a.checkpoint_sha256)
    blocks=torch.randn(24,2,240,generator=torch.Generator().manual_seed(81))*.01
    print(json.dumps({'scope':'native Torch CPU allocator events on numerical fixture; sum of positive self allocations across events is allocation churn, not live bytes or throughput; profiler overhead invalidates timing', 'variant':a.variant,'checkpoint_sha256':digest,'arms':[sample(model,blocks,False),sample(model,blocks,True)]},indent=2,allow_nan=False))

if __name__=='__main__':main()
