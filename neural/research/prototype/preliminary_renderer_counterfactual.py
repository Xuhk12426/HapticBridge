"""Three frozen development pairs, read-only trained inference and privileged
physical projection counterfactuals through actual NeuralLab. No training,
test decoding, inference labels, saved PCM/weights, or qualification claim.
Projection residual E is *not* guaranteed isolated nuisance.
"""
import argparse, hashlib, io, json, os, pathlib, sys, time
import numpy as np
import torch


def hashbytes(data): return hashlib.sha256(data).hexdigest()


def numeric_projection(f, p, *, frame=1920, hop=960, bound=2.0):
    """Signed shared-stereo LS, 40 ms Hann windows, 20 ms hop, exact overlap.
    A=alpha*F and E=P-A. Alpha's time smoothing is for this diagnostic, not
    an inference processor. Quiet zero-reference windows have alpha=0.
    """
    if f.shape != p.shape or f.ndim != 2 or f.shape[0] != 2:
        raise ValueError("Expected aligned stereo source and candidate")
    f64=f.astype(np.float64);p64=p.astype(np.float64)
    n=f.shape[-1];w=np.hanning(frame)
    alpha_num=np.zeros(n,dtype=np.float64);window_sum=np.zeros(n,dtype=np.float64)
    valid=[];zero_count=0;clipped=0
    for start in range(-hop,n,hop):
        lo,hi=max(0,start),min(n,start+frame)
        if lo>=hi:continue
        weight=w[lo-start:hi-start]
        target=f64[:,lo:hi];observed=p64[:,lo:hi]
        den=float(np.sum(target*target*weight))
        if den<=1e-12:
            coeff=0.;zero_count+=1
        else:
            raw=float(np.sum(target*observed*weight)/den)
            coeff=float(np.clip(raw,-bound,bound));clipped+=int(raw!=coeff)
            valid.append((raw,coeff,den))
        alpha_num[lo:hi]+=coeff*weight;window_sum[lo:hi]+=weight
    if np.any(window_sum<=0):raise ValueError("Projection has uncovered samples")
    alpha=alpha_num/window_sum
    a=(f64*alpha).astype(np.float32)
    e=(p-a).astype(np.float32)
    err=float(np.max(np.abs(a.astype(np.float64)+e.astype(np.float64)-p64)))
    if err>2e-7:raise ValueError("Projection/residual numerical reconstruction failed")
    return a,e,{"window_frames":frame,"hop_frames":hop,"alpha_bound":bound,
        "valid_windows":len(valid),"zero_target_windows":zero_count,"clipped_windows":clipped,
        "alpha_min":float(alpha.min()),"alpha_median":float(np.median(alpha)),"alpha_max":float(alpha.max()),
        "raw_coefficient_min":min((v[0] for v in valid),default=0.),
        "raw_coefficient_max":max((v[0] for v in valid),default=0.),
        "reconstruction_max_abs":err}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("prototype-dir","root","manifest","checkpoint","oracle-receipt","phase-receipt","renderer-dll","renderer-profile","dotnet","output"):
        ap.add_argument("--"+key,type=pathlib.Path,required=True)
    a=ap.parse_args()
    if a.output.exists():raise ValueError("Use fresh numerical receipt")
    sys.path.insert(0,str(a.prototype_dir.resolve()))
    from train_preliminary import validate_manifest,decode,tensors,full_sequence,rms,CONTEXT,SCORE
    from preliminary_complex_n1 import ComplexConditionedCascade
    from preliminary_tactile_active_pairs import fixed_fx_pair
    from preliminary_oracle_pairs import render,digital_metrics,acoustic_metrics
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    t0=time.perf_counter()
    manifest=a.manifest.read_bytes();mh=hashbytes(manifest)
    oracle_raw=a.oracle_receipt.read_bytes();oh=hashbytes(oracle_raw);oracle=json.loads(oracle_raw)
    phase_raw=a.phase_receipt.read_bytes();phase=json.loads(phase_raw)
    cp_raw=a.checkpoint.read_bytes();ch=hashbytes(cp_raw)
    if (mh!="bf6d6dc538ef32d38e7201e4df162d664def006ad376617caea87c6ebf005ab6"
        or oh!="7fded5d0f79d510870ab902103e2f74d01a0a6956684c68e3358979532bfffec"
        or ch!="123b446b283788ca77cbd92cb20eb7adf1d489db91782abcf2cf8a121b73c453"
        or phase["manifest_sha256"]!=mh or phase["oracle_receipt_sha256"]!=oh
        or phase["private_checkpoint_sha256"]!=ch):
        raise ValueError("Frozen checkpoint/manifest/oracle scope mismatch")
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),str(a.dotnet.resolve(strict=True)))
    rh,ph=hashbytes(renderer[0].read_bytes()),hashbytes(renderer[1].read_bytes())
    if rh!=oracle["renderer_sha256"] or ph!=oracle["profile_sha256"]:
        raise ValueError("Renderer/profile hash does not match original oracle")
    cp=torch.load(io.BytesIO(cp_raw),weights_only=True,map_location="cpu")
    if cp["manifest_sha256"]!=mh:raise ValueError("Model manifest mismatch")
    model=ComplexConditionedCascade(16);model.load_state_dict(cp["model"]);model.eval()
    # Select strictly from the pre-existing oracle's clean-only eligibility;
    # no candidate outcomes used. Only decode val speech/effect sources.
    selected=[]
    for snr in (-18.,-12.,-6.):
        elig=sorted((r for r in oracle["rows"] if r["snr"]==snr and r["quiet_clean_active"]>0),key=lambda r:r["index"])
        if not elig:raise ValueError("Predeclared clean-active support absent")
        selected.append(elig[0])
    rows_by_role=validate_manifest(manifest)
    bank={key:[(r,decode(a.root,r)[0]) for r in rows_by_role[key]]
          for key in (("val","dx"),("val","fx"))}
    result=[]
    with torch.no_grad():
        for old in selected:
            snr,index=old["snr"],old["index"]
            ex,reason=fixed_fx_pair(bank,index,snr)
            if reason or ex[2]!=old["metadata"]:
                raise ValueError("Frozen pair metadata mismatch")
            x,_=tensors([ex]);pred=full_sequence(model,x)[0].numpy()
            f=ex[1][2];nuisance=ex[1][0];p=pred[2]
            ref=render(f,renderer,a.output.parent)
            active=ref.max(1)>=max(1.,float(ref.max())*.05)
            def acoustic_rms(v):
                return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
            fr,nr=acoustic_rms(f),acoustic_rms(nuisance)
            quiet=active&(fr>=10**(-70/20))&(nr>=.001)&(fr<=nr*10**(-6/20))
            if int(quiet.sum())!=old["quiet_clean_active"] or not np.isclose(float(np.sum(ref[quiet]**2)),old["quiet_clean_energy"],rtol=0,atol=1e-9):
                raise ValueError("Frozen clean renderer support changed")
            earlier=next(r for r in phase["paired_rows"] if r["snr"]==snr and r["index"]==index)
            pa=acoustic_metrics(p,f,nuisance)
            if not np.isclose(pa["relative_wave_error"],earlier["full"]["acoustic"]["relative_wave_error"],rtol=2e-6,atol=2e-6):
                raise ValueError("Phase checkpoint output did not reproduce")
            projected,residual,projection=numeric_projection(f,p)
            # No nonlinear renderer summation: each signal independently
            # rendered from its complete original left context and fresh state.
            values={"F_clean":f,"A_projected":projected,"F_plus_E":(f+residual).astype(np.float32),
                    "P_candidate":p,"E_projection_error":residual}
            row={"index":index,"snr":snr,"fx_source":ex[2]["sources"][1]["source"],
                 "dx_source":ex[2]["sources"][0]["source"],
                 "quiet_clean_active_blocks":int(quiet.sum()),"quiet_clean_energy":float(np.sum(ref[quiet]**2)),
                 "clean_active_nonzero_blocks":int((ref.max(1)>0).sum()),"projection":projection,"signals":{}}
            for name,v in values.items():
                item={"peak":float(np.max(np.abs(v))),"acoustic":acoustic_metrics(v,f,nuisance)}
                try:
                    rendered=ref if name=="F_clean" else render(v,renderer,a.output.parent)
                    item["digital"]=digital_metrics(rendered,ref,quiet)
                except ValueError as err:
                    item["digital"]={"unavailable":str(err)}
                row["signals"][name]=item
            c=row["signals"]["P_candidate"]["digital"]
            if "unavailable" not in c:
                old_c=earlier["full"]["digital"]
                if c["strict_quiet"]!=old_c["strict_quiet"] or not np.isclose(c["quiet_energy"],old_c["quiet_energy"],rtol=1e-4,atol=.1):
                    raise ValueError("Existing candidate's actual renderer did not reproduce")
            row["prior_candidate_replayed"]=True
            result.append(row)
            print("SNR",snr,"index",index,"quiet",int(quiet.sum()),flush=True)
            for name,item in row["signals"].items():
                dm=item["digital"]
                print(name,"wave_error",round(item["acoustic"]["relative_wave_error"],4),
                      "strict_quiet",dm.get("strict_quiet"),"quiet_energy_ratio",round(dm["quiet_energy"]/row["quiet_clean_energy"],4) if "quiet_energy" in dm else None,
                      "false_inactive_energy",dm.get("inactive_false_energy"),"unavailable",dm.get("unavailable"),flush=True)
            print("projection",projection,flush=True)
    report={"scope":__doc__,"checkpoint_sha256":ch,"manifest_sha256":mh,"oracle_receipt_sha256":oh,
            "phase_receipt_sha256":hashbytes(phase_raw),"renderer_sha256":rh,"profile_sha256":ph,
            "development_only":True,"test_decode":False,"training":False,"rows":result,
            "selection_rule":"first (smallest index) clean-only quiet-active pair for each frozen SNR; correlated support, no outcome selection",
            "elapsed_seconds":time.perf_counter()-t0,"torch_threads":torch.get_num_threads()}
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n");a.output.chmod(0o600)

if __name__=="__main__":main()
