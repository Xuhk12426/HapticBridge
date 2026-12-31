#!/usr/bin/env python3
"""Run ONLY controlled nonmusical public SDK fixtures when CPU is coordinated.
All outputs go to a fresh private temp directory. Never launches a game.
"""
import argparse, hashlib, json, os, pathlib, re, subprocess, tempfile

p=argparse.ArgumentParser()
for name in ("stock","reference","candidate","fixture"):
    p.add_argument("--"+name,required=True,type=pathlib.Path)
p.add_argument("--device-close",required=True,type=pathlib.Path)
p.add_argument("--stress",required=True,type=pathlib.Path)
a=p.parse_args()
def require(cond,msg):
    if not cond:raise RuntimeError(msg)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def elf(path):
    text=subprocess.check_output(["readelf","-W","-h","-d","--dyn-syms",str(path)],text=True)
    require("ELF64" in text and "Advanced Micro Devices X86-64" in text and "libopenal.so.1" in text,
            f"unexpected ABI {path}")
    require(not re.search(r"\((RPATH|RUNPATH)\)",text), f"unexpected runtime search path {path}")
    symbols=set()
    for line in text.splitlines():
        fields=line.split()
        if len(fields)>=8 and fields[0].endswith(":") and fields[3] in ("FUNC","OBJECT") and fields[4] in ("GLOBAL","WEAK") and fields[6]!="UND":
            name=fields[7].split("@",1)[0]
            if re.match(r"^(al|alc)[A-Z]",name):symbols.add(name)
    require("alBufferData" in symbols and "alcOpenDevice" in symbols, "public exports absent")
    return symbols
libs={n:getattr(a,n).resolve(strict=True) for n in ("stock","reference","candidate")}
exports={n:elf(lib) for n,lib in libs.items()}
require(exports["reference"]==exports["candidate"],"exact-source reference/candidate exports differ")
require(exports["stock"]<=exports["candidate"],"candidate missing stock public export(s)")
print("PUBLIC_EXPORTS", {n:len(x) for n,x in exports.items()})
with tempfile.TemporaryDirectory(prefix="hb-oal123-controlled-") as temp:
    root=pathlib.Path(temp)
    controls={}
    for n,lib in libs.items():
        d=root/n;d.mkdir(mode=0o700)
        (d/"libopenal.so.1").symlink_to(lib)
        env=dict(os.environ)
        for key in list(env):
            if key.startswith("LD_") or key.startswith("HB_OPENAL_"):del env[key]
        env.update(LD_LIBRARY_PATH=str(d),ALSOFT_DRIVERS="null")
        if n=="candidate":env["HB_OPENAL_RUNTIME_FEED"]=str(d/"feed.jsonl")
        pcm=d/"loopback.pcm"
        run=subprocess.run([str(a.fixture.resolve()),str(pcm)],env=env,check=True,text=True,capture_output=True,timeout=90)
        controls[n]=(digest(pcm),run.stdout)
        if n=="candidate":
            rows=[json.loads(x) for x in (d/"feed.jsonl").read_text().splitlines()]
            require(not any("HapticBridgeEffectsAlive" in row for row in rows),"partial route advertised ownership")
            packets=[r for r in rows if "Instance" in r]
            require(packets and all(r["Category"]=="Unknown" and r["Adapter"]=="OpenAL" and
                r["Id"].startswith("openal.buffer.") for r in packets),"unexpected route/category or queued source")
            require(len({r["Id"] for r in packets})==2,"mutation/stream invented a third identity or legitimate source missing")
            starts={r["Instance"] for r in packets if r["Phase"]=="Start"}
            stops={r["Instance"] for r in packets if r["Phase"]=="Stop"}
            require(len(starts)>=6 and starts==stops,"insufficient repeated live instances or incomplete teardown")
            require(any(r.get("Spectrum") for r in packets),"no actual per-source measured spectrum")
            require(any(r.get("Source",[0])[0]<0 for r in packets) and any(r.get("Source",[0])[0]>0 for r in packets),
                    "opposing measured source positions missing")
            require("partial-coverage-only" in run.stderr,"runtime observer teardown summary missing")
            print("OBSERVATION",{"identities":2,"instances":len(starts),"closed":len(stops),"records":len(packets)})
            # Each lifecycle test has a fresh feed and no persistent source files.
            for fixture,arguments in ((a.device_close,[]),(a.device_close,["allocated"]),(a.device_close,["exit"]),
                                      (a.stress,[]),(a.stress,["multi"]),(a.stress,["early"])):
                for trial in range(3):
                    env["HB_OPENAL_RUNTIME_FEED"]=str(d/f"lifecycle-{fixture.name}-{arguments}-{trial}.jsonl")
                    life=subprocess.run([str(fixture.resolve()),*arguments],env=env,check=True,timeout=90,
                                   stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
                    require("partial-coverage-only" in life.stderr,"missing teardown evidence")
                print("LIFECYCLE",fixture.name,arguments,"3/3 normal exits with partial observer teardown")
    # This is an exact controlled playback parity gate, not a game qualification.
    require(controls["reference"]==controls["candidate"],"exact-source enabled listening or extension metadata differs")
    require(controls["stock"]==controls["candidate"],"stock listening/extension metadata differs; investigate build features before game")
    print("PASS controlled stock/reference/candidate byte parity, exports, source identity and teardown",controls["candidate"][0])
