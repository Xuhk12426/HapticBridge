"""Metadata-only audit of official DnR v3 multilingual and pinned FMA CSV.
Reads exact known archives while refusing unexpected non-CSV tar files. Does not
download, decode or reconstruct audio. All classifications are declared labels,
not a legal clearance or approval to fetch content.
"""
import argparse
import collections
import csv
import hashlib
import gzip
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

DNR_SHA256="777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05"
FMA_SHA256="f73260fd112b8cd42bcd4f7c8918fc66b19d9d4c7b97f4faedce524b59e95d6b"
FMA_RAW_SHA256="b025dc407ed663c10a0e3fd03b7b98154674bab043dff3ed8883f255010f7147"
PD={"CC0","PD","PDM"}
BY=PD|{"BY"}
SA=BY|{"BY-SA"}
OPEN=SA|{"other-permissive"}
SPLITS={"train":6000,"val":600,"test":1200}
STEMS={"music","speech","sfx_fg","sfx_bg"}

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def category(s):
    if s=="CC0 1.0 Universal": return "CC0"
    if s=="Public Domain": return "PD"
    if s=="Public Domain Mark 1.0": return "PDM"
    if s in {"Art Libre","Electronic Frontier Foundation Open Audio License"}:
        return "other-permissive"
    lower=s.casefold()
    if any(x in lower for x in ("noncommercial","non-commercial","non commercial","no derivatives","noderivatives","cc by-nc","cc by-nd")):
        return "restricted"
    if "Attribution-Share" in s or "ShareAlike" in s: return "BY-SA"
    if "Attribution" in s: return "BY"
    return "unresolved"

def scene_class(roles):
    if not roles or "unresolved" in roles:return "unresolved"
    if "restricted" in roles:return "restricted-present"
    if roles<=PD:return "PD-labelled-only"
    if roles<=BY:return "BY-without-SA-or-other"
    if roles<=SA:return "SA-without-other"
    if roles<=OPEN:return "other-permissive-present"
    raise ValueError("Unexpected license classification")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dnr_metadata_tar_gz",type=Path)
    ap.add_argument("fma_tracks_csv",type=Path)
    ap.add_argument("fma_raw_tracks_csv",type=Path)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    if digest(a.dnr_metadata_tar_gz)!=DNR_SHA256 or digest(a.fma_tracks_csv)!=FMA_SHA256 or digest(a.fma_raw_tracks_csv)!=FMA_RAW_SHA256:
        raise SystemExit("Unrecognized metadata identity; review version before parsing")
    scenes={}; stem_events=collections.Counter()
    sources=collections.defaultdict(collections.Counter)
    raw=collections.defaultdict(lambda:collections.defaultdict(set))
    metadata_files=set()
    with tarfile.open(a.dnr_metadata_tar_gz,"r:gz") as t:
        for m in t:
            if m.isdir(): continue
            if not m.isfile() or m.size>100000:raise ValueError("Unexpected tar object")
            path=PurePosixPath(m.name)
            p=path.parts
            if path.is_absolute() or ".." in p or path.suffix!=".csv" or p[0]!="multi":
                raise ValueError("Unexpected metadata file")
            if p[1]=="audio_metadata":
                if len(p)!=4 or p[2] not in SPLITS:raise ValueError("Unexpected audio metadata path")
                metadata_files.add((p[2],path.stem));continue
            if len(p)!=5 or p[1]!="manifest" or p[2] not in SPLITS or path.stem not in STEMS:
                raise ValueError("Unexpected manifest")
            _,_,split,clip,filename=p
            stem=path.stem
            rows=list(csv.DictReader(io.TextIOWrapper(t.extractfile(m),encoding="utf8")))
            key=(split,clip)
            if stem in scenes.setdefault(key,{}):raise ValueError("Duplicate manifest")
            scenes[key][stem]=rows
            stem_events[split,stem]+=len(rows)
            for row in rows:
                f=row["file"]
                if stem=="music":
                    match=re.fullmatch(r"(\d{6})_mo\d+_(left|right)\.wav",f.rsplit("/",1)[-1])
                    if not match:raise ValueError("Unexpected music raw identity "+f)
                    raw["music"][split].add(int(match.group(1)))
                elif stem=="speech":
                    match=re.search(r"/(speech-[^/]+)/audio/",f)
                    if not match:raise ValueError("Unexpected speech origin")
                    sources[match.group(1)][split]+=1
                    raw["speech"][split].add(f)
                else:
                    raw["effects"][split].add(f)
    if set(scenes)!=metadata_files or collections.Counter(k[0] for k in scenes)!=SPLITS or any(set(x)!=STEMS for x in scenes.values()):
        raise ValueError("Unexpected coverage")
    ids=set().union(*raw["music"].values())
    tracks={}
    with a.fma_tracks_csv.open(newline="",encoding="utf8") as f:
        rd=csv.reader(f);names=dict((k,i) for i,k in enumerate(zip(next(rd),next(rd))));next(rd)
        for row in rd:
            tid=int(row[0])
            if tid not in ids:continue
            if tid in tracks:raise ValueError("Duplicate FMA ID")
            tracks[tid]={k:row[names[k]] for k in [("track","license"),("artist","name"),("artist","id"),("album","id"),("album","title"),("track","title"),("set","split")]}
    exact={}
    with a.fma_raw_tracks_csv.open(newline="",encoding="utf8") as f:
        for row in csv.DictReader(f):
            tid=int(row["track_id"])
            if tid not in ids:continue
            if tid in exact:raise ValueError("Duplicate FMA raw identity")
            exact[tid]=row
    if set(exact)!=ids or set(tracks)!=ids:raise ValueError("Missing FMA identity")
    other=collections.defaultdict(collections.Counter)
    count=collections.defaultdict(collections.Counter)
    nested=collections.defaultdict(collections.Counter)
    combinations=collections.defaultdict(collections.Counter)
    unique_licenses=collections.Counter()
    for tid in ids:
        cat=category(tracks[tid]["track","license"]) if tid in tracks else "unresolved"
        unique_licenses[cat]+=1
    a.out.mkdir(parents=True,exist_ok=True)
    candidates={}
    with (a.out/"DNR_SOURCE_MANIFEST.scenes.csv").open("w",newline="",encoding="utf8") as out:
        w=csv.writer(out);w.writerow(["split","scene_id","music_events","music_source_ids","declared_license_labels_in_same_order","declared_families","classification","full_scene_clearance"])
        for (split,clip),stems in sorted(scenes.items()):
            r=stems["music"]
            tids=sorted({int(re.match(r"\d+",row["file"].rsplit("/",1)[-1]).group()) for row in r})
            labels=[tracks[i]["track","license"] if i in tracks else "<missing>" for i in tids]
            cats={category(s) for s in labels}
            cl=scene_class(cats);count[split][cl]+=1
            has_fal=any(tracks[i]["track","license"]=="Art Libre" for i in tids)
            has_oal=any(tracks[i]["track","license"]=="Electronic Frontier Foundation Open Audio License" for i in tids)
            if has_fal:other[split]["FAL-scenes"]+=1
            if has_oal:other[split]["OAL-scenes"]+=1
            if has_fal and has_oal:other[split]["both-scenes"]+=1
            combinations[split][",".join(sorted(cats))]+=1
            if cats:
                if cats=={"CC0"}:nested[split]["CC0-only"]+=1
                for dest,allowed in [("PD+CC0+PDM",PD),("PD+BY",BY),("PD+BY+SA",SA),("all-declared-permissive",OPEN)]:
                    if cats<=allowed:nested[split][dest]+=1
                if cats<=PD:
                    candidates[f"{split}/{clip}"]={"events":len(r),"music_duration_seconds":sum(float(x["length_seconds"]) for x in r),
                      "tracks":[{"id":i,"license":tracks[i]["track","license"],"license_url":exact[i]["license_url"],"original_track_url":exact[i]["track_url"],"artist":tracks[i]["artist","name"],"artist_id":tracks[i]["artist","id"],"album":tracks[i]["album","title"],"album_id":tracks[i]["album","id"],"title":tracks[i]["track","title"]} for i in tids]}
            w.writerow([split,clip,len(r),";".join(map(str,tids)),";".join(labels),";".join(sorted(cats)),cl,"NOT CLEARED (declared music labels only; other stems/source rights/decoding not verified)"])
    pairs=[("train","val"),("train","test"),("val","test")]
    overlaps={typ:{x+"-"+y:len(v[x]&v[y]) for x,y in pairs} for typ,v in raw.items()}
    for field in [("artist","id"),("album","id")]:
        groups={s:{tracks[i][field] for i in raw["music"][s] if i in tracks} for s in SPLITS}
        overlaps[field[0]+"_id"]={x+"-"+y:len(groups[x]&groups[y]) for x,y in pairs}
    summary={"input_sha256":{"Netflix_DnR_metadata":DNR_SHA256,"FMA_tracks_metadata":FMA_SHA256,"FMA_raw_tracks_metadata":FMA_RAW_SHA256},
        "scope":"music declared source metadata only; no legal clearance, no claim of family independence; this parser fetches no audio",
        "scenes":SPLITS,"stem_event_counts":{s+"/"+k:v for (s,k),v in stem_events.items()},
        "music_event_unique_track_ids":{s:len(raw["music"][s]) for s in SPLITS},
        "matched_tracks":len(tracks),"unique_tracks":len(ids),"unique_track_license_families":dict(unique_licenses),
        "unique_track_license_labels":dict(collections.Counter(t["track","license"] for t in tracks.values())),
        "exact_license_url_counts":dict(collections.Counter(t["license_url"] for t in exact.values())), "other_permissive_scene_counts":{s:{k:other[s][k] for k in ("FAL-scenes","OAL-scenes","both-scenes")} for s in SPLITS},
        "mutually_exclusive_scene_class_counts":{s:{k:count[s][k] for k in ("PD-labelled-only","BY-without-SA-or-other","SA-without-other","other-permissive-present","restricted-present","unresolved")} for s in SPLITS},
        "nested_scene_class_counts":nested,"families_per_scene_combinations":combinations,
        "exact_identity_overlaps":overlaps,"speech_groups_event_counts":sources,
        "pd_label_candidates_not_cleared":candidates}
    with (a.out/"DNR_SOURCE_MANIFEST.tracks.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["fma_track_id","declared_license","license_family","artist_id","album_id","fma_split","license_url"])
        for i,t in sorted(tracks.items()):
            w.writerow([i,t["track","license"],category(t["track","license"]),t["artist","id"],t["album","id"],t["set","split"],exact[i]["license_url"]])
    summary["generated_manifest_hashes"]={}
    for kind in ("scenes","tracks"):
        plain=a.out/f"DNR_SOURCE_MANIFEST.{kind}.csv"
        data=plain.read_bytes()
        compressed=gzip.compress(data,mtime=0)
        archive=plain.with_suffix(".csv.gz")
        archive.write_bytes(compressed)
        summary["generated_manifest_hashes"][archive.name]={"sha256":hashlib.sha256(compressed).hexdigest(),"decoded_csv_sha256":hashlib.sha256(data).hexdigest(),"decoded_bytes":len(data)}
        plain.unlink()
    (a.out/"DNR_SOURCE_MANIFEST.summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n")
    print("AUDITED",len(scenes),"scenes,",len(tracks),"/",len(ids),"FMA IDs matched, metadata only; NO audio fetched")

if __name__=="__main__": main()
