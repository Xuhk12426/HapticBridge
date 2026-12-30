"""Independent audit of frozen rendered PCM; no model/training or tuning."""
import argparse,hashlib,json,pathlib,math
import numpy as np
HOP=240
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    return np.fromfile(p,dtype="<i2").reshape(-1,HOP,2).astype(np.float64)
def env(x):return np.sqrt(np.mean(x*x,axis=1))
def audit(root):
    man=json.loads((root/"manifest.json").read_text())
    data=json.loads((root/"results.json").read_text())
    output=[]
    for row in man["cases"]:
        case=root/row["case"]
        for name,sha in row["files"].items():assert digest(case/(name+".pcm"))==sha
        if row["kind"]=="silence":
            output.append({"case":row["case"],"zero":{mode:bool(np.all(read(case/("mix-"+mode+".raw"))==0)) for mode in ["v2","positive","negative"]}})
            continue
        clean=env(read(case/"clean-v2.raw"));peak=clean.max()
        active=clean.max(axis=1)>=max(2.,peak*.12)
        # Separately measure per-grip temporal error, without positive
        # rectification. This exposes reductions of a genuine source by
        # interference, not just low overall output or coincidental vibration.
        measurements={}
        for mode in ["v2","positive","negative"]:
            mix=read(case/("mix-"+mode+".raw"));bg=read(case/("bg-"+mode+".raw"))
            assert mix.shape==bg.shape and mix.shape[0]==clean.shape[0]
            paired=env(mix)-env(bg)
            expected=clean[active];actual=paired[active]
            den=max(1e-12,np.linalg.norm(expected))
            error=float(np.linalg.norm(actual-expected)/den)
            proj=float(np.sum(actual*expected)/max(1e-12,np.sum(expected*expected)))
            psigned=actual.sum(axis=0);target=expected.sum(axis=0)
            pan=lambda x:float((x[1]-x[0])/max(1e-9,abs(x).sum()))
            outside=paired[~active]
            measurements[mode]={"relative_signed_envelope_error":error,"projection_on_clean":proj,"pan_error":abs(pan(psigned)-pan(target)),
                "outside_effect_rms":float(np.sqrt(np.mean(outside*outside))),"zero_nuisance_digital":bool(np.all(bg==0)),
                "sample_clips":int(np.count_nonzero((mix<=-32768)|(mix>=32767))),
                "raw_pcm_sha256":digest(case/("mix-"+mode+".raw"))}
        output.append({"case":row["case"],"quiet":row["quiet"],"clean_peak_digital":float(peak),"measurements":measurements})
    return {"manifest_sha256":digest(root/"manifest.json"),"model_sha256":data["model_sha"],"method":"independent signed paired-envelope error, raw PCM, per-grip pan; no target threshold adjustment","cases":output}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=pathlib.Path);p.add_argument("report",type=pathlib.Path);a=p.parse_args();a.report.write_text(json.dumps(audit(a.root),indent=2)+"\n")
