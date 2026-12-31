"""Reacquire only exact pinned nonmusical audio/acceleration pairs, not all modalities."""
import argparse, concurrent.futures, gzip, hashlib, json, pathlib, urllib.parse, urllib.request

def prepare(root, fetch=False):
    doc=json.loads(gzip.decompress(pathlib.Path(__file__).with_name("manifest.json.gz").read_bytes()))
    if doc["repo"]!="tamago117/cluster-haptic-texture-dataset" or doc["revision"]!="b7c2fb70ed2d68219389478660f35c2cd49c69fb" or doc["license"]!="Apache-2.0":
        raise ValueError("unexpected published source")
    if len(doc["scenes"])!=18 or {s["texture_id"] for s in doc["scenes"] if s["split"]=="development"}!={0,38,49,65} or {s["texture_id"] for s in doc["scenes"] if s["split"]=="holdout"}!={74,102}:
        raise ValueError("frozen family partition changed")
    meta={r["path"]:r for r in doc["files"]}
    names=[s["files"][modality] for s in doc["scenes"] for modality in ("audio","accel")]
    def one(name):
        spec=meta[name]; dest=root/name
        if not dest.is_file():
            if not fetch: raise FileNotFoundError(name)
            url="https://huggingface.co/datasets/"+doc["repo"]+"/resolve/"+doc["revision"]+"/"+urllib.parse.quote(name,safe="/")
            with urllib.request.urlopen(url,timeout=45) as stream: raw=stream.read(spec["size"]+1)
            if len(raw)!=spec["size"] or hashlib.sha256(raw).hexdigest()!=spec["lfs"]["oid"]: raise ValueError("publisher digest mismatch")
            dest.parent.mkdir(parents=True,exist_ok=True)
            tmp=dest.with_suffix(dest.suffix+".partial");tmp.write_bytes(raw);tmp.replace(dest)
        raw=dest.read_bytes()
        if len(raw)!=spec["size"] or hashlib.sha256(raw).hexdigest()!=spec["lfs"]["oid"]: raise ValueError("local digest mismatch: "+name)
        return len(raw)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        total=0
        for n,size in enumerate(executor.map(one,names),1):
            total+=size
            if n%6==0: print("verified paired inputs",n,"/",len(names),total,"bytes",flush=True)
    return doc
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=pathlib.Path);p.add_argument("--fetch",action="store_true")
    a=p.parse_args();prepare(a.root,a.fetch)
