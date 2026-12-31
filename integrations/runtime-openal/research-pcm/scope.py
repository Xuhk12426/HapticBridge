#!/usr/bin/env python3
"""Private host authorization, supervised launch, independent integrity/join and cleanup."""
import argparse,array,errno,hashlib,json,math,os,re,secrets,stat,subprocess,sys,time
from pathlib import Path
HEX64=re.compile(r"[0-9a-f]{64}")
ID=re.compile(r"openal\.buffer\.([0-9a-f]{16})")
RAW=re.compile(r"window-0[0-7]\.(f32le|json)")
DERIVED=re.compile(r"[0-9a-f]{32}\.(wav|proof\.json)")
MARKER="HB private OpenAL research scope v1\n"
def require(ok,msg):
    if not ok:raise SystemExit(msg)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def no_dups(pairs):
    d={}
    for k,v in pairs:
        require(k not in d,"duplicate JSON key");d[k]=v
    return d
def read_json(p,maximum=4_000_000):
    s=regular(p,True);require(s.st_size<=maximum,"oversize private metadata")
    return json.loads(p.read_text(),object_pairs_hook=no_dups)
def integer(x,minimum,maximum):return type(x)==int and minimum<=x<=maximum
def regular(p,private=False):
    s=p.lstat();require(stat.S_ISREG(s.st_mode),"not ordinary file")
    if private:require(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_nlink==1,"private file permission/link mismatch")
    return s
def directory(p):
    s=p.lstat();require(stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode)==0o700 and s.st_uid==os.getuid(),"private directory required")
    return p
def owned(p):
    directory(p);regular(p/"private-capture-owned",True)
    require((p/"private-capture-owned").read_text()==MARKER,"private scope ownership marker missing")
def write(p,data):
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:f.write(data);f.flush();os.fsync(f.fileno())
    d=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(d)
    finally:os.close(d)
def save_json(p,obj):write(p,json.dumps(obj,indent=2,sort_keys=True)+"\n")
def check_binary(p,expected):
    p=p.resolve(strict=True);s=regular(p)
    require(not s.st_mode&(stat.S_ISUID|stat.S_ISGID|0o022),"privileged or writable binary unsupported")
    try:require(not os.getxattr(p,"security.capability",follow_symlinks=False),"file capabilities unsupported")
    except OSError as e:
        if e.errno not in (errno.ENODATA,errno.ENOTSUP):raise
    require(HEX64.fullmatch(expected) and digest(p)==expected,"binary SHA-256 mismatch")
    return str(p),s.st_dev,s.st_ino
def source_spec(text):
    fields=text.split(":");require(len(fields)==7,"source permit must specify identity:sha256:rate:channels:frames:format-index:bytes")
    m=ID.fullmatch(fields[0]);require(m and m.group(1)!="0"*16 and HEX64.fullmatch(fields[1]),"exact static source identity and full SHA-256 required")
    rate,ch,frames,fmt,size=map(int,fields[2:])
    require(8000<=rate<=192000 and ch in (1,2) and 0<frames<=2**32-1 and 0<=fmt<=32 and 0<size<=16*1024*1024,"unsupported source shape")
    return dict(identity=m.group(1),sha256=fields[1],rate=rate,channels=ch,frames=frames,format=fmt,bytes=size)
def grant_text(s):
    ids=",".join(x["identity"] if s["mode"]=="hash-only" else ":".join(str(x[k]) for k in ("identity","sha256","rate","channels","frames","format","bytes")) for x in s["sources"])
    magic="HB_OPENAL_HASH_V1" if s["mode"]=="hash-only" else "HB_OPENAL_PCM_V1"
    return f"{magic} {s['session']} {s['game']} {s['build']} {s['runtime']} {s['gameDev']} {s['gameIno']} {s['runtimeDev']} {s['runtimeIno']} {s['captureUntil']} {s['retainUntil']} {ids}\n"
def load(p):
    owned(p);s=read_json(p/"host-scope.json",4096);regular(p/"grant.txt",True)
    require((p/"grant.txt").read_text()==grant_text(s),"canonical grant bytes differ")
    return s
def verify(p,s):
    for k in ("game","runtime"):
        path,dev,ino=check_binary(Path(s[k+"Path"]),s[k])
        require((path,dev,ino)==(s[k+"Path"],s[k+"Dev"],s[k+"Ino"]),"binary inode/path changed")
def purge(p):
    # Independent directory marker, so revocation still works on missing or
    # corrupted host-scope/grant. No recursive or arbitrary paths.
    owned(p)
    if not (p/"revoke").exists():
        try:write(p/"revoke","revoked\n")
        except FileExistsError:pass
    residual=0
    for x in p.iterdir():
        if RAW.fullmatch(x.name) or DERIVED.fullmatch(x.name) or x.name in ("capture-integrity.json","ordinary-mapping.json","complete.json","ordinary-feed.jsonl","exit-receipt.json","hash-preflight.json","hash-integrity.json","liquid-research-grant.json","liquid-collector.json","liquid-join.json","liquid-profiler-result.json"):
            try:
                regular(x,True);x.unlink()
            except FileNotFoundError:pass
            except (SystemExit,OSError):residual+=1
    if residual:
        # Do not follow or blindly remove unowned matches. Continue cleaning
        # every independently verified ordinary file, report residual count.
        print(f"Private cleanup left {residual} unexpected entries; inspect ownership/permissions",file=sys.stderr)
        if not (p/"cleanup-residual.json").exists():
            try:save_json(p/"cleanup-residual.json",{"residualEntries":residual,"revoked":True})
            except OSError:pass
        return False
    return True
def active(p,s,capture=False):
    if (p/"revoke").exists() or time.time()>=s["retainUntil"]:
        purge(p);raise SystemExit("Retention expired or revoked; artifacts unlinked.")
    if capture:require(time.time()<s["captureUntil"] and not (p/"started").exists(),"capture grant expired/used")
def env_for(p,s):
    return {"HB_OPENAL_RESEARCH_DIR":str(p),"HB_OPENAL_RESEARCH_SESSION":s["session"],"HB_OPENAL_RESEARCH_GRANT_TEXT":grant_text(s)}
def finalize(p,s):
    require(not (p/"capture-integrity.json").exists(),"already finalized")
    regular(p/"started",True);pid=int((p/"started").read_text())
    require(pid>0 and not Path(f"/proc/{pid}").exists(),"capture process still alive or PID reused")
    exit=read_json(p/"exit-receipt.json",4096);require(exit==dict(session=s["session"],pid=pid,exitCode=0,feedSha256=digest(p/"ordinary-feed.jsonl")),"not a verified normal supervised exit/feed")
    if s["mode"]=="hash-only":
        require(not list(p.glob("window-*")) and not (p/"capture-integrity.json").exists(),"hash-only grant emitted PCM/invalid raw receipt")
        result=read_json(p/"hash-preflight.json",8192)
        require(set(result)=={"session","mode","rows"} and result["mode"]=="hash-only" and result["session"]==s["session"],"hash-only scope mismatch")
        counts={}
        for row in result["rows"]:
            require(set(row)=={"identity","sha256","rate","channels","frames","format","bytes"} and row["identity"] in {x["identity"] for x in s["sources"]},"unselected hash result")
            source_spec("openal.buffer."+":".join(str(row[k]) for k in ("identity","sha256","rate","channels","frames","format","bytes")))
            counts[row["identity"]]=counts.get(row["identity"],0)+1;require(counts[row["identity"]]<=2,"hash attempt cap")
        require(result["rows"],"no selected source content digest observed")
        active(p,s);save_json(p/"hash-integrity.json",dict(session=s["session"],hashPreflightSha256=digest(p/"hash-preflight.json"),scopeSha256=digest(p/"host-scope.json"),ordinaryFeedSha256=exit["feedSha256"]))
        print(json.dumps({"hashRows":len(result["rows"]),"privateReceipt":"hash-integrity.json","rawAuthorized":False}));return
    completion=read_json(p/"complete.json",4096)
    require(set(completion)=={"session","ordinarySettled","drops","published","unmeasured","rollovers","unsupported","overflow","contention","windows"}
            and completion["session"]==s["session"] and completion["ordinarySettled"] is True
            and all(completion[k]==0 and type(completion[k])==int for k in ("drops","rollovers","overflow","contention"))
            and all(integer(completion[k],0,2**63-1) for k in ("published","unsupported","unmeasured")),"ordinary writer not settled or transport lost records")
    # Independent exact persisted ordinary feed lifecycle, not merely a
    # successful queue admission or an opaque buffer ID match.
    regular(p/"ordinary-feed.jsonl",True);require((p/"ordinary-feed.jsonl").stat().st_size<=8_000_000,"ordinary feed too large")
    f=(p/"ordinary-feed.jsonl").read_bytes();require(f.endswith(b"\n"),"incomplete ordinary feed")
    rows=[json.loads(l,object_pairs_hook=no_dups) for l in f.splitlines()]
    require(rows and rows[0]=={"HapticBridgeEpoch":1},"ordinary feed epoch missing or rolled")
    seq=0;local={}
    for r in rows[1:]:
        require(r.get("Sequence")==seq+1 and r.get("Adapter")=="OpenAL" and r.get("Category")=="Unknown","ordinary feed sequence/category mismatch");seq+=1
        i=r["Instance"];phase=r["Phase"];require(integer(i,1,2**63-1) and phase in ("Start","Update","Stop"),"ordinary event shape")
        if i not in local:
            require(phase=="Start","orphan ordinary Start");local[i]=[r["Id"],0,0,False,0]
        a=local[i];require(a[0]==r["Id"] and not a[3],"ordinary local identity/lifecycle conflict")
        if phase=="Start":a[1]+=1
        elif phase=="Update":a[2]+=1
        else:a[3]=True
        if r.get("Level",0)>0 and r.get("Spectrum") is not None:a[4]+=1
    require(all(x[3] for x in local.values()),"ordinary capture not settled: incomplete lifecycle")
    require(completion["published"]==sum(a[1]+a[2] for a in local.values()),"accepted ordinary count differs from persisted")
    mapping=read_json(p/"ordinary-mapping.json",4_000_000);require(isinstance(mapping,list) and len(mapping)<=16384,"mapping bound")
    selected={int(x["identity"],16):x for x in s["sources"]};links={}
    for r in mapping:
        require(type(r)==list and len(r)==6 and all(integer(r[i],1,2**64-1) for i in range(4)) and r[4] in (0,1) and type(r[5])==bool,"invalid mapping row")
        source,identity,li,stamp,phase,positive=r
        require(identity in selected and li in local and local[li][0]=="openal.buffer."+selected[identity]["identity"],"unbound ordinary mapping")
        links.setdefault((source,identity),[]).append(r)
    data={x.stem:x for x in p.glob("window-*.f32le") if RAW.fullmatch(x.name)}
    meta={x.stem:x for x in p.glob("window-*.json") if RAW.fullmatch(x.name)}
    require(data.keys()==meta.keys() and set(data)=={f"window-{i:02d}" for i in completion["windows"]} and 0<len(data)<=8,"unmatched/unsettled capture inventory")
    entries=[];seen=set();ids={}
    keys={"version","session","game","build","runtime","identity","instance","sourceRate","captureRate","channels","sourceLength","startPosition","startFraction","fractionBits","pitchStep","deviceStartNs","lastBlockNs","steadyStartNs","steadyLastNs","observationDrop","frames","encoding","endReason","completeClip"}
    for key in sorted(data):
        raw,m=data[key],meta[key];regular(raw,True);j=read_json(m,4096)
        require(set(j)==keys and j["version"]==1 and all(j[k]==s[k] for k in ("session","game","build","runtime")),"capture scope/schema mismatch")
        i=j["instance"];ident=j["identity"];require(integer(i,1,2**63-1) and i not in seen and ident in {x["identity"] for x in s["sources"]},"source selection/instance mismatch")
        seen.add(i);ids[ident]=ids.get(ident,0)+1;require(ids[ident]<=2,"repeat cap exceeded")
        sel=selected[int(ident,16)]
        require(j["sourceRate"]==sel["rate"] and j["channels"]==sel["channels"] and j["sourceLength"]==sel["frames"],"source shape changed")
        rate=j["captureRate"];ch=j["channels"];frames=j["frames"];bits=j["fractionBits"];step=j["pitchStep"]
        require(integer(rate,8000,96000) and integer(ch,1,2) and integer(frames,1,4*rate) and integer(bits,1,24) and integer(step,1,2**32-1)
                and integer(j["startPosition"],0,sel["frames"]-1) and integer(j["startFraction"],0,(1<<bits)-1)
                and raw.stat().st_size==frames*ch*4,"invalid capture sample shape")
        require(j["encoding"]=="float32-le-interleaved" and j["observationDrop"] is False and j["endReason"] in ("natural-source-end","bounded-window-cap","discontinuity","source-no-longer-observed","capture-expired","shutdown"),"unqualified encoding/transport")
        start=j["startPosition"]*(1<<bits)+j["startFraction"];last=start+frames*step;limit=j["sourceLength"]*(1<<bits)
        if j["endReason"]=="natural-source-end":require(limit<=last<limit+step,"natural end not source aligned")
        else:require(last<limit,"partial window crossed source end")
        if j["endReason"]=="bounded-window-cap":require(frames==4*rate,"bad window cap")
        require(type(j["completeClip"])==bool and j["completeClip"]==(start==0 and j["endReason"]=="natural-source-end"),"incorrect complete clip claim")
        require(all(integer(j[k],0,2**63-1) for k in ("deviceStartNs","lastBlockNs","steadyStartNs","steadyLastNs")) and
                j["deviceStartNs"]<=j["lastBlockNs"]<=j["deviceStartNs"]+frames*10**9//rate and j["steadyStartNs"]<=j["steadyLastNs"],"invalid timeline")
        a=array.array("f");a.frombytes(raw.read_bytes())
        if sys.byteorder!="little":a.byteswap()
        require(all(math.isfinite(v) for v in a),"nonfinite raw sample")
        # Source instance->actual local ID mapping must be unique, have
        # positive observed evidence, match persisted counts and overlap the
        # selected raw window. No fabricated source/oracle join.
        mapped=links.get((i,int(ident,16)),[]);ls={r[2] for r in mapped}
        require(len(ls)==1,"missing or ambiguous exact runtime-to-wire mapping")
        li=next(iter(ls));a=local[li]
        require(sum(r[4]==0 for r in mapped)==a[1] and sum(r[4]==1 for r in mapped)==a[2] and sum(r[5] for r in mapped)==a[4]
            and a[3] and any(r[5] and j["steadyStartNs"]<=r[3]<=j["steadyLastNs"] for r in mapped),"mapping/persisted lifecycle or raw window overlap mismatch")
        entries.append(dict(file=raw.name,sha256=digest(raw),metadataSha256=digest(m),metadata=j,sourceSha256=sel["sha256"],ordinaryLocalInstance=li,
            durationSeconds=frames/rate,windowKind="complete-playback" if j["completeClip"] else "bounded-onset" if start==0 else "partial-playback",
            nativeRateUnresampled=(j["sourceRate"]==rate and step==(1<<bits) and j["startFraction"]==0)))
    active(p,s);save_json(p/"capture-integrity.json",dict(session=s["session"],captureUntil=s["captureUntil"],retainUntil=s["retainUntil"],entries=entries,
        ordinaryFeedSha256=exit["feedSha256"],mappingSha256=digest(p/"ordinary-mapping.json"),completionSha256=digest(p/"complete.json")))
    print(json.dumps({"windows":len(entries),"complete":sum(e["metadata"]["completeClip"] for e in entries),"over2s":sum(e["durationSeconds"]>2 for e in entries),"privateReceipt":"capture-integrity.json"}))
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="op",required=True)
    for mode in ("grant","grant-hash"):
        g=sub.add_parser(mode);g.add_argument("directory",type=Path);g.add_argument("--game-executable",type=Path,required=True)
        g.add_argument("--game-sha256",required=True);g.add_argument("--build-fingerprint",required=True)
        g.add_argument("--runtime-library",type=Path,required=True);g.add_argument("--runtime-sha256",required=True)
        g.add_argument("--capture-seconds",type=int,default=300);g.add_argument("--retain-seconds",type=int,default=3600)
        if mode=="grant":
            g.add_argument("--source",action="append",required=True);g.add_argument("--authorized-selected-source-pcm",action="store_true",required=True)
        else:
            g.add_argument("--identity",action="append",required=True);g.add_argument("--authorized-selected-source-hash",action="store_true",required=True)
    for op in ("verify","finalize","revoke"):sub.add_parser(op).add_argument("directory",type=Path)
    w=sub.add_parser("watch");w.add_argument("directory",type=Path);w.add_argument("--deadline",required=True,type=int)
    r=sub.add_parser("run");r.add_argument("directory",type=Path);r.add_argument("--authorized-offline-launch",action="store_true",required=True);r.add_argument("game_args",nargs=argparse.REMAINDER)
    a=p.parse_args();d=a.directory.absolute()
    if a.op=="revoke":
        require(purge(d),"Revoked; verified owned files removed, unexpected residuals remain")
        print("Revoked and unlinked private capture artifacts; repeat after process exit.");return
    if a.op in ("grant","grant-hash"):
        require(not d.exists() and not d.is_symlink(),"fresh directory only");require(HEX64.fullmatch(a.build_fingerprint),"exact build fingerprint required")
        require(10<=a.capture_seconds<=1800 and a.capture_seconds<a.retain_seconds<=86400,"bounded independent capture/retention durations")
        if a.op=="grant":sources=[source_spec(x) for x in a.source]
        else:
            sources=[]
            for x in a.identity:
                m=ID.fullmatch(x);require(m and m.group(1)!="0"*16,"exact observed static identity");sources.append({"identity":m.group(1)})
        require(1<=len(sources)<=4 and len({x["identity"] for x in sources})==len(sources),"1–4 unique exact source selections")
        game,gd,gi=check_binary(a.game_executable,a.game_sha256);runtime,rd,ri=check_binary(a.runtime_library,a.runtime_sha256)
        now=int(time.time());d.mkdir(mode=0o700)
        s=dict(mode="hash-only" if a.op=="grant-hash" else "raw",session=secrets.token_hex(16),game=a.game_sha256,build=a.build_fingerprint,runtime=a.runtime_sha256,
               gamePath=game,gameDev=gd,gameIno=gi,runtimePath=runtime,runtimeDev=rd,runtimeIno=ri,
               sources=sources,captureUntil=now+a.capture_seconds,retainUntil=now+a.retain_seconds)
        write(d/"private-capture-owned",MARKER);save_json(d/"host-scope.json",s);write(d/"grant.txt",grant_text(s))
        watch=subprocess.Popen([sys.executable,__file__,"watch",str(d),"--deadline",str(s["retainUntil"])],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        write(d/"cleanup-pid",str(watch.pid)+"\n");require(watch.poll() is None,"cleanup supervisor did not start")
        print(json.dumps(env_for(d,s)));return
    if a.op=="watch":
        owned(d);require(0<a.deadline and a.deadline-time.time()<=86400,"cleanup deadline outside bound")
        while d.exists():
            if (d/"revoke").exists() or time.time()>=a.deadline:
                purge(d);return
            time.sleep(1)
        return
    try:
        s=load(d);active(d,s,capture=a.op in ("verify","run"));verify(d,s)
    except BaseException:
        if a.op in ("run","finalize"):purge(d)
        raise
    if a.op=="verify":print("Exact scope verified; no launch occurred.");return
    if a.op=="run":
        env={k:v for k,v in os.environ.items() if not k.startswith(("LD_","HB_OPENAL_"))}
        env.update(env_for(d,s),LD_LIBRARY_PATH=str(Path(s["runtimePath"]).parent),HB_OPENAL_RUNTIME_FEED=str(d/"ordinary-feed.jsonl"))
        args=a.game_args[1:] if a.game_args and a.game_args[0]=="--" else a.game_args
        proc=subprocess.Popen([s["gamePath"],*args],env=env,umask=0o077)
        try:code=proc.wait(timeout=max(1,s["captureUntil"]-time.time()+60))
        except subprocess.TimeoutExpired:
            purge(d);proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
            purge(d);raise SystemExit("Controlled launch timed out; revoked and discarded")
        try:
            require(code==0,"game did not exit normally")
            regular(d/"ordinary-feed.jsonl",True)
            save_json(d/"exit-receipt.json",dict(session=s["session"],pid=proc.pid,exitCode=code,feedSha256=digest(d/"ordinary-feed.jsonl")))
        except BaseException:
            purge(d);raise
        return
    try:finalize(d,s)
    except BaseException:
        purge(d);raise
if __name__=="__main__":main()
