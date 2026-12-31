#!/usr/bin/env python3
"""Compare ordinary listening bytes and source-bound capture on real OpenAL loopback."""
import hashlib,json,os,pathlib,struct,subprocess,sys,tempfile
here=pathlib.Path(__file__).resolve().parent
exe,ordinary,research=map(lambda x:pathlib.Path(x).resolve(strict=True),sys.argv[1:])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(args,env=None):
    r=subprocess.run([str(x) for x in args],env=env,check=True,capture_output=True,text=True);return r
base={k:v for k,v in os.environ.items() if not k.startswith(("HB_OPENAL_","LD_"))}
base["ALSOFT_DRIVERS"]="null"
scope=[sys.executable,str(here/"scope.py")]
samples=b"".join(struct.pack("<h",(i%31-15)*500) for i in range(144000))
def fnv(data):
    h=14695981039346656037
    def add(b):
        nonlocal h;h=((h^b)*1099511628211)&((1<<64)-1)
    for n in (48000,1,144000,1,len(data)):
        for x in n.to_bytes(8,"little"):add(x)
    for i in range(65536):add(data[i*(len(data)-1)//65535])
    return f"{h:016x}"
id="openal.buffer."+fnv(samples)
with tempfile.TemporaryDirectory(prefix="hb-openal-real-loopback-") as tmp:
    t=pathlib.Path(tmp)
    def direct(label,lib):
        output=t/(label+".pcm");feed=t/(label+".jsonl")
        env=dict(base,LD_LIBRARY_PATH=str(lib.parent),HB_OPENAL_RUNTIME_FEED=str(feed))
        p=run([exe,output],env);print(label,p.stderr.strip().splitlines()[-1]);return sha(output),feed
    baseline,ordinaryFeed=direct("ordinary",ordinary)
    disabled,researchFeed=direct("research-no-grant",research)
    assert baseline==disabled,"listening PCM differs even without grant"
    def grant(kind,d):
        cmd=[*scope,kind,d,"--game-executable",exe,"--game-sha256",sha(exe),"--build-fingerprint","1"*64,
             "--runtime-library",research,"--runtime-sha256",sha(research)]
        if kind=="grant-hash":cmd+=["--identity",id,"--authorized-selected-source-hash"]
        else:cmd+=["--source",f"{id}:{hashlib.sha256(samples).hexdigest()}:48000:1:144000:1:{len(samples)}","--authorized-selected-source-pcm"]
        run(cmd,base)
    h=t/"hash";grant("grant-hash",h)
    output=t/"hash-output.pcm";p=run([*scope,"run","--authorized-offline-launch",h,"--",output],base);print("hash",p.stderr.strip().splitlines()[-1])
    assert sha(output)==baseline and not list(h.glob("window-*"))
    print(run([*scope,"finalize",h],base).stdout.strip())
    rows=json.loads((h/"hash-preflight.json").read_text())["rows"]
    assert rows and {r["sha256"] for r in rows}=={hashlib.sha256(samples).hexdigest()}
    raw=t/"raw";grant("grant",raw)
    output=t/"raw-output.pcm";p=run([*scope,"run","--authorized-offline-launch",raw,"--",output],base);print("raw",p.stderr.strip().splitlines()[-1])
    assert sha(output)==baseline,"capture modifies listening PCM"
    print(run([*scope,"finalize",raw],base).stdout.strip())
    receipt=json.loads((raw/"capture-integrity.json").read_text())
    assert len(receipt["entries"])==1
    e=receipt["entries"][0];m=e["metadata"]
    assert m["identity"]==id.removeprefix("openal.buffer.") and m["completeClip"] and m["frames"]==144000 and m["channels"]==1
    expected=b"".join(struct.pack("<f",v[0]/32768) for v in struct.iter_unpack("<h",samples))
    assert (raw/e["file"]).read_bytes()==expected,"actual isolated playback sample bytes differ from authorized fixture"
    # Source event coverage and exact identity counts, not timestamps or
    # time-dependent repeated Start markers (which are intentionally dynamic).
    def profile(feed):
        rows=[json.loads(l) for l in feed.read_text().splitlines()][1:];return sorted({r["Id"] for r in rows})
    assert profile(ordinaryFeed)==profile(researchFeed)==profile(raw/"ordinary-feed.jsonl")
    run([*scope,"revoke",raw],base);run([*scope,"revoke",h],base)
    print("PASS actual loopback same listening bytes across ordinary/disabled/hash-only/raw, exact selected clip 3s and independent ordinary source mapping; no real game")
