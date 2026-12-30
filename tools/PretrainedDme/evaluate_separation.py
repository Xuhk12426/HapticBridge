"""Evaluate fixed stereo acoustic estimates independently of tactile rendering.
All comparisons use original PCM scale and alignment; no fitted delay or gain.
"""
import argparse
import hashlib
import json
import pathlib
import numpy as np

RATE = 48000
HOP = 240
BANDS = ((20,80),(80,200),(200,500),(500,1000),(1000,2000),
         (2000,4000),(4000,8000),(8000,16000),(16000,20000))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    raw = np.fromfile(path, dtype="<i2")
    if raw.size % 2:
        raise ValueError("incomplete stereo frame")
    return raw.reshape(-1, 2).astype(np.float64)

def energy(x):
    return float(np.sum(x*x))

def db_ratio(a,b):
    # A precise digital zero is represented separately, not as invented dB.
    return float(10*np.log10(a/b)) if a > 0 and b > 0 else None

def stereo(x):
    l,r=x.T
    le,re=energy(l),energy(r)
    # Bounded interchannel lag estimate only. No alignment of estimates to
    # targets is performed. Near-ties are ambiguous, not a spatial claim.
    lag=None; confidence=None
    if le>0 and re>0 and len(x)>64:
        candidates=[]
        for shift in range(-48,49):
            a,b=(l[-shift:],r[:shift]) if shift<0 else ((l[:-shift],r[shift:]) if shift>0 else (l,r))
            denom=np.sqrt(energy(a)*energy(b))
            score=float(np.dot(a,b)/denom) if denom else 0.
            candidates.append((abs(score),shift,score))
        candidates.sort(reverse=True)
        top=candidates[0]
        other=max((item[0] for item in candidates if abs(item[1]-top[1])>3),default=0.)
        confidence=max(0.,top[0]-other)
        if top[0]>.45 and confidence>.015:
            lag=top[1]
    return {"ild_db":db_ratio(re,le),
            "estimated_itd_samples":lag,"itd_peak_margin":confidence,
            "icc":float(np.dot(l,r)/np.sqrt(le*re)) if le and re else None,
            "left_energy":le,"right_energy":re}

def band_energies(x):
    spec=np.fft.rfft(x,axis=0)
    hz=np.fft.rfftfreq(len(x),1/RATE)
    return {f"{lo}-{hi}":energy(np.abs(spec[(hz>=lo)&(hz<hi)]))
            for lo,hi in BANDS}

def compare(y,x):
    if y.shape != x.shape or len(x)==0:
        raise ValueError("estimate and reference must have identical length")
    den=energy(x)
    if not den:
        return {"energy":energy(y),"exact_zero":not np.any(y)}
    projection=float(np.sum(y*x)/den)
    projected=x*projection
    # Signed projection exposes polarity errors; SI-SDR alone does not.
    cov=stereo(y)
    ref=stereo(x)
    n=(len(x)//HOP)*HOP
    target=np.sqrt(np.mean(x[:n].reshape(-1,HOP,2)**2,axis=1))
    observed=np.sqrt(np.mean(y[:n].reshape(-1,HOP,2)**2,axis=1))
    threshold=max(1.,target.max()*.12)
    active=target.max(axis=1)>=threshold
    observed_active=observed.max(axis=1)>=threshold
    indices=np.flatnonzero(active); found=np.flatnonzero(observed_active)
    onset_error_ms=(int(found[0])-int(indices[0]))*5 if len(found) and len(indices) else None
    temporal_iou=float(np.count_nonzero(active&observed_active)/max(1,np.count_nonzero(active|observed_active)))
    envelope_error=float(np.linalg.norm(observed-target)/max(1e-12,np.linalg.norm(target)))
    rates={}
    estimated_bands=band_energies(y)
    for label,v in band_energies(x).items():
        rates[label]=db_ratio(estimated_bands[label],v)
    return {"energy_ratio":energy(y)/den,"signed_projection":projection,
            "unscaled_sdr_db":db_ratio(den,energy(y-x)),
            "exact_match":bool(np.array_equal(y,x)),
            "si_sdr_db":db_ratio(energy(projected),energy(y-projected)),
            "relative_envelope_error":envelope_error,
            "onset_error_ms":onset_error_ms,"active_frame_iou":temporal_iou,
            "active_effect_projection":float(np.sum((observed*target)[active])/max(1e-12,np.sum((target*target)[active]))),
            "stereo":cov,"reference_stereo":ref,
            "band_energy_ratio_db":rates}

def audit(root):
    manifest=json.loads((root/"manifest.json").read_text())
    if manifest["rate"]!=RATE:
        raise ValueError("unexpected sample rate")
    results=[]
    for row in manifest["cases"]:
        case=root/row["case"]
        for name,sha in row["files"].items():
            if digest(case/(name+".pcm"))!=sha:
                raise ValueError("input changed: "+name)
        if row["kind"]=="silence":
            output={}
            for mode in ("v2","positive","negative"):
                a=read(case/("mix"+("" if mode=="v2" else "-"+mode)+".pcm"))
                output[mode]={"exact_zero":not np.any(a),"energy":energy(a)}
            results.append({"case":row["case"],"kind":"silence","quiet":False,"arms":output})
            continue
        mix,bg,clean=(read(case/(n+".pcm")) for n in ("mix","bg","clean"))
        if not (mix.shape==bg.shape==clean.shape):
            raise ValueError("reference length mismatch")
        arms={}
        for mode in ("v2","positive","negative"):
            def get(name):
                return read(case/(name+("" if mode=="v2" else "-"+mode)+".pcm"))
            a,b,c=(get(n) for n in ("mix","bg","clean"))
            if not(a.shape==b.shape==c.shape==clean.shape):
                raise ValueError("estimate length mismatch")
            arms[mode]={"mixture_vs_clean":compare(a,clean),
                        "paired_effect_vs_clean":compare(a-b,clean),
                        "clean_only_vs_clean":compare(c,clean),
                        "nuisance_only_energy":energy(b),
                        "nuisance_exact_zero":not np.any(b),
                        "nuisance_attenuation_db":db_ratio(energy(bg),energy(b)),
                        "clipped_samples":int(np.count_nonzero((a<=-32768)|(a>=32767)))}
        results.append({"case":row["case"],"kind":row["kind"],"quiet":row.get("quiet"),
                        "input_reconstruction_error_rms":float(np.sqrt(np.mean((mix-bg-clean)**2))),
                        "arms":arms})
    return {"manifest_sha256":digest(root/"manifest.json"),
            "method":"raw stereo acoustic estimate before any tactile renderer; fixed scale and alignment; paired interaction is NOT standalone separation proof",
            "sample_rate":RATE,"cases":results}

def self_test():
    t=np.arange(4800)/RATE
    x=np.column_stack((np.sin(2*np.pi*733*t),.2*np.sin(2*np.pi*733*t)))*1000
    assert compare(x,x)["exact_match"]
    assert compare(x,x)["signed_projection"]==1
    assert compare(np.zeros_like(x),x)["signed_projection"]==0
    assert compare(-x,x)["signed_projection"]==-1
    assert compare(x[:,::-1],x)["stereo"]["ild_db"]>0
    # Exact synthetic delayed, nonperiodic pulse test; no arbitrary stereo
    # delay correction. Reject cyclic tone ambiguity rather than infer 3D.
    rng=np.random.default_rng(7); left=rng.normal(size=4800)
    right=np.r_[np.zeros(11),left[:-11]]
    assert stereo(np.column_stack((left,right)))["estimated_itd_samples"]==11
    assert compare(np.roll(x,240,axis=0),x)["relative_envelope_error"]>=0
    assert compare(np.zeros_like(x),np.zeros_like(x))["exact_zero"]

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=pathlib.Path,nargs="?")
    p.add_argument("report",type=pathlib.Path,nargs="?")
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    self_test()
    if a.root and a.report:
        a.report.write_text(json.dumps(audit(a.root),indent=2,allow_nan=False)+"\n")
    elif not a.self_test:
        p.error("provide root and report or --self-test")
