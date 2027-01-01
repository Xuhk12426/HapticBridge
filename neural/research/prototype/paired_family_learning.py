"""Paired family-level diagnostics of frozen actual renderer checkpoint results.

For prospective scientific POC stage design, not a retrospective gate override.
All 5ms blocks remain within their source-family cluster. No model execution,
data access, threshold modification or final evaluation access.
"""
from __future__ import annotations
from collections import defaultdict
import argparse, json, math, hashlib
from pathlib import Path
import numpy as np
import torch

def paired(a,b):
    key=lambda r:(r["role"],r["family"],r["index"],r["leakage_family"])
    keys_a,keys_b=list(map(key,a)),list(map(key,b))
    if keys_a!=keys_b:raise ValueError("Frozen evaluation identities differ")
    if len(set(keys_a))!=len(keys_a):raise ValueError("Duplicate frozen evaluation identity")
    by=defaultdict(list)
    for x,y in zip(a,b):
        u,v=dict(x["digital"]),dict(y["digital"])
        for k in ("active","quiet","onsets","baseline_energy","clean_energy"):
            if u[k]!=v[k]:raise ValueError("Frozen reference changed: "+k)
        # Historical invalid-output metrics omit directional reference counts.
        # If the other candidate is valid, recover that *same* reference count;
        # otherwise leave it unknown, never count missing support as zero.
        for w in (u,v):
            if "directional_blocks" not in w and not w["invalid"]:
                raise ValueError("Valid output missing directional reference")
        du,dv=u.get("directional_blocks"),v.get("directional_blocks")
        if du is not None and dv is not None and du!=dv:
            raise ValueError("Frozen reference changed: directional_blocks")
        known=du if du is not None else dv
        for w in (u,v):
            if w["invalid"]:
                w["directional_blocks"]=known
                w["direction_retained"]=0
        by[(x["role"],x["leakage_family"])].append((u,v))
    return by

def metric_values(groups,role,num,den):
    v=[]
    for (r,_),rows in groups.items():
        if role!=r:continue
        if any(u.get(den) is None or w.get(den) is None for u,w in rows):
            continue
        d=sum(u[den] for u,_ in rows)
        if d:
            x=sum(u[num] or 0 for u,_ in rows)/d
            y=sum(v[num] or 0 for _,v in rows)/d
            v.append((x,y))
    return np.asarray(v,dtype=float).reshape((-1,2))

def nuisance_values(groups,role):
    v=[]
    for (r,_),rows in groups.items():
        if role!=r:continue
        d=sum(u["baseline_energy"] for u,_ in rows)
        if d<=0:continue
        if any(u["invalid"] or w["invalid"] for u,w in rows):continue
        a=sum(u["candidate_energy"] or 0 for u,_ in rows)
        b=sum(w["candidate_energy"] or 0 for _,w in rows)
        # Identical energy floor used by the original renderer family summary.
        v.append((10*math.log10(d/max(a,1e-20)),10*math.log10(d/max(b,1e-20))))
    return np.asarray(v,dtype=float).reshape((-1,2))

def cluster_stats(v,seed=20270101,reps=10000,median=False):
    if not len(v):return {"clusters":0,"baseline":None,"candidate":None,"delta":None,"confidence95":None}
    f=np.median if median else np.mean
    a,b=(float(f(v[:,i])) for i in (0,1))
    if len(v)<2:ci=None
    else:
        rng=np.random.default_rng(seed)
        idx=rng.integers(0,len(v),size=(reps,len(v)))
        z=f(v[idx,1],axis=1)-f(v[idx,0],axis=1)
        ci=[float(w) for w in np.quantile(z,[.025,.975])]
    return {"clusters":len(v),"baseline":a,"candidate":b,"delta":b-a,
            "confidence95":ci,"resampling":"paired family clusters","statistic":"median" if median else "mean"}

def compare(old,new,stage):
    if stage not in ("n1","n2"):raise ValueError("Unknown isolated comparison stage")
    if old.get("unavailable",[])!=new.get("unavailable",[]):
        raise ValueError("Frozen unavailable identities differ")
    groups=paired(old["rows"],new["rows"])
    n="speech" if stage=="n1" else "music"
    result={name:cluster_stats(metric_values(groups,"effects",num,den))
            for name,num,den in [("physical","strict","active"),("quiet","quiet_retained","quiet"),
                ("onsets","onsets_retained","onsets"),("direction","direction_retained","directional_blocks")]}
    result["nuisance_db"]=cluster_stats(nuisance_values(groups,n),median=True)
    result["comparison_support"]={
        "unavailable_rows":len(old.get("unavailable",[])),
        "nuisance_positive_reference_clusters":sum(
            sum(u["baseline_energy"] for u,_ in rows)>0
            for (role,_),rows in groups.items() if role==n),
        "nuisance_invalid_positive_clusters_excluded":sum(
            sum(u["baseline_energy"] for u,_ in rows)>0 and
            any(u["invalid"] or w["invalid"] for u,w in rows)
            for (role,_),rows in groups.items() if role==n),
        "effect_direction_reference_unknown_clusters_excluded":sum(
            any(u.get("directional_blocks") is None or w.get("directional_blocks") is None for u,w in rows)
            for (role,_),rows in groups.items() if role=="effects"),
    }
    result["scope"]="diagnostic paired actual renderer; no automatic phase or production pass"
    result["same_frozen_panel"]=True
    result["original_production_checks"]={"baseline":old["phase1_component_checks"],"candidate":new["phase1_component_checks"]}
    result["invalid_or_unsupported"]={k:{r:{m:e["summary"][r][m] for m in ("invalid","unsupported_active_blocks","silent_baseline_false_active_blocks","direction_reversed")} for r in e["summary"]} for k,e in (("baseline",old),("candidate",new))}
    result["pooled"]={k:{r:{m:e["summary"][r][m] for m in ("strict","quiet","digital_attenuation_db","onsets","unwanted_positive_blocks")} for r in e["summary"]} for k,e in (("baseline",old),("candidate",new))}
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkpoint",type=Path,required=True);p.add_argument("--sha256",required=True)
    p.add_argument("--baseline-step",type=int,required=True);p.add_argument("--candidate-step",type=int,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();raw=a.checkpoint.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=a.sha256:raise ValueError("Exact actual checkpoint SHA required")
    import io
    s=torch.load(io.BytesIO(raw),weights_only=True,map_location="cpu")
    e={v["step"]:v for v in s["evaluations"]}
    b,c=e[a.baseline_step],e[a.candidate_step]
    d=compare(b["evaluation"],c["evaluation"],s["config"]["stage"])
    d.update(checkpoint_sha256=a.sha256,baseline_local=b["step"],candidate_local=c["step"],baseline_global=b["global_step"],candidate_global=c["global_step"],frozen_panel_sha256=s["panel_sha256"])
    a.output.write_text(json.dumps(d,sort_keys=True,indent=2)+"\n")
if __name__=="__main__":main()
