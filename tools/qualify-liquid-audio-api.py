#!/usr/bin/env python3
"""Offline CPU LFM3 audio API smoke. Controls are nonmusical numerical fixtures.
No trained/production or game qualification; no raw audio or model outputs sent remotely.
"""
from __future__ import annotations
import argparse, base64, hashlib, io, json, math, os, pathlib, random, socket, struct, subprocess, time, urllib.error, urllib.parse, urllib.request, wave

EXPECTED = {
    "LFM3-Audio-2B-Q4_K_M.gguf": "9a773289bd321ed879cd3a76545f6aca506e403851a45fb315420aee45625be2",
    "mmproj-LFM3-Audio-2B-F16.gguf": "bd0fce0670c96e405a753f996701dee6568bc6a1318a80091d74fb58f7510d79",
}
LABELS = ("silence","single","repeated","other","unknown")
QUESTION = "Listen to the recording. Is it silence, one brief noise burst, or repeated separated noise bursts? If none, answer other. If no recording, answer unknown. Reply with only one word, exactly: silence, single, repeated, other, unknown. Text only; do not generate audio."
CAPTION = "Describe what you actually hear. Do not invent speech. Answer in text only."
SCHEMA = {"type":"json_schema","schema":{"type":"object","properties":{"category":{"type":"string","enum":list(LABELS)}},"required":["category"],"additionalProperties":False}}

def fixture(kind: str) -> bytes:
    r=random.Random(2345); a=[0]*32000
    for s in {"silence":[], "single":[8000], "repeated":[3200,12800,22400]}[kind]:
        for i in range(1200):
            a[s+i]=round(r.uniform(-1,1)*15000*math.exp(-i/300))
    b=io.BytesIO()
    with wave.open(b,"wb") as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000)
        w.writeframes(struct.pack("<"+"h"*len(a),*a))
    return b.getvalue()

def stable_hash(path: pathlib.Path) -> str:
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

LOCAL_OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

def local_open(request,timeout=5):
    url=request.full_url if isinstance(request,urllib.request.Request) else request
    parsed=urllib.parse.urlsplit(url)
    if parsed.scheme!="http" or parsed.hostname!="127.0.0.1" or parsed.username is not None or parsed.password is not None or parsed.port is None:
        raise ValueError("Only explicit local IPv4 loopback HTTP is permitted")
    return LOCAL_OPENER.open(request,timeout=timeout)

def get(base,url,timeout=5):
    with local_open(base+url,timeout=timeout) as f:return json.load(f)

def memory(pid):
    try:
        fields={}
        for line in pathlib.Path(f"/proc/{pid}/status").read_text().splitlines():
            k,_,v=line.partition(":")
            if k in ("VmRSS","VmHWM"):fields[k]=int(v.split()[0])*1024
        return fields
    except (OSError,ValueError):return {}

def no_duplicate_pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("duplicate key")
        d[k]=v
    return d
def query(base,kind,form,extended=False):
    content=[]
    if kind in ("silence","single","repeated"):
        content.append({"type":"input_audio","input_audio":{"data":base64.b64encode(fixture(kind)).decode(),"format":"wav"}})
    elif kind=="malformed":
        content.append({"type":"input_audio","input_audio":{"data":"AAAA","format":"wav"}})
    content.append({"type":"text","text":CAPTION if form=="caption" else QUESTION})
    if extended and form!="caption":
        content[-1]["text"]="Which sound is present? Answer one word: silence, single, repeated, other, unknown."
    msg={"model":"LFM3-Audio-2B-Q4_K_M","messages":[{"role":"user","content":content}],"temperature":0,"max_tokens":192 if extended else 48,"stream":False,"reasoning_format":"none"}
    if form=="schema":
        msg["response_format"]=SCHEMA
        content[-1]["text"]="Return JSON with category: silence, single, repeated, other, or unknown." if extended else "Return a JSON object with category. "+QUESTION
    elif form=="json_object":
        msg["response_format"]={"type":"json_object"}
        content[-1]["text"]="Return JSON with category: silence, single, repeated, other, or unknown." if extended else "Return a JSON object with category. "+QUESTION
    t=time.monotonic()
    try:
        req=urllib.request.Request(base+"/v1/chat/completions",data=json.dumps(msg).encode(),headers={"Content-Type":"application/json"})
        with local_open(req,timeout=90) as f: j=json.load(f)
        ch=j["choices"][0]; m=ch["message"]
        raw=m.get("content")
        text=raw if isinstance(raw,str) else None
        wrapped_reasoning=False
        # Never save or expose reasoning trace. Recognize only one complete
        # leading template wrapper; incomplete or embedded markup is rejected.
        if text is not None and text.lstrip().startswith("<think>"):
            wrapped_reasoning=True
            end=text.find("</think>")
            text=text[end+8:].strip() if end>=0 else None
        if text is not None and ("<think>" in text or "</think>" in text):
            text=None
        accepted=None
        if text and form=="label" and text.strip().lower() in LABELS: accepted=text.strip().lower()
        elif text and form in ("schema","json_object"):
            try:
                obj=json.loads(text,object_pairs_hook=no_duplicate_pairs)
                if isinstance(obj,dict) and set(obj)=={"category"} and obj["category"] in LABELS:accepted=obj["category"]
            except (TypeError,ValueError):pass
        if ch.get("finish_reason")!="stop" or m.get("audio") or m.get("tool_calls") or m.get("function_call") or kind in ("absent","malformed"):accepted=None
        return {"fixture":kind,"format":form,"wall_seconds":round(time.monotonic()-t,3),"text":text,
                "accepted_exact_label":accepted,"has_audio_output":bool(m.get("audio")),
                "message_keys":sorted(m),"reasoning_content_present":bool(m.get("reasoning_content")) or wrapped_reasoning,
                "finish_reason":ch.get("finish_reason"),"usage":j.get("usage"),"timings":j.get("timings")}
    except urllib.error.HTTPError as e:
        return {"fixture":kind,"format":form,"wall_seconds":round(time.monotonic()-t,3),"http_status":e.code,
                "error":e.read(1000).decode(errors="replace")}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("assets",type=pathlib.Path);ap.add_argument("server",type=pathlib.Path);ap.add_argument("output",type=pathlib.Path)
    ap.add_argument("--extended",action="store_true",help="Limited concise-prompt, 192-token hypothesis test")
    ap.add_argument("--bounded-reasoning",action="store_true",help="One explicit server reasoning-budget=0 format trial")
    args=ap.parse_args()
    assets=args.assets.resolve(); server=args.server.resolve()
    if args.output.exists():raise SystemExit("Refusing to overwrite evidence")
    for name,digest in EXPECTED.items():
        if stable_hash(assets/name)!=digest:raise SystemExit("Artifact mismatch: "+name)
    version=subprocess.check_output([str(server),"--version"],stderr=subprocess.STDOUT,text=True)
    if "13368" not in version or "7b923e60a" not in version:raise SystemExit("Unsupported runtime")
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    receipt={"scope":"nonmusical controlled API mechanics only","runtime":version.strip(),"artifact_sha256":EXPECTED,
             "cpu_threads":4,"context":4096,"extended":args.extended,"bounded_reasoning":args.bounded_reasoning,"start":None,"cases":[]}
    log=args.output.with_suffix(".server.log")
    with log.open("x") as f:
        p=subprocess.Popen([str(server),"--model",str(assets/"LFM3-Audio-2B-Q4_K_M.gguf"),
            "--mmproj",str(assets/"mmproj-LFM3-Audio-2B-F16.gguf"),"--device","none","--gpu-layers","0",
            "--no-mmproj-offload","--threads","4","--threads-batch","4","--ctx-size","4096","--parallel","1",
            "--host","127.0.0.1","--port",str(port)]+(["--reasoning-budget","0"] if args.bounded_reasoning else []),stdout=f,stderr=subprocess.STDOUT)
        try:
            started=time.monotonic()
            for _ in range(180):
                if p.poll() is not None:raise RuntimeError("server exited before readiness")
                try:
                    if get(base,"/health",2).get("status")=="ok":break
                except (OSError,ValueError):time.sleep(.5)
            else:raise RuntimeError("server readiness timeout")
            props=get(base,"/props",15)
            if props.get("modalities",{}).get("audio") is not True:raise RuntimeError("Actual runtime did not expose audio")
            receipt["start"]={"seconds":round(time.monotonic()-started,3),"modalities":props["modalities"],"build_info":props.get("build_info"),"memory":memory(p.pid)}
            # Fixed order and identical prompt for silent, single, repeatedly
            # spaced bursts; repeated order check includes swapped input.
            cases=[("silence","label"),("single","label"),("repeated","label"),("single","schema")] if args.extended or args.bounded_reasoning else [
                ("silence","label"),("repeated","label"),("single","label"),("repeated","label"),
                ("silence","caption"),("single","caption"),("repeated","caption"),
                ("single","schema"),("single","json_object"),("absent","label"),("malformed","label")]
            for kind, form in cases:
                row=query(base,kind,form,args.extended or args.bounded_reasoning);row["server_memory"]=memory(p.pid);receipt["cases"].append(row)
                print(json.dumps(row),flush=True)
        finally:
            receipt["peak_memory"]=memory(p.pid)
            p.terminate()
            try:p.wait(15)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            receipt["worker_exited"]=p.poll() is not None
            args.output.write_text(json.dumps(receipt,indent=2)+"\n")
if __name__=="__main__":main()
