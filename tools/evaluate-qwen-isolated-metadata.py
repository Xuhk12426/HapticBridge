#!/usr/bin/env python3
"""Matched private text-only Qwen comparison on independently verified source identities.
No raw audio, external inference or profile activation.
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, pathlib, socket, subprocess, time, urllib.request, urllib.error
import numpy as np
spec=importlib.util.spec_from_file_location("liquid_api",pathlib.Path(__file__).with_name("qualify-liquid-audio-api.py"))
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
LABELS=["PHYSICAL_EFFECT","DIALOGUE","MUSIC","UI","AMBIENT","UNKNOWN"]
PIN="00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("run",type=pathlib.Path);p.add_argument("model",type=pathlib.Path);p.add_argument("server",type=pathlib.Path);p.add_argument("output",type=pathlib.Path);a=p.parse_args()
    if a.output.exists() or api.stable_hash(a.model)!=PIN:raise RuntimeError("Existing output or model mismatch")
    run=a.run.resolve();scope=json.loads((run/"scope.json").read_text());host=json.loads((run/"host-verified.json").read_text())
    feed=(run/(scope["Launch"]+".jsonl")).read_bytes()
    if hashlib.sha256(feed).hexdigest().upper()!=host["FeedHash"]:raise RuntimeError("Feed changed")
    events={}
    for line in feed.decode("utf-8").splitlines():
        j=json.loads(line)
        if "Instance" in j and j.get("Level",0)>0 and j.get("Spectrum") is not None:events.setdefault((j["Id"],j["Instance"]),[]).append(j)
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}";result={"scope":"matched five-source research broad semantic metadata comparator; no active profile","model_sha256":PIN,"host_report_sha":hashlib.sha256((run/"host-verified.json").read_bytes()).hexdigest().upper(),"rows":[]}
    with a.output.with_suffix(".server.log").open("x") as log:
        worker=subprocess.Popen([str(a.server.resolve()),"-m",str(a.model.resolve()),"--device","none","--gpu-layers","0","--threads","4","--threads-batch","4","--ctx-size","4096","--parallel","1","--reasoning","off","--host","127.0.0.1","--port",str(port)],stdout=log,stderr=subprocess.STDOUT)
        try:
            start=time.monotonic()
            for _ in range(240):
                if worker.poll() is not None:raise RuntimeError("worker exited")
                try:
                    if api.get(base,"/health",2).get("status")=="ok":break
                except (OSError,ValueError):time.sleep(.5)
            else:raise RuntimeError("worker not ready")
            result["load_seconds"]=time.monotonic()-start
            for i,c in enumerate(host["Captures"]):
                es=events[(c["id"],c["instance"])]; levels=np.array([e["Level"] for e in es]); spectra=np.array([e["Spectrum"] for e in es])
                meta={"source_identity":c["id"],"native_sample_rate":c["rate"],"duration_ms":round(1000*c["frames"]/c["rate"],3),"positive_measurements":len(es),
                    "sampled_levels":[round(float(np.min(levels)),6),round(float(np.max(levels)),6),round(float(np.mean(levels)),6)],
                    "measured_mean_spectral_weights":[round(float(v),4) for v in spectra.mean(axis=0)],"native_peak":c["peak"],"native_rms":c["rms"],"pre_mix_clip_window":True,"cursor_estimated":True}
                # Same underlying measured metadata as Liquid metadata-only.
                # Qwen receives actual source identity and compatible concise
                # typed JSON, without native audio or external authored truth.
                system="Classify an individual observed game audio source for optional offline haptic profiling. Do not infer a role solely from frequency distribution, intensity, duration, or opaque identity. If insufficient evidence, return UNKNOWN. Never claim you heard a waveform. Choose a broad semantic category; explain briefly from observations."
                schema={"type":"object","properties":{"category":{"type":"string","enum":LABELS},"reason":{"type":"string"}},"required":["category","reason"],"additionalProperties":False}
                body={"model":"Qwen3.5-4B-Q4_K_M","messages":[{"role":"system","content":system},{"role":"user","content":json.dumps(meta,separators=(",",":"))}],
                      "temperature":0,"max_tokens":256,"response_format":{"type":"json_object","schema":schema},"chat_template_kwargs":{"enable_thinking":False},"stream":False}
                t=time.monotonic();request=urllib.request.Request(base+"/v1/chat/completions",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
                try:
                    with urllib.request.urlopen(request,timeout=120) as f:r=json.load(f)
                    ch=r["choices"][0];msg=ch["message"];label=None;text=msg.get("content")
                    if isinstance(text,str) and "<think>" not in text and "</think>" not in text and ch.get("finish_reason")=="stop" and not (msg.get("tool_calls") or msg.get("audio")):
                        try:
                            j=json.loads(text,object_pairs_hook=api.no_duplicate_pairs)
                            if set(j)=={"category","reason"} and j["category"] in LABELS and isinstance(j["reason"],str):label=j["category"]
                        except (ValueError,TypeError):pass
                    if isinstance(text,str) and ("<think>" in text or "</think>" in text):text=None
                    row={"source_ordinal":i,"source_id":c["id"],"exact_label":label,"finish_reason":ch.get("finish_reason"),
                         "text":text,"usage":r.get("usage"),"timings":r.get("timings"),"wall_seconds":time.monotonic()-t,"memory":api.memory(worker.pid)}
                except urllib.error.HTTPError as e:row={"source_ordinal":i,"source_id":c["id"],"exact_label":None,"http_status":e.code}
                result["rows"].append(row)
                print(json.dumps({k:row.get(k) for k in ("source_ordinal","exact_label","finish_reason","wall_seconds","memory")}),flush=True)
        finally:
            result["peak_memory"]=api.memory(worker.pid);worker.terminate()
            try:worker.wait(15)
            except subprocess.TimeoutExpired:worker.kill();worker.wait()
            result["worker_exited"]=worker.poll() is not None
            with a.output.open("x") as f:json.dump(result,f,indent=2)
            a.output.chmod(0o600)
if __name__=="__main__":main()
