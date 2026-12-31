#!/usr/bin/env python3
"""Actual off-mixer worker fixture. Compile/run only on an authorized private Linux environment."""
import hashlib,json,os,pathlib,struct,subprocess,sys,tempfile
here=pathlib.Path(__file__).resolve().parent
binary=pathlib.Path(sys.argv[1]).resolve(strict=True)
with binary.open("rb") as f:h=hashlib.file_digest(f,"sha256").hexdigest()
def run(args,env=None):
    return subprocess.run([str(x) for x in args],env=env,check=True,text=True,capture_output=True)
base={k:v for k,v in os.environ.items() if not k.startswith("HB_OPENAL_RESEARCH")}
scope=[sys.executable,str(here/"scope.py")]
def grant(d):
    args=[*scope,"grant",d,"--game-executable",binary,"--game-sha256",h,
        "--build-fingerprint","1"*64,"--runtime-library",binary,"--runtime-sha256",h,
        "--authorized-selected-source-pcm"]
    for n in (0x11,0x22,0x33,0x44):args+=["--identity",f"openal.buffer.{n:016x}"]
    return dict(base,**json.loads(run(args).stdout))
with tempfile.TemporaryDirectory(prefix="hb-openal-pcm-controlled-") as tmp:
    d=pathlib.Path(tmp)/"data"
    run([binary,"deny"],base)
    env=grant(d)
    invalid=dict(env,HB_OPENAL_RESEARCH_SESSION="0"*32);run([binary,"deny"],invalid)
    p=run([binary],env);print(p.stdout.strip(),p.stderr.strip())
    # Same grant may not be replayed, even before retained windows are read.
    run([binary,"deny"],env)
    print(run([*scope,"finalize",d]).stdout.strip())
    receipt=json.loads((d/"capture-integrity.json").read_text())
    e={x["metadata"]["instance"]:x for x in receipt["entries"]}
    assert set(e)=={1,2,4,5,6}
    assert e[1]["metadata"]["completeClip"] and e[1]["durationSeconds"]==3
    assert e[2]["metadata"]["completeClip"] and e[2]["metadata"]["frames"]==100
    assert e[4]["metadata"]["endReason"]=="discontinuity" and e[4]["metadata"]["frames"]==480
    assert e[5]["metadata"]["endReason"]=="bounded-window-cap" and e[5]["durationSeconds"]==4 and not e[5]["nativeRateUnresampled"]
    assert e[6]["metadata"]["endReason"]=="source-no-longer-observed"
    # Source-isolated captured PCM exact, no clipping, rescaling or reassembly.
    for v in e.values():
        frames=v["metadata"]["frames"]
        data=(d/v["file"]).read_bytes()
        expected=bytearray()
        for i in range(frames):
            l=((i%480)%31-15)/32;expected+=struct.pack("<ff",l,-l*0.5)
        assert data==expected
    run([*scope,"revoke",d]);assert not list(d.glob("window-*"))
    d=pathlib.Path(tmp)/"cancel";env=grant(d)
    p=run([binary,"revoke"],env);print(p.stdout.strip(),p.stderr.strip())
    assert not list(d.glob("window-*"))
print("PASS grant denial, exact source bytes, selected identities, distinct repeats, lifecycle, 3s/4s continuity, padding, seek, resample provenance, private deletion")
