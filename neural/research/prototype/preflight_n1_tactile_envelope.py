"""Prospective training-only counterfactual and gradient preflight.

Uses exact Adam920 parent + expanded bank + original deck first eight
attempts. No optimizer step or development/test media, no data acquisition.
Plan must be frozen and independently reviewed before actual run.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, re, subprocess
from pathlib import Path
from collections import defaultdict
import numpy as np
import torch
import train_expanded_curriculum as old
import continue_expanded_curriculum as cont
from on_demand_curriculum import SourceBank,GeneratorConfig,OnDemandGenerator
from recording_deck_curriculum import RecordingDeckOnDemandGenerator,recording_identity
from digital_replay import Renderer
from probe_train_history import FixedRowBank
from n1_tactile_envelope_objective import envelope,tactile_terms,terms,base_loss,auxiliary_loss,SCHEMA,EPS

PARENT="d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9"
ATTEMPTS=8
MAX_RATIO=.25
ARMS=("identity","zero","retain_all","attenuate","quiet_attenuate","delay_5ms","brightness","orthogonal",
      "left_grip_attenuate","right_grip_attenuate","nuisance_leak_quarter","nuisance_leak_half","mixed_dx_leak_quarter","mixed_dx_leak_half")
SEED=20270101

def files():
    root=Path(__file__).parent
    return {**cont.source_hashes(),**{f:old.sha(root/f) for f in
        ("n1_tactile_envelope_objective.py","preflight_n1_tactile_envelope.py","train_n1_tactile_matched.py")}}

def load_context(a):
    if a.parent_sha256!=PARENT:raise ValueError("Only preregistered exact retention parent")
    parent=cont.load_exact_checkpoint(a.parent,PARENT);hashes=files()
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=old.renderer_identity(renderer)
    panel=a.parent_dev_plan.read_bytes()
    cfg,panel_rows,parent_eval=cont.contract_parent(parent,"n1",panel,[old.sha(x) for x in a.base_index],hashes,pin)
    if cfg["parent_step"]+parent["step"]!=920:raise ValueError("Adam920 parent required")
    adds=cont.validate_expansions(a.train_index)
    expected_adds=["97c55a91bf60a8878db1f769ed5cfa03397d2b176eabc13dc3a3e0c319410106",
        "1f12fd97ad4fdba223581fd371b398bd23a4c567beac825ad9e0d6da9e3bb285",
        "928f409776af88be2e4d40b3593084e492a41fd2f2dfbfd8aabf3cb508dbfd64"]
    if adds!=expected_adds:raise ValueError("Exact registered expanded bank required")
    base=SourceBank.from_indexes(a.base_index,cache_bytes=0)
    bank=SourceBank.from_indexes([*a.base_index,*a.train_index],cache_bytes=64*1024*1024)
    if base.census()!=cfg["bank_census"] or [v["sha256"] for v in bank.indexes]!=cfg["index_sha256"]+adds:
        raise ValueError("Exact parent/base and additive bank binding")
    prior=cont.exposure_keys(parent["history"],bank)
    roles=old.stages_roles("n1",bank,"train")
    if roles!=cfg["roles"]:raise ValueError("Parent roles changed")
    gen=RecordingDeckOnDemandGenerator(bank,seed=cfg["seed"],config=GeneratorConfig(),
        prior_exposed_ids=prior["ids"],prior_exposed_families=prior["families"])
    binding={"schema":SCHEMA,"parent_sha256":PARENT,"parent_global_step":920,
        "base_index_sha256":cfg["index_sha256"],"additive_train_index_sha256":adds,
        "prior_exposure_sha256":old.digest(old.canonical(prior)),"panel_sha256":old.digest(panel),
        "renderer":pin,"source_files":hashes,"seed":cfg["seed"],"roles":roles,"eps":EPS,
        "calibration_attempts":ATTEMPTS,"max_median_ratio":MAX_RATIO}
    return parent,cfg,bank,gen,renderer,binding,prior,panel,panel_rows,parent_eval

def freeze(gen,bank,binding):
    rows=[]
    for i in range(ATTEMPTS):
        for role in binding["roles"]:
            if role=="music" and i%4:continue
            draw=i//4 if role=="music" else i
            src,component=gen.deck_bank.sample_family("train",role,draw,binding["seed"])
            if src.split!="train":raise ValueError("Train only")
            rows.append(dict(attempt=i+1,role=role,draw=draw,source_id=src.id,source_sha256=src.sha256,
                component=component,leakage_component=bank.leakage_component[src.id],recording=recording_identity(src)))
    diagnostics=[]
    # Four fixed supplementary DX/FX overlap probes only, not training or
    # coefficient calibration. Original Phase2 generator does not support
    # DX+MX-only pair; isolated music replay already verified separately.
    for i in range(4):
        draw=1000+i;ids=[];used=[];leaks=[]
        for role in ("speech","effects"):
            src,component=bank.sample_family("train",role,draw,binding["seed"],excluded=used,excluded_leakage=leaks)
            used.append(component);leaks.append(bank.leakage_component[src.id])
            ids.append({"role":role,"source_id":src.id,"source_sha256":src.sha256,
                        "leakage_component":bank.leakage_component[src.id]})
        diagnostics.append({"kind":"overlap","draw":draw,"quiet_effect_db":-12. if i>=2 else None,"sources":ids})
    # At most two independent metadata-labelled attack sources. Select
    # solely from attributable original textual metadata, never decode or
    # use renderer/model outcomes. No replacement for absent eligibility.
    used={x["leakage_component"] for x in rows}
    used_original={x["recording"] for x in rows}
    used_original.update(recording_identity(bank.by_id[z["source_id"]]) for d in diagnostics for z in d["sources"])
    used.update(z["leakage_component"] for d in diagnostics for z in d["sources"])
    candidates=[]
    for r in bank.rows:
        if r.role!="effects" or r.split!="train" or bank.leakage_component[r.id] in used or recording_identity(r) in used_original:continue
        d=r.provenance.get("provenance",{})
        if not isinstance(d,dict):continue
        labels=d.get("official_collection_labels",[])
        text=" ".join([str(d.get("source_title","")),*map(str,labels if isinstance(labels,list) else [labels])])
        if re.search(r"\b(impact|knock|hammer|footsteps?|slam|thump|hit|clap)\b",text,re.I):
            candidates.append((old.digest(old.canonical([SEED,"attack",r.id])),r,text))
    for _,r,text in sorted(candidates,key=lambda x:x[0]):
        group=bank.leakage_component[r.id]
        if group in used or recording_identity(r) in used_original:continue
        used.add(group);used_original.add(recording_identity(r))
        diagnostics.append({"kind":"attack_metadata","draw":2000+len(diagnostics),"metadata_tag":text,
                            "sources":[{"role":"effects","source_id":r.id,"source_sha256":r.sha256,"leakage_component":group}]})
        if len(diagnostics)>=6:break
    return {"binding":binding,"rows":rows,"counterfactuals":list(ARMS),"supplementary_diagnostics":diagnostics,
            "calibration":"median full-update raw gradient norms and ratios; limit every role median ratio to .25, max coefficient 1; no dev tuning; diagnostics excluded"}

def delay(x,n):
    y=np.zeros_like(x);y[:,n:]=x[:,:-n];return y

def counterfactuals(sample):
    x=sample.mixture;target=sample.targets[1]+sample.targets[2]
    lo,hi=sample.score_start,sample.score_stop
    z=np.zeros_like(x)
    if not target[:,lo:hi].any():
        if target.any():raise ValueError("Non-dialogue present only outside scored span; diagnostic unsupported")
        return {"identity":z,"zero":z,"retain_all":x,
                "nuisance_leak_quarter":.25*x,"nuisance_leak_half":.5*x},{}
    # All perturbations specified before renderer results, same context.
    # brightness: simple causal one-sample averaging, no gain boost.
    q=target.copy()
    rms=np.sqrt(np.mean(target[:,lo:hi].astype(np.float64).reshape(2,-1,240)**2,axis=(0,2)))
    quiet=(rms>=10**(-70/20))&(rms<=old.QUIET_RMS)
    prev=1.
    for i,isquiet in enumerate(quiet):
        want=.5 if isquiet else 1.
        q[:,lo+i*240:lo+(i+1)*240]*=np.linspace(prev,want,240,endpoint=False,dtype=np.float32)
        prev=want
    q[:,hi:hi+240]*=np.linspace(prev,1.,240,endpoint=False,dtype=np.float32)
    left=target.copy();left[0]*=.5;right=target.copy();right[1]*=.5
    arms={"identity":target,"zero":z,"retain_all":x,"attenuate":.7*target,"left_grip_attenuate":left,"right_grip_attenuate":right,
          "quiet_attenuate":q,"delay_5ms":delay(target,240),"brightness":.5*(target+delay(target,1))}
    dx=sample.targets[0]
    if dx[:,lo:hi].any():
        arms.update(mixed_dx_leak_quarter=target+.25*dx,mixed_dx_leak_half=target+.5*dx)
    # Orthogonal perturbation from actual own signal: shifted copy with
    # score-wide projection subtracted. Fixed relative 0.1 L2, capped only
    # to ensure PCM validity (no clipping or scaling original).
    t=target.astype(np.float64);d=delay(t,128)
    a=np.sum(t[:,lo:hi]*d[:,lo:hi])/np.sum(t[:,lo:hi]**2)
    e=d-a*t;norm=float(np.linalg.norm(e[:,lo:hi]))
    meta={"quiet_input_hops":int(quiet.sum())}
    if norm>1e-15:
        margin=min(float(old.PCM_MAX-t.max()),float(t.min()-old.PCM_MIN))
        scale=min(.1*float(np.linalg.norm(t[:,lo:hi]))/norm,.9*margin/max(float(np.abs(e).max()),1e-30))
        if scale>0:
            y=(t+scale*e).astype(np.float32)
            if not old.valid_pcm(y):raise ValueError("Orthogonal invariant PCM")
            arms["orthogonal"]=y
            meta["orthogonal_scale"]=scale
            meta["orthogonal_clean_projection"]=float(np.sum(t[:,lo:hi]*y[:,lo:hi])/np.sum(t[:,lo:hi]**2))
            meta["orthogonal_relative_l2"]=float(np.linalg.norm((y-t)[:,lo:hi])/np.linalg.norm(t[:,lo:hi]))
        else:meta["orthogonal_unavailable"]="no PCM headroom"
    else:meta["orthogonal_unavailable"]="degenerate source shift"
    return arms,meta

def norm(grads):
    return float(torch.sqrt(sum(x.detach().double().square().sum() for x in grads)))

def add(a,b):
    return tuple(x+y for x,y in zip(a,b)) if a is not None else tuple(x.clone() for x in b)

def calibrate(grad_rows,updates):
    # Single frozen coefficient: the stricter of median norm ratio, median
    # per-update ratio and maximum role-median ratio, capped at 1.
    by=defaultdict(list)
    for row in grad_rows:
        if row["base_grad"]<=0 or row["aux_grad"]<=0:return {"pass":False,"reason":"unusable actual per-role gradient"}
        by[row["role"]].append(row["aux_grad"]/row["base_grad"])
    if not updates or not all(v["base_grad"]>0 and v["aux_grad"]>0 for v in updates):
        return {"pass":False,"reason":"unusable actual update gradient"}
    med_base=float(np.median([v["base_grad"] for v in updates]))
    med_aux=float(np.median([v["aux_grad"] for v in updates]))
    ratio=float(np.median([v["aux_grad"]/v["base_grad"] for v in updates]))
    role_med={r:float(np.median(v)) for r,v in by.items()}
    coeff=min(1.,MAX_RATIO*med_base/med_aux,MAX_RATIO/ratio,MAX_RATIO/max(role_med.values()))
    return {"pass":bool(math.isfinite(coeff) and coeff>0),"coefficient":coeff,
        "median_full_update_base_grad":med_base,"median_full_update_aux_grad":med_aux,
        "median_update_ratio_unscaled":ratio,"median_role_ratios_unscaled":role_med,
        "max_scaled_update_ratio":max(coeff*v["aux_grad"]/v["base_grad"] for v in updates),
        "max_scaled_case_ratio":max(coeff*v["aux_grad"]/v["base_grad"] for v in grad_rows),
        "scaled_role_medians":{r:coeff*v for r,v in role_med.items()},
        "scaled_ratio_of_update_medians":coeff*med_aux/med_base}

def evaluate_counterfactuals(s,role,pipe):
    x=s.mixture;target=s.targets[1]+s.targets[2];lo,hi=s.score_start,s.score_stop
    ref=old.digital(pipe,target,lo,hi);baseline=old.digital(pipe,x,lo,hi)
    arms,meta=counterfactuals(s);ar={}
    for k,y in arms.items():
        if not old.valid_pcm(y):
            if k in ("identity","zero","retain_all"):raise ValueError("Reference anchor invalid PCM")
            ar[k]={"unavailable":"invalid PCM, no clamp", "input_hash":old.digest(y.tobytes())}
            continue
        pred=torch.from_numpy(y[None,:,lo:hi].copy()).requires_grad_(True)
        tar=torch.from_numpy(target[None,:,lo:hi]);mix=torch.from_numpy(x[None,:,lo:hi])
        v=tactile_terms(pred,tar,mix)
        grad=torch.autograd.grad(auxiliary_loss(v),pred)[0]
        if not torch.isfinite(grad).all():raise ValueError("Nonfinite counterfactual gradient")
        cand=old.digital(pipe,y,lo,hi)
        denom=(tar.square().sum() if bool(tar.any()) else mix.square().sum())/240
        grip=((envelope(pred)-envelope(tar)).square().sum(-1)/denom).detach()[0].tolist()
        wavegrad=torch.autograd.grad(.5*(pred-tar).square().sum()/(denom*240),pred)[0]
        ar[k]={"rms_error_per_grip":grip,"original_residual_wave_gradient_l2":float(wavegrad.double().norm()),"loss":[float(u.detach()) for u in v],"total":float(auxiliary_loss(v).detach()),
               "gradient_l2":float(grad.double().norm()),"input_hash":old.digest(y.tobytes()),
               "digital":old.metric(ref,baseline,cand,target,lo,hi,"nuisance" if role=="speech" else "retained")}
    if ar["identity"]["total"]!=0 or ar["identity"]["gradient_l2"]!=0:
        raise ValueError("Aux identity not exact zero")
    # Original waveform gradient is nonzero at silent output when target is active.
    if target[:,lo:hi].any():
        if ar["zero"]["gradient_l2"]!=0 or ar["zero"]["original_residual_wave_gradient_l2"]<=0:
            raise ValueError("Unexpected zero-output RMS gradient")
        if ar["attenuate"]["total"]<=0:raise ValueError("Physical attenuation sanity failed")
        for j,k in enumerate(("left_grip_attenuate","right_grip_attenuate")):
            vals=ar[k]["rms_error_per_grip"]
            if vals[1-j]!=0 or (bool(target[j,lo:hi].any()) and vals[j]<=0):
                raise ValueError("Per-grip isolation sanity failed")
    else:
        if not 0<ar["nuisance_leak_quarter"]["total"]<ar["nuisance_leak_half"]["total"]<ar["retain_all"]["total"]:
            raise ValueError("Nuisance envelope monotonicity failed")
    return meta,ar

def run(a,parent,cfg,gen,renderer,plan):
    head,opt=cont.model_and_optimizer(parent,cfg);head.eval()
    params=tuple(head.parameters());gr=[];groups=[];rows=[];failed=[];diagnostic_rows=[]
    by_attempt=defaultdict(list)
    for row in plan["rows"]:by_attempt[row["attempt"]].append(row)
    with subprocess.Popen([str(renderer[2]),str(renderer[0]),"reference-pipe",str(renderer[1])],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for attempt,items in sorted(by_attempt.items()):
            results=[];bad=[]
            for item in items:
                try:s=gen.sample(1,"train",item["draw"],roles=(item["role"],))
                except ValueError as e:bad.append({**item,"reason":str(e)});continue
                m=s.metadata["sources"][0]
                if m["id"]!=item["source_id"] or m["source_sha256"]!=item["source_sha256"]:raise ValueError("Frozen preflight source drift")
                results.append((item,s))
            if bad:
                failed.extend(bad);continue
            gbase=gaux=None
            for item,s in results:
                x=s.mixture;target=s.targets[1]+s.targets[2];lo,hi=s.score_start,s.score_stop
                old_values=old.terms(head,s,"n1")
                base,aux=terms(head,s)
                if not all(torch.equal(u.detach(),v.detach()) for u,v in zip(old_values,base)):
                    raise ValueError("Exact original full-band loss drift")
                # Three gradients on actual parent: old/base exact parity
                # and independent auxiliary. No optimizer update.
                gb_legacy=torch.autograd.grad(base_loss(old_values),params)
                gb=torch.autograd.grad(base_loss(base),params,retain_graph=True)
                if not all(torch.equal(u,v) for u,v in zip(gb_legacy,gb)):
                    raise ValueError("Original gradient drift")
                component_grad=[norm(torch.autograd.grad(v,params,retain_graph=True))
                                if bool(v.detach()>0) else 0. for v in aux]
                ga=torch.autograd.grad(auxiliary_loss(aux),params)
                gbase=add(gbase,gb);gaux=add(gaux,ga)
                rec={**item,"base":list(map(lambda v:float(v.detach()),base)),
                     "aux":list(map(lambda v:float(v.detach()),aux)),"base_grad":norm(gb),"aux_grad":norm(ga),
                     "base_nonzero_grad_tensors":sum(int(torch.count_nonzero(v)>0) for v in gb),
                     "aux_nonzero_grad_tensors":sum(int(torch.count_nonzero(v)>0) for v in ga),
                     "aux_component_grad_l2":component_grad,
                     "mixture_sha256":old.digest(x.tobytes()),"targets_sha256":old.digest(s.targets.tobytes()),
                     "score_start":lo,"score_stop":hi,"scored_mixture_sha256":old.digest(x[:,lo:hi].tobytes()),
                     "scored_target_sha256":old.digest(target[:,lo:hi].tobytes()),
                     "metadata_sha256":old.digest(old.canonical(s.metadata))}
                gr.append(rec)
                meta,ar=evaluate_counterfactuals(s,item["role"],pipe)
                rows.append({"source":rec,"counterfactual_metadata":meta,"counterfactuals":ar})
            groups.append({"attempt":attempt,"roles":[r["role"] for r,s in results],
                           "base_grad":norm(gbase)/len(results),"aux_grad":norm(gaux)/len(results)})
            print(json.dumps({"preflight_attempt":attempt,"draws":len(results)}),flush=True)
        # Supplemental actual train-only cases, no parent gradients or
        # optimizer use and no influence on coefficient calibration.
        for item in plan["supplementary_diagnostics"]:
            try:
                if item["kind"]=="overlap":
                    s=gen.sample(2,"train",item["draw"],roles=("speech","effects"),
                        diagnostic=True,quiet_effect_db=item["quiet_effect_db"])
                else:
                    source=gen.bank.by_id[item["sources"][0]["source_id"]]
                    s=OnDemandGenerator(FixedRowBank(gen.bank,source),seed=cfg["seed"],config=GeneratorConfig()).sample(1,"train",item["draw"],roles=("effects",))
            except ValueError as e:
                diagnostic_rows.append({**item,"unavailable":str(e)});continue
            actual=[(r["id"],r["source_sha256"]) for r in s.metadata["sources"]]
            if actual!=[(r["source_id"],r["source_sha256"]) for r in item["sources"]]:
                raise ValueError("Frozen supplementary diagnostic identity drift")
            try:meta,ar=evaluate_counterfactuals(s,"effects",pipe)
            except ValueError as e:
                if str(e)!="Non-dialogue present only outside scored span; diagnostic unsupported":raise
                diagnostic_rows.append({**item,"unavailable":str(e)});continue
            lo,hi=s.score_start,s.score_stop
            diagnostic_rows.append({**item,"mixture_sha256":old.digest(s.mixture.tobytes()),
                "target_sha256":old.digest(s.targets.tobytes()),"scored_target_sha256":old.digest(s.targets[...,lo:hi].tobytes()),
                "metadata_sha256":old.digest(old.canonical(s.metadata)),"score_start":lo,"score_stop":hi,
                "counterfactual_metadata":meta,"counterfactuals":ar})
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError("Actual renderer failed")
    calibration=calibrate(gr,groups)
    # No cherry-picked success: exact eight attempts must all produce all roles.
    if failed or len(gr)!=len(plan["rows"]) or len(groups)!=ATTEMPTS:
        calibration={**calibration,"pass":False,"reason":"Frozen full matched attempt support unavailable"}
    old.verify_opt(head,opt,920)
    if any(not torch.equal(v,parent["model"][k]) for k,v in head.state_dict().items()):
        raise ValueError("Parent model mutated")
    # Counterfactual loss vs renderer ranking is a diagnostic; explicitly
    # summarize anchor, attenuate, quiet, timing and nuisance responses.
    summary={}
    for role in plan["binding"]["roles"]:
        rr=[r for r in rows if r["source"]["role"]==role]
        for arm in ARMS:
            ss=[r["counterfactuals"][arm] for r in rr if arm in r["counterfactuals"] and "digital" in r["counterfactuals"][arm]]
            if ss:summary[role+"/"+arm]={"draws":len(ss),"median_aux":float(np.median([v["total"] for v in ss])),
                "median_gradient":float(np.median([v["gradient_l2"] for v in ss])),
                "strict":[sum(v["digital"]["strict"] for v in ss),sum(v["digital"]["active"] for v in ss)],
                "quiet":[sum(v["digital"]["quiet_retained"] for v in ss),sum(v["digital"]["quiet"] for v in ss)],
                "onsets":[sum(v["digital"]["onsets_retained"] for v in ss),sum(v["digital"]["onsets"] for v in ss)],
                "candidate_energy":sum(v["digital"]["candidate_energy"] or 0 for v in ss),
                "unwanted":sum(v["digital"]["nuisance_positive"] or 0 for v in ss)}
    coverage={r:{"draws":sum(z["role"]==r for z in gr),
        "recordings":len({z["recording"] for z in gr if z["role"]==r}),
        "conservative_groups":len({z["leakage_component"] for z in gr if z["role"]==r})}
        for r in plan["binding"]["roles"]}
    return {"binding":plan["binding"],"plan_sha256":a.plan_sha256,"coverage":coverage,"calibration":calibration,
        "rows":rows,"update_gradients":groups,"unavailable":failed,"summary":summary,"supplementary_diagnostics":diagnostic_rows,"optimizer_updates":0,
        "scope":"TRAIN-only actual counterfactual/gradient diagnostic; no development or test media, no model qualification"}

def common_args(p):
    p.add_argument("--base-index",type=Path,action="append",required=True)
    p.add_argument("--train-index",type=Path,action="append",default=[])
    p.add_argument("--parent",type=Path,required=True);p.add_argument("--parent-sha256",required=True)
    p.add_argument("--parent-dev-plan",type=Path,required=True)
    p.add_argument("--renderer-dll",type=Path,required=True);p.add_argument("--renderer-profile",type=Path,required=True)
    p.add_argument("--dotnet",required=True)

def write(path,obj):
    with path.open("xb") as f:os.fchmod(f.fileno(),0o600);f.write(old.canonical(obj))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("plan","run"));common_args(p)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--plan",type=Path);p.add_argument("--plan-sha256")
    p.add_argument("--approved-by-root",action="store_true")
    a=p.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    parent,cfg,bank,gen,renderer,binding,*_=load_context(a)
    plan=freeze(gen,bank,binding)
    if a.mode=="plan":write(a.output,plan);return
    if not a.approved_by_root or not a.plan or not a.plan_sha256 or old.sha(a.plan)!=a.plan_sha256 or old.canonical(json.loads(a.plan.read_bytes()))!=old.canonical(plan):
        raise ValueError("Approved exact freeze required")
    write(a.output,run(a,parent,cfg,gen,renderer,plan))
if __name__=="__main__":main()
