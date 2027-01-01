"""Separate N2 zero-baseline research experiment: balanced vs mixed-control.

Exact preserved original Adam200 baseline, frozen dev generator/renderer/gates,
original model/loss/optimizer, actual train-only QA common support. No production
activation or phase progression. The original positive-parent runner is unchanged.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json, math, random, time
from pathlib import Path
import numpy as np
import torch

import train_expanded_curriculum as old
from continue_expanded_curriculum import (
    model_and_optimizer, load_exact_checkpoint, contract_resume, history_check,
    atomic_checkpoint, publish_evaluated_checkpoint, evaluated_due,
    exposure_receipt, corpus_identity, conservative_components,
)
from verify_n2_zero_baseline import verify_rollback
from on_demand_curriculum import SourceBank, OnDemandGenerator, GeneratorConfig
from recording_deck_curriculum import RecordingDeckOnDemandGenerator, recording_identity
from n2_level_plan import load_qa, build_plan, level, occupancy
from n2_shared_level_sampler import N2SharedLevelGenerator, SCHEMA as BALANCE_SCHEMA, CANDIDATE_GEOMETRIES
from train_source_qa import dbfs

SCHEMA="HB-N2-ZERO-BASELINE-LEVEL-EXPERIMENT-1"
DEPENDENCIES=("train_n2_rollback_levels.py","verify_n2_zero_baseline.py","n2_level_plan.py",
 "n2_shared_level_sampler.py","train_source_qa.py","continue_expanded_curriculum.py",
 "recording_deck_curriculum.py","train_expanded_curriculum.py","on_demand_curriculum.py",
 "causal_separator.py","subband.py","n1_mixture_objective_audit.py","n1_n2_poc.py",
 "digital_replay.py","train_preliminary.py")


def actual_balance_receipt(history,bank,plan,previous_step=0):
    """Successful optimizer draws only: actual native/placed/gain exposure."""
    independent=conservative_components(bank)
    slots=defaultdict(lambda:{"native":[],"post":[],"gain":[],"source_gain":[],"master_gain":[],"occupancy":[],"source_ids":set(),
        "recordings":set(),"components":set(),"prior_recordings":set(),"prior_components":set(),"corpora":Counter(),"matches":0,"shared":0,
        "attempted_placements":0,"requested_strata":Counter(),"target_vs_achieved":Counter(),"quiet_tail":set(),"sparse_tail":set(),
        "quiet_tail_active_blocks":0,"quiet_tail_scored_blocks":0,"quiet_tail_draws":0,
        "sparse_tail_active_blocks":0,"sparse_tail_scored_blocks":0,"sparse_tail_draws":0})
    for h in history:
        if "step" not in h or "failed" in h:continue
        for e in h["exposure"]:
            m=e["metadata"];src=m["sources"][0];row=bank.by_id[src["id"]]
            if row.split!="train" or row.sha256!=src["source_sha256"] or row.role not in ("effects","music"):
                raise ValueError("Actual rollback exposure outside exact N2 train bank")
            if src["role"]!=row.role or e["role"]!=row.role:
                raise ValueError("Actual rollback exposure role drift")
            rec=recording_identity(row);d=m.get("selection_deck",{})
            if d.get("recording_identity")!=rec:
                raise ValueError("Actual exposure recording identity drift")
            if d.get("shared_plan_sha256",plan.plan_sha256)!=plan.plan_sha256:
                raise ValueError("Actual shared plan identity drift")
            arm=d.get("balance_arm","unconditional")
            native=dbfs(src["native_scored_rms"])
            post=dbfs(src["native_scored_rms"]*src["source_gain"]*m["common_mastering_gain"])
            gain=dbfs(src["source_gain"]*m["common_mastering_gain"])
            occ=src["active_scored_blocks"]/(m["score_samples"]/240)
            if not 0<=occ<=1:raise ValueError("Actual scored occupancy invalid")
            for key in (row.role,f"{row.role}/{arm}",f"{row.role}/corpus:{corpus_identity(row)}"):
                a=slots[key]
                a["native"].append(native);a["post"].append(post);a["gain"].append(gain);a["occupancy"].append(occ)
                a["source_gain"].append(dbfs(src["source_gain"]));a["master_gain"].append(m["common_mastering_gain"])
                a["source_ids"].add(row.id);a["recordings"].add(rec);a["components"].add(independent[row.id])
                if h["step"]<=previous_step:
                    a["prior_recordings"].add(rec);a["prior_components"].add(independent[row.id])
                a["corpora"][corpus_identity(row)]+=1
                if d.get("balance_arm")=="shared-native":
                    a["shared"]+=1;a["matches"]+=int(d["matched_native_stratum"])
                    a["attempted_placements"]+=int(d["candidate_natural_placements_attempted"])
                    a["requested_strata"][d["shared_stratum"]]+=1
                    a["target_vs_achieved"][d["shared_stratum"]+" -> "+level(native)+"/"+occupancy(occ)]+=1
                if plan.records[(row.role,rec)]["level"]=="<-45":
                    a["quiet_tail"].add(rec);a["quiet_tail_draws"]+=1
                    a["quiet_tail_active_blocks"]+=src["active_scored_blocks"];a["quiet_tail_scored_blocks"]+=m["score_samples"]//240
                if plan.records[(row.role,rec)]["occupancy"]=="<.25":
                    a["sparse_tail"].add(rec);a["sparse_tail_draws"]+=1
                    a["sparse_tail_active_blocks"]+=src["active_scored_blocks"];a["sparse_tail_scored_blocks"]+=m["score_samples"]//240
    def quant(v):
        a=[x for x in v if x is not None and math.isfinite(x)]
        return {"n":len(a),"p10":float(np.percentile(a,10)),"median":float(np.median(a)),
                "p90":float(np.percentile(a,90))} if a else {"n":0}
    return {k:{"successful_draws":len(a["native"]),"native_rms_dbfs":quant(a["native"]),
                "post_gain_rms_dbfs":quant(a["post"]),"actual_gain_db":quant(a["gain"]),
                "source_gain_db":quant(a["source_gain"]),"common_mastering_gain":quant(a["master_gain"]),
                "scored_active_fraction":quant(a["occupancy"]),
                "native_strata":dict(Counter(level(x) for x in a["native"])),
                "post_gain_strata":dict(Counter(level(x) for x in a["post"])),
                "occupancy_strata":dict(Counter(occupancy(x) for x in a["occupancy"])),
                "corpus_draws":dict(a["corpora"]),"source_ids":len(a["source_ids"]),
                "original_recording_keys":len(a["recordings"]),"independent_components":len(a["components"]),
                "reference_local_step":previous_step,
                "new_recordings_since_reference":len(a["recordings"]-a["prior_recordings"]),
                "new_independent_components_since_reference":len(a["components"]-a["prior_components"]),
                "quiet_tail_recordings_exposed":len(a["quiet_tail"]),"sparse_tail_recordings_exposed":len(a["sparse_tail"]),
                "quiet_tail_draws":a["quiet_tail_draws"],"quiet_tail_active_blocks":a["quiet_tail_active_blocks"],
                "quiet_tail_scored_blocks":a["quiet_tail_scored_blocks"],
                "sparse_tail_draws":a["sparse_tail_draws"],"sparse_tail_active_blocks":a["sparse_tail_active_blocks"],
                "sparse_tail_scored_blocks":a["sparse_tail_scored_blocks"],
                "shared_draws":a["shared"],"matched_native_strata":a["matches"],
                "attempted_natural_placements":a["attempted_placements"],
                "requested_shared_strata":dict(a["requested_strata"]),
                "target_vs_achieved_strata":dict(a["target_vs_achieved"])}
            for k,a in sorted(slots.items())}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design",choices=("balanced","mixed-control"),required=True)
    p.add_argument("--baseline",type=Path,required=True);p.add_argument("--baseline-sha256",required=True)
    p.add_argument("--ancestor",type=Path,required=True);p.add_argument("--ancestor-sha256",required=True)
    p.add_argument("--parent-dev-plan",type=Path,required=True)
    p.add_argument("--base-index",type=Path,action="append",required=True)
    p.add_argument("--train-index",type=Path,action="append",default=[])
    p.add_argument("--qa-db",type=Path,required=True);p.add_argument("--qa-sha256",required=True)
    p.add_argument("--level-plan-sha256",required=True)
    p.add_argument("--renderer-dll",type=Path,required=True);p.add_argument("--renderer-profile",type=Path,required=True)
    p.add_argument("--dotnet",required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--updates",type=int,required=True);p.add_argument("--check-every",type=int,default=200)
    p.add_argument("--resume-sha256");p.add_argument("--validate-only",action="store_true")
    p.add_argument("--allow-zero-baseline-research",action="store_true")
    a=p.parse_args(argv)
    if a.updates<=0 or a.check_every<=0:
        raise ValueError("Positive rollback research update budget/cadence required")
    # The exact original N2 parent used one CPU thread. Configure before any
    # model/state initialization; restore the parent RNG after initialization.
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    v=verify_rollback(baseline=a.baseline,baseline_sha=a.baseline_sha256,
        ancestor=a.ancestor,ancestor_sha=a.ancestor_sha256,panel_path=a.parent_dev_plan,
        base_indexes=a.base_index,train_indexes=a.train_index,renderer=renderer,
        allow_zero_baseline=a.allow_zero_baseline_research)
    parent=v.state;cfg=v.config;panel_bytes=v.panel_bytes;panel=json.loads(panel_bytes);parent_eval=v.evaluation
    base=SourceBank.from_indexes(a.base_index,cache_bytes=256*1024*1024)
    train=SourceBank.from_indexes([*a.base_index,*a.train_index],cache_bytes=256*1024*1024)
    if [i["sha256"] for i in base.indexes]!=v.receipt["original_index_sha256"] or [i["sha256"] for i in train.indexes]!=v.receipt["original_index_sha256"]+v.receipt["additive_train_index_sha256"]:
        raise ValueError("Validated rollback index bytes changed")
    qa,binding=load_qa(a.qa_db,a.qa_sha256,train)
    plan=build_plan(train,qa,a.qa_sha256,binding)
    if plan.plan_sha256!=a.level_plan_sha256:
        raise ValueError("Exact preregistered level/occupancy plan SHA required")
    if a.design=="balanced":
        gen=N2SharedLevelGenerator(train,plan,cfg["seed"],GeneratorConfig())
    else:
        gen=RecordingDeckOnDemandGenerator(train,seed=cfg["seed"],config=GeneratorConfig())
    # Old development bank, seed, generator, plan and actual renderer untouched.
    dev=OnDemandGenerator(base,seed=cfg["dev_seed"],config=GeneratorConfig())
    global_parent=200
    # The validation helper initialized exact state without forward/update. Set
    # threads only once, then load exact original Adam/model for this experiment.
    if cfg["threads"]!=1:raise ValueError("Exact original N2 CPU thread setting differs")
    head,opt=model_and_optimizer(parent,cfg)
    roots=Path(__file__).resolve().parent
    files={n:old.sha(roots/n) for n in DEPENDENCIES}
    config={"schema":SCHEMA,"scope":"isolated N2 zero-baseline research, not representative DnR or production",
        "design":a.design,"stage":"n2","phase":1,"parent_checkpoint_sha256":a.baseline_sha256,
        "original_ancestor_sha256":a.ancestor_sha256,"parent_global_step":global_parent,
        "original_parent_config":cfg,"parent_panel_sha256":v.receipt["frozen_dev_plan_sha256"],
        "base_index_sha256":v.receipt["original_index_sha256"],"additive_train_index_sha256":v.receipt["additive_train_index_sha256"],
        "qa_db_sha256":a.qa_sha256,"level_plan_sha256":plan.plan_sha256,"qa_binding_sha256":plan.receipt["qa_binding_sha256"],
        "selection_schema":BALANCE_SCHEMA if a.design=="balanced" else "HB-PHASE1-ALTERNATING-RECORDING-DECK-1",
        "candidate_geometries":CANDIDATE_GEOMETRIES if a.design=="balanced" else 1,
        "roles":cfg["roles"],"seed":cfg["seed"],"dev_seed":cfg["dev_seed"],"renderer":v.receipt["renderer"],
        "source_files":files,"additional_update_budget":a.updates,"check_every":a.check_every,
        "loss":cfg["loss"],"lr":cfg["lr"],"threads":cfg["threads"],"quiet_rms":cfg["quiet_rms"],
        "music_replay_every":cfg["music_replay_every"],"train_census":train.census()}
    prior={"ids":[],"families":[]} # actual local zero baseline history, not fabricated exposure
    if a.resume_sha256:
        state=load_exact_checkpoint(a.output/"current.pt",a.resume_sha256)
        step,attempts=contract_resume(state,config,(a.output/"dev-plan.json").read_bytes(),panel_bytes,
                                       (a.output/"prior-exposures.json").read_bytes(),old.canonical(prior),a.updates)
        head.load_state_dict(state["model"],strict=True);opt.load_state_dict(state["optimizer"])
        old.verify_opt(head,opt,global_parent+step)
        history,evals=state["history"],state["evaluations"]
        torch.set_rng_state(state["torch_rng"]);random.setstate(state["python_rng"])
    else:
        step=0;attempts=0;history=[]
        evals=[{"step":0,"global_step":global_parent,"evaluation":parent_eval,
                "receipt":"exact preserved actual evaluated zero-local-update baseline"}]
        torch.set_rng_state(parent["torch_rng"]);random.setstate(parent["python_rng"])
    if a.validate_only:
        print(json.dumps({"validated":True,"config":config,"baseline_receipt":v.receipt,
                          "level_plan":plan.receipt,"resume_step":step},indent=2))
        return
    if not a.resume_sha256:
        a.output.mkdir(mode=0o700,parents=True,exist_ok=False)
        (a.output/"dev-plan.json").write_bytes(panel_bytes)
        old.save_json(a.output/"config.json",config);old.save_json(a.output/"prior-exposures.json",prior)
        old.save_json(a.output/"level-plan.json",plan.receipt);old.save_json(a.output/"zero-baseline-receipt.json",v.receipt)
        # One original WOLA parity forward on a train source only; no heldout
        # regeneration or duplicate baseline evaluation. Restore RNG again
        # after initialization/preflight so first update begins at exact origin.
        s=gen.sample(1,"train",0,roles=(cfg["roles"][0],))
        x=torch.from_numpy(s.mixture[None])
        with torch.inference_mode():
            _,_,w=old.predict(head,x);legacy=old.full_sequence(old.SoloStage(head,"n2"),x)[:,1:]
            if not torch.equal(w,legacy) and (w-legacy).abs().max()>2e-6:
                raise ValueError("Actual original WOLA parity failed")
        old.save_json(a.output/"preflight.json",{"full_wola_max_abs":float((w-legacy).abs().max()),
                      "legal_input":old.valid_pcm(s.mixture),"parent_panel_sha256":v.receipt["frozen_dev_plan_sha256"]})
        torch.set_rng_state(parent["torch_rng"]);random.setstate(parent["python_rng"])
    def derived_receipts():
        old.save_json(a.output/"exposure.json",exposure_receipt([],history,train))
        previous=max((e["step"] for e in evals if e["step"]<step),default=0)
        old.save_json(a.output/"balance.json",actual_balance_receipt(history,train,plan,previous))
    def checkpoint():
        old.verify_opt(head,opt,global_parent+step)
        z={"config":config,"panel_sha256":v.receipt["frozen_dev_plan_sha256"],"step":step,"attempts":attempts,
           "model":head.state_dict(),"optimizer":opt.state_dict(),"history":history,"evaluations":evals,
           "torch_rng":torch.get_rng_state(),"python_rng":random.getstate()}
        h=atomic_checkpoint(a.output/"current.pt",z);derived_receipts();return h
    def finish_eval():
        ev=old.evaluate(head,dev,panel,"n2",renderer)
        evals.append({"step":step,"global_step":global_parent+step,"evaluation":ev})
        h=checkpoint();publish_evaluated_checkpoint(a.output,h)
        print("evaluated",step,"global",global_parent+step,json.dumps(ev["summary"]),h,flush=True)
    if not a.resume_sha256:checkpoint()
    else:derived_receipts()
    if evaluated_due(step,a.updates,a.check_every):
        if not any(e["step"]==step for e in evals):finish_eval()
        else:publish_evaluated_checkpoint(a.output,a.resume_sha256)
    start=time.monotonic()
    while step<a.updates:
        head.train();opt.zero_grad(set_to_none=True);attempts+=1
        examples=[];bad=[]
        # Exact original N2 role cadence: one music and one effects isolated
        # source each ordinary Adam update. Shared arm same target stratum per role.
        for role in cfg["roles"]:
            try:s=gen.sample(1,"train",attempts-1,roles=(role,));examples.append((role,s))
            except ValueError as exc:bad.append({"role":role,"error":str(exc)})
        if bad:
            history.append({"attempt":attempts,"failed":bad})
            if attempts>max(50,a.updates*3):raise ValueError("Too many actual generation failures")
            continue
        vals=np.zeros(3);exposure=[]
        for role,s in examples:
            losses=old.terms(head,s,"n2");loss=losses[0]+losses[1]+20*losses[2]
            if not torch.isfinite(loss):raise ValueError("Nonfinite actual loss")
            (loss/len(examples)).backward();vals+=np.array([float(x.detach()) for x in losses])/len(examples)
            exposure.append({"role":role,"score_seconds":(s.score_stop-s.score_start)/48000,"metadata":s.metadata})
        norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();step+=1
        history.append({"attempt":attempts,"step":step,"loss":vals.tolist(),"raw_gradient_norm":norm,"exposure":exposure})
        if step%20==0:print("step",step,"global",global_parent+step,"loss",vals.tolist(),"seconds",round(time.monotonic()-start,2),flush=True)
        if step%50==0:checkpoint()
        if evaluated_due(step,a.updates,a.check_every):checkpoint();finish_eval()
    old.save_json(a.output/"result.json",{"config":config,"step":step,"global_step":global_parent+step,
        "attempts":attempts,"evaluations":evals,"checkpoint_sha256":old.sha(a.output/"current.pt"),
        "exposure_sha256":old.sha(a.output/"exposure.json"),"balance_sha256":old.sha(a.output/"balance.json")})


if __name__=="__main__":
    main()
