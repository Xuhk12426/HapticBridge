"""Model-free native OFFIS train-only verification of broad margin companion."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import torch
from broad_route_margin_loss import BroadRouteObservation, clean_ordinary_labels, threshold_components, THRESHOLD


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("source","output"):
        p.add_argument("--"+k,required=True,type=Path)
    p.add_argument("--dotnet",default="dotnet")
    args=p.parse_args()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    base=Path(__file__).resolve().parent
    repo=base.parents[2]
    dll=repo/"tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll"
    profile=repo/"tests/NeuralLab/static.json"
    profile_sha=sha(profile.read_bytes())
    if profile_sha!="dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672":
        raise RuntimeError("Unexpected reference profile")
    receipt=json.loads((base/"n3_cross_source/offis-acquisition.json").read_text())
    source_rows=[r for r in receipt["rows"] if r.get("split")=="train" and r["path"].endswith(".wav")]
    x=[]; rows=[]
    for r in source_rows:
        path=args.source/r["path"]
        if sha(path.read_bytes())!=r["sha256"]:
            raise RuntimeError("Source mismatch")
        decoded=np.frombuffer(subprocess.check_output(["ffmpeg","-nostdin","-v","error","-threads","1","-i",str(path),"-map","0:a:0","-ar","48000","-f","f32le","pipe:1"]),"<f4").reshape(-1,int(r["channels"]))
        for start in (48000,144000):
            q=decoded[start:start+24000]
            if q.shape!=(24000,2) or not np.isfinite(q).all() or q.min() < -1 or q.max()>32767/32768:
                rows.append(dict(source=r["path"],start_frame=start,excluded="not native representable complete stereo"))
                continue
            q=np.rint(q.astype(np.float64)*32768).astype("<i2")
            rows.append(dict(source=r["path"],start_frame=start,source_sha256=r["sha256"],native_pcm_sha256=sha(q.tobytes())))
            x.append(q)
    data=np.stack(x)
    valid=[r for r in rows if "excluded" not in r]
    with tempfile.TemporaryDirectory(dir=args.source) as td:
        t=Path(td); ip=t/"input"; obs=t/"observed"; out=t/"output"
        ip.write_bytes(data.tobytes())
        for action,path in (("tactile-observe",obs),("reference-clips",out)):
            subprocess.run([args.dotnet,str(dll),action,str(ip),str(path),str(profile)],check=True,stdout=subprocess.DEVNULL,timeout=120)
        act=np.frombuffer(obs.read_bytes(),"<f8").copy().reshape(len(x),100,128)
        actual=act[...,:126].reshape(len(x),100,18,7)
        y=np.frombuffer(out.read_bytes(),"<i2").copy().reshape(len(x),100,240,2)
    pos,neg,target,eligible=clean_ordinary_labels(actual)
    obs=BroadRouteObservation(24000)
    pcm=torch.from_numpy(data.transpose(0,2,1).astype(np.float64)/32768)
    with torch.no_grad():
        fs,levels=obs(pcm)
    error=np.abs(fs.numpy()-actual[...,:4,:])
    pm=levels.numpy()[...,:2]
    margin_error=np.abs(pm-target)
    if error.max()>2e-8 or margin_error.max()>2e-8:
        raise RuntimeError(f"Actual observer mismatch: {error.max()} {margin_error.max()}")
    digital=np.any(y!=0,axis=(2,3))
    ordinary_active=pos.any(-1)
    for i,r in enumerate(valid):
        r.update(actual_digital_active_hops=int(digital[i].sum()), ordinary_positive_hops=int(ordinary_active[i].sum()),
                 ordinary_positive_without_output=int((ordinary_active[i]&~digital[i]).sum()),
                 digital_active_without_ordinary_positive=int((digital[i]&~ordinary_active[i]).sum()),
                 near_threshold_ordinary_positive_band_hops=int((pos[i]&(target[i]<=THRESHOLD+.001)).sum()),
                 near_threshold_ordinary_negative_band_hops=int((neg[i]&(target[i]>=THRESHOLD-.001)).sum()))
    # Test native identity, deliberate one-hop time error without gain, and
    # nuisance excess against all-zero clean target. Do not render any altered
    # input and do not optimize any variables. Train-only source still native.
    def values(v,p,n):
        _,lev=obs(v)
        terms=threshold_components(lev,p,n)
        return terms
    identity=values(pcm,pos,neg)
    shifted=torch.cat((torch.zeros_like(pcm[:,:,:240]),pcm[:,:,:-240]),-1).requires_grad_(True)
    shift_terms=values(shifted,pos,neg)
    shift_grad=torch.autograd.grad(sum(shift_terms.values()),shifted)[0]
    native=pcm.clone().requires_grad_(True)
    false_terms=values(native,np.zeros_like(pos),np.ones_like(neg))
    false_grad=torch.autograd.grad(sum(false_terms.values()),native)[0]
    z=torch.zeros_like(pcm).requires_grad_(True)
    missing=values(z,pos,neg)
    zg=torch.autograd.grad(sum(missing.values()),z)[0]
    if not all(torch.isfinite(g).all() for g in (shift_grad,false_grad,zg)):
        raise RuntimeError("Nonfinite diagnostic gradient")
    f=lambda terms:{k:float(v.detach()) for k,v in terms.items()}
    result=dict(scope="Actual native train-only OFFIS source clips, no new model, optimizer, heldout audio, gain or renderer changes. Auxiliary ordinary broad margin only, not digital activity predictor. Relative sample shifts and silence are mathematical gradient diagnostics only; actual renderer only receives original level native clips.",
                renderer_sha256=sha(dll.read_bytes()), core_sha256=sha(dll.with_name("HapticBridge.Core.dll").read_bytes()), profile_sha256=profile_sha,
                broad_actual_observer_max_abs_by_field=error.reshape(-1,7).max(0).tolist(),
                weighted_level_max_abs=float(margin_error.max()), threshold=THRESHOLD,
                cases=rows, independent_materials=len({r["source"] for r in valid}), clip_count=len(x),
                actual_digital_active_hops=int(digital.sum()), ordinary_positive_hops=int(ordinary_active.sum()),
                ordinary_positive_without_output=int((ordinary_active&~digital).sum()), digital_active_without_ordinary_positive=int((digital&~ordinary_active).sum()),
                ordinary_positive_band_hops=int(pos.sum()), ordinary_negative_band_hops=int(neg.sum()),
                native_identity_losses=f(identity), sample_shift_losses=f(shift_terms), sample_shift_gradient_l2=float(torch.linalg.vector_norm(shift_grad)),
                native_against_silent_target_losses=f(false_terms), native_false_gradient_l2=float(torch.linalg.vector_norm(false_grad)),
                exact_silence_against_native_losses=f(missing), exact_silence_gradient_l2=float(torch.linalg.vector_norm(zg)),
                optimizer_updates=0)
    with args.output.open("x") as fo:
        json.dump(result,fo,indent=2,allow_nan=False);fo.write("\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
