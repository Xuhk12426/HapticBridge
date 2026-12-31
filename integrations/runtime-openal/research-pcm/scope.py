#!/usr/bin/env python3
"""Host-side private opt-in grant and durable capture integrity receipt.
Does not launch a game, acquire assets, train, or export raw PCM."""
import argparse, errno, hashlib, json, os, pathlib, re, secrets, stat, time
from pathlib import Path
HEX64=re.compile(r"[0-9a-f]{64}")
ID=re.compile(r"openal\.buffer\.([0-9a-f]{16})")
RAW=re.compile(r"window-0[0-7]\.(f32le|json)")
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(ok,msg):
    if not ok:raise SystemExit(msg)
def regular(p,private=False):
    s=p.lstat()
    require(stat.S_ISREG(s.st_mode) and not p.is_symlink(),"not a regular non-symlink file")
    if private:require(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1,"private file permission/link mismatch")
    return s
def directory(p):
    s=p.lstat()
    require(stat.S_ISDIR(s.st_mode) and not p.is_symlink() and stat.S_IMODE(s.st_mode)==0o700 and s.st_uid==os.getuid(),"private directory required")
    return p
def write(p,data):
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    d=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(d)
    finally:os.close(d)
def check_binary(p,expected):
    p=p.resolve(strict=True);s=regular(p)
    require(not s.st_mode&(stat.S_ISUID|stat.S_ISGID|0o022),"privileged or group/world-writable binary is unsupported")
    try:require(not os.getxattr(p,"security.capability",follow_symlinks=False),"file capabilities unsupported")
    except OSError as e:
        if e.errno not in (errno.ENODATA,errno.ENOTSUP):raise
    require(HEX64.fullmatch(expected) and digest(p)==expected,"binary SHA-256 mismatch")
    return str(p),s.st_dev,s.st_ino
def save_json(p,obj):write(p,json.dumps(obj,indent=2,sort_keys=True)+"\n")
def load(p):
    directory(p);regular(p/"host-scope.json",True)
    return json.loads((p/"host-scope.json").read_text())
def verify(p,s):
    for k in ("game","runtime"):
        path,dev,ino=check_binary(Path(s[k+"Path"]),s[k])
        require((path,dev,ino)==(s[k+"Path"],s[k+"Dev"],s[k+"Ino"]),"binary inode/path changed")
def purge(p):
    directory(p)
    if not (p/"revoke").exists():write(p/"revoke","revoked\n")
    for x in p.iterdir():
        if RAW.fullmatch(x.name) or x.name=="capture-integrity.json":
            x.unlink()
    # Ordinary unlink is not a claim of secure physical storage erasure.
def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="op",required=True)
    g=sub.add_parser("grant")
    g.add_argument("directory",type=Path);g.add_argument("--game-executable",type=Path,required=True)
    g.add_argument("--game-sha256",required=True);g.add_argument("--build-fingerprint",required=True)
    g.add_argument("--runtime-library",type=Path,required=True);g.add_argument("--runtime-sha256",required=True)
    g.add_argument("--identity",action="append",required=True)
    g.add_argument("--capture-seconds",type=int,default=300);g.add_argument("--retain-seconds",type=int,default=3600)
    g.add_argument("--authorized-selected-source-pcm",action="store_true",required=True)
    for op in ("verify","finalize","revoke"):sub.add_parser(op).add_argument("directory",type=Path)
    a=p.parse_args();d=a.directory.absolute()
    if a.op=="grant":
        require(not d.exists() and not d.is_symlink(),"fresh directory only")
        require(HEX64.fullmatch(a.build_fingerprint),"exact build fingerprint required")
        require(10<=a.capture_seconds<=1800 and a.capture_seconds<a.retain_seconds<=86400,"bounded independent capture/retention durations")
        ids=[]
        for x in a.identity:
            m=ID.fullmatch(x);require(m and m.group(1)!="0000000000000000","select observed static fingerprint, not a filename")
            ids.append(m.group(1))
        require(1<=len(ids)<=4 and len(set(ids))==len(ids),"1–4 unique observed identities")
        game,gd,gi=check_binary(a.game_executable,a.game_sha256)
        runtime,rd,ri=check_binary(a.runtime_library,a.runtime_sha256)
        now=int(time.time());session=secrets.token_hex(16)
        d.mkdir(mode=0o700)
        s=dict(session=session,game=a.game_sha256,build=a.build_fingerprint,runtime=a.runtime_sha256,
               gamePath=game,gameDev=gd,gameIno=gi,runtimePath=runtime,runtimeDev=rd,runtimeIno=ri,
               identities=ids,captureUntil=now+a.capture_seconds,retainUntil=now+a.retain_seconds)
        save_json(d/"host-scope.json",s)
        write(d/"grant.txt",f"HB_OPENAL_PCM_V1 {session} {s['game']} {s['build']} {s['runtime']} {gd} {gi} {rd} {ri} {s['captureUntil']} {s['retainUntil']} {','.join(ids)}\n")
        print(json.dumps({"HB_OPENAL_RESEARCH_DIR":str(d),"HB_OPENAL_RESEARCH_SESSION":session}))
        return
    s=load(d)
    if a.op=="revoke":purge(d);print("Revoked and unlinked private capture artifacts; repeat after process exit.");return
    if (d/"revoke").exists() or time.time()>=s["retainUntil"]:
        purge(d);raise SystemExit("Retention expired or revoked; captures unlinked.")
    verify(d,s)
    if a.op=="verify":
        require(time.time()<s["captureUntil"] and not (d/"started").exists(),"capture grant expired or already used")
        print("Exact binary hashes, inode and scope verified; still requires authorized isolated launch.");return
    # Call only after the game exits. No incomplete/orphaned pair may qualify.
    require(not (d/"capture-integrity.json").exists(),"already finalized")
    regular(d/"started",True)
    pid=int((d/"started").read_text())
    require(pid>0 and not Path(f"/proc/{pid}").exists(),"capture process still alive or PID reused; require exit before finalization")
    data={p.stem:p for p in d.glob("window-*.f32le")}
    meta={p.stem:p for p in d.glob("window-*.json")}
    require(data.keys()==meta.keys() and 0<len(data)<=8,"missing capture or unmatched raw/metadata pair")
    entries=[]; seen=set();ids={}
    for key in sorted(data):
        raw,m=data[key],meta[key];regular(raw,True);regular(m,True);j=json.loads(m.read_text())
        require(j["version"]==1 and all(j[k]==s[k] for k in ("session","game","build","runtime")),"capture scope mismatch")
        require(j["identity"] in s["identities"] and j["instance"] not in seen,"source/instance selection mismatch")
        seen.add(j["instance"]);ids[j["identity"]]=ids.get(j["identity"],0)+1;require(ids[j["identity"]]<=2,"repeat cap exceeded")
        rate=j["captureRate"];ch=j["channels"];frames=j["frames"];bits=j["fractionBits"];step=j["pitchStep"];start=j["startPosition"]*(1<<bits)+j["startFraction"]
        require(8000<=rate<=96000 and ch in (1,2) and 0<frames<=4*rate and 1<=bits<=24 and step>0
                and 8000<=j["sourceRate"]<=192000 and 0<=start<j["sourceLength"]*(1<<bits) and raw.stat().st_size==frames*ch*4,
                "invalid capture shape/source position")
        require(j["encoding"]=="float32-le-interleaved" and j["endReason"] in ("natural-source-end","bounded-window-cap","discontinuity","source-no-longer-observed","capture-expired","shutdown"),"invalid encoding/end reason")
        last=start+frames*step; limit=j["sourceLength"]*(1<<bits)
        if j["endReason"]=="natural-source-end":require(limit<=last<limit+step,"natural end not aligned to boundary")
        else:require(last<limit,"partial window reached source end without end provenance")
        if j["endReason"]=="bounded-window-cap":require(frames==4*rate,"wrong bounded window")
        require(j["completeClip"]==(start==0 and j["endReason"]=="natural-source-end"),"incorrect complete clip claim")
        entries.append(dict(file=raw.name,sha256=digest(raw),metadataSha256=digest(m),metadata=j,
            durationSeconds=frames/rate,windowKind="complete-playback" if j["completeClip"] else "bounded-onset" if start==0 else "partial-playback",
            nativeRateUnresampled=(j["sourceRate"]==rate and step==(1<<bits) and j["startFraction"]==0)))
    save_json(d/"capture-integrity.json",dict(session=s["session"],captureUntil=s["captureUntil"],retainUntil=s["retainUntil"],entries=entries))
    print(json.dumps({"windows":len(entries),"complete":sum(e["metadata"]["completeClip"] for e in entries),"over2s":sum(e["durationSeconds"]>2 for e in entries),"privateReceipt":"capture-integrity.json"}))
if __name__=="__main__":main()
