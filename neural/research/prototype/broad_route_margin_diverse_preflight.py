"""Bounded model-free physical mechanisms and dialogue nuisance route proxy audit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import numpy as np
import torch
from broad_route_margin_loss import BroadRouteObservation, clean_ordinary_labels, threshold_components

def sha(b):return hashlib.sha256(b).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-root",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True,help="Fresh private directory for raw arrays and report")
    p.add_argument("--dotnet",default="dotnet")
    a=p.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1)
    base=Path(__file__).resolve().parent;repo=base.parents[2]
    if repo in a.output.resolve().parents or repo==a.output.resolve():raise RuntimeError("Raw evidence must remain outside Git")
    a.output.mkdir(mode=0o700)
    dll=repo/"tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll";profile=repo/"tests/NeuralLab/static.json"
    pins=json.loads((base/"broad-route-diverse-source-pins.json").read_text())
    all_pcm=[];cases=[]
    for r in pins["records"]:
        source=a.data_root/r["relative_path"]
        if r["split"]!="train" or sha(source.read_bytes())!=r["sha256"]:raise RuntimeError("Train provenance mismatch")
        decoded=np.frombuffer(subprocess.check_output(["ffmpeg","-nostdin","-v","error","-threads","1","-i",str(source),"-map","0:a:0","-ar","48000","-f","f32le","pipe:1"]),"<f4").reshape(-1,r["channels"])
        native=decoded[:24000]
        if native.shape[0]!=24000 or native.shape[1] not in (1,2) or not np.isfinite(native).all() or native.min()<-1 or native.max()>32767/32768:
            cases.append(dict(source=r["id"],excluded="native original first-half-second not representable or complete"));continue
        if native.shape[1]==1:native=np.repeat(native,2,axis=1)
        variants={"native":native}
        if r["role"]=="effects":
            variants["attenuate_0.8"]=native*.8
            variants["delay_25ms_crop"]=np.concatenate((np.zeros_like(native[:1200]),native[:-1200]))
        else:
            variants={"native_nuisance":native,"clean_silence":np.zeros_like(native)}
        start=len(all_pcm)
        for k,v in variants.items():
            all_pcm.append(np.rint(v.astype(np.float64)*32768).astype("<i2"))
            cases.append(dict(source=r["id"],family=r["family"],category=r["category"],role=r["role"],variant=k,
                              clean_row=start if r["role"]=="effects" else start+1,pcm_row=len(all_pcm)-1,
                              native_peak=float(np.abs(v).max())))
    q=np.stack(all_pcm)
    ip=a.output/"inputs.pcm";rr=a.output/"reference.pcm";ob=a.output/"observer.bin"
    ip.write_bytes(q.tobytes())
    for action,out in (("reference-clips",rr),("tactile-observe",ob)):
        subprocess.run([a.dotnet,str(dll),action,str(ip),str(out),str(profile)],check=True,stdout=subprocess.DEVNULL,timeout=120)
    actual=np.fromfile(ob,"<f8").reshape(len(q),100,128)[...,:126].reshape(len(q),100,18,7)
    y=np.fromfile(rr,"<i2").reshape(len(q),100,240,2)
    active=(y!=0).any(axis=(2,3));rms=np.sqrt(np.mean((y.astype(np.float64)/32768)**2,axis=(2,3)))
    pcm=torch.from_numpy(q.transpose(0,2,1).astype(np.float64)/32768)
    obs=BroadRouteObservation(24000)
    with torch.no_grad():fld,levels=obs(pcm)
    err=float(np.abs(fld.numpy()-actual[...,:4,:]).max())
    if err>2e-8:raise RuntimeError("Actual broad field parity failed")
    positive,negative,weights,ordinary=clean_ordinary_labels(actual)
    if float(np.abs(weights-levels.numpy()[...,:2]).max())>2e-8:raise RuntimeError("Exact weighted level parity failed")
    for case in cases:
        if "excluded" in case:continue
        i,j=case["pcm_row"],case["clean_row"]
        v=pcm[i:i+1].clone().requires_grad_(True);_,level=obs(v)
        miss=threshold_components(level,positive[j:j+1],negative[j:j+1]);g=torch.autograd.grad(sum(miss.values()),v)[0]
        if not torch.isfinite(g).all():raise RuntimeError("Nonfinite gradients")
        c,p=active[j],active[i]
        case.update(clean_actual_active=int(c.sum()),candidate_actual_active=int(p.sum()),actual_missed_hops=int((c&~p).sum()),
                    actual_excess_hops=int((~c&p).sum()),clean_ordinary_positive_hops=int(positive[j].any(-1).sum()),
                    candidate_actual_ordinary_positive_hops=int(positive[i].any(-1).sum()),
                    candidate_ordinary_positive_without_output=int((positive[i].any(-1)&~p).sum()),
                    candidate_output_without_ordinary_positive=int((p&~positive[i].any(-1)).sum()),
                    clean_positive_band_hops=int(positive[j].sum()),clean_negative_band_hops=int(negative[j].sum()),
                    below_threshold_on_clean_positive_band_hops=int(((weights[i]<.008)&positive[j]).sum()),
                    above_threshold_on_clean_negative_band_hops=int(((weights[i]>.008)&negative[j]).sum()),
                    missed_cross=float(miss["missed_cross"].detach()),false_cross=float(miss["false_cross"].detach()),
                    gradient_l2=float(torch.linalg.vector_norm(g)),
                    candidate_to_clean_digital_energy_ratio=float((rms[i]**2).sum()/(rms[j]**2).sum()) if (rms[j]**2).sum()>0 else None,
                    above_threshold_clean_band_mean_level_error=float(np.abs(weights[i]-weights[j])[positive[j]].mean()) if positive[j].any() else None,
                    native_pcm_sha256=sha(q[i].tobytes()))
    hashes={p.name:sha(p.read_bytes()) for p in (ip,rr,ob)}
    result=dict(scope="Five physical source families and two speech train speakers, metadata preselection. Actual native clips plus unboosted .8 attenuation and 25ms delay/crop diagnostic only. Universal reference-clips/observer mode uses .008 Low and Body, Strength+Device imported from static JSON; not custom reference-profile-clips. No training, no threshold changes, no heldout data. Matched clean/pred temporal windows exact, no claimed physical actuator response.",
                source_pins_sha256=sha((base/"broad-route-diverse-source-pins.json").read_bytes()),
                renderer_sha256=sha(dll.read_bytes()),core_sha256=sha(dll.with_name("HapticBridge.Core.dll").read_bytes()),
                profile_sha256=sha(profile.read_bytes()),actual_observer_max_abs=err,raw_hashes=hashes,cases=cases)
    (a.output/"receipt.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    for path in a.output.iterdir():os.chmod(path,0o600)
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=="__main__":main()
