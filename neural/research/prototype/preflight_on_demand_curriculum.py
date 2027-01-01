"""Reproduce real-source generator checks from supplied eligible local indexes.
No optimization, external acquisition, or deployment. No sealed split access.
"""
import argparse
from pathlib import Path
import time
import numpy as np
from on_demand_curriculum import (SourceBank, OnDemandGenerator, GeneratorConfig,
                                  canonical, digest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index",type=Path,action="append",required=True)
    p.add_argument("--receipt",type=Path,required=True)
    p.add_argument("--seed",type=int,default=17021)
    p.add_argument("--count",type=int,default=5)
    p.add_argument("--dev-count",type=int,default=3)
    p.add_argument("--check-stream",action="store_true")
    a=p.parse_args()
    if a.receipt.exists() or a.count<1 or a.dev_count<0:
        raise ValueError("Fresh receipt and valid counts required")
    bank=SourceBank.from_indexes(a.index)
    g=OnDemandGenerator(bank,seed=a.seed)
    rows=[];beg=time.monotonic()
    for split,phase,roles,n in [
        ("train",1,("speech",),a.count),("train",1,("effects",),a.count),
        ("train",2,("speech","effects"),a.count),("dev",1,("speech",),a.dev_count)]:
        for i in range(n):
            try:
                s=g.sample(phase,split,i,roles=roles)
                if not np.array_equal(s.targets.sum(0),s.mixture):
                    raise AssertionError("Target sum does not equal mixture")
                if s.mixture.shape[-1]-s.score_stop<511:
                    raise AssertionError("Insufficient real scene tail")
                rows.append({"phase":phase,"split":split,"roles":roles,"index":i,
                    "shape":s.mixture.shape,"score_start":s.score_start,"score_stop":s.score_stop,
                    "metadata":s.metadata})
            except (ValueError, FileNotFoundError) as e:
                rows.append({"phase":phase,"split":split,"roles":roles,"index":i,"failure":str(e)})
    receipt={"scope":"actual source generation preflight only; no optimizer updates or qualification",
        "source_indexes":bank.indexes,"census":bank.census(),"rows":rows,
        "verified_raw_count":len(bank.verified_raw),"decode_count":bank.decode_count,
        "elapsed_seconds":time.monotonic()-beg}
    if a.check_stream:
        import torch
        from causal_separator import full_sequence,Stream,MAX_LOOKAHEAD_SAMPLES
        from n1_n2_poc import SoloStage
        from n1_signed_range_branch import RangeHead,Q99
        torch.set_num_threads(1);torch.manual_seed(19274)
        model=SoloStage(RangeHead(Q99),"n1").eval()
        s=OnDemandGenerator(bank,seed=a.seed,
            config=GeneratorConfig(context_seconds=(.4,.4),score_seconds=(.5,.5))).sample(
                2,"train",2,roles=("speech","effects"))
        x=torch.from_numpy(s.mixture.copy()[None])
        with torch.inference_mode():
            y=full_sequence(model,x);st=Stream(model);parts=[]
            for a0 in range(0,x.shape[-1],240):
                parts.append(st.push(x[...,a0:a0+240]).samples)
            parts.append(st.flush().samples);v=torch.cat(parts,-1)
            diff=(y-v).abs().max().item()
            n=s.score_stop+MAX_LOOKAHEAD_SAMPLES
            limited=full_sequence(model,x[...,:n])
            prefix=(y[...,s.score_start:s.score_stop]-limited[...,s.score_start:s.score_stop]).abs().max().item()
        receipt["stream_parity"]={"scope":"untrained signed model numerical parity only; not learning/latency",
            "sample":s.metadata,"max_full_vs_stream":diff,"max_scored_tail_prefix_difference":prefix,
            "lookahead_samples":MAX_LOOKAHEAD_SAMPLES,"pass":diff<3e-5 and prefix<3e-5}
    a.receipt.parent.mkdir(parents=True,exist_ok=True)
    with a.receipt.open("xb") as f:f.write(canonical(receipt))
    failures=sum("failure" in row for row in rows)
    print("Receipt",a.receipt,digest(a.receipt.read_bytes()),"failures",failures)
    if failures or not receipt.get("stream_parity",{"pass":True})["pass"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
