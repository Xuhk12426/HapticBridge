"""Recovery-only wrapper around exact reviewed H5 probe; no feature or score changes."""
import argparse,copy,hashlib,json,os,sys,tempfile
from pathlib import Path
import numpy as np
# Approved code is imported unmodified from repository.
B=Path(__file__).resolve().parent
if B.name=="role-feature-source":
    sys.path.insert(0,str(B.parent/"HapticBridge/neural/research/prototype"))
import probe_h5_fsd_same_corpus as p
from audit_n1_residual_mechanism import ckpt,sha
from on_demand_curriculum import SourceBank,canonical,digest
from probe_train_history import write
from plan_h5_fsd_same_corpus import IDX
PROBE_SHA="a702317d95210c7a87aef66e8d452fe49b580043856f9c4bc1cc1d4e2d59c446"
RUN_SHA="5e6e989e52705cb3934ab356527af37d6c2703085dc7a48752f402243813b679"
SCHEMA="H5-staged-recovery-only-v1"

def safe(x):
    if isinstance(x,np.ndarray):return x.tolist()
    if isinstance(x,np.generic):return x.item()
    if isinstance(x,dict):return {k:safe(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [safe(v) for v in x]
    return x

def restore_features(rows):
    out=[]
    for r in rows:
        f={}
        for k,v in r["features"].items():
            f[k]=float(v) if k.endswith("/ratio") else np.asarray(v,dtype=np.float64)
        out.append(r|{"stratum":tuple(r["stratum"]),"features":f})
    return out

def staged_one(collector,bank,rows,heads,i):
    # Preserve enumerate(draw) exactly, but do not decode any earlier item.
    # The original collect unconditionally appends coverage for nonavailable
    # rows then continues; the final row is identical to original plan.
    prefix=[r|{"status":"checkpoint_skip"} for r in rows[:i]]+[rows[i]]
    rr,cc=collector(bank,prefix,heads)
    if len(cc)!=i+1 or any(r["id"]!=rows[i]["id"] for r in rr) or cc[-1]["id"]!=rows[i]["id"]:
        raise ValueError("staged collector coverage or identity drift")
    return rr,cc[-1]

def binding(plan,rows,i):
    return dict(schema=SCHEMA,run_plan_sha256=RUN_SHA,probe_sha256=PROBE_SHA,
                wrapper_sha256=sha(__file__),checkpoints=plan["checkpoints"],index_sha256=plan["index_sha256"],
                receipt_sha256=plan["receipt_sha256"],source_plan_sha256=plan["source_plan_sha256"],
                draw=i,source=rows[i])

def save_atomic(path,obj):
    raw=canonical(obj);fd,tmp=tempfile.mkstemp(prefix="."+path.name+".",suffix=".partial",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as fp:
            fp.write(raw);fp.flush();os.fsync(fp.fileno())
        os.link(tmp,path) # atomic no-replacement publication; crash partial never loaded
        dfd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
    finally:
        os.unlink(tmp)
    return digest(raw)

def save_source(root,plan,rows,i,rr,cov):
    payload=dict(binding=binding(plan,rows,i),frames=safe(rr),coverage=safe(cov))
    path=root/f"source-{i:02d}.json"
    if path.exists():raise ValueError("refuse overwrite immutable source checkpoint")
    save_atomic(path,dict(payload=payload,payload_sha256=digest(canonical(payload))))
    return path
def load_source(root,plan,rows,i):
    path=root/f"source-{i:02d}.json";o=json.loads(path.read_bytes());b=o["payload"];expected=binding(plan,rows,i)
    if digest(canonical(b))!=o["payload_sha256"] or canonical(b["binding"])!=canonical(expected):raise ValueError("checkpoint binding/hash drift")
    rr=restore_features(b["frames"]);cov=b["coverage"];src=rows[i]
    if cov["id"]!=src["id"] or cov["role"]!=src["role"] or cov["fold"]!=src["fold"] or cov["uploader_group"]!=src["uploader_group"]:
        raise ValueError("coverage identity drift")
    if src["status"]=="available":
        if cov.get("raw_sha256")!=src["raw_sha256"]:raise ValueError("coverage raw source SHA drift")
        if int(cov.get("selected_frames",0))!=len(rr) or len(rr)>p.MAX_FRAMES:raise ValueError("frame coverage drift")
        if rr and (len(cov.get("mixture_sha256",""))!=64 or len(cov.get("generator_metadata_sha256",""))!=64):raise ValueError("missing source provenance")
    elif rr:raise ValueError("unavailable source has frames")
    if len({r["frame"] for r in rr})!=len(rr):raise ValueError("duplicate frame")
    for r in rr:
        for k in ("id","role","fold","uploader_group","raw_sha256"):
            if r[k]!=src[k]:raise ValueError("checkpoint frame identity drift")
        if set(r["features"])!={"input","nuisance_only",*(a+"/"+k for a in p.PINS for k in p.KEYS[1:]),*(a+"/ratio" for a in p.PINS)}:
            raise ValueError("missing/extra feature")
        for k,v in r["features"].items():
            dim=6 if k=="nuisance_only" else p.DIM
            if k.endswith("/ratio"):
                if not np.isfinite(v) or v<0:raise ValueError("invalid actual residual ratio")
            elif v.shape!=(dim,) or not np.isfinite(v).all():raise ValueError("invalid feature geometry")
    return rr,cov

def verify_equivalence(root,plan,rows):
    e=json.loads((root/"equivalence.json").read_bytes())
    if not e["exact_direct_staged_match"] or not e["exact_roundtrip"] or e["run_plan_sha256"]!=RUN_SHA or e["wrapper_sha256"]!=sha(__file__) or e["probe_sha256"]!=PROBE_SHA or e["nonzero_draw"]!=1:
        raise ValueError("nonzero-draw equivalence evidence absent/drift")
    for i,h in enumerate(e["source_checkpoint_sha256"]):
        if sha(root/f"source-{i:02d}.json")!=h:raise ValueError("equivalence checkpoint drift")
        load_source(root,plan,rows,i)
    if len(e["source_checkpoint_sha256"])!=2:raise ValueError("equivalence checkpoint membership drift")
    return e

def material(a):
    if sha(Path(p.__file__))!=PROBE_SHA or sha(a.plan)!=RUN_SHA:raise ValueError("exact probe/plan drift")
    plan=json.loads(a.plan.read_bytes())
    if sha(Path(p.__file__).with_name("H5_FSD_SAME_CORPUS_PROTOCOL.md"))!=plan["protocol_sha256"]:raise ValueError("exact protocol hash drift")
    sp=json.loads(a.source_plan.read_bytes());acq=json.loads(a.acquired_index.read_bytes());receipt=json.loads(a.receipt.read_bytes())
    if sha(a.source_plan)!=p.PLAN_SHA or plan["source_plan_sha256"]!=p.PLAN_SHA or sha(a.acquired_index)!=plan["index_sha256"] or sha(a.receipt)!=plan["receipt_sha256"] or plan["checkpoints"]!=p.PINS:
        raise ValueError("source or checkpoint pin drift")
    expected={r["fsd_id"]:r["publisher_sha256"] for r in sp["selected_speech"]}
    if receipt["plan_sha256"]!=p.PLAN_SHA or {r["fsd_id"] for r in receipt["rows"]}!=set(expected) or len(receipt["rows"])!=12:raise ValueError("receipt drift")
    eligible={r["fsd_id"] for r in receipt["rows"] if r["status"]=="exact_verified" and r["numeric_qa"]["eligible_numeric"]}
    if len(acq["records"])!=len(eligible) or {r["id"] for r in acq["records"]}!={"h5-fsd-speech:"+i for i in eligible}:raise ValueError("membership drift")
    bank=SourceBank.from_indexes([*IDX,a.acquired_index],cache_bytes=64*1024*1024)
    if [v["sha256"] for v in bank.indexes[:-1]]!=sp["source_index_sha256"]:raise ValueError("base indexes drift")
    rows=p.run_plan(sp,bank,acq)
    if canonical(rows)!=canonical(plan["rows"]):raise ValueError("prospective plan rows drift")
    # Original exact file SHA is checked for retained and future sources; no decode here.
    for r in rows:
        if r["status"]=="available" and sha(bank.by_id[r["id"]].path)!=r["raw_sha256"]:raise ValueError("actual source bytes drift")
    paths={k:getattr(a,k) for k in p.PINS}
    if any(v is None or sha(v)!=p.PINS[k] for k,v in paths.items()):raise ValueError("exact checkpoint path mismatch")
    return plan,bank,rows,paths

def main():
    q=argparse.ArgumentParser(description=__doc__);q.add_argument("mode",choices=("equivalence","collect","score"))
    for k in ("plan","source-plan","acquired-index","receipt","staged-directory"):q.add_argument("--"+k,type=Path,required=True)
    for k in p.PINS:q.add_argument("--"+k,type=Path,required=True)
    q.add_argument("--max-sources",type=int,default=3);q.add_argument("--output",type=Path);q.add_argument("--approved-by-root",action="store_true");a=q.parse_args()
    if not a.approved_by_root or not 1<=a.max_sources<=3:raise ValueError("root-approved bounded recovery only")
    plan,bank,rows,paths=material(a);root=a.staged_directory;root.mkdir(parents=True,exist_ok=True);root.chmod(0o700)
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    if a.mode=="equivalence":
        # Ordinary actual prefix draws 0 and 1 vs staged nonzero draw 1.
        # At most one extra immutable source trace; keep outputs for both.
        if (root/"equivalence.json").is_file():
            verify_equivalence(root,plan,rows);print("equivalence already verified",flush=True);return
        heads={k:ckpt(paths[k],p.PINS[k]) for k in p.PINS}
        direct,coverage=p.collect(bank,rows[:2],heads);rr,cov=staged_one(p.collect,bank,rows,heads,1)
        direct0=[r for r in direct if r["id"]==rows[0]["id"]]
        direct1=[r for r in direct if r["id"]==rows[1]["id"]]
        if not direct0 or not direct1 or canonical(safe(direct1))!=canonical(safe(rr)) or canonical(safe(coverage[1]))!=canonical(safe(cov)):
            raise ValueError("discarded nonzero direct and staged source unequal/insufficient")
        hashes=[]
        for i,rs,cs in ((0,direct0,coverage[0]),(1,rr,cov)):
            f=root/f"source-{i:02d}.json"
            if not f.exists():save_source(root,plan,rows,i,rs,cs)
            r2,c2=load_source(root,plan,rows,i)
            if canonical(safe(r2))!=canonical(safe(rs)) or canonical(c2)!=canonical(safe(cs)):raise ValueError("serialized or recovered immutable output unequal")
            hashes.append(sha(f))
        save_atomic(root/"equivalence.json",dict(source_ids=[rows[0]["id"],rows[1]["id"]],frame_counts=[len(direct0),len(rr)],nonzero_draw=1,
                    source_checkpoint_sha256=hashes,wrapper_sha256=sha(__file__),
                    exact_direct_staged_match=True,exact_roundtrip=True,probe_sha256=PROBE_SHA,run_plan_sha256=RUN_SHA,model_updates=0))
        print("nonzero-draw equivalence sources persisted",hashes,flush=True)
    elif a.mode=="collect":
        verify_equivalence(root,plan,rows)
        for i in range(len(rows)):
            if (root/f"source-{i:02d}.json").is_file():load_source(root,plan,rows,i)
        todo=[i for i in range(len(rows)) if not (root/f"source-{i:02d}.json").is_file()][:a.max_sources]
        if todo:
            heads={k:ckpt(paths[k],p.PINS[k]) for k in p.PINS}
            for i in todo:
                rr,cov=staged_one(p.collect,bank,rows,heads,i);f=save_source(root,plan,rows,i,rr,cov);load_source(root,plan,rows,i)
                print(json.dumps(dict(draw=i,id=rows[i]["id"],frames=len(rr),sha256=sha(f))),flush=True)
    else:
        verify_equivalence(root,plan,rows)
        if not a.output:raise ValueError("explicit result path required")
        traces=[];coverage=[]
        for i in range(len(rows)):
            rr,cov=load_source(root,plan,rows,i);traces.extend(rr);coverage.append(cov)
        res=p.score(traces)
        write(a.output,dict(scope="same-corpus supplementary train-only diagnostic; staged recovery only; not independent generalization or qualification",
            run_plan_sha256=RUN_SHA,coverage=coverage,scores=res,model_updates=0,probe_fit="fixed linear only",
            staged_checkpoint_sha256=[sha(root/f"source-{i:02d}.json") for i in range(len(rows))]))
    for k,v in paths.items():
        if sha(v)!=p.PINS[k]:raise ValueError("checkpoint changed")
if __name__=="__main__":main()
