#!/usr/bin/env python3
"""Bounded, private offline real-source evaluator. Requires verified research receipt.
No profile activation, original waveform modifications, listening output or external inference.
"""
from __future__ import annotations
import argparse, base64, hashlib, importlib.util, io, json, math, pathlib, re, socket, struct, subprocess, time, urllib.request, urllib.error, wave
import numpy as np
from scipy.signal import resample_poly

HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("liquid_api",HERE/"qualify-liquid-audio-api.py")
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
LABELS={"PHYSICAL_EFFECT","DIALOGUE","MUSIC","UI","AMBIENT","UNKNOWN"}
def hash_bytes(b):return hashlib.sha256(b).hexdigest().upper()
def strict_json(p):return json.loads(p.read_text(),object_pairs_hook=api.no_duplicate_pairs)
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("run",type=pathlib.Path);ap.add_argument("assets",type=pathlib.Path);ap.add_argument("server",type=pathlib.Path);ap.add_argument("output",type=pathlib.Path)
    ap.add_argument("--caption-bridge",action="store_true",help="Fresh independent panel: native caption then same-model text decision");a=ap.parse_args();run=a.run.resolve(); assets=a.assets.resolve();server=a.server.resolve()
    if a.output.exists():raise SystemExit("Refuse overwrite")
    scope=strict_json(run/"scope.json");host=strict_json(run/"host-verified.json")
    marker=run/"isolated-pcm"/"grant.txt"
    def consent():
        if time.time()*1000>=scope["ExpiryUtcMs"] or hash_bytes(marker.read_bytes())!=scope["GrantSha256"]:raise RuntimeError("Consent revoked or expired")
    consent()
    if host["Retained"]!=len(host["Captures"]) or host["session"]!=scope["Session"] or host["fingerprint"]!=scope["Fingerprint"] or host["game"]!=scope["Id"] or host["build"]!=scope["Build"]: raise RuntimeError("Verified receipt mismatch")
    feed=(run/(scope["Launch"]+".jsonl")).read_bytes()
    if hash_bytes(feed)!=host["FeedHash"]:raise RuntimeError("Verified feed changed")
    events={}
    for line in feed.decode("utf-8").splitlines():
        j=json.loads(line)
        if "Instance" in j and j.get("Level",0)>0 and j.get("Spectrum") is not None:events.setdefault((j["Id"],j["Instance"]),[]).append(j)
    for name,digest in api.EXPECTED.items():
        if api.stable_hash(assets/name)!=digest:raise RuntimeError("Model hash mismatch")
    if "13368" not in subprocess.check_output([str(server),"--version"],stderr=subprocess.STDOUT,text=True):raise RuntimeError("runtime mismatch")
    def pcm_clip(c):
        consent();path=run/"isolated-pcm"/c["file"]
        if path.resolve()!=path or path.is_symlink():raise RuntimeError("Untrusted source path")
        raw=path.read_bytes()
        if hash_bytes(raw)!=c["sha256"]:raise RuntimeError("Sidecar changed after host verification")
        x=np.frombuffer(raw,dtype="<f4",offset=c["pcmOffset"]).astype(np.float64).reshape(c["frames"],c["channels"])
        if not np.isfinite(x).all():raise RuntimeError("Nonfinite input")
        # Native stereo remains unchanged; semantic-only mono derived by
        # actual measured channels. If average substantially cancels, select
        # one measured actual channel; never synthesize new content.
        peak=float(np.max(np.abs(x)))
        mono=x.mean(axis=1); rule="mono" if c["channels"]==1 else "stereo-average"
        if c["channels"]==2 and np.mean(mono**2)<.05*np.max(np.mean(x**2,axis=0)):
            ch=int(np.argmax(np.mean(x**2,axis=0)));mono=x[:,ch];rule=f"channel-{ch}"
        g=math.gcd(c["rate"],16000)
        y=resample_poly(mono,16000//g,c["rate"]//g)
        if not np.isfinite(y).all():raise RuntimeError("Invalid resampled input")
        limit=float(np.max(np.abs(y))) if len(y) else 0
        # No enhancement/normalization. If the resampler alone overshoots,
        # a common recorded scale prevents PCM16 clipping of semantic copy.
        scale=min(1.,32767/32768/limit) if limit else 1.
        q=np.rint(y*scale*32768)
        if np.max(q)>32767 or np.min(q)<-32768:raise RuntimeError("PCM16 overflow")
        b=io.BytesIO()
        with wave.open(b,"wb") as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(q.astype("<i2").tobytes())
        return b.getvalue(),{"native_peak":peak,"semantic_frames":len(q),"semantic_sample_rate":16000,"mono_rule":rule,"semantic_only_scale":scale,"zero_quantized":int(np.count_nonzero(q)==0)}
    def metadata(c):
        es=events[(c["id"],c["instance"])]
        levels=np.array([e["Level"] for e in es])
        spectra=np.array([e["Spectrum"] for e in es])
        # Deterministic measured descriptors, no ground-truth semantic tags.
        return {"source_identity":c["id"],"native_sample_rate":c["rate"],"duration_ms":round(1000*c["frames"]/c["rate"],3),
                "positive_measurements":len(es),"sampled_levels":[round(float(np.min(levels)),6),round(float(np.max(levels)),6),round(float(np.mean(levels)),6)],
                "measured_mean_spectral_weights":[round(float(v),4) for v in spectra.mean(axis=0)],
                "native_peak":c["peak"],"native_rms":c["rms"],"pre_mix_clip_window":True,"cursor_estimated":True}
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"; receipt={"scope":"private bounded real-game research only, no live profile activation","host_report_sha":hash_bytes((run/"host-verified.json").read_bytes()),"caption_bridge":a.caption_bridge,"rows":[]}
    log=a.output.with_suffix(".server.log")
    with log.open("x") as f:
        p=subprocess.Popen([str(server),"-m",str(assets/"LFM3-Audio-2B-Q4_K_M.gguf"),"--mmproj",str(assets/"mmproj-LFM3-Audio-2B-F16.gguf"),"--device","none","--gpu-layers","0","--no-mmproj-offload","--threads","4","--threads-batch","4","--ctx-size","4096","--parallel","1","--host","127.0.0.1","--port",str(port)],stdout=f,stderr=subprocess.STDOUT)
        try:
            t=time.monotonic()
            for _ in range(180):
                if p.poll() is not None:raise RuntimeError("Server exited")
                try:
                    if api.get(base,"/health",2).get("status")=="ok":break
                except (OSError,ValueError):time.sleep(.5)
            else:raise RuntimeError("Server timeout")
            props=api.get(base,"/props",15);assert props["modalities"]["audio"] is True
            receipt["load_seconds"]=time.monotonic()-t
            for i,c in enumerate(host["Captures"]):
                wav,prep=pcm_clip(c);meta=metadata(c)
                # Independent labels are not loaded by this process.
                caption=None
                modes=("audio_caption","caption_audio_only","metadata_only","caption_combined","combined_direct") if a.caption_bridge else ("audio_caption","audio_only","metadata_only","combined")
                for mode in modes:
                    consent()
                    content=[]
                    if mode in ("audio_caption","audio_only","combined","combined_direct"):
                        content.append({"type":"input_audio","input_audio":{"data":base64.b64encode(wav).decode(),"format":"wav"}})
                    if mode in ("caption_audio_only","caption_combined") and caption is None:
                        row={"source_ordinal":i,"source_id":c["id"],"mode":mode,"exact_label":None,"finish_reason":"caption_unresolved","wall_seconds":0}
                        receipt["rows"].append(row)
                        print(json.dumps({k:row.get(k) for k in ("source_ordinal","mode","exact_label","finish_reason","wall_seconds")}),flush=True)
                        continue
                    if mode=="audio_caption":
                        prompt="What sound do you hear? Describe the sound in a short phrase, not a speech transcript. If unclear, say unclear. Text only."
                    else:
                        prompt="What kind of game sound is this? Choose PHYSICAL_EFFECT, DIALOGUE, MUSIC, UI, AMBIENT, or UNKNOWN. Reply LABEL | brief evidence. If unsure choose UNKNOWN. Do not transcribe speech."
                        if mode in ("metadata_only","combined","combined_direct","caption_combined"):
                            prompt+=" Deterministic observations: "+json.dumps(meta,separators=(",",":"))
                        if mode=="metadata_only":prompt+=" You have no waveform in this request; do not claim to hear it."
                        if mode in ("caption_audio_only","caption_combined"):
                            prompt+=" You receive the previous native audio caption as an unverified description, not ground truth: "+json.dumps(caption)+". If role remains unclear, return UNKNOWN. Do not invent a specific source or use an opaque ID as semantic evidence."
                    content.append({"type":"text","text":prompt})
                    body={"model":"LFM3-Audio-2B-Q4_K_M","messages":[{"role":"user","content":content}],"temperature":0,"reasoning_format":"none","max_tokens":128 if mode=="audio_caption" else 256,"stream":False}
                    start=time.monotonic()
                    try:
                        req=urllib.request.Request(base+"/v1/chat/completions",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
                        with api.local_open(req,timeout=90) as f:res=json.load(f)
                        ch=res["choices"][0];msg=ch["message"];raw=msg.get("content")
                        text=raw if isinstance(raw,str) else None
                        if text is not None and text.lstrip().startswith("<think>"):
                            pos=text.find("</think>");text=text[pos+8:].strip() if pos>=0 else None
                        if text is not None and ("<think>" in text or "</think>" in text):text=None
                        answer=None
                        if mode=="audio_caption" and text and ch.get("finish_reason")=="stop" and not(msg.get("tool_calls") or msg.get("audio")) and len(text)<=400:
                            caption=text
                        if text and mode!="audio_caption" and ch.get("finish_reason")=="stop" and not (msg.get("audio") or msg.get("tool_calls") or msg.get("function_call")):
                            match=re.fullmatch(r"(PHYSICAL_EFFECT|DIALOGUE|MUSIC|UI|AMBIENT|UNKNOWN)\s*\|\s*(.{1,400})",text.strip(),re.DOTALL|re.IGNORECASE)
                            if match:answer=match.group(1).upper()
                            elif text.strip().upper() in LABELS:answer=text.strip().upper()
                        row={"source_ordinal":i,"source_id":c["id"],"mode":mode,"preprocessing":prep if mode!="metadata_only" else None,
                             "text":text,"exact_label":answer,"finish_reason":ch.get("finish_reason"),"usage":res.get("usage"),"timings":res.get("timings"),
                             "wall_seconds":time.monotonic()-start,"memory":api.memory(p.pid)}
                    except urllib.error.HTTPError as err:row={"source_ordinal":i,"source_id":c["id"],"mode":mode,"http_status":err.code,"exact_label":None}
                    receipt["rows"].append(row)
                    # Public terminal receipt deliberately excludes raw micro-clip
                    # text, opaque identity, and any private source material.
                    print(json.dumps({k:row.get(k) for k in ("source_ordinal","mode","exact_label","finish_reason","wall_seconds","memory")}),flush=True)
        finally:
            receipt["peak_memory"]=api.memory(p.pid)
            p.terminate()
            try:p.wait(15)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            receipt["worker_exited"]=p.poll() is not None
            fd=a.output.open("x");json.dump(receipt,fd,indent=2);fd.write("\n");fd.close();a.output.chmod(0o600)
if __name__=="__main__":main()
