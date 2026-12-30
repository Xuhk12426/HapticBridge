#!/usr/bin/env python3
"""Small deterministic archive mechanics only, without game files or a model."""
import hashlib,json,os,pathlib,stat,subprocess,sys,tempfile,uuid,zipfile
SCRIPT=pathlib.Path(__file__).with_name("checkpoint_profile.py")
def sha(data):return hashlib.sha256(data).hexdigest().upper()
def encoded(value):return json.dumps(value,separators=(",",":")).encode()
def dump(path,value):path.write_bytes(encoded(value))
def call(*args,ok=True):
    run=subprocess.run([sys.executable,str(SCRIPT),*map(str,args)],capture_output=True,text=True)
    if (run.returncode==0)!=ok:raise AssertionError(f"{args}: {run.returncode}\n{run.stdout}\n{run.stderr}")
    return json.loads(run.stdout) if ok else run.stderr
with tempfile.TemporaryDirectory(prefix="hb-private-checkpoint-") as temp:
    temp=pathlib.Path(temp);game=temp/"game"/"stock.x86_64"
    gid="local-"+sha(str(game).encode());build="12345-1000+FIXTURE";fp="A"*64
    identity={"Id":gid,"Build":build,"Runtime":{"Adapter":0,"GameBuild":build,"RuntimeVersion":"Unity AudioSource",
        "Architecture":"ELF x64","AdapterFingerprint":fp,"EngineVersion":"Unity Mono 2019.4.40f1"},
        "Passed":"Exact installed reusable identity and six negative controls"}
    binding=temp/"binding.json";dump(binding,identity)
    common=["--binding",binding,"--game-executable",game,"--model-sha","B"*64,"--worker-sha","C"*64,"--source-commit","d"*40,"--game-metadata-sha","E"*64]
    root=temp/"private";root.mkdir();cache=root/"cache";cache.mkdir()
    prefix=sha((gid+"|"+build).encode())+"-"
    profile={"Version":2,"GameId":gid,"Build":build,"Route":"Engine","RuntimeAdapterFingerprint":fp}
    candidate=dict(profile,Classifications=[{"Id":"source.x","Category":"Impact","Certain":True}])
    ck={"Build":build,"StartingProfile":sha(b"null"),"Candidate":candidate,"Revisions":1,"HoldoutPassed":False}
    ck_path=root/(gid+".checkpoint");dump(ck_path,ck)
    spectrum=[1.0]+[0.0]*13
    history_id=uuid.uuid4()
    history={"Version":4,"CaptureId":str(history_id),"GameId":gid,"Build":build,"EngineVersion":"Unity Mono 2019.4.40f1",
        "MiddlewareVersion":"Unity AudioSource","Id":"source.x","Instance":1,"Generation":0,"Category":8,
        "Provenance":"AuthorizedFeed.Generic","DurationMs":20,"Complete":True,"Points":[
        {"OffsetMs":0,"Level":.1,"Spectrum":spectrum},{"OffsetMs":10,"Level":.05,"Spectrum":spectrum}],
        "Discovery":{"Name":None,"Bus":None,"SourceHint":"fixture","Spatial":False},"RuntimeAdapterFingerprint":fp}
    history_path=cache/(prefix+"F"+fp[:16]+"-"+history_id.hex+".hbeffect");dump(history_path,history)
    key="400-8-F"+fp[:16]
    snapshot={"Key":key,"Bands":[{"Energy":0,"Pan":0,"Direct":0,"Correlation":0,"Flux":0,"Class":8}]*4,
        "Pcm":[0]*480,"CaptureId":str(uuid.uuid4()),"RuntimeAdapterFingerprint":fp,
        "Event":{"Id":"source.x","Instance":1,"Phase":0,"Milliseconds":0,"Category":8,"Level":.1,"Confidence":.2,
                 "Provenance":"AuthorizedFeed.Generic","Version":1,"Spectrum":spectrum}}
    snap_path=cache/(prefix+key+".hbobs");dump(snap_path,snapshot)
    for i,path in enumerate((ck_path,history_path,snap_path)):os.utime(path,ns=(1_700_000_000_123_456_789+i,)*2)
    # Existing known temporary/lock state is not included.
    (root/(gid+".profile-job.lock")).write_bytes(b"ignored")
    archive=temp/"safe.zip"
    pack=call("pack",*common,"--root",root,"--output",archive,"--boundary","live")
    assert pack["state"]=={"activePresent":False,"activeSha256":sha(b"null"),"checkpointPresent":True,"histories":1,"journalPresent":False,"snapshots":1}
    verify=["--archive",archive,"--sha256",pack["sha256"],*common]
    call("verify",*verify)
    recovered=temp/"new-private";call("restore",*verify,"--target",recovered)
    for path in (ck_path,history_path,snap_path):
        restored=recovered/path.relative_to(root)
        assert restored.read_bytes()==path.read_bytes() and restored.stat().st_mtime_ns==path.stat().st_mtime_ns
    assert not (recovered/(gid+".json")).exists()
    call("restore",*verify,"--target",recovered,ok=False)
    altered=temp/"tampered.zip";altered.write_bytes(archive.read_bytes()+b"change")
    call("verify",*common,"--archive",altered,"--sha256",pack["sha256"],ok=False)
    # Even a newly recomputed outer SHA cannot authorize payload mismatch.
    badzip=temp/"payload-tampered.zip"
    with zipfile.ZipFile(archive) as src,zipfile.ZipFile(badzip,"w") as dst:
        for i in src.infolist():
            data=src.read(i)
            if i.filename.endswith(".checkpoint"):data=data.replace(b'"Revisions":1',b'"Revisions":2')
            dst.writestr(i,data)
    call("verify",*common,"--archive",badzip,"--sha256",sha(badzip.read_bytes()),ok=False)
    def rejected(tag):
        return call("pack",*common,"--root",root,"--output",temp/(tag+".zip"),"--boundary","live",ok=False)
    history["RuntimeAdapterFingerprint"]="A"*16+"F"*48;dump(history_path,history);rejected("foreign")
    history["RuntimeAdapterFingerprint"]=fp;dump(history_path,history)
    snapshot["Pcm"][7]=123;dump(snap_path,snapshot);rejected("pcm")
    snapshot["Pcm"][7]=0;dump(snap_path,snapshot)
    alias=cache/(prefix+key+"1.hbobs");alias.symlink_to(snap_path);rejected("symlink");alias.unlink()
    os.link(snap_path,alias);rejected("hardlink");alias.unlink()
    foreign_binding=temp/"other-binding.json";identity["Runtime"]["AdapterFingerprint"]="F"*64;dump(foreign_binding,identity)
    badcommon=common.copy();badcommon[1]=foreign_binding
    call("verify",*badcommon,"--archive",archive,"--sha256",pack["sha256"],ok=False)
    ck["StartingProfile"]="F"*64;dump(ck_path,ck);rejected("starting")
    ck["StartingProfile"]=sha(b"null");dump(ck_path,ck)
    # Recovery-paired quiescent journal is captured, but the candidate stays
    # a checkpoint and the exact active profile remains absent.
    ck["HoldoutPassed"]=True;ck["HoldoutSeed"]=1;dump(ck_path,ck)
    journal=root/(gid+".commit")
    dump(journal,{"Build":build,"StartingProfile":sha(b"null"),"Decision":ck,"Receipts":{snap_path.name:sha(snap_path.read_bytes())}})
    rejected("live-journal")
    q=temp/"quiescent.zip";qpack=call("pack",*common,"--root",root,"--output",q,"--boundary","quiescent")
    assert qpack["state"]["journalPresent"] and not qpack["state"]["activePresent"]
    qroot=temp/"quiescent-new";call("restore",*common,"--archive",q,"--sha256",qpack["sha256"],"--target",qroot)
    assert (qroot/journal.name).read_bytes()==journal.read_bytes() and not (qroot/(gid+".json")).exists()
    print("PASS private checkpoint byte/hash/mtime round-trip, no activation, live journal refusal, paired quiescent recovery, changed hash/foreign fingerprint/nonzero PCM/links/scope/starting-profile rejection")
