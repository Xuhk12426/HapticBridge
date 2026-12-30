"""Bounded, offline pretrained D/M/E comparison. No training or activation.

Sources must be approved by the caller: public-domain / CC0 game effect and
music assets, authorized speech. Fixed independent panel, no tuning on results.
The original model independently estimates each channel; no claim of
joint stereo separation or streaming/causal operation.
"""
import argparse, hashlib, json, os, pathlib, resource, subprocess, time
import numpy as np
from scipy.signal import resample_poly

ROOT=pathlib.Path(__file__).resolve().parents[2]
RATE=48000; SECONDS=2.4; N=int(RATE*SECONDS); HOP=240
REV="9f18d4a10a7137e1ce8052cfb62215179f1287b6"
MODEL_SHA="dd1c696e72f6adea0085ef1af640882a8260519ad666422835e387a5b4abdd2a"
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def save(obj,p): pathlib.Path(p).write_text(json.dumps(obj,indent=2)+"\n")
def decode(p):
    x=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(p),"-f","f32le","-ac","1","-ar",str(RATE),"-"])
    return np.frombuffer(x,dtype="<f4").copy()
def fragment(x,count,start):
    y=x[start:start+count]
    return np.pad(y,(0,max(0,count-len(y))))[:count]
def level(x,rms):
    return x*rms/max(1e-8,float(np.sqrt(np.mean(x*x))))
def stereo(x,pan):
    return x[:,None]*np.stack([np.sqrt((1-pan)/2),np.sqrt((1+pan)/2)],-1)
def pcm(x):
    return np.rint(np.clip(x,-1,32767/32768)*32768).astype("<i2")
def freeze(a):
    a.out.mkdir(parents=True,exist_ok=True)
    if (a.out/"manifest.json").exists(): raise ValueError("Frozen panel already exists.")
    sounds=a.game/"Audio/Sounds"; music=a.game/"Audio/Music"
    fx=[sounds/n for n in ["Drop1.wav","CollectSeed.wav","Plop.wav","SwordSwoosh.wav","SoftPop.wav","PlantShrink.wav"]]
    songs=sorted(music.glob("*.mp3")); speech=sorted(a.speech.glob("*.flac"))
    assert len(songs)>=3 and len(speech)>=4 and all(p.is_file() for p in fx)
    rows=[]
    rng=np.random.default_rng(90127)
    # Separate original recording families; all reserved for evaluation only.
    # Same-side mixtures and quiet transients dominate the selected panel.
    for i,f in enumerate(fx):
        kind=["dialogue","music","both","both","dialogue","music"][i]
        quiet=i in [0,2,3,5]; side=-1 if i%2==0 else 1
        effect=decode(f); effect=effect[:min(len(effect),RATE)]
        fstem=np.zeros(N,np.float32); onset=int(RATE*(.65+.06*i))
        used=min(len(effect),N-onset);fstem[onset:onset+used]=level(effect[:used],.012 if quiet else .065)
        pan=np.full(N,side*.85,np.float32)
        if i==3: pan=np.linspace(-.9,.9,N)
        clean=stereo(fstem,pan)
        d=np.zeros((N,2),np.float32);m=d.copy(); src=[]
        if kind in ["dialogue","both"]:
            p=speech[i%len(speech)];x=decode(p);d=stereo(level(fragment(x,N,min(1000,max(0,len(x)-N))),.060),np.full(N,side*.85));src.append(dict(role="dialogue",name=p.name,sha256=sha(p)))
        if kind in ["music","both"]:
            p=songs[i%len(songs)];x=decode(p);m=stereo(level(fragment(x,N,min(RATE*4,max(0,len(x)-N))),.060),np.full(N,side*.85));src.append(dict(role="music_CC0",name=p.name,sha256=sha(p)))
        bg=d+m;mix=bg+clean
        gain=min(1.,.92/max(.01,float(np.max(np.abs(mix))),float(np.max(np.abs(bg))),float(np.max(np.abs(clean)))))
        case=a.out/f"case{i:02}";case.mkdir()
        for name,x in (("mix",mix),("bg",bg),("clean",clean),("dialogue",d),("music",m)):
            pcm(x*gain).tofile(case/(name+".pcm"))
        rows.append(dict(case=case.name,kind=kind,quiet=quiet,side=side,onset=onset,physical=f.name,physical_sha256=sha(f),sources=src,gain=gain,
                         files={n:sha(case/(n+".pcm")) for n in ["mix","bg","clean","dialogue","music"]}))
    # Exact zero and a clean effect-only control; no training or tuning.
    case=a.out/"silence";case.mkdir();np.zeros((N,2),dtype="<i2").tofile(case/"mix.pcm")
    rows.append(dict(case="silence",kind="silence",files={"mix":sha(case/"mix.pcm")}))
    save(dict(seed=90127,rate=RATE,seconds=SECONDS,game_source="Spydarlee/Plantasia CC0 SFX and TRG Banks CC0 music; https://github.com/Spydarlee/Plantasia#credits",speech_source="LibriSpeech ASR clean/test, CC BY 4.0; separate speaker families",cases=rows),a.out/"manifest.json")
    print("frozen",len(rows),"cases",flush=True)
def load(p):return np.fromfile(p,dtype="<i2").reshape(-1,2).astype(np.float32)/32768
def renderer(src,dst):
    dll=ROOT/"tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll"
    subprocess.run([os.environ.get("HB_DOTNET","dotnet"),str(dll),"reference",str(src),str(dst),str(ROOT/"tests/NeuralLab/static.json")],check=True)
def env(p):
    x=np.fromfile(p,dtype="<i2").reshape(-1,HOP,2).astype(np.float64)
    return np.sqrt((x*x).mean(axis=1))
def metric(out,bg,clean,side):
    expected=np.max(clean,axis=1); peak=expected.max()
    if peak<2:return dict(eligible=False,clean_peak=float(peak))
    active=expected>=max(2.,peak*.12)
    # The paired nuisance-only case rejects coincidental threshold-crossings.
    delta=np.maximum(0,out-bg)
    delta_max=delta.max(axis=1); first=np.flatnonzero(active)[0]
    matches=np.flatnonzero((delta_max>=max(2.,peak*.12)) & (np.arange(len(active))>=max(0,first-2)))
    lag=(int(matches[0])-int(first))*5 if len(matches) else None
    amp=float(np.linalg.norm(delta[active])/max(1e-9,np.linalg.norm(clean[active])))
    cos=float(np.dot(delta[active].ravel(),clean[active].ravel())/max(1e-9,np.linalg.norm(delta[active])*np.linalg.norm(clean[active])))
    dir_ok=int(np.argmax(delta[active].sum(axis=0)))==int(np.argmax(clean[active].sum(axis=0)))
    nuisance=float(np.sum(bg*bg))
    return dict(eligible=True,amp=amp,cosine=cos,lag_ms=lag,direction=bool(dir_ok),nuisance_energy=nuisance,
        strict=bool(.9<=amp<=1.1 and cos>=.8 and lag is not None and abs(lag)<=5 and dir_ok),clean_peak=float(peak))
def infer(a):
    import torch
    from safetensors.torch import load_file
    import sys
    sys.path.insert(0,str(a.source))
    # Import actual model/layers unchanged; upstream package initializers
    # eagerly import unrelated STFT/TF-GridNet models and legacy dependencies.
    import types
    for name in ["models","layers"]:
        module=types.ModuleType("look2hear."+name)
        module.__path__=[str(a.source/"look2hear"/name)]
        sys.modules[module.__name__]=module
    from look2hear.models.tiger_dnr import TIGERDNR
    assert subprocess.check_output(["git","-C",str(a.source),"rev-parse","HEAD"],text=True).strip()==REV
    assert sha(a.model/"model.safetensors")==MODEL_SHA
    cfg=json.loads((a.model/"config.json").read_text());assert cfg["sample_rate"]==44100
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1)
    model=TIGERDNR(**cfg).eval();model.load_state_dict(load_file(str(a.model/"model.safetensors")),strict=True)
    params=sum(x.numel() for x in model.parameters())
    man=json.loads((a.out/"manifest.json").read_text());results=[]
    # Independent monaural model per channel; keep original channel identity.
    # Direct 2.4s context is deliberately measured separately from the
    # official offline 12s/4s overlap-add. No latency/causality claim.
    @torch.inference_mode()
    def separate(x):
        x44=resample_poly(x,147,160,axis=0).astype(np.float32)
        inputs=torch.from_numpy(np.ascontiguousarray(x44.T[:,None,:]))
        t=time.perf_counter();names={}
        for name,head,index in [("dialogue",model.dialog,2),("effects",model.effect,1),("music",model.music,0)]:
            y=head(inputs)[:,index,:].detach().numpy().T
            names[name]=resample_poly(y,160,147,axis=0)[:N]
        took=time.perf_counter()-t
        return names,took
    for row in man["cases"]:
        case=a.out/row["case"]
        assert all(sha(case/(name+".pcm"))==digest for name,digest in row["files"].items())
        signals=["mix"] if row["kind"]=="silence" else ["mix","bg","clean"]
        timing={};over={}
        for name in signals:
            renderer(case/(name+".pcm"),case/(name+"-v2.raw"))
            pred,took=separate(load(case/(name+".pcm")));timing[name]=took
            # Compare direct extracted effects and independent negative
            # subtraction; do not double-subtract or normalize.
            preds={"positive":pred["effects"],"negative":load(case/(name+".pcm"))-pred["dialogue"]-pred["music"]}
            over[name]={}
            for strategy,y in preds.items():
                over[name][strategy]=int(np.count_nonzero(np.abs(y)>=1))
                pcm(y).tofile(case/(name+"-"+strategy+".pcm"))
                renderer(case/(name+"-"+strategy+".pcm"),case/(name+"-"+strategy+".raw"))
        if row["kind"]=="silence":
            result={"case":row["case"],"kind":"silence","peaks":{s:float(np.max(env(case/("mix-"+s+".raw")))) for s in ["v2","positive","negative"]}}
        else:
            clean=env(case/"clean-v2.raw")
            result={"case":row["case"],"kind":row["kind"],"quiet":row["quiet"],
                    "scores":{s:metric(env(case/("mix-"+s+".raw")),env(case/("bg-"+s+".raw")),clean,row["side"]) for s in ["v2","positive","negative"]}}
            for s in ["positive","negative"]:
                base=result["scores"]["v2"].get("nuisance_energy",0)
                residual=result["scores"][s].get("nuisance_energy",0)
                result["scores"][s]["nuisance_zero_digital"]=residual==0
                result["scores"][s]["nuisance_attenuation_db"]=float(10*np.log10(base/residual)) if base>0 and residual>0 else None
                result["scores"][s]["nuisance_attenuation_lower_bound_db"]=float(10*np.log10(base)) if base>=1 and residual==0 else None
                result["scores"][s]["clean_only_rms_ratio"]=float(np.linalg.norm(env(case/("clean-"+s+".raw")))/max(1e-9,np.linalg.norm(clean)))
        result["seconds"]=timing;result["clip_samples"]=over;results.append(result)
        save(dict(model_sha=MODEL_SHA,code_rev=REV,parameters=params,threads=a.threads,model_rate=44100,scene_seconds=SECONDS,mode="offline independent channel direct 2.4s, no future-context restriction",peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,results=results),a.out/"results.json")
        print(row["case"],result,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["freeze","infer"]);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--game",type=pathlib.Path);p.add_argument("--speech",type=pathlib.Path);p.add_argument("--source",type=pathlib.Path);p.add_argument("--model",type=pathlib.Path);p.add_argument("--threads",type=int,default=2);a=p.parse_args()
    (freeze if a.mode=="freeze" else infer)(a)
