"""Prospective paired N1 objective candidate/control; no production or Phase2.

Exact root-approved actual train preflight, parent Adam920, shared ordinary
full-band loss and replay. Stop both at 200 interim; optional same config
resume to 400 each only after root review. No self-execution by preparer.
"""
from __future__ import annotations
import argparse,json,random,time
from pathlib import Path
import numpy as np
import torch
import train_expanded_curriculum as old
import continue_expanded_curriculum as cont
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig
from preflight_n1_tactile_envelope import common_args,load_context,freeze,PARENT
from n1_tactile_envelope_objective import terms,base_loss,auxiliary_loss,SCHEMA

BUDGET=400
CADENCE=200

def compare_histories(a,b):
    """Exact paired successful attempts and source/geometry receipts."""
    def key(h):
        return [{"attempt":v["attempt"],"step":v.get("step"),"failed":v.get("failed"),
                 "exposure":v.get("exposure")} for v in h]
    if a["step"]!=b["step"] or a["attempts"]!=b["attempts"] or key(a["history"])!=key(b["history"]):
        raise ValueError("Paired input/exposure mismatch")
    ca,cb=dict(a["config"]),dict(b["config"])
    arms={ca.pop("arm"),cb.pop("arm")};ca.pop("applied_coefficient");cb.pop("applied_coefficient")
    if arms!={"control","candidate"} or ca!=cb:raise ValueError("Paired experiment configuration mismatch")
    return {"paired":True,"updates":a["step"],"attempts":a["attempts"],
            "exposure_sha256":old.digest(old.canonical(key(a["history"])))}

def main():
    p=argparse.ArgumentParser(description=__doc__);common_args(p)
    p.add_argument("--arm",choices=("control","candidate"),required=True)
    p.add_argument("--preflight",type=Path,required=True);p.add_argument("--preflight-sha256",required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--stop-after",type=int,choices=(200,400),default=200)
    p.add_argument("--resume-sha256");p.add_argument("--validate-only",action="store_true")
    p.add_argument("--approved-by-root",action="store_true")
    a=p.parse_args()
    if not a.validate_only and not a.approved_by_root:raise ValueError("Explicit matched experiment authorization required")
    # Original pair uses parent's thread setting, same across arms; one
    # inter-op, deterministic algorithms and exact RNG/Adam state.
    parent,cfg,train,gen,renderer,binding,prior,panel_bytes,panel,parent_eval=load_context(a)
    torch.set_num_threads(cfg["threads"]);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if old.sha(a.preflight)!=a.preflight_sha256:raise ValueError("Exact preflight bytes required")
    pf=json.loads(a.preflight.read_bytes());cal=pf["calibration"]
    expected_plan=freeze(gen,train,binding)
    if pf["binding"]!=binding or pf["optimizer_updates"]!=0 or pf["plan_sha256"]!=old.digest(old.canonical(expected_plan)):
        raise ValueError("Preflight config/frozen plan mismatch")
    if not cal["pass"] or not 0<cal["coefficient"]<=1 or cal["scaled_ratio_of_update_medians"]>.25+1e-12 or any(v>.25+1e-12 for v in cal["scaled_role_medians"].values()):
        raise ValueError("Prospectively calibrated gradient bounds not satisfied")
    coefficient=cal["coefficient"] if a.arm=="candidate" else 0.
    head,opt=cont.model_and_optimizer(parent,cfg)
    base=SourceBank.from_indexes(a.base_index,cache_bytes=256*1024*1024)
    dev=OnDemandGenerator(base,seed=cfg["dev_seed"],config=GeneratorConfig())
    roles=binding["roles"];global_parent=920
    config={"schema":SCHEMA,"scope":"matched N1 Phase1 tactile-envelope diagnostic only","arm":a.arm,
        "stage":"n1","phase":1,"parent_checkpoint_sha256":PARENT,"parent_global_step":920,
        "original_parent_config":cfg,"parent_panel_sha256":binding["panel_sha256"],
        "base_index_sha256":binding["base_index_sha256"],"additive_train_index_sha256":binding["additive_train_index_sha256"],
        "prior_exposure_sha256":binding["prior_exposure_sha256"],"train_census":train.census(),
        "selection_schema":cont.SCHEMA,"roles":roles,"seed":cfg["seed"],"dev_seed":cfg["dev_seed"],
        "renderer":binding["renderer"],"source_files":binding["source_files"],"additional_update_budget":BUDGET,
        "check_every":CADENCE,"loss":cfg["loss"],"lr":cfg["lr"],"threads":cfg["threads"],"quiet_rms":cfg["quiet_rms"],
        "music_replay_every":cfg["music_replay_every"],"preflight_sha256":a.preflight_sha256,
        "calibrated_coefficient":cal["coefficient"],"applied_coefficient":coefficient,
        "auxiliary":"shared score RMS+signed adjacent-hop differences; absent residual RMS only; fixed EPS; full original clean-relative spectral/WOLA/PCM20 retained"}
    if a.resume_sha256:
        state=cont.load_exact_checkpoint(a.output/"current.pt",a.resume_sha256)
        step,attempts=cont.contract_resume(state,config,(a.output/"dev-plan.json").read_bytes(),panel_bytes,
            (a.output/"prior-exposures.json").read_bytes(),old.canonical(prior),BUDGET)
        head.load_state_dict(state["model"],strict=True);opt.load_state_dict(state["optimizer"])
        old.verify_opt(head,opt,global_parent+step)
        history,evals=state["history"],state["evaluations"]
        torch.set_rng_state(state["torch_rng"]);random.setstate(state["python_rng"])
    else:
        step=0;attempts=0;history=[]
        evals=[{"step":0,"global_step":global_parent,"evaluation":parent_eval,
                "receipt":"exact evaluated parent checkpoint, unchanged renderer/dev panel"}]
        torch.set_rng_state(parent["torch_rng"]);random.setstate(parent["python_rng"])
    if step>a.stop_after:raise ValueError("Stop boundary precedes resumed checkpoint")
    if a.validate_only:
        print(json.dumps({"validated":True,"config":config,"step":step,"attempts":attempts},indent=2));return
    if not a.resume_sha256:
        a.output.mkdir(mode=0o700,parents=True,exist_ok=False)
        (a.output/"dev-plan.json").write_bytes(panel_bytes)
        old.save_json(a.output/"config.json",config);old.save_json(a.output/"prior-exposures.json",prior)
    def checkpoint():
        old.verify_opt(head,opt,global_parent+step)
        z={"config":config,"panel_sha256":binding["panel_sha256"],"step":step,"attempts":attempts,
           "model":head.state_dict(),"optimizer":opt.state_dict(),"history":history,"evaluations":evals,
           "torch_rng":torch.get_rng_state(),"python_rng":random.getstate()}
        h=cont.atomic_checkpoint(a.output/"current.pt",z)
        old.save_json(a.output/"exposure.json",cont.exposure_receipt(parent["history"],history,train))
        return h
    def evaluate():
        ev=old.evaluate(head,dev,panel,"n1",renderer)
        evals.append({"step":step,"global_step":global_parent+step,"evaluation":ev})
        h=checkpoint();cont.publish_evaluated_checkpoint(a.output,h)
        print("evaluated",a.arm,step,global_parent+step,json.dumps(ev["summary"]),h,flush=True)
    if not a.resume_sha256:checkpoint()
    else:old.save_json(a.output/"exposure.json",cont.exposure_receipt(parent["history"],history,train))
    if cont.evaluated_due(step,BUDGET,CADENCE):
        if not any(v["step"]==step for v in evals):evaluate()
        else:cont.publish_evaluated_checkpoint(a.output,a.resume_sha256)
    start=time.monotonic()
    while step<a.stop_after:
        head.train();opt.zero_grad(set_to_none=True);attempts+=1
        examples=[];bad=[]
        active=[r for r in roles if not (r=="music" and (attempts-1)%4)]
        for role in active:
            draw=(attempts-1)//4 if role=="music" else attempts-1
            try:s=gen.sample(1,"train",draw,roles=(role,));examples.append((role,s))
            except ValueError as e:bad.append({"role":role,"error":str(e)})
        if bad:
            history.append({"attempt":attempts,"failed":bad})
            if attempts>max(50,BUDGET*3):raise ValueError("Too many actual generation failures")
            continue
        vv=np.zeros(3);av=np.zeros(3);exposure=[]
        for role,s in examples:
            original,aux=terms(head,s)
            # Both arms execute identical forward/aux math; zero coefficient
            # control has *exact* original graph and gradient, not 0*aux.
            loss=base_loss(original)
            if a.arm=="candidate":loss=loss+coefficient*auxiliary_loss(aux)
            if not torch.isfinite(loss) or not all(torch.isfinite(v) for v in aux):
                raise ValueError("Nonfinite actual objective")
            (loss/len(examples)).backward()
            vv+=np.array([float(v.detach()) for v in original])/len(examples)
            av+=np.array([float(v.detach()) for v in aux])/len(examples)
            exposure.append({"role":role,"score_seconds":(s.score_stop-s.score_start)/48000,"metadata":s.metadata})
        norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();step+=1
        history.append({"attempt":attempts,"step":step,"loss":vv.tolist(),"auxiliary_loss":av.tolist(),
                        "raw_gradient_norm":norm,"exposure":exposure})
        if step%20==0:print("step",a.arm,step,"global",global_parent+step,"base",vv.tolist(),"aux",av.tolist(),"seconds",round(time.monotonic()-start,2),flush=True)
        if step%50==0:checkpoint()
        if cont.evaluated_due(step,BUDGET,CADENCE):checkpoint();evaluate()
    old.save_json(a.output/"result.json",{"config":config,"step":step,"global_step":global_parent+step,
        "attempts":attempts,"evaluations":evals,"checkpoint_sha256":old.sha(a.output/"current.pt"),
        "exposure_sha256":old.sha(a.output/"exposure.json"),"interim":step<BUDGET})
if __name__=="__main__":main()
