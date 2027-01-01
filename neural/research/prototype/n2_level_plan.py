"""Preregister natural-level common-support strata from actual train-only N2 QA.

This is metadata-only. Does not decode audio, use held-out labels, tune a
model or change renderer/gain. A source recording occupies one median stratum;
its repeated intervals/windows cannot inflate independent support.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json, math, sqlite3
from pathlib import Path
import numpy as np

from on_demand_curriculum import SourceBank, canonical, digest
from recording_deck_curriculum import recording_identity
from continue_expanded_curriculum import conservative_components, corpus_identity

SCHEMA="HB-N2-TRAIN-QA-SHARED-STRATA-1"
ROLES=("effects","music")
LEVELS=("<-45","-45..-35","-35..-25","-25..-15",">=-15")
OCCS=("<.25",".25..75",">=.75")
# Minimal *sampling* support, not a stage/qualification gate: avoid creating
# a shared arm whose target bin is anchored in one recording/one family.
MIN_RECORDINGS=3
MIN_COMPONENTS=2


def level(v):
    if v is None or not math.isfinite(v):return "unknown"
    return "<-45" if v<-45 else "-45..-35" if v<-35 else "-35..-25" if v<-25 else "-25..-15" if v<-15 else ">=-15"


def occupancy(v):
    if v is None or not math.isfinite(v):return "unknown"
    return "<.25" if v<.25 else ".25..75" if v<.75 else ">=.75"


def median(v):
    a=[x for x in v if x is not None and math.isfinite(x)]
    return float(np.median(a)) if a else None


def sha(path):
    import hashlib
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


@dataclass(frozen=True)
class LevelPlan:
    # Private schedule-only maps. Receipt below has aggregate counts only.
    assignments: dict
    records: dict
    strata: tuple
    qa_sha256: str
    plan_sha256: str
    receipt: dict


def load_qa(path,expected_sha,bank):
    path=Path(path).resolve(strict=True)
    if sha(path)!=expected_sha:raise ValueError("Exact completed QA DB SHA required")
    if path.with_name(path.name+"-wal").exists():
        raise ValueError("QA DB has active/uncommitted WAL; wait for completion")
    con=sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)
    try:
        b=con.execute("SELECT value FROM metadata WHERE key='binding'").fetchone()
        if b is None:raise ValueError("Unbound QA DB")
        binding=json.loads(b[0])
        if binding.get("schema")!="HB-TRAIN-SOURCE-LEVEL-QA-1" or binding.get("index_sha256")!=[i["sha256"] for i in bank.indexes]:
            raise ValueError("QA schema/ordered bank hash mismatch")
        source=Path(__file__).resolve().parent
        for name,h in binding["code_sha256"].items():
            if name not in ("train_source_qa.py","on_demand_curriculum.py","recording_deck_curriculum.py") or sha(source/name)!=h:
                raise ValueError("QA measured source code lineage drift")
        if set(binding["code_sha256"])!={"train_source_qa.py","on_demand_curriculum.py","recording_deck_curriculum.py"}:
            raise ValueError("Incomplete QA code binding")
        from dataclasses import asdict
        from on_demand_curriculum import GeneratorConfig
        if binding.get("generator_config")!=json.loads(canonical(asdict(GeneratorConfig()))):
            raise ValueError("QA geometry/gain config drift")
        data={k:json.loads(v) for k,v in con.execute("SELECT source_id,payload FROM results")}
    finally:con.close()
    if sha(path)!=expected_sha:raise ValueError("QA DB changed during read")
    expected={r.id:r for r in bank.rows if r.split=="train" and r.role in ROLES}
    if set(data)!=set(expected):raise ValueError("Require completed exact N2 train-only QA interval census")
    for k,x in data.items():
        r=expected[k]
        if (x.get("source_id")!=k or x.get("role")!=r.role or x.get("source_sha256")!=r.sha256
            or x.get("native_geometry")!=[r.sample_rate,r.samples,r.channels,r.start,r.end]
            or x.get("original_recording_identity")!=recording_identity(r)):
            raise ValueError("QA source identity/geometry drift")
        if "error" in x or len(x.get("windows",()))!=binding["windows"]:
            raise ValueError("Incomplete measured QA interval")
    return data,binding


def build_plan(bank,qa_data,qa_sha,binding):
    comps=conservative_components(bank)
    rows={r.id:r for r in bank.rows if r.split=="train" and r.role in ROLES}
    if set(qa_data)!=set(rows):raise ValueError("QA plan requires full eligible N2 source coverage")
    grouped=defaultdict(list)
    for k,r in rows.items():
        grouped[(r.role,recording_identity(r))].append(r)
    recs={}
    for (role,rec),members in sorted(grouped.items()):
        # Avoid double-weighting the same exact indexed interval if aliased in
        # different rows. Original identity still counted once.
        seen=set();wins=[]
        for r in sorted(members,key=lambda v:v.id):
            k=(r.sha256,r.sample_rate,r.samples,r.channels,r.start,r.end)
            if k in seen:continue
            seen.add(k);wins.extend(w for w in qa_data[r.id]["windows"] if "error" not in w)
        v=median(w.get("native_scored_rms_dbfs") for w in wins)
        o=median(w.get("active_scored_fraction") for w in wins)
        independent={comps[r.id] for r in members}
        if len(independent)!=1:raise ValueError("Reviewed original recording crosses conservative closure")
        recs[(role,rec)]={"role":role,"identity":rec,"members":tuple(sorted(r.id for r in members)),
            "component":next(iter(independent)),"sampling_components":tuple(sorted({bank.component[r.id] for r in members})),
            "corpora":tuple(sorted({corpus_identity(r) for r in members})),
            "median_native_level":v,"median_occupancy":o,"level":level(v),"occupancy":occupancy(o),
            "successful_windows":len(wins)}
    def support(items):
        return {"recordings":len(items),"independent_components":len({v["component"] for v in items}),
                "sampling_components":len({c for v in items for c in v["sampling_components"]}),
                "corpora":dict(Counter(c for v in items for c in v["corpora"]))}
    def good(items):
        s=support(items);return s["recordings"]>=MIN_RECORDINGS and s["independent_components"]>=MIN_COMPONENTS
    def get(role,l=None,o=None):
        return [v for (r,_),v in recs.items() if r==role and (l is None or v["level"]==l)
                and (o is None or v["occupancy"]==o)]
    level_receipt={l:{r:support(get(r,l)) for r in ROLES} for l in (*LEVELS,"unknown")}
    joint_receipt={f"{l}/{o}":{r:support(get(r,l,o)) for r in ROLES}
                   for l in (*LEVELS,"unknown") for o in (*OCCS,"unknown")}
    strata=[]
    # A level must have independently supported recordings in both roles.
    # Occupancy sub-stratification is only used when >=2 occupancy sub-bins
    # each retain this support; otherwise keep the entire level, not a tiny
    # forced joint bin. The unconditional arm always keeps every tail.
    for l in LEVELS:
        if not all(good(get(r,l)) for r in ROLES):continue
        supported=[o for o in OCCS if all(good(get(r,l,o)) for r in ROLES)]
        if len(supported)>=2:
            strata.extend((l,o) for o in supported)
        else:
            strata.append((l,None))
    assignments={}
    for role in ROLES:
        assignments[role]={}
        for l,o in strata:
            key=l if o is None else f"{l}/{o}"
            assignments[role][key]=tuple(sorted(v["identity"] for v in get(role,l,o)))
    private={"schema":SCHEMA,"qa_sha256":qa_sha,"strata":[list(x) for x in strata],
             "assignments":assignments,
             "records":[{"role":k[0],"recording":k[1],**v} for k,v in sorted(recs.items())]}
    ph=digest(canonical(private))
    windows={}
    for r in ROLES:
        wins=[w for k,x in qa_data.items() if rows[k].role==r for w in x["windows"] if "error" not in w]
        windows[r]={"count":len(wins),"failed":sum("error" in w for k,x in qa_data.items() if rows[k].role==r for w in x["windows"]),
            "native_level":dict(Counter(level(w.get("native_scored_rms_dbfs")) for w in wins)),
            "post_gain_level":dict(Counter(level(w.get("post_gain_scored_rms_dbfs")) for w in wins)),
            "active_occupancy":dict(Counter(occupancy(w.get("active_scored_fraction")) for w in wins)),
            "median_native_rms":median(w.get("native_scored_rms_dbfs") for w in wins),
            "median_post_gain_rms":median(w.get("post_gain_scored_rms_dbfs") for w in wins)}
    receipt={"schema":SCHEMA,"scope":"actual full train-only N2 QA census, source recording median strata; no training/heldout labels",
        "qa_db_sha256":qa_sha,"qa_binding_sha256":digest(canonical(binding)),"plan_sha256":ph,
        "index_sha256":[i["sha256"] for i in bank.indexes],
        "sampling_floor":{"minimum_recordings_each_role":MIN_RECORDINGS,"minimum_independent_components_each_role":MIN_COMPONENTS,
                          "scope":"anti-single-record/family sampling floor, not qualification or representation"},
        "whole_role_support":{r:support(get(r)) for r in ROLES},
        "recording_level_support":level_receipt,"recording_level_occupancy_support":joint_receipt,
        "actual_qa_windows":windows,
        "shared_strata":{(l if o is None else f"{l}/{o}"):{r:support(get(r,l,o)) for r in ROLES} for l,o in strata},
        "shared_arm_viable":len({l for l,_ in strata})>=2,
        "unconditional_arm_keeps_all_sources":True,
        "unconditional_arm_quiet_and_sparse":{r:{"quiet_native_median_lt45":support(get(r,"<-45")),
          "sparse_occupancy_lt25":support(get(r,None,"<.25"))} for r in ROLES}}
    return LevelPlan(assignments,recs,tuple(strata),qa_sha,ph,receipt)


def private_plan_bytes(plan):
    """Exact private preregistration artifact; never commit raw source identities."""
    private={"schema":SCHEMA,"qa_sha256":plan.qa_sha256,"strata":[list(x) for x in plan.strata],
             "assignments":plan.assignments,
             "records":[{"role":k[0],"recording":k[1],**v} for k,v in sorted(plan.records.items())]}
    raw=canonical(private)
    if digest(raw)!=plan.plan_sha256:
        raise ValueError("Private plan canonical SHA mismatch")
    return raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index",type=Path,action="append",required=True)
    p.add_argument("--qa-db",type=Path,required=True);p.add_argument("--qa-sha256",required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--private-plan-out",type=Path,help="Optional exact private source-identity plan artifact")
    a=p.parse_args()
    bank=SourceBank.from_indexes(a.index,cache_bytes=0)
    data,binding=load_qa(a.qa_db,a.qa_sha256,bank)
    plan=build_plan(bank,data,a.qa_sha256,binding)
    a.out.write_bytes(canonical(plan.receipt));a.out.chmod(0o600)
    if a.private_plan_out:
        a.private_plan_out.write_bytes(private_plan_bytes(plan));a.private_plan_out.chmod(0o600)
    print(json.dumps(plan.receipt,indent=2))


if __name__=="__main__":main()
