"""Privileged aligned source target/guard comparison, actual authorized ESC10 train FX.

No learning or inference claim; declared panning/placement/attenuation is
controlled, not original stereo or a perceptual/controller target.
"""
import argparse, hashlib, json, pathlib, subprocess, os
os.environ.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
import numpy as np
RATE=48000; N=5*RATE; HOP=240
IDS=("esc10-19898","esc10-21935","esc10-21189")

def load(args):
    rows={r["id"]:r for r in json.loads(args.manifest.read_text())["sources"]}
    out={}
    for key in IDS:
        r=rows[key]
        if r["role"]!="fx" or r["split"]!="train" or not r["provenance"].startswith("ESC-10 CC BY"):raise ValueError("unexpected FX authorization/split")
        p=args.root/r["path"]
        if hashlib.sha256(p.read_bytes()).hexdigest()!=r["sha256"]:raise ValueError("source digest mismatch")
        v=np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-threads","1","-i",str(p),"-ar","48000","-ac","1","-f","f32le","-"]),dtype="<f4").astype(float)
        if len(v)!=N or not np.isfinite(v).all():raise ValueError("invalid source length")
        out[key]=v
    return out

def stereo(v,l,r):return np.stack((v*l,v*r),axis=1)
def power(v):return np.sum(v.astype(float)**2,axis=0)
def pan(p,threshold=0):
    e=float(np.sum(p))
    return None if e<=threshold or e<=0 else float((p[1]-p[0])/e)
def window_power(v):return np.sum(v.reshape(-1,HOP,2).astype(float)**2,axis=(1,2))
def main():
    p=argparse.ArgumentParser();p.add_argument("--manifest",type=pathlib.Path,required=True);p.add_argument("--root",type=pathlib.Path,required=True)
    p.add_argument("--output",type=pathlib.Path,required=True);p.add_argument("--renderer",required=True);p.add_argument("--guard",required=True);p.add_argument("--dotnet",required=True);p.add_argument("--profile",required=True)
    a=p.parse_args();src=load(a);a.output.mkdir(exist_ok=False)
    # Predeclared synthetic placement, original recorded PCM levels intact.
    chainsaw,clock,rain=(src[k] for k in IDS)
    quiet=np.r_[np.zeros(RATE),rain[:-RATE]]*.1
    # A short fade on added placement prevents inventing a hard splice transient.
    quiet[RATE:RATE+240]*=np.linspace(0,1,240)
    fixed=np.stack((stereo(chainsaw,1,.15),stereo(clock,.15,1),stereo(quiet,.15,1)))
    movement=np.linspace(0,1,N)
    moving=fixed.copy();moving[0]=stereo(chainsaw,1-.85*movement,.15+.85*movement)
    # Common attenuation only if the full mixture would clip; same scale
    # every arm, every omit, every source. No per-recording normalization.
    ceiling=max(1.,float(max(np.max(np.abs(fixed.sum(0))),np.max(np.abs(moving.sum(0)))))/(32766/32768))
    def write_pcm(path,pcm):
        q=np.rint(pcm/ceiling*32768)
        if np.max(q)>32767 or np.min(q)<-32768:raise ValueError("counterfactual clips")
        path.write_bytes(q.astype("<i2").tobytes())
    def render(raw,target,arm,name):
        inp=a.output/(name+".pcm");out=a.output/(name+".raw")
        write_pcm(inp,raw)
        reference=None
        if arm=="guard":
            reference=a.output/(name+".target")
            write_pcm(reference,target)
            cmd=[a.dotnet,a.guard,"--aligned-oracle-guard",str(inp),str(reference),str(out)]
        else:cmd=[a.dotnet,a.renderer,"reference",str(inp),str(out),a.profile]
        subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
        result=np.fromfile(out,dtype="<i2").reshape(-1,2).astype(float)
        if result.shape!=(N,2):raise ValueError("renderer shape mismatch")
        inp.unlink();out.unlink()
        if reference:reference.unlink()
        return result
    rows=[]
    for key,stems,weights in [("retain-both-with-quiet",fixed,[1,1,1]),("justified-left-reduction-control",fixed,[.1,1,1]),("moving-source-retain",moving,[1,1,1])]:
        target=stems*np.array(weights)[:,None,None]
        mixture=stems.sum(0);ref=target.sum(0)
        b=render(mixture,None,"reference",key+"-baseline")
        t=render(ref,None,"reference",key+"-target")
        g=render(mixture,ref,"guard",key+"-guard")
        pwr=power(t);total=float(pwr.sum())
        def metrics(v,r):
            rp=power(r); vp=power(v);rp_total=float(rp.sum())
            return {"power":float(vp.sum()),"pan":pan(vp,rp_total*.01),
                    "reference_power":rp_total,"power_ratio":float(vp.sum()/rp_total) if rp_total>0 else None,
                    "relative_waveform_mse":float(power(v-r).sum()/rp_total) if rp_total>0 else None}
        entry={"case":key,"declared_gains":weights,"target":metrics(t,t),"baseline":metrics(b,t),"guard":metrics(g,t),"sources":[]}
        for i,identity in enumerate(IDS):
            rb=render(mixture-stems[i],None,"reference",key+"-baseline-omit"+str(i))
            rt=render(ref-target[i],None,"reference",key+"-target-omit"+str(i))
            rg=render(mixture-stems[i],ref-target[i],"guard",key+"-guard-omit"+str(i))
            solo=render(target[i],None,"reference",key+"-target-isolated"+str(i))
            dm,dt,dg=b-rb,t-rt,g-rg
            item={"source":identity,"isolated_target":metrics(solo,solo),"conditional_target":metrics(dt,dt),
                  "baseline_conditional":metrics(dm,dt),"guard_conditional":metrics(dg,dt)}
            if i==2:
                pr=window_power(dt);pg=window_power(dg);cut=float(pr.max()*.01)
                ti=np.flatnonzero(pr>=cut) if cut>0 else []
                gi=np.flatnonzero(pg>=cut) if cut>0 else []
                item.update(target_marginal_onset_ms=int(ti[0])*5 if len(ti) else None,
                            guard_marginal_onset_ms=int(gi[0])*5 if len(gi) else None,
                            target_preplacement_power=float(pr[:200].sum()),guard_preplacement_power=float(pg[:200].sum()),
                            diagnostic_power_cutoff=cut)
            entry["sources"].append(item)
        if key=="moving-source-retain":
            entry["early_late"]=[{"window":label,"target":metrics(t[lo:hi],t[lo:hi]),"guard":metrics(g[lo:hi],t[lo:hi])}
                                 for label,lo,hi in [("first-second",0,RATE),("last-second",4*RATE,5*RATE)]]
        rows.append(entry)
    receipt={"scope":"three real ESC10 train-only physical recordings, controlled stereo; no learned or game/physical claim",
             "common_scale":1/ceiling,"rows":rows}
    (a.output/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False))
    print(json.dumps(receipt,indent=2,allow_nan=False))
if __name__=="__main__":main()
