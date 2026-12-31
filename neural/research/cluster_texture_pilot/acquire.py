#!/usr/bin/env python3
"""Pinned public nonmusical texture dataset, no training or model."""
import concurrent.futures, hashlib, json, os, pathlib, re, time, urllib.request, urllib.parse
REV="b7c2fb70ed2d68219389478660f35c2cd49c69fb"
REPO="tamago117/cluster-haptic-texture-dataset"
API=f"https://huggingface.co/api/datasets/{REPO}"
BASE=f"https://huggingface.co/datasets/{REPO}/resolve/{REV}"
root=pathlib.Path(__file__).resolve().parent
groups={0:("wood","development"),38:("stone","development"),49:("polymer","development"),65:("metal","development"),74:("glass","holdout"),102:("cloth","holdout")}
conditions=[(0,20,500,0),(0,20,500,1),(90,60,1000,0)]
modalities={"audio":".flac","raw_audio":".flac","accel":".parquet","force":".parquet","position":".parquet"}
paths=[]; scenes=[]
for texture,(family,split) in groups.items():
 for direction,velocity,force,repeat in conditions:
  key=f"{texture}_{direction}_{velocity}_{force}_{repeat}"
  files={m:f"sensor_data/{m}/{texture}/{key}{ext}" for m,ext in modalities.items()}
  paths.extend(files.values());scenes.append(dict(key=key,texture_id=texture,family=family,split=split,velocity_mm_s=velocity,force_mN=force,direction_deg=direction,repeat=repeat,files=files))
def request_json(url,data=None):
 req=urllib.request.Request(url,data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type":"application/json"} if data is not None else {})
 with urllib.request.urlopen(req,timeout=30) as f:return json.load(f)
paths+=["texture_list.xlsx","README.md"]
info=request_json(API+"/revision/"+REV)
assert info["sha"]==REV and info["cardData"]["license"]=="apache-2.0" and not info.get("private") and not info.get("gated")
rows=request_json(API+"/paths-info/"+REV,{"paths":paths,"expand":False})
assert {r["path"] for r in rows}==set(paths)
meta={r["path"]:r for r in rows}
for path,r in meta.items():
 assert r["type"]=="file" and 0<r["size"]<10_000_000
 if path.startswith("sensor_data/"):
  assert r["lfs"]["size"]==r["size"] and re.fullmatch("[0-9a-f]{64}",r["lfs"]["oid"])
assert sum(r["size"] for r in rows)<100_000_000
manifest=dict(repo=REPO,revision=REV,license="Apache-2.0",source="official author HF record linked from Figshare",scenes=scenes,files=rows)
(root/"manifest.json").write_text(json.dumps(manifest,indent=2))
def fetch(path):
 r=meta[path]; dst=root/"data"/path
 if dst.exists():
  raw=dst.read_bytes()
 else:
  raw=None
  for attempt in range(2):
   try:
    req=urllib.request.Request(BASE+"/"+urllib.parse.quote(path,safe="/"))
    with urllib.request.urlopen(req,timeout=40) as f:
     raw=f.read(r["size"]+1)
    assert len(raw)==r["size"]
    if "lfs" in r:assert hashlib.sha256(raw).hexdigest()==r["lfs"]["oid"]
    else:assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==r["oid"]
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open("xb") as f:f.write(raw)
    break
   except Exception as e:
    if attempt==1:raise RuntimeError(f"{path}: {type(e).__name__} {e}") from e
    time.sleep(1)
 assert len(raw)==r["size"]
 if "lfs" in r:assert hashlib.sha256(raw).hexdigest()==r["lfs"]["oid"]
 else:assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==r["oid"]
 return len(raw)
first=list(scenes[0]["files"].values())
print("pinned public license + exact metadata",len(rows),"files",sum(r["size"] for r in rows),"bytes",flush=True)
for path in first:
 print("first paired file",path,fetch(path),flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 completed=0;total=0
 for result in pool.map(fetch,paths):
  completed+=1;total+=result
  if completed%10==0 or completed==len(paths):print("verified",completed,"/",len(paths),total,"bytes",flush=True)
print("all exact SHA/size verified",completed,total,flush=True)
