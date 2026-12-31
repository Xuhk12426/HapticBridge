#!/usr/bin/env python3
"""One bounded retrospective relevance diagnostic; actual metadata, no private game PCM.
Native audio formatting/dependence controls are original nonmusical fixtures only.
Output is research evidence, never an active profile.
"""
from __future__ import annotations
import argparse,base64,hashlib,importlib.util,json,pathlib,re,socket,subprocess,time,urllib.request,urllib.error
spec=importlib.util.spec_from_file_location("api",pathlib.Path(__file__).with_name("qualify-liquid-audio-api.py"))
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
RELEVANCE=["INCLUDE","EXCLUDE","DEFER"]
CATEGORIES=["IMPACT","ENGINE","AMBIENT","BRIGHT","DIG","DIALOGUE","MUSIC","UNKNOWN","UI"]
PIN_QWEN="00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"
CRITERIA="""You advise HapticBridge's offline engine-source profiler. Separate what a source appears to represent from whether it should produce controller haptics. Include meaningful physical interactions, motion, impacts, machine/environmental effects and intentional menu interaction cues where independently supported. Exclude confirmed dialogue, background music, and unrelated ambience or irrelevant UI. A quiet effect is not irrelevant. Defer when source role, relevance or isolation is insufficiently established; do not silently turn unknown into exclusion. Use actual source metadata together with measured lifecycle/spectrum/relative-level/position evidence, not an opaque ID or frequency alone. No invented sound identity, gain, spatial position, or timing. A precise source name isn't required unless it materially affects haptic rendering. Choose a rendering category only if evidence supports it; otherwise UNKNOWN. Do not prescribe amplification or alter listening audio. The validated deterministic renderer retains measured level and direction; this is a proposed source route, not authorization. Briefly cite observations you used and their limitations."""
FIELDS={"recognition":{"type":"string"},"relevance":{"type":"string","enum":RELEVANCE},"category":{"type":"string","enum":CATEGORIES},"evidence":{"type":"string"}}
SCHEMA={"type":"object","properties":FIELDS,"required":list(FIELDS),"additionalProperties":False}
def parse_model(response, liquid):
    ch=response["choices"][0];msg=ch["message"];raw=msg.get("content");text=raw if isinstance(raw,str) else None
    if text and text.lstrip().startswith("<think>"):
        pos=text.find("</think>");text=text[pos+8:].strip() if pos>=0 else None
    if text and ("<think>" in text or "</think>" in text):text=None
    answer=None
    if text and ch.get("finish_reason")=="stop" and not(msg.get("tool_calls") or msg.get("audio") or msg.get("function_call")):
        try:
            if liquid:
                m=re.fullmatch(r"RECOGNITION:\s*([^\n]{1,160})\nRELEVANCE:\s*(INCLUDE|EXCLUDE|DEFER)\nCATEGORY:\s*(IMPACT|ENGINE|AMBIENT|BRIGHT|DIG|DIALOGUE|MUSIC|UNKNOWN|UI)\nEVIDENCE:\s*(.{1,500})",text.strip(),re.I|re.S)
                if m:answer={"recognition":m[1].strip(),"relevance":m[2].upper(),"category":m[3].upper(),"evidence":m[4].strip()}
            else:
                x=json.loads(text, object_pairs_hook=api.no_duplicate_pairs)
                if set(x)==set(FIELDS) and x["relevance"] in RELEVANCE and x["category"] in CATEGORIES and isinstance(x["recognition"],str) and 0<len(x["recognition"])<=160 and isinstance(x["evidence"],str) and 0<len(x["evidence"])<=500:answer=x
        except (ValueError,TypeError):pass
    return {"finish_reason":ch.get("finish_reason"),"parsed":answer,"text":text,
            "response_shape":{"content_type":type(raw).__name__,"content_length":len(raw) if isinstance(raw,str) else None,
                              "has_open_think":isinstance(raw,str) and "<think>" in raw,
                              "has_close_think":isinstance(raw,str) and "</think>" in raw,
                              "separate_reasoning_present":bool(msg.get("reasoning_content")),
                              "audio_output_present":bool(msg.get("audio")),
                              "tool_output_present":bool(msg.get("tool_calls") or msg.get("function_call"))},
            "usage":response.get("usage"),"timings":response.get("timings")}
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("mode",choices=["liquid","qwen"]);a.add_argument("panel",type=pathlib.Path);a.add_argument("panel_sha");a.add_argument("assets",type=pathlib.Path);a.add_argument("server",type=pathlib.Path);a.add_argument("output",type=pathlib.Path);a.add_argument("--liquid-final-parser",action="store_true",help="Diagnostic standard user turn and server-separated thinking, no assistant prefill");a.add_argument("--control-only",action="store_true",help="One synthetic acoustic input-format check, no game cases");a.add_argument("--qwen-plain",action="store_true",help="Same four fields as Liquid, avoid structured decode stall");p=a.parse_args()
    if p.output.exists() or api.stable_hash(p.panel)!=p.panel_sha:raise ValueError("Output exists or panel hash mismatch")
    panel=json.loads(p.panel.read_text(),object_pairs_hook=api.no_duplicate_pairs)
    if set(panel)!={"cases","scope"} or not 1<=len(panel["cases"])<=10:raise ValueError("Unexpected bounded panel")
    allowed={"authored_metadata","case_id","complete_observed_instances","engine_adapter","game","instances"}
    if any(set(x)!=allowed for x in panel["cases"]):raise ValueError("Unexpected case fields")
    liquid=p.mode=="liquid"
    if (p.control_only or p.liquid_final_parser) and not liquid:raise ValueError("Liquid native diagnostic only")
    if p.qwen_plain and liquid:raise ValueError("Qwen plain mode only")
    if liquid:
        for n,h in api.EXPECTED.items():
            if api.stable_hash(p.assets/n)!=h:raise ValueError("Liquid model hash mismatch")
        model=p.assets/"LFM3-Audio-2B-Q4_K_M.gguf"
    else:
        model=p.assets
        if api.stable_hash(model)!=PIN_QWEN:raise ValueError("Qwen model hash mismatch")
    if "13368" not in subprocess.check_output([str(p.server.resolve()),"--version"],stderr=subprocess.STDOUT,text=True):raise ValueError("Runtime mismatch")
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    args=[str(p.server.resolve()),"-m",str(model.resolve()),"--device","none","--gpu-layers","0","--threads","4","--threads-batch","4","--ctx-size","4096","--parallel","1","--host","127.0.0.1","--port",str(port)]
    if liquid:args+=["--mmproj",str((p.assets/"mmproj-LFM3-Audio-2B-F16.gguf").resolve()),"--no-mmproj-offload","--prefill-assistant"]
    else:args+=["--reasoning","off"]
    r={"scope":"retrospective matched real metadata only; generated nonmusical audio controls separate; no profile activation","panel_sha256":p.panel_sha,"mode":p.mode,"liquid_final_parser":p.liquid_final_parser,"control_only":p.control_only,"qwen_plain":p.qwen_plain,"rows":[]}
    with p.output.with_suffix(".server.log").open("x") as log:
        worker=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT)
        try:
            st=time.monotonic()
            for _ in range(240):
                if worker.poll() is not None:raise RuntimeError("worker exited")
                try:
                    if api.get(base,"/health",2).get("status")=="ok":break
                except (OSError,ValueError):time.sleep(.5)
            else:raise RuntimeError("worker startup timeout")
            r["load_seconds"]=time.monotonic()-st
            r["audio_capability"]=api.get(base,"/props",15).get("modalities",{}).get("audio",False)
            if liquid and not r["audio_capability"]:raise RuntimeError("No native audio API")
            cases=[("control","single")] if p.control_only else [("metadata",x) for x in panel["cases"]]+([("control",x) for x in ("single","repeated","silence")] if liquid else [])
            for kind,case in cases:
                system=CRITERIA+" Return four brief fields; do not produce audio. "
                content=[]
                if kind=="metadata":
                    system+="No waveform is present. State recognition as an inference from engine observations, not a listening claim. Counts are records, not durations."
                    content=[{"type":"text","text":json.dumps(case,separators=(",",":"))}]
                    case_id=case["case_id"]
                else:
                    system+="This is a nonmusical acoustic-only format control, not gameplay. Describe the audible pattern. No attributable game event is provided, so relevance cannot be established."
                    content=[{"type":"input_audio","input_audio":{"data":base64.b64encode(api.fixture(case)).decode(),"format":"wav"}},{"type":"text","text":"Describe audible pattern and give haptic recommendation based on available evidence."}]
                    case_id="control-"+case
                if liquid or p.qwen_plain:
                    system+=" Text only; four lines exactly: RECOGNITION: brief description\nRELEVANCE: INCLUDE or EXCLUDE or DEFER\nCATEGORY: one of "+", ".join(CATEGORIES)+"\nEVIDENCE: brief attributable observations and limitation."
                    # Liquid official model card specifies closed thinking prefill for a direct text answer. Pinned server defaults to assistant prefill.
                    messages=[{"role":"system","content":system},{"role":"user","content":content[0]["text"] if p.qwen_plain else content}]
                    if liquid and not p.liquid_final_parser:messages.append({"role":"assistant","content":"<think></think>"})
                    body={"model":model.stem,"messages":messages,"temperature":0,"max_tokens":1024,"reasoning_format":"deepseek" if p.liquid_final_parser else "none","stream":False}
                    if p.qwen_plain:body["chat_template_kwargs"]={"enable_thinking":False}
                else:
                    system+=" Return a JSON object with recognition, relevance, category, evidence."
                    messages=[{"role":"system","content":system},{"role":"user","content":content[0]["text"]}]
                    body={"model":model.stem,"messages":messages,"temperature":0,"max_tokens":1024,"response_format":{"type":"json_object","schema":SCHEMA},"chat_template_kwargs":{"enable_thinking":False},"stream":False}
                st=time.monotonic()
                try:
                    req=urllib.request.Request(base+"/v1/chat/completions",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
                    with api.local_open(req,timeout=120) as f:result=parse_model(json.load(f),liquid or p.qwen_plain)
                except urllib.error.HTTPError as err:result={"http_status":err.code,"parsed":None}
                except (TimeoutError,OSError) as err:
                    # Stop this bounded run after transport loss; no repeated request against a possibly busy worker.
                    result={"transport_error":type(err).__name__,"parsed":None}
                result.update(case_id=case_id,kind=kind,wall_seconds=time.monotonic()-st,memory=api.memory(worker.pid))
                r["rows"].append(result)
                print(json.dumps({"case_id":case_id,"kind":kind,"relevance":(result.get("parsed") or {}).get("relevance"),"category":(result.get("parsed") or {}).get("category"),"finish_reason":result.get("finish_reason"),"http_status":result.get("http_status"),"seconds":result["wall_seconds"]}),flush=True)
                if result.get("transport_error"):break
        finally:
            r["peak_memory"]=api.memory(worker.pid);worker.terminate()
            try:worker.wait(15)
            except subprocess.TimeoutExpired:worker.kill();worker.wait()
            r["worker_exited"]=worker.poll() is not None
            with p.output.open("x") as f:json.dump(r,f,indent=2)
            p.output.chmod(0o600)
if __name__=="__main__":main()
