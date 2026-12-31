#!/usr/bin/env python3
"""Private authorized asset-only panel feeder. No download, no disk PCM output.
The blinded manifest is separate from independently sealed evaluation truth.
Produces opaque ID and numerical evidence, plus in-memory semantic WAV only
for the explicitly requested local native-audio arm.
"""
import argparse, base64, hashlib, io, json, math, os, pathlib, stat, subprocess, sys, wave, zipfile
import numpy as np
from scipy.signal import resample_poly

def digest(b): return hashlib.sha256(b).hexdigest()
def file_digest(p):
    with p.open("rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()

def private_file(p):
    if p.is_symlink() or not p.is_file() or p.stat().st_mode & 0o077: raise ValueError("Owner-private ordinary file required")
    return p
def ffmpeg(data, *args):
    return subprocess.run(["ffmpeg","-threads","1","-nostdin","-hide_banner","-loglevel","error","-protocol_whitelist","pipe","-i","pipe:0","-threads","1",*args,"pipe:1"],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=60).stdout
def db(v): return round(20*math.log10(max(float(v),1e-9)),3)
def measures(window,rate):
    n,ch=window.shape
    rms=np.sqrt(np.mean(window.astype(np.float64)**2))
    length=round(rate*.02)
    envelopes=[]
    for start in range(0,n,length):
        a=window[start:start+length].astype(np.float64)
        envelopes.append(float(np.sqrt(np.mean(a*a))))
    e=np.asarray(envelopes)
    # Native-rate, independently measured, fixed band power for every case.
    # Preserve each stereo channel's energy before aggregating (no phase cancellation).
    spec=np.zeros(7,dtype=np.float64); bounds=[0,80,250,1000,4000,8000,16000,max(16001,rate//2+1)]
    fft_size=2048; taper=np.hanning(fft_size); freq=np.fft.rfftfreq(fft_size,1/rate)
    for start in range(0,n,fft_size):
        a=window[start:start+fft_size].astype(np.float64)
        a=np.pad(a,((0,fft_size-len(a)),(0,0)))
        power=np.mean(abs(np.fft.rfft(a*taper[:,None],axis=0))**2,axis=1)
        for k in range(7):spec[k]+=float(power[(freq>=bounds[k])&(freq<bounds[k+1])].sum())
    total=spec.sum(); correlation=None
    if ch==2 and np.std(window[:,0])>0 and np.std(window[:,1])>0:correlation=round(float(np.corrcoef(window.T)[0,1]),4)
    segments=np.array_split(e,min(16,len(e)))
    return {"durationSeconds":round(n/rate,6),"sampleRate":rate,"channels":ch,"frames":n,
        "rmsDbFS":db(rms),"peakDbFS":db(np.max(np.abs(window))),"envelope20msQuantileDbFS":[db(np.quantile(e,q)) for q in [0,.1,.5,.9,1]],
        "envelopeOrderedSegmentRmsDbFS":[db(np.sqrt(np.mean(s*s))) for s in segments],
        "nativeSpectrumBandEdgesHz":[int(v) for v in bounds],"nativeSpectrumBandPowerFractions":[round(float(v/total),6) if total else 0 for v in spec],
        "stereoCorrelation":correlation}
def semantic(window,rate):
    # Anti-aliased offline semantic copy. Preserve actual gain; select the
    # stronger original channel only when arithmetic averaging nearly cancels.
    source=window.astype(np.float64)
    mono=source.mean(axis=1)
    if source.shape[1]==2:
        channel_power=np.sum(source*source,axis=0)
        if np.sum(mono*mono)<.05*max(channel_power):mono=source[:,int(np.argmax(channel_power))]
    frames=len(mono)*16000//rate
    if not 0<frames<=480000:raise ValueError("Semantic frame count outside bounded window")
    divisor=math.gcd(rate,16000)
    y=resample_poly(mono,16000//divisor,rate//divisor,window=("kaiser",5.0))[:frames]
    peak=float(np.max(np.abs(y)))
    scale=min(1,(32767/32768)/peak) if peak else 1
    pcm=np.rint(np.clip(y*scale*32768,-32768,32767)).astype("<i2").tobytes()
    b=io.BytesIO()
    with wave.open(b,"wb") as w:w.setparams((1,2,16000,frames,"NONE",""));w.writeframes(pcm)
    return b.getvalue()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("manifest");p.add_argument("manifest_sha");p.add_argument("arm",choices=["native","metadata","dry-run"]);p.add_argument("--expected-receipt");p.add_argument("--expected-sha");a=p.parse_args()
    path=pathlib.Path(a.manifest).absolute(); parent=path.parent
    if parent.is_symlink() or parent.stat().st_mode & 0o077:raise ValueError("Private panel root required")
    private_file(path)
    data=path.read_bytes()
    if digest(data)!=a.manifest_sha.lower():raise ValueError("Blind manifest digest mismatch")
    m=json.loads(data); cases=m["cases"]
    v2=m["schema"]=="HB-ASSET-CONTENT-RELEVANCE-PANEL-2"
    if m["schema"] not in ("HB-ASSET-RELEVANCE-PANEL-1","HB-ASSET-CONTENT-RELEVANCE-PANEL-2") or not 1<=len(cases)<=20:raise ValueError("Invalid blinded manifest")
    trusted_rows=None
    if a.expected_receipt or a.expected_sha:
        trusted=private_file(pathlib.Path(a.expected_receipt).absolute()).read_bytes()
        if digest(trusted)!=a.expected_sha.lower():raise ValueError("Dry-run receipt digest mismatch")
        trusted_rows=[json.loads(line) for line in trusted.splitlines()]
        if len(trusted_rows)!=len(cases):raise ValueError("Dry-run receipt count mismatch")
    elif a.arm!="dry-run":raise ValueError("Actual arm requires independently verified exact dry-run receipt")
    archives={}
    try:
        for ordinal,c in enumerate(cases):
            archive_name=c["archive"]
            if pathlib.Path(archive_name).name!=archive_name:raise ValueError("Bad archive name")
            if archive_name not in archives:
                arch=private_file(parent/archive_name)
                if file_digest(arch) not in m["sourceArchiveSha256"]:raise ValueError("Archive digest mismatch")
                archives[archive_name]=zipfile.ZipFile(arch)
            z=archives[archive_name]; info=z.getinfo(c["member"])
            if info.file_size!=c["originalBytes"] or not 0<info.file_size<=32*1024*1024:raise ValueError("Bad selected member size")
            orig=z.read(info)
            if digest(orig)!=c["originalSha256"]:raise ValueError("Source digest mismatch")
            rate,ch=c["sourceSampleRate"],c["sourceChannels"]
            if (v2 and not 8000<=rate<=192000 or not v2 and rate!=44100) or ch not in (1,2):raise ValueError("Unexpected panel source shape")
            probe=json.loads(subprocess.run(["ffprobe","-v","error","-protocol_whitelist","pipe","-select_streams","a","-show_entries","stream=sample_rate,channels","-of","json","pipe:0"],input=orig,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=15).stdout)
            if len(probe["streams"])!=1 or int(probe["streams"][0]["sample_rate"])!=rate or probe["streams"][0]["channels"]!=ch or not 0<c["sourceDurationSecondsReported"]<=600:raise ValueError("Independent decoded stream metadata mismatch")
            decode_cap=128*1024*1024
            # ffmpeg -fs may finish just below/above its byte limit. Refuse
            # a one-MiB margin plus declared duration uncertainty so a
            # truncated prefix can never be certified as the full source.
            decode_guard=decode_cap-1024*1024
            if v2 and (c["sourceDurationSecondsReported"]+max(.1,c["sourceDurationPrecisionSeconds"]))*rate*ch*4>=decode_guard:raise ValueError("Declared native source exceeds bounded asset diagnostic")
            raw=ffmpeg(orig,"-map","0:a:0",*(["-fs",str(decode_cap)] if v2 else []),"-f","f32le","-acodec","pcm_f32le")
            if v2 and len(raw)>=decode_guard:raise ValueError("Native decode exceeded bound; full source hash unavailable")
            if len(raw)% (4*ch):raise ValueError("Invalid native frame alignment")
            pcm=np.frombuffer(raw,dtype="<f4").reshape(-1,ch); n=len(pcm)
            if not np.isfinite(pcm).all() or n>rate*600 or abs(n/rate-c["sourceDurationSecondsReported"])>max(.1,c["sourceDurationPrecisionSeconds"]):raise ValueError("Decoded source duration/shape mismatch")
            rule=c["window"]; frames=n if rule["kind"]=="full-source" else rule["frames"]
            offset=0 if rule["kind"]=="full-source" else (n-frames)//2
            if rule["kind"] not in ("full-source","centered-contiguous") or not 0<frames<=rate*30 or offset<0:raise ValueError("Invalid predetermined window")
            selected=pcm[offset:offset+frames]
            sem=semantic(selected,rate)
            evidence=measures(selected,rate)
            binding={"originalSha256":c["originalSha256"].upper(),"decodedNativeSha256":digest(raw).upper(),
                "selectedNativeSha256":digest(selected.astype("<f4").tobytes()).upper(),"fullSourceFrames":n,
                "windowStartFrame":offset,"windowKind":rule["kind"],"semanticFrames":(len(sem)-44)//2,"semanticSampleRate":16000}
            row={"caseId":c["caseId"],"manifestSha256":a.manifest_sha.upper(),"semanticSha256":digest(sem).upper(),"measured":evidence,"binding":binding}
            if trusted_rows is not None and row!=trusted_rows[ordinal]:raise ValueError("Actual model input differs from verified dry-run")
            if a.arm=="native":row["wave"]=base64.b64encode(sem).decode()
            
            print(json.dumps(row,separators=(",",":")),flush=True)
    finally:
        for z in archives.values():z.close()
if __name__=="__main__":main()
