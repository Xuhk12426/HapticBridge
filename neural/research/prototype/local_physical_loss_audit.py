"""Model-free comparison of local scale-sensitive physical supervision.

No new renders. Read prior private native/delay/attenuation observations and
waveforms, compare exact current two-role clean-mean waveform error to
existing generic RMS/flux and proposed per-hop physical waveform, envelope
and signed envelope-change errors. No selected composite weights or training.
"""
import argparse
import hashlib
import json
from pathlib import Path
import torch
from n1_mixture_objective_audit import clean_mean_role_errors
from n1_renderer_observation_loss import RendererObservation, calibrated_scales, components, FIELD_INDICES
import numpy as np

HOP=240
# Existing absolute quiet evaluation ceiling, not a new renderer threshold.
QUIET_RMS=10**(-35/20)


def local_physical_terms(pred, target, quiet_rms=QUIET_RMS):
    """Per-grip, real 5 ms waveform/RMS/signed temporal difference error.
    Scale is fixed by clean physical target and existing quiet RMS floor;
    it is never inversely proportional to a near-zero individual sample or
    an output-dependent value. Overprediction and underprediction receive
    symmetric squared penalty, including false output in quiet/silent hops.
    No division by a global pan ratio, no waveform amplification.
    """
    if pred.shape!=target.shape or pred.ndim!=3 or pred.shape[1]!=2 or pred.shape[-1]%HOP:
        raise ValueError("Expected exact aligned [B,2,5ms*N]")
    p=pred.reshape(pred.shape[0],2,-1,HOP)
    t=target.reshape_as(p)
    tr=torch.linalg.vector_norm(t,dim=-1)/HOP**.5
    pr=torch.linalg.vector_norm(p,dim=-1)/HOP**.5
    scale=tr.detach().square().clamp_min(quiet_rms**2)
    waveform=(p-t).square().mean(-1)/scale
    envelope=(pr-tr).square()/scale
    # Causal signed change; no leading fabricated onset, previous real hop
    # required. Adjacent clean energy sets the scale for both rise and decay.
    if p.shape[-2]>1:
        delta=(torch.diff(pr,dim=-1)-torch.diff(tr,dim=-1)).square()/torch.maximum(scale[...,1:],scale[...,:-1])
        transient=delta.mean()
    else:transient=p.sum()*0
    return dict(waveform=waveform.mean(),envelope=envelope.mean(),transient=transient)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1)
    d=json.loads((a.raw/"receipt.json").read_text())
    for name,h in d["raw_hashes"].items():
        if hashlib.sha256((a.raw/name).read_bytes()).hexdigest()!=h:raise ValueError("Raw prior evidence mismatch")
    records=[r for r in d["cases"] if "excluded" not in r]
    pcm=np.fromfile(a.raw/"inputs.pcm","<i2").reshape(len(records),24000,2)
    fields=np.fromfile(a.raw/"observer.bin","<f8").reshape(len(records),100,128)[...,:126].reshape(len(records),100,18,7)
    actual=torch.from_numpy(fields[...,list(FIELD_INDICES)].copy())
    cleanrows=sorted({r["clean_row"] for r in records})
    scales=calibrated_scales(actual[cleanrows],0)
    obs=RendererObservation(24000)
    rows=[]
    for r in records:
        i,j=r["pcm_row"],r["clean_row"]
        target=torch.from_numpy(pcm[j].T.copy()[None]).double()/32768
        candidate=(torch.from_numpy(pcm[i].T.copy()[None]).double()/32768).requires_grad_(True)
        # Maintain exact mixture conservation in comparator role diagnostic:
        # isolated FX clean nuisance=0, isolated dialogue clean FX=0.
        mix=target if r["role"]=="effects" else candidate.detach() if r["variant"]=="native_nuisance" else target
        role_target=torch.stack((mix-target,target),1)
        role_pred=torch.stack((mix-candidate,candidate),1)
        current=None
        if bool(mix.square().sum()>0):
            current=clean_mean_role_errors(role_pred,role_target,mix.square().sum((1,2)),(2,3)).mean()
        terms=local_physical_terms(candidate,target)
        generic=components(obs(candidate),actual[j:j+1],0,scales)
        out=dict(source=r["source"],variant=r["variant"],actual_missed_hops=r["actual_missed_hops"],
                 actual_excess_hops=r["actual_excess_hops"],digital_energy_ratio=r["candidate_to_clean_digital_energy_ratio"],
                 broad_missed_cross=r["missed_cross"],broad_false_cross=r["false_cross"])
        for name,t in [("clean_mean_waveform",current),*[(f"local_{k}",v) for k,v in terms.items()],*[(f"generic_{k}",v) for k,v in generic.items()]]:
            if t is None:out[name]=None;continue
            g=torch.autograd.grad(t,candidate,retain_graph=True)[0]
            if not torch.isfinite(g).all():raise RuntimeError("Nonfinite comparison gradient")
            out[name]=dict(loss=float(t.detach()),gradient_l2=float(torch.linalg.vector_norm(g)))
        rows.append(out)
    # Explicit missing-waveform counterexample on already-rendered quiet
    # water and thump sources; no renderer invocation.
    zero_probe={}
    for r in records:
        if r.get("variant")!="native" or r["source"] not in ("fsd:108788","fsd:364790"):
            continue
        t=torch.from_numpy(pcm[r["pcm_row"]].T.copy()[None]).double()/32768
        z=torch.zeros_like(t).requires_grad_(True)
        tr=torch.linalg.vector_norm(t.reshape(1,2,-1,HOP),dim=-1)/HOP**.5
        terms=local_physical_terms(z,t)
        row=dict(below_floor_hops=int((tr<QUIET_RMS).sum()),grip_hops=tr.numel(),
                 clean_min_rms=float(tr.min()),clean_max_rms=float(tr.max()),losses={})
        for k,v in terms.items():
            g=torch.autograd.grad(v,z,retain_graph=True)[0]
            row["losses"][k]=dict(value=float(v.detach()), gradient_l2=float(torch.linalg.vector_norm(g)))
        zero_probe[r["source"]]=row
    out=dict(scope="Existing diverse train-only actual renderer raw arrays, no additional rendering or optimizer. Per-role comparator uses exact clean_mean_role_errors with nuisance residual chosen to conserve isolated mixture. Silent-only zero mixture unscorable by existing function. Per-hop local terms are proposed independent auxiliary scales, not selected composition; generic groups use pooled actual clean observations. Gradients are w.r.t. waveforms, not network parameters.",
             evidence_sha256=hashlib.sha256((a.raw/"receipt.json").read_bytes()).hexdigest(),quiet_rms_floor=QUIET_RMS,
             generic_clean_scales=scales,rows=rows,exact_zero_candidate_probe=zero_probe)
    with a.output.open("x") as f:json.dump(out,f,indent=2,allow_nan=False);f.write("\n")
    print(json.dumps(out,indent=2,allow_nan=False))

if __name__=="__main__":main()
