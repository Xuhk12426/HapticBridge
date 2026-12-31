#!/usr/bin/env python3
"""Controlled hostile input regression for research-side host receipt. No game/PCM qualification."""
import argparse, hashlib, json, pathlib, struct, subprocess, tempfile, time, uuid

def header(s):b=s.encode("ascii");return struct.pack("<i",len(b))+b
def make(root,mode):
    root=pathlib.Path(root)
    launch=uuid.uuid4().hex
    session=uuid.UUID(bytes_le=hashlib.sha256(("HB-context-v1/"+launch).encode()).digest()[:16]).hex
    feed=root/(launch+".jsonl"); d=root/"isolated-pcm"; d.mkdir(mode=0o700)
    game="fixture-game";build="fixture-build";fp="A"*64;sid="unity.fixture1";inst=1
    now=int(time.time()*1000); expiry=now+60000 if mode!="expired" else now-1
    v2=mode.startswith("v2")
    marker=(f"HBIPCM-GRANT-{2 if v2 else 1}\n{game}\n{build}\nGeneric\n{fp}\n{session}\n{expiry}\n{sid}\n"+("2\n" if v2 else "")).encode()
    (d/"grant.txt").write_bytes(marker);sha=hashlib.sha256(marker).hexdigest()
    def packet(seq,phase,level,source=sid,instance=inst):
        row={"Version":3,"Adapter":"Generic","Sequence":seq,"Id":source,"Instance":instance,"Phase":phase,
             "Category":"Unknown","Level":level,"Confidence":1,"Pan":0,
             "Discovery":{"Name":"opaque","Bus":None,"SourceHint":None,"Spatial":False}}
        if level>0:row["Spectrum"]=[0,0,0,1,0,0,0,0,0,0,0,0,0,0]
        return json.dumps(row,separators=(",",":"))
    windows=10 if v2 else 2
    lines=['{"HapticBridgeEpoch":1}',packet(1,"Start",.05)]+[packet(i,"Update",.03) for i in range(2,windows+1)]
    if mode!="open":lines.append(packet(windows+1,"Stop",0,source="unity.other" if mode=="wrong-wired-id" else sid))
    feed.write_text("\n".join(lines)+"\n")
    name=uuid.uuid4().hex+".hbipcm"; frames=16001 if mode=="v2-overcap" else (9000 if v2 else 8)
    sample=([.001,-.002,.003,-.004,.005,-.006,.007,-.008]*((frames+7)//8))[:frames]
    if mode=="nan":sample[3]=float("nan")
    b=(b"HBIPCM02"+struct.pack("<ii",2,3 if mode=="v2-wronglimit" else 2) if v2 else b"HBIPCM01"+struct.pack("<i",1))+b"".join(map(header,[game,build,"Generic","B"*64 if mode=="wrong-scope" else fp,session,sid]))
    b+=struct.pack("<q",2 if mode=="wrong-instance" else inst)
    b+=struct.pack("<10i",8000 if v2 else 16000,1,17000 if v2 else 800,0,frames,3,3 if mode=="too-many-windows" else windows,frames-1 if v2 else 4,1,1)
    b+=struct.pack("<ddqqffff",1.0,1.01,now-100,now-90,1.,1.,1.,1.)
    b+=struct.pack("<"+"f"*frames,*sample)
    if mode=="trailing": b+=b"!"
    (d/name).write_bytes(b)
    if mode!="no-completion":
        (d/"completion.txt").write_text(f"HBIPCM-COMPLETE-1\n{session}\n1\n0\n0\nsettled=1\nnormal=1\n{name} {len(b)}\n")
    if mode=="part":(d/"unknown.part").write_bytes(b"")
    if mode=="revoked":(d/"grant.txt").write_bytes(marker+b"\n")
    writer=root/"writer.json"
    writer.write_text(json.dumps({"Launch":launch,"FeedHash":hashlib.sha256(feed.read_bytes()).hexdigest().upper(),
                                  "ExitCode":0,"WriterSettled":True,"WriterFailed":False,"WriterAgeDrops":1 if mode=="writer-loss" else 0,
                                  "WriterOrphanDrops":0,"WriterAbandonedDrops":0,"GrantCreatedUtcMs":now-200}))
    return [str(feed),game,build,fp,sha.upper(),str(writer),str(root/"report.json")]

def main():
    p=argparse.ArgumentParser();p.add_argument("dotnet");p.add_argument("dll");a=p.parse_args()
    for mode in ["valid","no-completion","wrong-scope","wrong-instance","wrong-wired-id","too-many-windows","open","nan","trailing","part","revoked","expired","writer-loss","v2-valid","v2-overcap","v2-wronglimit"]:
        with tempfile.TemporaryDirectory() as d:
            cmd=[a.dotnet,a.dll,*make(d,mode)]
            r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            if mode in ("valid","v2-valid"):
                assert r.returncode==0,r.stdout
                j=json.loads((pathlib.Path(d)/"report.json").read_text())
                assert j["Retained"]==1 and j["Captures"][0]["acceptedWindows"]==(10 if mode=="v2-valid" else 2)
            else:
                assert r.returncode!=0 and not (pathlib.Path(d)/"report.json").exists(),(mode,r.stdout)
            print("PASS",mode)
if __name__=="__main__":main()
