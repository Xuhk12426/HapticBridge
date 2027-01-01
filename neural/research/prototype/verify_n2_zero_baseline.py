"""Validate the preserved *actual evaluated zero-additional-update* N2 rollback.

Separate contract from positive-parent continuation. No training, evaluation,
model forward, fake local step, or qualification claim. Exposes verified parent
state for a later independently approved N2 research runner.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import struct
from pathlib import Path

import torch

import train_expanded_curriculum as old
from continue_expanded_curriculum import (
    PARENT_SCOPE, PARENT_LOSS, PARENT_FILES, source_hashes,
    load_exact_checkpoint, history_check, validate_expansions,
    model_and_optimizer,
)
from on_demand_curriculum import SourceBank
from recording_deck_curriculum import RecordingDeckSourceBank

SCHEMA="HB-N2-ORIGINAL-BASELINE-ROLLBACK-CONTRACT-1"
BASELINE_SHA="ea85edd9ed3eb248e3edc2548ee8ee9b3c8c4f32e222084fc7df63c09213ab0a"
ANCESTOR_SHA="5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e"
PANEL_SHA="ab11429c964102aff504f081de86b61d2be44e6305bce66b3729fc57db460f5a"
BASE_HASHES=[
    "8c52f2c02ffc2ae02ab10c93d0e76d0eed05e9b9cb656158b437d2061eafa921",
    "5ea504bfb4d9b313ead529e52005b7ee96d8a9d8f1120c44bfe92c74e0e1551d",
    "4e834feb799a0a77b43609820c694ed065ccfa9de537618fdbf89cf4be844265",
    "1d636f53f06612a820333600178b50cd20295370e1a31e73cf897cd4d63c9984",
    "019ac5e8dafea611f7f4973025f127c2d1afe7171cabe282bb4fbd444fd6cc17",
]
RENDERER_PIN={
    "dll":"200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a",
    "core":"693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb",
    "profile":"dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672",
}
GATE_KEYS={"independent_support","physical_retention","quiet_retention","nuisance_attenuation",
           "no_invented_output","onsets","direction_if_supported","no_invalid_or_missing"}


def exact_tree_equal(a,b,where="root"):
    """Verify semantic container identity and exact tensor/scalar bits.

    Dict ordering is immaterial (state keys identify tensors); list/tuple order
    is significant. Tensor bytes, shapes, dtype and CPU device must agree,
    including signed zero. No optimizer state is synthesized.
    """
    if torch.is_tensor(a) or torch.is_tensor(b):
        if not(torch.is_tensor(a) and torch.is_tensor(b)):
            raise ValueError(f"Tensor type mismatch: {where}")
        if a.dtype!=b.dtype or a.shape!=b.shape or a.device.type!="cpu" or b.device.type!="cpu":
            raise ValueError(f"Tensor dtype/shape/device mismatch: {where}")
        if not bool(torch.isfinite(a).all()) or not bool(torch.isfinite(b).all()):
            raise ValueError(f"Nonfinite tensor state: {where}")
        aa=a.detach().contiguous().reshape(-1).view(torch.uint8)
        bb=b.detach().contiguous().reshape(-1).view(torch.uint8)
        if not torch.equal(aa,bb):
            raise ValueError(f"Tensor bytes differ: {where}")
        return 1
    if isinstance(a,dict) or isinstance(b,dict):
        if not(isinstance(a,dict) and isinstance(b,dict)):
            raise ValueError(f"Dictionary type mismatch: {where}")
        # Avoid Python bool/int key equivalence silently broadening exact keys.
        if {(type(k),k) for k in a}!={(type(k),k) for k in b}:
            raise ValueError(f"Dictionary keys differ: {where}")
        return sum(exact_tree_equal(a[k],b[k],f"{where}.{k}") for k in a)
    if isinstance(a,(tuple,list)) or isinstance(b,(tuple,list)):
        if type(a)!=type(b) or len(a)!=len(b):
            raise ValueError(f"Sequence type/length mismatch: {where}")
        return sum(exact_tree_equal(x,y,f"{where}[{i}]") for i,(x,y) in enumerate(zip(a,b)))
    if type(a)!=type(b):
        raise ValueError(f"Scalar type mismatch: {where}")
    if isinstance(a,float):
        if struct.pack(">d",a)!=struct.pack(">d",b):
            raise ValueError(f"Scalar float bytes differ: {where}")
    elif a!=b:
        raise ValueError(f"Scalar state differs: {where}")
    return 0


def contract_zero_baseline(state,ancestor,panel_bytes,base_hashes,file_hashes,renderer_pin):
    """Independent zero-only metadata and complete ancestor-state contract.

    Call only after the exact pinned checkpoint byte digests pass. No reuse of
    positive-parent contract via fictitious step or modified state.
    """
    cfg=state["config"]
    if type(state["step"]) is not int or state["step"]!=0 or type(state["attempts"]) is not int or state["attempts"]!=0:
        raise ValueError("Rollback requires an actual zero-local-step, zero-attempt checkpoint")
    history_check(state["history"],0,0)
    if cfg.get("stage")!="n2" or cfg.get("phase")!=1 or cfg.get("scope")!=PARENT_SCOPE:
        raise ValueError("Not original independent Phase-1 N2")
    if cfg.get("loss")!=PARENT_LOSS or cfg.get("quiet_rms")!=old.QUIET_RMS:
        raise ValueError("Original loss/quiet gate drift")
    if cfg.get("seed")!=old.SEED or cfg.get("dev_seed")!=old.SEED+79:
        raise ValueError("Original train/dev seed drift")
    if cfg.get("music_replay_every")!=1 or cfg.get("roles")!=["music","effects"]:
        raise ValueError("Original independent N2 role/replay cadence drift")
    if old.PARENT_N2!=ANCESTOR_SHA or cfg.get("parent_checkpoint_sha256")!=ANCESTOR_SHA or cfg.get("parent_step")!=200:
        raise ValueError("Original Adam200 ancestor lineage differs")
    if cfg.get("index_sha256")!=BASE_HASHES or base_hashes!=BASE_HASHES:
        raise ValueError("Exact original five ordered index hashes required")
    if cfg.get("source_files")!={f:file_hashes[f] for f in PARENT_FILES}:
        raise ValueError("Original model/trainer/generator source bytes drift")
    if cfg.get("renderer")!=RENDERER_PIN or renderer_pin!=RENDERER_PIN:
        raise ValueError("Exact original core/renderer/profile hashes required")
    if old.digest(panel_bytes)!=PANEL_SHA or state.get("panel_sha256")!=PANEL_SHA:
        raise ValueError("Exact original N2 dev-plan bytes required")
    panel=json.loads(panel_bytes)
    if not isinstance(panel,list) or not panel or old.canonical(panel)!=panel_bytes:
        raise ValueError("Original dev plan canonical bytes differ")
    if len(state["evaluations"])!=1 or state["evaluations"][0].get("step")!=0:
        raise ValueError("Missing actual stored zero-step baseline evaluation")
    ev=state["evaluations"][0]["evaluation"]
    if not {"summary","rows","unavailable","phase1_component_checks","phase1_component_pass"}.issubset(ev):
        raise ValueError("Missing baseline evaluation receipt")
    checks=ev["phase1_component_checks"]
    if not ev["summary"] or set(checks)!=GATE_KEYS or any(type(v) is not bool for v in checks.values()):
        raise ValueError("Incomplete measured gate receipt")
    if ev["phase1_component_pass"] is not False or all(checks.values()):
        raise ValueError("Exact baseline failed gate; no qualifying rollback claim")
    key=lambda r:(r["role"],r["family"],r["index"])
    if [key(r) for r in ev["rows"]]!=[key(r) for r in panel if "unavailable" not in r]:
        raise ValueError("Actual stored baseline evaluation row coverage drift")
    if ev["unavailable"]!=[r for r in panel if "unavailable" in r]:
        raise ValueError("Actual stored baseline unavailable-row coverage drift")
    if "torch_rng" not in state or "python_rng" not in state:
        raise ValueError("Missing original zero-step RNG replay states")
    if ancestor.get("cursor")!=200:
        raise ValueError("Ancestor is not the exact original Adam200 step")
    expected_model={k.removeprefix("n2."):v for k,v in ancestor["model"].items() if k.startswith("n2.")}
    if not expected_model:
        raise ValueError("No original N2 submodule in ancestor")
    model_tensors=exact_tree_equal(state["model"],expected_model,"model")
    optimizer_tensors=exact_tree_equal(state["optimizer"],ancestor["optimizers"]["n2"],"Adam")
    if model_tensors<=0 or optimizer_tensors<=0:
        raise ValueError("Missing original tensor state")
    groups=state["optimizer"]["param_groups"]
    if len(groups)!=1 or groups[0]["lr"]!=cfg["lr"]:
        raise ValueError("Original Adam group/LR mismatch")
    steps=state["optimizer"]["state"]
    if not steps or len(steps)!=len(groups[0]["params"]) or set(steps)!=set(groups[0]["params"]):
        raise ValueError("Original Adam parameter-state identity mismatch")
    for param,st in steps.items():
        if not {"step","exp_avg","exp_avg_sq"}.issubset(st):
            raise ValueError("Original Adam moments missing")
        if not torch.is_tensor(st["step"]) or st["step"].numel()!=1 or float(st["step"])!=200.0:
            raise ValueError("Original Adam step differs")
    return cfg,panel,ev,{"model_tensor_count":model_tensors,"optimizer_tensor_count":optimizer_tensors,
                         "adam_parameter_states":len(steps),"adam_global_step":200}


@dataclass(frozen=True)
class VerifiedN2Rollback:
    # Caller may only use this after independent post-census balanced-deck
    # approval. It is deliberately not a positive evaluated continuation parent.
    state: dict
    config: dict
    panel_bytes: bytes
    evaluation: dict
    receipt: dict


def verify_rollback(*, baseline, baseline_sha, ancestor, ancestor_sha, panel_path,
                    base_indexes, train_indexes, renderer, allow_zero_baseline):
    if not allow_zero_baseline:
        raise ValueError("Explicit zero-baseline research acknowledgement required")
    if baseline_sha!=BASELINE_SHA or ancestor_sha!=ANCESTOR_SHA:
        raise ValueError("Require pinned verified zero baseline and ancestor SHA-256")
    state=load_exact_checkpoint(Path(baseline),BASELINE_SHA)
    origin=load_exact_checkpoint(Path(ancestor),ANCESTOR_SHA)
    files=source_hashes()
    panel_bytes=Path(panel_path).read_bytes()
    base_indexes=[Path(x) for x in base_indexes];train_indexes=[Path(x) for x in train_indexes]
    base_hashes=[old.sha(x) for x in base_indexes]
    pin=old.renderer_identity(renderer)
    cfg,panel,ev,counts=contract_zero_baseline(state,origin,panel_bytes,base_hashes,files,pin)
    additive_hashes=validate_expansions(train_indexes)
    base=SourceBank.from_indexes(base_indexes,cache_bytes=0)
    train=SourceBank.from_indexes([*base_indexes,*train_indexes],cache_bytes=0)
    if [i["sha256"] for i in base.indexes]!=BASE_HASHES or [i["sha256"] for i in train.indexes]!=BASE_HASHES+additive_hashes:
        raise ValueError("Index bytes changed during zero-baseline validation")
    if base.census()!=cfg["bank_census"]:
        raise ValueError("Original base census drift")
    if old.stages_roles("n2",train,"train")!=cfg["roles"]:
        raise ValueError("Original N2 isolated role schedule changed")
    # Enforce raw+family and reviewed original recording cross-split closure;
    # instantiate metadata sampler only, no source decode or schedule drawing.
    RecordingDeckSourceBank(train)
    # Reuse original model/optimizer strict loader and every-parameter step
    # validation. This initializes tensors only; performs no forward/update.
    head,opt=model_and_optimizer(state,cfg)
    counts["runtime_model_keys_verified"]=len(head.state_dict())
    # Confirm loading did not change dtype/bit state or Adam group/counters.
    exact_tree_equal(head.state_dict(),state["model"],"loaded-model")
    exact_tree_equal(opt.state_dict(),state["optimizer"],"loaded-Adam")
    receipt={"schema":SCHEMA,"scope":"verified original zero-local-update N2 research rollback only; no training/forward/evaluation/activation",
             "baseline_checkpoint_sha256":BASELINE_SHA,"original_ancestor_sha256":ANCESTOR_SHA,
             "frozen_dev_plan_sha256":PANEL_SHA,"original_index_sha256":BASE_HASHES,
             "additive_train_index_sha256":additive_hashes,"renderer":pin,
             "original_source_files":cfg["source_files"],"contract_code_sha256":old.sha(Path(__file__)),
             "zero_local_steps":0,"zero_attempts":0,"actual_baseline_evaluation_step":0,
             "phase1_component_pass":False,"phase1_component_checks":ev["phase1_component_checks"],
             "actual_frozen_panel_rows":len(panel),"evaluated_rows":len(ev["rows"]),
             "unavailable_rows":len(ev["unavailable"]),"tensor_verification":counts,
             "combined_train_bank_census":{k:v for k,v in train.census().items() if k.startswith("train/")},
             "further_training_authorized_by_contract":False,
             "next_prerequisite":"completed actual train-only N2 QA census and independently reviewed symmetric level/occupancy exposure plan"}
    return VerifiedN2Rollback(state,cfg,panel_bytes,ev,receipt)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--baseline-sha256",required=True)
    p.add_argument("--ancestor",type=Path,required=True)
    p.add_argument("--ancestor-sha256",required=True)
    p.add_argument("--parent-dev-plan",type=Path,required=True)
    p.add_argument("--base-index",type=Path,action="append",required=True)
    p.add_argument("--train-index",type=Path,action="append",default=[])
    p.add_argument("--renderer-dll",type=Path,required=True)
    p.add_argument("--renderer-profile",type=Path,required=True)
    p.add_argument("--allow-zero-baseline-research",action="store_true")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(argv)
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    v=verify_rollback(baseline=a.baseline,baseline_sha=a.baseline_sha256,
        ancestor=a.ancestor,ancestor_sha=a.ancestor_sha256,panel_path=a.parent_dev_plan,
        base_indexes=a.base_index,train_indexes=a.train_index,
        renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),"not-executed"),
        allow_zero_baseline=a.allow_zero_baseline_research)
    # Always emit a validation receipt only. No training CLI or mode exists.
    a.out.parent.mkdir(parents=True,exist_ok=True)
    old.save_json(a.out,v.receipt)
    print(json.dumps(v.receipt,indent=2))


if __name__=="__main__":
    main()
