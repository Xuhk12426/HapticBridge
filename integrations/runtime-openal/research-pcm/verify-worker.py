#!/usr/bin/env python3
"""Actual off-mixer worker fixture; ordinary metadata is explicitly synthetic."""
import hashlib,json,os,pathlib,struct,subprocess,sys,tempfile
here=pathlib.Path(__file__).resolve().parent
binary=pathlib.Path(sys.argv[1]).resolve(strict=True)
with binary.open("rb") as f:h=hashlib.file_digest(f,"sha256").hexdigest()
def run(args,env=None):return subprocess.run([str(x) for x in args],env=env,check=True,text=True,capture_output=True)
base={k:v for k,v in os.environ.items() if not k.startswith("HB_OPENAL_")}
scope=[sys.executable,str(here/"scope.py")]
def samples(frames):
    data=bytearray()
    for i in range(frames):
        l=((i%480)%31-15)/32;data+=struct.pack("<ff",l,-l*0.5)
    return data
def grant(d,hash_only=False,short=False):
    args=[*scope,"grant-hash" if hash_only else "grant",d,"--game-executable",binary,"--game-sha256",h,
        "--build-fingerprint","1"*64,"--runtime-library",binary,"--runtime-sha256",h,
        "--authorized-selected-source-hash" if hash_only else "--authorized-selected-source-pcm"]
    if short:args+=["--capture-seconds","10","--retain-seconds","11"]
    for n,length,rate in ((0x11,144000,48000),(0x22,100,48000),(0x33,144000,48000),(0x44,120000,24000)):
        if hash_only:args+=["--identity",f"openal.buffer.{n:016x}"]
        else:
            raw=samples(length);args+=["--source",f"openal.buffer.{n:016x}:{hashlib.sha256(raw).hexdigest()}:{rate}:2:{length}:0:{len(raw)}"]
    return dict(base,**json.loads(run(args).stdout))
with tempfile.TemporaryDirectory(prefix="hb-openal-pcm-controlled-") as tmp:
    d=pathlib.Path(tmp)/"data";run([binary,"deny"],base);env=grant(d)
    run([binary,"deny"],dict(env,HB_OPENAL_RESEARCH_SESSION="0"*32))
    run([binary,"deny"],dict(env,HB_OPENAL_RESEARCH_GRANT_TEXT="bad"))
    p=run([*scope,"run","--authorized-offline-launch",d]);print(p.stdout.strip(),p.stderr.strip())
    run([binary,"deny"],env)
    print(run([*scope,"finalize",d]).stdout.strip())
    e={x["metadata"]["instance"]:x for x in json.loads((d/"capture-integrity.json").read_text())["entries"]}
    assert set(e)=={1,2,4,5,6,7}
    assert e[1]["metadata"]["completeClip"] and e[1]["durationSeconds"]==3 and e[2]["durationSeconds"]==3
    assert e[4]["metadata"]["completeClip"] and e[4]["metadata"]["frames"]==100
    assert e[5]["metadata"]["endReason"]=="discontinuity" and e[5]["metadata"]["frames"]==480
    assert e[6]["metadata"]["endReason"]=="source-no-longer-observed"
    assert e[7]["metadata"]["endReason"]=="bounded-window-cap" and e[7]["durationSeconds"]==4 and not e[7]["nativeRateUnresampled"]
    for v in e.values():
        assert (d/v["file"]).read_bytes()==samples(v["metadata"]["frames"])
        assert v["ordinaryLocalInstance"]==v["metadata"]["instance"]+1000
    # Revocation must work independently of valid host-scope.
    (d/"host-scope.json").unlink();run([*scope,"revoke",d]);assert not list(d.glob("window-*"))
    d=pathlib.Path(tmp)/"cancel";env=grant(d)
    p=run([binary,"revoke"],dict(env,HB_OPENAL_RUNTIME_FEED=str(d/"ordinary-feed.jsonl")));print(p.stdout.strip(),p.stderr.strip())
    assert not list(d.glob("window-*"))
    d=pathlib.Path(tmp)/"tamper";env=grant(d)
    run([binary,"tamper"],dict(env,HB_OPENAL_RUNTIME_FEED=str(d/"ordinary-feed.jsonl")))
    assert not list(d.glob("window-*"))
    d=pathlib.Path(tmp)/"hash";grant(d,hash_only=True)
    print(run([*scope,"run","--authorized-offline-launch",d,"--","hash"]).stdout.strip())
    print(run([*scope,"finalize",d]).stdout.strip())
    rows=json.loads((d/"hash-preflight.json").read_text())["rows"]
    assert len(rows)==8 and all(len({r["sha256"] for r in rows if r["identity"]==i})==2 for i in {r["identity"] for r in rows})
    assert not list(d.glob("window-*"))
    # A nonzero child exit and malformed finalization discard raw immediately.
    d=pathlib.Path(tmp)/"failed";grant(d)
    try:run([*scope,"run","--authorized-offline-launch",d,"--","fail"]);raise AssertionError("nonzero exit accepted")
    except subprocess.CalledProcessError:pass
    assert not list(d.glob("window-*")) and (d/"revoke").exists()
    d=pathlib.Path(tmp)/"malformed";grant(d);run([*scope,"run","--authorized-offline-launch",d])
    (d/"complete.json").write_text("bad")
    try:run([*scope,"finalize",d]);raise AssertionError("malformed completion accepted")
    except subprocess.CalledProcessError:pass
    assert not list(d.glob("window-*")) and (d/"revoke").exists()
    # Independent cleanup skips suspicious nonregular files without aborting
    # removal of other owned files or touching the symlink's target.
    d=pathlib.Path(tmp)/"residual";grant(d)
    outside=pathlib.Path(tmp)/"outside";outside.write_text("outside sentinel")
    (d/"window-00.f32le").symlink_to(outside)
    owned=d/"window-01.f32le";owned.write_bytes(b"fixture");owned.chmod(0o600)
    try:run([*scope,"revoke",d]);raise AssertionError("suspicious cleanup falsely reported success")
    except subprocess.CalledProcessError:pass
    assert not owned.exists() and (d/"window-00.f32le").is_symlink() and outside.read_text()=="outside sentinel"
    # Retention watcher continues after process exit, then unlinks artifacts.
    d=pathlib.Path(tmp)/"expiry";grant(d,short=True)
    run([*scope,"run","--authorized-offline-launch",d])
    assert list(d.glob("window-*"))
    import time
    deadline=time.time()+13
    while list(d.glob("window-*")) and time.time()<deadline:time.sleep(.25)
    assert not list(d.glob("window-*")) and (d/"revoke").exists()
print("PASS grant denial, full source digest, exact bytes, repeats, lifecycle, 3s/4s continuity, seek, mapping, supervised exit and revoke deletion")
