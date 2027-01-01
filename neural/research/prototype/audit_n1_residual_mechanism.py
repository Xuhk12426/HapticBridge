"""H4/H6 exact N1 checkpoint mechanism diagnostic; TRAIN only, no updates.

Rebuilt from the previously reviewed source after cloud reset. Plan freezes
source groups before decode. Run requires explicit root approval.
No protected music acquisition; no dev/test media. Existing actual renderer,
unchanged signed Head and on-demand Phase1 geometry.
"""
from __future__ import annotations
import argparse, hashlib, json, math, subprocess
from collections import defaultdict
from pathlib import Path
import numpy as np
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig,canonical,digest
from recording_deck_curriculum import recording_identity
from probe_train_history import train_groups,FixedRowBank,corpus,write

SCHEMA="HB-H4H6-N1-RESIDUAL-MECHANISM-1"
SEED=2027010194
ROLES=("speech","effects")
CAP=24
HOP=240
FLOOR=1e-6
QUIET=10**(-35/20)
PINS={
 "retention_parent":"d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9",
 "suppression_200":"c0731413e09e2556da09df47c9a8f0bb818008705421a119ab21815c259df5c4",
 "mixed_800":"cc7751be8baad7819ddafb7563bd27300c7dbd2b9b339cd474b67b025395cc5e",
}
H3_PLAN_SHA="9d875e17b6a4b17648293e47c53cb6b29e8bad41e3e39126cab08a6595ba424c"
RENDERER_PINS={
 "dll":"200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a",
 "core":"693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb",
 "profile":"dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672",
}
def stable(*v):return digest(canonical([SEED,*v]))
def sha(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def make_plan(bank,h3,exposure):
    groups,mixed=train_groups(bank)
    excluded={x["group"] for x in h3["rows"]}
    excluded_ids={x["id"] for x in h3["rows"]}
    excluded_original={x["recording"] for x in h3["rows"]}
    available={role:[(g,rows) for g,rows in groups[role] if g not in excluded and
        not any(r.id in excluded_ids or recording_identity(r) in excluded_original for r in rows)] for role in ROLES}
    count=min(CAP,*(len(available[r]) for r in ROLES))
    if not count:raise ValueError("No non-H3 group support")
    expo={v["source_id"]:v for v in exposure["by_source"]}
    rec_expo={(v["role"],v["recording_identity"]):v for v in exposure["by_original_recording"]}
    out=[]
    for role in ROLES:
        for j,(g,rs) in enumerate(sorted(available[role],key=lambda z:stable("group",role,z[0]))[:count]):
            records=defaultdict(list)
            for r in rs:records[recording_identity(r)].append(r)
            rec=min(records,key=lambda v:stable("recording",g,v))
            row=min(records[rec],key=lambda v:stable("row",g,v.id))
            ee=expo.get(row.id,{})
            er=rec_expo.get((role,rec),{})
            draws=lambda v:int(v.get("parent_draws",0))+int(v.get("continuation_draws",0))
            group_draws=sum(draws(expo.get(r.id,{})) for r in rs)
            out.append(dict(role=role,group=g,id=row.id,recording=rec,raw_sha256=row.sha256,
                corpus=corpus(row),native_channels=row.channels,draw=j,
                tracked_source_draws=draws(ee),tracked_recording_draws=draws(er),
                tracked_group_draws=group_draws,exposure_scope="tracked expanded parent+mixed continuation only; no claim previously unseen"))
    return dict(schema=SCHEMA,seed=SEED,roles=list(ROLES),
        count_per_role=count,cap=CAP,index_sha256=[v["sha256"] for v in bank.indexes],
        groups_available={r:len(groups[r]) for r in ROLES},
        groups_after_h3_exclusion={r:len(available[r]) for r in ROLES},
        excluded_mixed_role_groups=mixed,rows=out,checkpoints=PINS,renderer=RENDERER_PINS,
        score_geometry=vars(GeneratorConfig()),active_rms_floor=FLOOR,quiet_rms=QUIET,
        matching="role-independent input 5ms RMS bins, measured score occupancy bins, actual/native channel geometry; family-macro within common-support strata; all unmatched support reported")

def projections(x,y):
    """Signed scalar + orthogonal error for each whole-span or 5ms row."""
    x=np.asarray(x,dtype=np.float64);y=np.asarray(y,dtype=np.float64)
    if x.shape!=y.shape or x.ndim!=2:raise ValueError("projection geometry")
    if not np.isfinite(x).all() or not np.isfinite(y).all():raise ValueError("nonfinite projection")
    n=x.shape[1];ex=np.sum(x*x,axis=1);ey=np.sum(y*y,axis=1)
    support=ex>=n*FLOOR**2
    dot=np.sum(x*y,axis=1)
    a=np.divide(dot,ex,out=np.zeros_like(ex),where=support)
    err=y-a[:,None]*x;orth=np.sum(err*err,axis=1)
    rel=np.divide(orth,ex,out=np.zeros_like(ex),where=support)
    eratio=np.divide(ey,ex,out=np.zeros_like(ex),where=support)
    if np.any(support) and not np.allclose(ey[support],(a*a*ex+orth)[support],atol=1e-10,rtol=1e-8):
        raise ValueError("projection residual not orthogonal")
    return {"support":support,"input_energy":ex,"output_energy":ey,"signed_gain":a,
            "orthogonal_energy":orth,"orthogonal_relative":rel,"energy_ratio":eratio,
            "input_rms":np.sqrt(ex/n),"output_rms":np.sqrt(ey/n)}

def one_projection(x,y):
    d=projections(x.reshape(1,-1),y.reshape(1,-1))
    return {k:(bool(v[0]) if k=="support" else float(v[0]) if d["support"][0] or
               k in ("input_energy","output_energy","input_rms","output_rms") else None) for k,v in d.items()}

def per_hop(x,y,lo,hi):
    f=lambda a:a[:,lo:hi].reshape(2,-1,HOP).transpose(1,0,2).reshape(-1,2*HOP)
    return projections(f(x),f(y))

def bin_level(rms):return int(np.searchsorted([-70,-60,-48,-36,-24,-12],20*math.log10(max(rms,1e-15))))
def mask_stats(z,mask,lo,hi,total):
    z=z[0].detach().numpy();m=mask[0,:,0].detach().numpy()
    frame_start=np.arange(len(z))*128-384
    use=(frame_start>=0)&(frame_start+512<=total)&(frame_start<hi)&(frame_start+512>lo)
    p=np.abs(z[use])**2;m=m[use]
    den=float(p.sum())
    if den<=0:return None
    wm=lambda x:float(np.sum(p*x)/den)
    return {"speech_real_mean":wm(m.real),"speech_imag_abs_mean":wm(np.abs(m.imag)),
        "residual_real_mean":wm(1-m.real),"residual_imag_abs_mean":wm(np.abs(m.imag)),
        "speech_mask_energy_ratio":wm(np.abs(m)**2),"residual_mask_energy_ratio":wm(np.abs(1-m)**2),
        "speech_negative_real_weight":wm(m.real<0),"speech_real_over_one_weight":wm(m.real>1),
        "speech_near_real_zero_weight":wm(np.abs(m.real)<=.05),"speech_near_real_one_weight":wm(np.abs(m.real-1)<=.05),
        "scored_analysis_frames":int(use.sum())}

def ckpt(path,expected):
    import torch
    from subband import Head
    if sha(path)!=expected:raise ValueError("Exact model checkpoint hash mismatch")
    state=torch.load(path,weights_only=True,map_location="cpu")
    head=Head(48,1,phase=True,signed=True,frequency_layout="ordered")
    head.load_state_dict(state["model"],strict=True)
    head.eval();return head

def actual_predict(head,x,lo,hi):
    import torch
    from train_expanded_curriculum import analyse,synthesise
    t=torch.from_numpy(x[None]);z=analyse(t)
    a,_,m=head(z,return_mask=True)
    spec=torch.stack((a[:,:,0],z-a[:,:,0]),2)
    w=synthesise(spec,t)[0].numpy()
    mix_err=float(np.max(np.abs(w.sum(0)-x)))
    spec_err=float(torch.max(torch.abs(spec.sum(2)-z)))
    if not math.isfinite(mix_err) or not math.isfinite(spec_err) or mix_err>2e-6 or spec_err>2e-5:
        raise ValueError("N1 complement identity drift")
    return w[1],w[0],{"waveform_additivity_max_abs":mix_err,
        "spectral_additivity_max_abs":spec_err,"mask":mask_stats(z,m,lo,hi,x.shape[-1])}

def rows_summary(rows,arms):
    from train_expanded_curriculum import summarize
    out={}
    for arm in arms:
        valid=[{"role":r["role"],"family":r["group"],"leakage_family":r["group"],
            "digital":r["arms"][arm]["digital"],"waveform_error":r["arms"][arm]["target_relative_error"]} for r in rows]
        out[arm]=summarize(valid,"n1") if valid else {}
        for role in ROLES:
            vv=[r["arms"][arm]["projection"] for r in rows if r["role"]==role and r["arms"][arm]["projection"]["support"]]
            if role in out[arm]:
                out[arm][role]["whole_score_projection_family_median"]={
                  k:float(np.median([v[k] for v in vv])) if vv else None for k in
                  ("signed_gain","orthogonal_relative","energy_ratio")}
                out[arm][role]["projection_supported_families"]=len(vv)
                subset=[r["arms"][arm] for r in rows if r["role"]==role]
                out[arm][role]["ref_active_output_zero"]=sum(z["ref_active_output_zero"] or 0 for z in subset)
                out[arm][role]["quiet_ref_active_output_zero"]=sum(z["quiet_ref_active_output_zero"] or 0 for z in subset)
                mask=[z["mask"] for z in subset if z.get("mask") is not None]
                if mask:out[arm][role]["spectral_mask_family_median"]={k:float(np.median([z[k] for z in mask])) for k in mask[0] if k!="scored_analysis_frames"}
        if arm in PINS:
            oracle=[{"role":r["role"],"family":r["group"],"leakage_family":r["group"],
                "digital":r["arms"][arm]["noncausal_scalar_oracle"]["digital"],
                "waveform_error":r["arms"][arm]["noncausal_scalar_oracle"]["target_relative_error"]}
                for r in rows if "noncausal_scalar_oracle" in r["arms"][arm]]
            if oracle:out[arm]["noncausal_scalar_oracle_summary"]=summarize(oracle,"n1")
    return out

def matched_hop_summary(hops,arms):
    strata=defaultdict(lambda:defaultdict(list))
    for h in hops:
        if h["active_input"]:strata[h["stratum"]][h["role"]].append(h)
    selected=[];report=[]
    for s,by in sorted(strata.items()):
        n=min(len(by[r]) for r in ROLES)
        group_support={r:len({h["group"] for h in by[r]}) for r in ROLES}
        common=min(group_support.values())>=2
        for r in ROLES:
            if common:
                bygroup=defaultdict(list)
                for h in by[r]:bygroup[h["group"]].append(h)
                queues=[sorted(bygroup[g],key=lambda v:stable("hopmatch",v["group"],v["hop"])) for g in
                        sorted(bygroup,key=lambda g:stable("groupmatch",s,g))]
                chosen=[];i=0
                while len(chosen)<n:
                    for q in queues:
                        if i<len(q):chosen.append(q[i])
                        if len(chosen)==n:break
                    i+=1
                selected.extend(chosen)
        report.append({"stratum":list(s),"input_hops":{r:len(by[r]) for r in ROLES},
            "input_groups":group_support,"common_support":common,"matched_per_role":n if common else 0})
    def aggregate(rr):
        result={}
        for arm in arms:
            roleout={}
            for role in ROLES:
                by=defaultdict(list)
                for h in rr:
                    if h["role"]==role:by[h["group"]].append(h)
                fields={}
                for field in ("signed_gain","orthogonal_relative","energy_ratio","output_rms"):
                    vals=[np.mean([h["arms"][arm][field] for h in v]) for v in by.values()]
                    fields[field+"_family_macro"]=float(np.mean(vals)) if vals else None
                fields["families"]=len(by);fields["hops"]=sum(map(len,by.values()))
                roleout[role]=fields
            a,b=(roleout[r]["signed_gain_family_macro"] for r in ("effects","speech"))
            result[arm]={"roles":roleout,"gain_gap_fx_minus_speech":a-b if a is not None and b is not None else None}
        return result
    return {"matching_strata":report,"all_active_family_macro":aggregate([h for h in hops if h["active_input"]]),
        "common_support_family_macro":aggregate(selected),
        "within_input_level_bin_family_macro":{str(k):aggregate([h for h in hops if h["active_input"] and h["stratum"][0]==k]) for k in sorted({h["stratum"][0] for h in hops if h["active_input"]})},
        "within_occupancy_bin_family_macro":{str(k):aggregate([h for h in hops if h["active_input"] and h["stratum"][1]==k]) for k in (0,1,2)},
        "within_corpus_family_macro":{k:aggregate([h for h in hops if h["active_input"] and h["corpus"]==k]) for k in sorted({h["corpus"] for h in hops})},
        "quiet_input_family_macro":aggregate([h for h in hops if h["quiet_input"]]),
        "matched_input_hops":len(selected),"unmatched_active_input_hops":sum(h["active_input"] for h in hops)-len(selected),
        "scope":"descriptive TRAIN mechanism evidence; family macro, not independent frame inference"}

def paired_checkpoint_projection(rows):
    out={};rng=np.random.default_rng(SEED)
    for a,b in (("retention_parent","suppression_200"),("retention_parent","mixed_800"),("suppression_200","mixed_800")):
        out[f"{a}_to_{b}"]={}
        for role in ROLES:
            paired=[(r["arms"][a],r["arms"][b]) for r in rows if r["role"]==role]
            rr=[(x,y) for x,y in paired if x["projection"]["support"] and y["projection"]["support"]]
            result={}
            for field in ("signed_gain","orthogonal_relative","energy_ratio"):
                q=np.asarray([y["projection"][field]-x["projection"][field] for x,y in rr])
                result[field]={"groups":len(q),"delta_family_mean":float(q.mean()) if len(q) else None,
                    "diagnostic_family_bootstrap_ci95":np.quantile(q[rng.integers(0,len(q),(5000,len(q)))].mean(1),[.025,.975]).tolist() if len(q)>=2 else None}
            for key,den in (("strict","active"),("quiet_retained","quiet"),("onsets_retained","onsets")):
                q=np.asarray([(y["digital"][key]-x["digital"][key])/x["digital"][den] for x,y in paired
                  if x["digital"][den] and not x["digital"]["invalid"] and not y["digital"]["invalid"]])
                result[key]={"supported_groups":len(q),"delta_family_mean":float(q.mean()) if len(q) else None,
                    "diagnostic_family_bootstrap_ci95":np.quantile(q[rng.integers(0,len(q),(5000,len(q)))].mean(1),[.025,.975]).tolist() if len(q)>=2 else None}
            out[f"{a}_to_{b}"][role]=result
    return out

def conduct(bank,plan,heads,renderer):
    import torch
    from train_expanded_curriculum import digital,metric,valid_pcm
    from digital_replay import Renderer
    rows=[];hops=[];fail=[]
    arms=["pass_through","zero",*PINS]
    with subprocess.Popen([str(renderer[2]),str(renderer[0]),"reference-pipe",str(renderer[1])],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        with torch.inference_mode():
            for item in plan["rows"]:
                r=bank.by_id[item["id"]]
                if r.split!="train" or r.sha256!=item["raw_sha256"]:raise ValueError("Frozen source drift")
                gen=OnDemandGenerator(FixedRowBank(bank,r),seed=SEED,config=GeneratorConfig())
                try:s=gen.sample(1,"train",item["draw"],roles=(r.role,))
                except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as e:
                    fail.append({**item,"unavailable":str(e)});continue
                x=s.mixture;lo,hi=s.score_start,s.score_stop;target=s.targets[1]+s.targets[2]
                if not np.array_equal(x,s.targets.sum(0)):raise ValueError("Exact source targets changed")
                if not valid_pcm(x) or not valid_pcm(target):raise ValueError("Invalid input/reference")
                base=digital(pipe,x,lo,hi);z=np.zeros_like(x);zero=digital(pipe,z,lo,hi)
                ref=zero if r.role=="speech" else base
                outputs={"pass_through":(x,z,{}),"zero":(z,x,{})}
                for k,head in heads.items():outputs[k]=actual_predict(head,x,lo,hi)
                source=s.metadata["sources"][0];span=source["scene_interval_48k"]
                row={**item,"whole_mixture_sha256":digest(x.tobytes()),"target_sha256":digest(target.tobytes()),
                     "scored_mixture_sha256":digest(x[:,lo:hi].tobytes()),"scored_target_sha256":digest(target[:,lo:hi].tobytes()),
                     "generator_metadata_sha256":digest(canonical(s.metadata)),"score_start":lo,"score_stop":hi,
                     "scene_samples":x.shape[-1],"source_crop_48k":source["source_crop_48k"],
                     "source_scene_interval_48k":span,"arms":{}}
                aa=per_hop(x,x,lo,hi);scored_active=aa["support"];occ=float(scored_active.mean())
                ch=1 if np.array_equal(x[0],x[1]) else 2;rr=[]
                for i,a in enumerate(scored_active):
                    overlap=max(0,min(lo+(i+1)*HOP,span[1])-max(lo+i*HOP,span[0]))
                    rr.append({"group":item["group"],"role":r.role,"hop":i,"active_input":bool(a),
                        "corpus":item["corpus"],"input_rms":float(aa["input_rms"][i]),
                        "quiet_input":bool(a and 10**(-70/20)<=aa["input_rms"][i]<=QUIET),
                        "stratum":(bin_level(aa["input_rms"][i]),int(np.searchsorted([.25,.75],occ)),int(overlap==HOP),ch,r.channels),"arms":{}})
                for k,(y,dx,extra) in outputs.items():
                    valid=valid_pcm(y) and valid_pcm(dx)
                    cand=(base if k=="pass_through" else zero if k=="zero" else digital(pipe,y,lo,hi)) if valid else None
                    p=one_projection(x[:,lo:hi],y[:,lo:hi]);q=per_hop(x,y,lo,hi)
                    den=max(float(np.sum(x[:,lo:hi].astype(np.float64)**2)),1e-30)
                    err=lambda v:float(np.sum((target[:,lo:hi].astype(np.float64)-v[:,lo:hi])**2)/den)
                    role="nuisance" if r.role=="speech" else "retained"
                    dm=metric(ref,base,cand,target,lo,hi,role)
                    active_ref=ref.max(1)>=max(1.,float(ref.max())*.05)
                    quiet_ref=active_ref&(aa["input_rms"]>=10**(-70/20))&(aa["input_rms"]<=QUIET)
                    row["arms"][k]={"projection":p,"target_relative_error":err(y),"digital":dm,
                        "silent_input_output_energy":float(q["output_energy"][~q["support"]].sum()),
                        "ref_active_output_zero":int((active_ref&(cand.max(1)==0)).sum()) if cand is not None else None,
                        "quiet_ref_active_output_zero":int((quiet_ref&(cand.max(1)==0)).sum()) if cand is not None else None,
                        "waveform_sha256":digest(y.tobytes()),**extra}
                    for i,h in enumerate(rr):
                        h["arms"][k]={v:float(q[v][i]) if h["active_input"] or v=="output_rms" else None
                                     for v in ("signed_gain","orthogonal_relative","energy_ratio","output_rms")}
                        h["arms"][k]["renderer_output_peak_rms"]=float(cand[i].max()) if cand is not None else None
                    if k in PINS and p["support"]:
                        projected=(x.astype(np.float64)*p["signed_gain"]).astype(np.float32)
                        projected_valid=valid_pcm(projected)
                        pd=digital(pipe,projected,lo,hi) if projected_valid else None
                        row["arms"][k]["noncausal_scalar_oracle"]={
                            "valid_pcm":projected_valid,"digital":metric(ref,base,pd,target,lo,hi,role),
                            "target_relative_error":err(projected),
                            "scope":"privileged whole-score signed gain applied to full context; not deployable or candidate"}
                rows.append(row);hops.extend(rr)
                print(json.dumps({"role":item["role"],"completed":len(rows),"planned":len(plan["rows"])}),flush=True)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError("Actual renderer failed")
    return {"rows":rows,"unavailable":fail,"summary":rows_summary(rows,arms),
        "hop_mechanism":matched_hop_summary(hops,arms),"paired_checkpoint_projection":paired_checkpoint_projection(rows),"hop_rows":hops,
        "actual_source_files_verified":len(bank.verified_raw),
        "scope":"TRAIN-only diagnostic, no model or optimizer updates; no gate or independent generalization claim"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("plan","run"))
    for k in ("config","h3-plan","exposure","output"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("config-sha256","exposure-sha256"):p.add_argument("--"+k,required=True)
    p.add_argument("--index",type=Path,action="append",required=True)
    p.add_argument("--plan",type=Path);p.add_argument("--plan-sha256")
    for k in ("retention-parent","suppression-200","mixed-800","renderer-dll","renderer-profile","dotnet"):
        p.add_argument("--"+k,type=Path)
    p.add_argument("--approved-by-root",action="store_true")
    a=p.parse_args()
    if sha(a.config)!=a.config_sha256 or sha(a.h3_plan)!=H3_PLAN_SHA or sha(a.exposure)!=a.exposure_sha256:
        raise ValueError("Exact config/H3/exposure binding mismatch")
    cfg=json.loads(a.config.read_bytes());h3=json.loads(a.h3_plan.read_bytes());exp=json.loads(a.exposure.read_bytes())
    expected=cfg["base_index_sha256"]+cfg["additive_train_index_sha256"]
    if cfg["phase"]!=1 or cfg["stage"]!="n1" or cfg["renderer"]!=RENDERER_PINS:raise ValueError("Unexpected config")
    bank=SourceBank.from_indexes(a.index,cache_bytes=64*1024*1024)
    if [v["sha256"] for v in bank.indexes]!=expected or h3["index_sha256"]!=expected:raise ValueError("Exact current frozen index order required")
    plan=make_plan(bank,h3,exp);plan.update(config_sha256=a.config_sha256,h3_plan_sha256=H3_PLAN_SHA,exposure_sha256=a.exposure_sha256)
    if a.mode=="plan":write(a.output,plan);return
    if not a.approved_by_root or not a.plan or not a.plan_sha256 or sha(a.plan)!=a.plan_sha256 or canonical(json.loads(a.plan.read_bytes()))!=canonical(plan):
        raise ValueError("Explicit approved frozen plan required")
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    paths={"retention_parent":a.retention_parent,"suppression_200":a.suppression_200,"mixed_800":a.mixed_800}
    if any(v is None for v in paths.values()) or any(v is None for v in (a.renderer_dll,a.renderer_profile,a.dotnet)):
        raise ValueError("Exact model and renderer paths required")
    if {"dll":sha(a.renderer_dll),"core":sha(a.renderer_dll.with_name("HapticBridge.Core.dll")),
        "profile":sha(a.renderer_profile)}!=RENDERER_PINS:raise ValueError("Exact renderer pin mismatch")
    heads={k:ckpt(v,PINS[k]) for k,v in paths.items()}
    result=conduct(bank,plan,heads,(a.renderer_dll,a.renderer_profile,a.dotnet))
    result.update(schema=SCHEMA,plan_sha256=a.plan_sha256,code_sha256=sha(__file__),source_config_sha256=a.config_sha256,
                  checkpoint_sha256=PINS,renderer=RENDERER_PINS,neural_updates=0)
    if any(sha(v)!=PINS[k] for k,v in paths.items()):raise ValueError("Checkpoint mutated")
    write(a.output,result)

if __name__=="__main__":main()
