"""Read-only exact step-128 objective-support audit; never evaluates held-out media.

Measure old per-role inverse energy vs clean-mean energy weighting. Restores
ordinary720 (not a fabricated pre-128 weight state) and decodes only frozen
training draws. No optimizer step.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import torch
from torch.nn import functional as F

from causal_separator import FRAME, HOP, full_sequence
from n1_n2_poc import SoloStage
from train_dnr_prototype import exact_bytes, unique_json
from train_n1_gain_diversity import bank_from_selection, canonical, model_hash
from train_n1_mixture_fork import (
    BLOCK, CONTEXT, SCORE, SCORE_START, SCORE_STOP, PCM_MIN, PCM_MAX,
    PCM_TOP_K, SCHEMA, parent_artifacts, recover_target, stft,
    normalized_role_errors, direct_terms,
)


def clean_mean_role_errors(pred, target, input_energy, axes):
    """Preserve exact legacy isolated arithmetic; clean-mean for overlap.

    On real isolated spectra, the same mathematical energy computed by the
    separate mix and target reductions can differ by a few float32 ulps.
    Keep the old present/absent denominator for one active role, and change
    only two-role scored support. This is not a loosened parity tolerance.
    """
    energy = target.abs().square().sum(axes)
    # Two-role arithmetic mean preserves the old weighting at equal source
    # energies, and bounds it as roles diverge. This is objective scaling,
    # not an audio gain or change to isolated replay.
    total = energy.sum(1, keepdim=True) / 2
    legacy = torch.where(energy>0,energy,input_energy[:,None])
    denom = torch.where((energy>0).sum(1,keepdim=True)==1,legacy,total)
    if not bool((torch.isfinite(denom) & (denom > 0)).all()):
        raise ValueError("No finite positive clean support in the score window")
    return (pred-target).abs().square().sum(axes) / denom


def measure_terms(head, target):
    x = target.sum(1)
    z = stft(x)
    clean = torch.stack([stft(target[:, r]) for r in (0, 1)], 2)
    est, _ = head(z)
    pred = torch.stack((est[:, :, 0], z-est[:, :, 0]), 2)
    score_frames = slice(SCORE_START, SCORE_STOP)
    a, b = pred[:, score_frames].transpose(1, 2), clean[:, score_frames].transpose(1, 2)
    spec_axes = (2, 3, 4)
    e_spec = b.abs().square().sum(spec_axes)
    mix_spec = z[:, score_frames].abs().square().sum((1, 2, 3))
    wave = full_sequence(SoloStage(head, 'n1'), x)[:, :2]
    score_samples = slice(CONTEXT, CONTEXT+SCORE)
    c,d = wave[..., score_samples], target[..., score_samples]
    wave_axes = (2, 3)
    e_wave = d.square().sum(wave_axes)
    mix_wave = x[...,score_samples].square().sum((1,2))
    residual = wave[:, 1, :, :CONTEXT+SCORE]
    over = (F.relu(residual-PCM_MAX)+F.relu(PCM_MIN-residual)).square().flatten(1)
    safety = (over.amax(1)+over.topk(PCM_TOP_K,dim=1).values.mean(1)+over.mean(1)).mean()
    old = (normalized_role_errors(a,b,mix_spec,spec_axes).mean(),
           normalized_role_errors(c,d,mix_wave,wave_axes).mean(), safety)
    new = (clean_mean_role_errors(a,b,mix_spec,spec_axes).mean(),
           clean_mean_role_errors(c,d,mix_wave,wave_axes).mean(), safety)
    backend = direct_terms(head,x,target)
    if any(not torch.equal(v.detach(),q.detach()) for v,q in zip(old,backend)):
        raise ValueError("Exact old terms differed from actual training function")
    result = {"spectral_clean_role_energies": e_spec.detach().tolist()[0],
              "waveform_clean_role_energies": e_wave.detach().tolist()[0],
              "spectral_mixture_energy": float(mix_spec.detach()[0]),
              "waveform_mixture_energy": float(mix_wave.detach()[0])}
    params = tuple(head.parameters());measured={}
    for name, values in (("old", old), ("clean_mean", new)):
        total = values[0]+values[1]+20*values[2]
        grads = torch.autograd.grad(total, params, retain_graph=(name=="old"))
        measured[name]=tuple(g.detach() for g in grads)
        norm = float(torch.sqrt(sum(g.double().square().sum() for g in grads)))
        result[name] = {"spectral":float(values[0].detach()),
                        "waveform":float(values[1].detach()), "pcm":float(values[2].detach()),
                        "total":float(total.detach()), "raw_gradient_l2":norm,
                        "would_clip_at_5":norm>5}
        if not all(math.isfinite(float(v)) for v in result[name].values()):
            raise ValueError("Nonfinite objective audit")
    grad_delta=float(torch.sqrt(sum((a.double()-b.double()).square().sum()
                                   for a,b in zip(measured["old"],measured["clean_mean"]))))
    result["gradient_comparison"]={"absolute_l2":grad_delta,
        "relative_l2":grad_delta/max(1e-30,result["old"]["raw_gradient_l2"]),
        "max_absolute":max(float((a-b).abs().max()) for a,b in zip(measured["old"],measured["clean_mean"]))}
    if (e_wave==0).any():
        if (result["old"] != result["clean_mean"] or
            any(not torch.equal(a,b) for a,b in zip(measured["old"],measured["clean_mean"]))):
            raise ValueError("Isolated old/new objective or gradient changed")
        result["exact_isolated_parity"] = True
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("root","manifest","selection","parent-folder","census","preflight","output"):
        p.add_argument("--"+k,type=Path,required=True)
    for k in ("parent-checkpoint-sha256","census-sha256","preflight-sha256"):
        p.add_argument("--"+k,required=True)
    a=p.parse_args();a.threads=4
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or a.output.resolve().is_relative_to(a.parent_folder.resolve()):
        raise ValueError("Fresh external output required")
    _,selected,_,prior,_,plan,head,opt,binding=parent_artifacts(a)
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if (pf.get("schema")!=SCHEMA or pf.get("binding")!=binding or pf.get("optimizer_updates")!=0
            or hashlib.sha256(canonical(pf["realized"])).hexdigest()!=pf["realized_sha256"]):
        raise ValueError("Immutable preflight mismatch")
    # Exactly first isolated update, first mixed all-SNR update, and observed
    # pathological actual local128; include every slot, not selected only on loss.
    rows=[pf["realized"]["updates"][s-1] for s in (1,2,128)]
    ids={c[k]["id"] for r in rows for c in r["batch"] for k in ("primary","donor") if k in c}
    subset={k:[v for v in g if v["id"] in ids] for k,g in selected.items() if k[0]=="train"}
    bank,receipt=bank_from_selection(a.root,subset)
    if set(bank)!=ids or receipt!={i:prior[i] for i in ids}:
        raise ValueError("Exact train-only source verification failed")
    before=model_hash(head);head.eval();output=[]
    for row in rows:
        for slot,case in enumerate(row["batch"]):
            t=torch.from_numpy(recover_target(bank,case)[None])
            result=measure_terms(head,t)
            result.update({"step":row["step"],"global_step":row["global_step"],"slot":slot,
                           "ratio_db":case.get("pair",{}).get("requested_ratio_db"),
                           "shared_block_indices":case.get("pair",{}).get("shared_block_indices"),
                           "target_sha256":case["target_sha256"]})
            output.append(result)
    if model_hash(head)!=before or any(v.grad is not None for v in head.parameters()):
        raise ValueError("Audit mutated model or accumulated training gradients")
    result={"scope":"Exact frozen train-only draws; objective/gradient audit at ordinary720 only, no claim of exact step127 weights",
            "parent_checkpoint_sha256":a.parent_checkpoint_sha256,"parent_model_sha256":before,
            "preflight_sha256":a.preflight_sha256,"source_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "optimizer_updates":0,"validation_audio_accessed":0,"test_audio_accessed":0,
            "score_waveform_sample_range":[CONTEXT,CONTEXT+SCORE],
            "score_spectral_frame_range":[SCORE_START,SCORE_STOP],
            "score_spectral_sample_range":[SCORE_START*HOP,(SCORE_STOP-1)*HOP+FRAME],
            "rows":output}
    with a.output.open("xb") as f:f.write(canonical(result))


if __name__=="__main__":main()
