"""One preregistered target-free native X-Capture Low/Body contrast.

Two opposite signed spectral contrast arms, no optimizer or candidate choice.
Current/past native ordinary-route evidence only. Hammer measurement is NOT a
runtime input or target and is not used for scoring this contrast. No dev.
Exact identity bridge parity required before any candidate rendering.
"""
from __future__ import annotations
import argparse,hashlib,json,math,os
from pathlib import Path
import subprocess,sys,tempfile
import numpy as np
import soundfile as sf

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent))
from broad_route_margin_loss import clean_ordinary_labels

HOP=240
RATE=48000
BOUND=math.log(1.05) # fixed strict subset of prior approved log(1.10)
QUIET_LO=10**(-70/20)
QUIET_HI=10**(-35/20)
PINS={
 "renderer":"200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a",
 "core":"693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb",
 "n3":"e47754d188f2e802e30fd60e31aeda5b63d2650515aac72d3b46899e5e1188e4",
 "n3_historical_unrecovered":"3f25585431246f220b4e47ed884df33ab8aabedc7f4787fe32d8bc4b9026e4ec",
 "n3_deps":"b5040aa6dedf655e907c1f559b873150d4f6907194984973cc273de4e5465aac",
 "n3_runtimeconfig":"9950d4583cfc9a106857c0d5b8a75b53e8774852b57b80bc3823a74d44a4d87f",
 "profile":"dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672",
 "baseline":"c758e7608e8d60d0183a54c4e81dbabd6572b331190444556d9f17b5a71674b5",
 "train_receipt":"d1e3d42dff0f1b9fea200d4350565e07c566e89cc1bf1bed61ed8a1f1bc68fa4",
 "train_digest":"a0c05e8aaa2daaa84e8e8c543bfc386c63439b892d0ffaad53f6aa4d9145d661",
}

# Independently reviewed actual identity-only receipt; not a substitute for
# rechecking the original source, Core, observer and every output here.
APPROVED_IDENTITY_SHA="4fc88b4fa377cedb785a3edff1642711fc256f4801f008d19f68028d8fc86fce"

def sha(v):return hashlib.sha256(v).hexdigest()

def approved_identity(data,digest,baseline,objects):
    if digest!=APPROVED_IDENTITY_SHA or sha(data)!=digest:raise ValueError("Approved identity receipt hash mismatch")
    result=json.loads(data)
    if result.get("pins")!=PINS or any(result.get(k) is not True for k in ("trace_core_verified","synthetic_roundtrip","all24_identity_equal")):
        raise ValueError("Approved identity prerequisite mismatch")
    rows=result.get("rows",[])
    if len(rows)!=24 or [r.get("object") for r in rows]!=objects:raise ValueError("Approved identity cohort/order mismatch")
    for r in rows:
        expected=baseline[r["object"]]
        digest=r.get("evidence_sha256","")
        if r.get("input_sha256")!=expected["input_sha256"] or r.get("identity_sha256")!=expected["output_sha256"] or r.get("evidence_geometry")!=[1000,128] or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Approved source identity/evidence mismatch")
    return result

def controlled_evidence(e,sign):
    if e.ndim!=2 or e.shape[1]!=128 or not np.isfinite(e).all():raise ValueError("Invalid native evidence")
    if sign not in (-1,1):raise ValueError("Only the two predeclared contrast arms")
    b=e[:,:126].reshape(-1,18,7)
    # Current and prior native ordinary Low/Body Project eligibility as
    # independently measured in the existing broad-margin companion.
    # No added activity downstream; do not modulate one-band-only frames
    # as a global gain substitute. Exact actual frame classification/tonal
    # state and opposed-fine/split exclusion precede any modulation.
    pos,_,_,_=clean_ordinary_labels(b[None])
    mask=pos[0].all(axis=-1)
    logg=np.zeros((len(e),18))
    logg[mask,0]=sign*BOUND
    logg[mask,1]=-sign*BOUND
    requested=np.exp(logg)
    # Same finite field cap as N3CausalTCN._safe_gain, and same projection
    # as cross_source.projection. No new normalization, direction constraint,
    # invented activity, or audio modification. Mono input only, identical
    # gain for left/right in each respective band.
    selected=b[:,:,[0,1,2,3,6]]
    cap=np.min(np.array([2,2,2,2,3])[None,None,:]/np.maximum(selected,1e-12),axis=2)
    g=np.minimum(requested,cap)
    if np.any(g<math.exp(-BOUND)-1e-12) or np.any(g>math.exp(BOUND)+1e-12):raise ValueError("Bound violated")
    z=e.copy();v=z[:,:126].reshape(-1,18,7);v[:,:,:4]*=g[:,:,None];v[:,:,6]*=g
    # Meaningful frequency-dependent pan/correlation and timing unchanged.
    assert np.array_equal(v[:,:,4:6],b[:,:,4:6]) and np.array_equal(z[:,-2:],e[:,-2:])
    assert np.array_equal(v[:,2:],b[:,2:]) and np.array_equal(z[~mask],e[~mask])
    return z,mask,g

def canonical_evidence(e,hops):
    if e.shape!=(hops,128) or not np.isfinite(e).all():raise ValueError("Invalid evidence geometry/finite values")
    b=e[:,:126].reshape(-1,18,7)
    lo=np.array([0,0,0,0,-1,-1,0]);hi=np.array([2,2,2,2,1,1,3])
    if np.any(b<lo) or np.any(b>hi) or np.any(np.abs(e[:,-2])>32) or np.any(e[:,-2]!=np.trunc(e[:,-2])) or np.any(e[:,-1]<0) or np.any(e[:,-1]>1):
        raise ValueError("Noncanonical evidence")
    return e

def renderer(a,mode,x,trace=False):
    with tempfile.TemporaryDirectory(dir=a.source) as td:
        p=Path(td);ip=p/"input";op=p/"output";ip.write_bytes(x.tobytes())
        env=os.environ.copy()
        if trace:
            env.update(DOTNET_HOST_TRACE="1",DOTNET_HOST_TRACEFILE=str(p/"host-trace"),DOTNET_HOST_TRACE_VERBOSITY="4")
        subprocess.run([a.dotnet,str(a.n3),mode,str(ip),str(op),str(a.profile)],check=True,stdout=subprocess.DEVNULL,timeout=120,env=env)
        if trace:
            lines=(p/"host-trace").read_text().splitlines()
            # Host trusted assembly path resolution must point only to exact private Core.
            tpa=[line for line in lines if "TRUSTED_PLATFORM_ASSEMBLIES" in line]
            expected=str(a.n3.resolve().with_name("HapticBridge.Core.dll"))
            paths={v.strip("' \"") for line in tpa for v in line.split(":") if "HapticBridge.Core.dll" in v}
            if paths!={expected}:raise ValueError(f"Host TPA Core not uniquely resolved: {paths}")
            if sha(Path(expected).read_bytes())!=PINS["core"]:raise ValueError("Trace-resolved Core mismatch")
            a.trace_core_verified=True
        y=op.read_bytes()
    if mode=="--continuous-observe":return np.frombuffer(y,"<f8").reshape(-1,128).copy()
    return np.frombuffer(y,"<i2").reshape(-1,2).copy()

def shape(y):
    y=y.astype(np.float64)
    y=(y-y.mean(0))*np.hanning(len(y))[:,None]
    power=(np.abs(np.fft.rfft(y,axis=0))**2).sum(1);f=np.fft.rfftfreq(len(y),1/RATE)
    v=np.array([power[(f>=l)&(f<h)].sum() for l,h in ((20,80),(80,200),(200,240))])
    return v/v.sum() if v.sum()>0 else None

def metrics(ref,out,mic_quiet,gate):
    a=ref.astype(np.float64).reshape(-1,HOP,2)
    b=out.astype(np.float64).reshape(-1,HOP,2)
    pa=(a*a).sum((1,2));pb=(b*b).sum((1,2));active=pa>0;now=pb>0
    rise_a=np.diff(np.sqrt(pa),prepend=0);rise_b=np.diff(np.sqrt(pb),prepend=0)
    nz=np.abs(rise_a)>0
    strong=nz&(np.abs(rise_a)>=np.quantile(np.abs(rise_a[nz]),.9)) if nz.any() else nz
    sa,sb=shape(ref),shape(out)
    ratio=pb[active]/pa[active] if active.any() else np.array([])
    return dict(exact_pcm_equal=bool(np.array_equal(ref,out)),
                output_sha256=sha(out.tobytes()),pcm_difference_rms=float(np.sqrt(np.mean((a-b)**2))),
                reference_active=int(active.sum()),candidate_active=int(now.sum()),
                reference_active_missed=int((active&~now).sum()),new_active=int((~active&now).sum()),
                reference_quiet_active=int((active&mic_quiet).sum()),candidate_quiet_active=int((now&mic_quiet).sum()),
                quiet_reference_active_missed=int((active&~now&mic_quiet).sum()),quiet_new_active=int((~active&now&mic_quiet).sum()),
                new_on_unmodulated_frames=int((~active&now&~gate).sum()), # release/history may propagate legitimately
                digital_energy_ratio=float(pb.sum()/pa.sum()) if pa.sum()>0 else None,
                active_hop_energy_ratio_quantiles=np.quantile(ratio,[0,.05,.5,.95,1]).tolist() if len(ratio) else None,
                strong_transient_hops=int(strong.sum()),
                strong_transient_relative_error=float(np.abs(rise_b[strong]-rise_a[strong]).sum()/np.abs(rise_a[strong]).sum()) if strong.any() else None,
                digital_texture_reference=sa.tolist() if sa is not None else None,
                digital_texture_candidate=sb.tolist() if sb is not None else None,
                digital_texture_shape_l1=float(np.abs(sa-sb).sum()) if sa is not None and sb is not None else None,
                candidate_lr_exactly_equal=bool(np.array_equal(out[:,0],out[:,1])),
                identity_lr_exactly_equal=bool(np.array_equal(ref[:,0],ref[:,1])))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("source","output","renderer","n3","profile","baseline"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--dotnet",default="dotnet")
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--identity-only",action="store_true")
    mode.add_argument("--candidate",action="store_true")
    p.add_argument("--approved-identity-receipt",type=Path)
    p.add_argument("--approved-identity-sha256")
    a=p.parse_args()
    if a.candidate and (not a.approved_identity_receipt or not a.approved_identity_sha256):p.error("candidate requires separately approved identity receipt and SHA")
    if a.identity_only and (a.approved_identity_receipt or a.approved_identity_sha256):p.error("identity-only does not use an approval receipt")
    for path,key in ((a.renderer,"renderer"),(a.renderer.with_name("HapticBridge.Core.dll"),"core"),(a.n3,"n3"),(a.n3.with_suffix(".deps.json"),"n3_deps"),(a.n3.with_suffix(".runtimeconfig.json"),"n3_runtimeconfig"),(a.n3.with_name("HapticBridge.Core.dll"),"core"),(a.profile,"profile"),(a.baseline,"baseline")):
        if sha(path.read_bytes())!=PINS[key]:raise ValueError("Exact prerequisite hash mismatch: "+key)
    if (a.source/"pilot/sealed-dev").exists():raise ValueError("Isolated train-only source path required")
    receipt=(BASE/"xcapture-pilot-acquisition.json").read_bytes()
    if sha(receipt)!=PINS["train_receipt"]:raise ValueError("Train receipt drift")
    rows=json.loads(receipt)["results"]
    if len(rows)!=24 or any(r["plan"]["split"]!="train" for r in rows) or sha(json.dumps(rows,sort_keys=True,separators=(",",":")).encode())!=PINS["train_digest"]:raise ValueError("Frozen train grouping changed")
    old=json.loads(a.baseline.read_text())
    baseline={r["object"]:r for r in old["rows"]}
    if set(baseline)!={r["plan"]["object"] for r in rows}:raise ValueError("Reference cohort drift")
    prior=approved_identity(a.approved_identity_receipt.read_bytes(),a.approved_identity_sha256,baseline,[r["plan"]["object"] for r in rows]) if a.candidate else None
    a.output.mkdir(mode=0o700,parents=False)
    # Tiny original nonmusic arithmetic tone checks the bridge projection contract.
    # Not a game/audio qualification input and not a policy candidate.
    test=np.zeros((HOP*4,2),dtype="<i2")
    test[HOP:3*HOP]=np.rint(1000*np.sin(2*np.pi*120*np.arange(2*HOP)/RATE)).astype("<i2")[:,None]
    a.trace_core_verified=False
    te=canonical_evidence(renderer(a,"--continuous-observe",test,trace=True),4)
    tb=te.tobytes()
    tr=renderer(a,"--continuous-render",te)
    if not a.trace_core_verified or tr.shape!=test.shape or not np.array_equal(te,np.frombuffer(tb,"<f8").reshape(4,128)) or te.tobytes()!=tb:
        raise ValueError("Synthetic bridge serialization/input contract failed")
    # First phase: no candidates until EVERY native identity matches.
    results=[]; identities=[]
    for r in rows:
        obj=r["plan"]["object"];source=a.source/"pilot/train"/obj
        # Verify bytes of both members; do not load gain metadata as runtime.
        for m in r["members"]:
            path=source/Path(m["name"]).name
            if sha(path.read_bytes())!=m["sha256"]:raise ValueError("Original source mismatch")
        raw,rate=sf.read(source/"audio.wav",dtype="int16",always_2d=True)
        if raw.shape!=(240000,2) or rate!=RATE:raise ValueError("Native source geometry drift")
        # Use only raw mic ch0, never hammer ch1 (except original file hash).
        pcm=np.repeat(raw[:,0,None],2,axis=1).astype("<i2")
        native=np.sqrt(np.mean((raw[:,0].astype(np.float64).reshape(-1,HOP)/32768)**2,axis=1))
        quiet=(native>=QUIET_LO)&(native<=QUIET_HI)
        if sha(pcm.tobytes())!=baseline[obj]["input_sha256"]:raise ValueError("Native input not identical to baseline")
        e=canonical_evidence(renderer(a,"--continuous-observe",pcm),1000);ref=renderer(a,"--continuous-render",e)
        if ref.shape!=pcm.shape or sha(ref.tobytes())!=baseline[obj]["output_sha256"]:raise ValueError("Exact observe-render identity mismatch "+obj)
        identities.append((obj,sha(pcm.tobytes()),e,ref,quiet))
    current=dict(pins=PINS,trace_core_verified=a.trace_core_verified,synthetic_roundtrip=True,all24_identity_equal=True,
                 rows=[dict(object=o,input_sha256=h,identity_sha256=sha(ref.tobytes()),evidence_sha256=sha(e.tobytes()),evidence_geometry=list(e.shape)) for o,h,e,ref,q in identities])
    with (a.output/"identity-parity.json").open("x") as f:
        json.dump(current,f,indent=2);f.write("\n")
    if a.identity_only:return
    if prior!=current:raise ValueError("Rerun identity/evidence differs from approved receipt")
    for obj,input_sha,e,ref,quiet in identities:
        arms={}
        for sign,name in ((1,"low_plus_body_minus"),(-1,"low_minus_body_plus")):
            z,gate,g=controlled_evidence(e,sign)
            out=renderer(a,"--continuous-render",z)
            if out.shape!=ref.shape:raise ValueError("Actual candidate length changed")
            refactive=np.any(ref.reshape(-1,HOP,2)!=0,axis=(1,2))
            actual_low=g[:,0]!=1;actual_body=g[:,1]!=1
            arms[name]=dict(gate_hops=int(gate.sum()),native_reference_active_in_joint_gate=int((refactive&gate).sum()),
                            native_reference_active_outside_joint_gate=int((refactive&~gate).sum()),
                            low_gain_changed_hops=int(actual_low.sum()),body_gain_changed_hops=int(actual_body.sum()),
                            both_gains_changed_hops=int((actual_low&actual_body).sum()),low_gain_minmax=[float(g[:,0].min()),float(g[:,0].max())],
                            body_gain_minmax=[float(g[:,1].min()),float(g[:,1].max())],**metrics(ref,out,quiet,gate))
        rr=dict(object=obj,input_sha256=input_sha,identity_sha256=sha(ref.tobytes()),arms=arms)
        results.append(rr)
        with (a.output/(obj+".json")).open("x") as f:json.dump(rr,f,indent=2,allow_nan=False);f.write("\n")
        print(obj,arms["low_plus_body_minus"]["gate_hops"],flush=True)
    report=dict(scope="One fixed train-only model-free joint ordinary broad Low/Body spectral redistribution contrast on native 24 object IDs. Current/past mic only; no hammer target, no normalized mic, no new gate, no replacement, no model, no physical hardware or location claim. Transfer of output texture and energy relative to reference only; not genuine enhancement qualification. Prior digital safety descriptive rule no new/missed hops and .9–1.1 energy ratio; no direction metric for duplicated mono. Empty joint gate is limited diagnostic, not inherent per-band incapacity.",
                pins=PINS,approved_identity_sha256=a.approved_identity_sha256,log_gain_bound=BOUND,rows=results)
    report["aggregate"]={}
    for name in ("low_plus_body_minus","low_minus_body_plus"):
        z=[r["arms"][name] for r in results]
        report["aggregate"][name]={"joint_gate_hops":sum(r["gate_hops"] for r in z),
             "joint_gate_objects":sum(r["gate_hops"]>0 for r in z),
             "reference_active_in_joint_gate":sum(r["native_reference_active_in_joint_gate"] for r in z),
             "reference_active_outside_joint_gate":sum(r["native_reference_active_outside_joint_gate"] for r in z),
             "objects_pcm_changed":sum(not r["exact_pcm_equal"] for r in z),
             "reference_active_missed":sum(r["reference_active_missed"] for r in z),
             "new_active":sum(r["new_active"] for r in z),
             "quiet_reference_active_missed":sum(r["quiet_reference_active_missed"] for r in z),
             "quiet_new_active":sum(r["quiet_new_active"] for r in z),
             "energy_ratio_per_object":{r["object"]:r["arms"][name]["digital_energy_ratio"] for r in results},
             "safe_diagnostic_object_count":sum(r["reference_active_missed"]==0 and r["new_active"]==0 and (r["digital_energy_ratio"] is None or .9<=r["digital_energy_ratio"]<=1.1) for r in z)}
    with (a.output/"result.json").open("x") as f:json.dump(report,f,indent=2,allow_nan=False);f.write("\n")

if __name__=="__main__":main()
