#!/usr/bin/env python3
"""Metadata-only candidate selection + offline validation of locally supplied DnR.
No network access, no audio acquisition, no training authorization implied.
"""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import io
import json
import pathlib
import re
import subprocess
import stat
import tarfile

REVISION = "24b089134ed926a364e4d165c47938cc76afbbd1"
META_SHA = "777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05"
# Historical raw API snapshot identity, kept in the frozen manifest. The live
# API envelope contains mutable counters; its alternative is accepted only
# by byte-exact reproduction of the independently recorded original plan.
HF_SHA = "02a8725dbbede1ce57088c0729e568fb879b1120adfbe0c23f0f6ae650511a3f"
HF_REPOSITORY = "kwatcharasupat/dnr-v3-multilingual"
FROZEN_CANDIDATE_SHA = "3205cc1a3f4811167a17f109288940f8b4a4b4372331aeef6fbfc77b67535298"
SOURCE_SHA = {
    "DNR_SOURCE_MANIFEST.tracks.csv.gz": "b9eeeb411135a4c92e5e4072b4aa6ea6ca6f80566e9270d29030b6bee66c01df",
    "DNR_SOURCE_MANIFEST.scenes.csv.gz": "7e2bc0671d0d96f1c520b2a2c79f4bc27891125dc7cf35b4818d91cded8342c2",
    "DNR_102_CANDIDATE_SCENES.csv": "4ef07170fd8af43d0e6620692ee485cec2c6f9e0607af528a683348f8ab17975",
    "DNR_FAMILY_AUDIT.json": "99d1cd730e0047308fbbbb457218e34cf7d1c9e91304b61cd4d9b25d5797d231",
    "dnr_family_audit.py": "9bcf3993165d88c0f2e7bf9be5fb8c0c270fdbe7b3da32f0f583f661e02451ce",
}
BASE_COUNTS = {"test":30,"val":12,"train":60}
COUNTS = {"test":33,"val":12,"train":60}
STEMS = ("mixture", "speech", "music", "sfx", "sfx_fg", "sfx_bg")
FAMILIES = {"PD", "PDM", "CC0", "BY", "BY-SA"}
# Explicit verified aliases, not an exhaustive creator identity resolution.
ALIASES = {"22472": "monplaisir", "22473": "monplaisir", "19816": "monplaisir"}


def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def table(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def speech_key(path):
    """Conservative known speaker/book keys; unresolved IDs require audit."""
    parts = path.split("cass-data-cleaned/", 1)[1].split("/")
    corpus, base = parts[0], pathlib.PurePosixPath(path).stem
    if corpus == "speech-english-slr12-librispeech-hq":
        family = base.split("-")[0]
    elif "aishell3" in corpus:
        family = base[:7]
    elif "-google" in corpus and re.match(r"^[a-z]+_\d+_", base):
        family = "_".join(base.split("_")[:2])
    elif "aucite" in corpus or "faroese" in corpus or "german" in corpus:
        family = re.sub(r"[_-]?\d+$", "", base)
    else:
        family = base
    return corpus, family


def _unique_json(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key: {k}")
        out[k] = v
    return out


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_json,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"Nonfinite JSON: {value}")))


def write_json_new(path, payload):
    # Never overwrite a supplied source, manifest, or prior receipt.
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(payload, out, indent=2, allow_nan=False)
        out.write("\n")


def publisher_files(meta):
    if not isinstance(meta,dict) or meta.get("id")!=HF_REPOSITORY or meta.get("sha")!=REVISION:
        raise ValueError("Incorrect official HF repository or revision")
    if not isinstance(meta.get("siblings"),list):
        raise ValueError("Invalid HF sibling metadata")
    seen=set();files={}
    for item in meta["siblings"]:
        if not isinstance(item,dict) or not isinstance(item.get("rfilename"),str) or not item["rfilename"]:
            raise ValueError("Invalid HF file entry")
        path=item["rfilename"]
        if path in seen:
            raise ValueError("Duplicate HF file path")
        seen.add(path)
        if path.startswith("flac/"):
            files[path]=item
    return files


def verify_frozen_payload(payload):
    # Exact historical writer encoding and object order; no reselected
    # independent test cases or new publisher checksums can silently enter.
    digest=hashlib.sha256((json.dumps(payload,indent=2,allow_nan=False)+"\n").encode("utf-8")).hexdigest()
    if digest!=FROZEN_CANDIDATE_SHA:
        raise ValueError("Regenerated candidate differs from exact historical frozen digest")
    return digest


def build_plan(netflix_metadata, hf_metadata, *, observed=None):
    if sha(netflix_metadata) != META_SHA:
        raise ValueError("Incorrect official Netflix metadata archive digest")
    hf_raw=hf_metadata.read_bytes()
    actual_hf_sha=hashlib.sha256(hf_raw).hexdigest()
    meta=json.loads(hf_raw.decode("utf-8"),object_pairs_hook=_unique_json,
                    parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"Nonfinite JSON: {value}")))
    here = pathlib.Path(__file__).resolve().parent
    for name, expected in SOURCE_SHA.items():
        if sha(here/name) != expected:
            raise ValueError(f"Checked-in source metadata or frozen panel changed: {name}")
    tracks = {r["fma_track_id"]: r for r in table(here/"DNR_SOURCE_MANIFEST.tracks.csv.gz")}
    scenes = {}
    for r in table(here/"DNR_SOURCE_MANIFEST.scenes.csv.gz"):
        ids = r["music_source_ids"].split(";")
        if not ids or any(i not in tracks or tracks[i]["license_family"] not in FAMILIES for i in ids):
            continue
        artists = {ALIASES.get(tracks[i]["artist_id"], tracks[i]["artist_id"]) for i in ids}
        if "-1" in artists or "" in artists:
            continue
        albums = {tracks[i]["album_id"] for i in ids} - {"-1", ""}
        scenes[(r["split"], r["scene_id"])] = {
            "split": r["split"], "scene": r["scene_id"], "music_ids": ids,
            "music_artists": sorted(artists), "music_albums": sorted(albums),
            "speech_paths": [], "speech_families": [], "fx_ids": [], "fx_roles":{"sfx_fg":[],"sfx_bg":[]},
            "fg_events": [], "bg_events": [], "speech_events": [], "music_events": [],
            "rights_status": "candidate metadata only; obtain source-rights validation before use",
        }
    files=publisher_files(meta)
    with tarfile.open(netflix_metadata) as tar:
        for member in tar:
            p = member.name.split("/")
            if len(p)!=5 or p[:2]!=["multi","manifest"] or not member.isfile():
                continue
            row = scenes.get((p[2],p[3]))
            if row is None or p[4] not in ("speech.csv","music.csv","sfx_fg.csv","sfx_bg.csv"):
                continue
            data = list(csv.DictReader(io.TextIOWrapper(tar.extractfile(member), encoding="utf-8")))
            for event in data:
                path = event["file"]
                start=int(event["start_sample"]); length=int(event["length_sample"]); end=start+length
                if not 0<=start<end<=2880000: raise ValueError("Invalid official event sample interval")
                timeline={"start_sample":start,"end_sample":end,"segment_start_sample":int(event["segment_start_sample"]),
                          **{k:float(event[k]) for k in ("start_seconds","end_seconds","lufs","submix_lufs")}}
                if abs(timeline["start_seconds"]*48000-start)>1e-5 or abs(timeline["end_seconds"]*48000-end)>1e-5:
                    raise ValueError("Official sample/seconds metadata disagreement")
                if p[4]=="speech.csv":
                    family="/".join(speech_key(path))
                    row["speech_paths"].append(path)
                    row["speech_families"].append(family)
                    row["speech_events"].append({"source_id":path,"speaker_family":family,**timeline})
                elif p[4]=="music.csv":
                    identity=str(int(pathlib.PurePosixPath(path).stem.split("_")[0]))
                    track=tracks[identity]
                    row["music_events"].append({"source_id":identity,"artist":ALIASES.get(track["artist_id"],track["artist_id"]),
                                                 "album":track["album_id"],**timeline})
                else:
                    identity = pathlib.PurePosixPath(path).stem
                    row["fx_ids"].append(identity)
                    row["fx_roles"][p[4].removesuffix(".csv")].append(identity)
                    row["fg_events" if p[4]=="sfx_fg.csv" else "bg_events"].append({"source_id":identity,**timeline})
    def pin_files(row):
        if set(row["music_ids"])!={event["source_id"] for event in row["music_events"]}:
            raise ValueError("Music timeline differs from independently audited source identities")
        row["files"] = {}
        for stem in STEMS:
            path = f"flac/{row['split']}/{row['scene']}/{stem}.flac"
            item = files[path]
            if type(item["size"]) is not int or item["size"] <= 0 or not re.fullmatch(r"[0-9a-f]{64}",item["lfs"]["sha256"]):
                raise ValueError(f"Invalid pinned file metadata: {path}")
            if "size" in item["lfs"] and item["lfs"]["size"] != item["size"]:
                raise ValueError(f"Inconsistent pinned LFS size: {path}")
            row["files"][stem] = {"path":path,"bytes":item["size"],"sha256":item["lfs"]["sha256"]}
        return row

    used = set()
    selected = []
    for split, count in BASE_COUNTS.items():
        pool = [r for r in scenes.values() if r["split"]==split and r["speech_paths"] and r["fx_ids"] and r["fg_events"]]
        seen = set()
        for _ in range(count):
            def keys(r):
                return {(k, v) for k in ("music_ids","music_artists","music_albums","speech_families","speech_paths","fx_ids") for v in r[k]}
            eligible = [r for r in pool if not (keys(r)&used)]
            if not eligible:
                raise ValueError(f"Split {split}: unable to meet disjoint candidate floor")
            # Encourage diverse source families and a range of foreground counts/levels.
            def categories(r):
                return {("corpus",x.split("/")[0]) for x in r["speech_families"]} | {
                    ("fg_count",str(min(8,len(r["fg_events"])//3))),
                    ("fg_lufs",str(int(min(e["lufs"] for e in r["fg_events"])//8))),
                } | {("artist",x) for x in r["music_artists"]}
            best = max(eligible, key=lambda r:(len(categories(r)-seen), len(set(r["speech_families"])), -int(r["scene"])))
            pool.remove(best)
            seen.update(categories(best))
            pin_files(best)
            selected.append(best)
        for r in selected:
            if r["split"]==split:
                used |= keys(r)
    # Verify the original frozen challenge before prospective additions.
    with (here/"DNR_102_CANDIDATE_SCENES.csv").open(encoding="utf-8",newline="") as f:
        frozen = [(r["split"], r["scene"], int(r["compressed_bytes"]), int(r["physical_foreground_event_count"])) for r in csv.DictReader(f)]
    actual = [(r["split"],r["scene"],sum(x["bytes"] for x in r["files"].values()),len(r["fg_events"])) for r in selected]
    if actual != frozen:
        raise ValueError("Deterministic selection differs from frozen 102-scene challenge")
    audit=read_json(here/"DNR_FAMILY_AUDIT.json")
    secondary=[r["scene"] for r in selected if r["split"]=="test"]
    if set(secondary)!=set(audit["frozen_secondary_all30"]):
        raise ValueError("Supplement audit does not match original test challenge")
    prior_test=[r for r in selected if r["split"]=="test"]
    train_val_keys=set().union(*(keys(r) for r in selected if r["split"]!="test"))
    previous_fg=set().union(*(set(r["fx_roles"]["sfx_fg"]) for r in prior_test))
    previous_fx=set().union(*(set(r["fx_ids"]) for r in prior_test))
    supplements=[]
    for entry in audit["supplements"]:
        scene=entry["scene"]
        if entry["split"]!="test" or scene in secondary or scene in supplements:
            raise ValueError("Invalid prospective test supplement")
        row=pin_files(scenes["test",scene])
        fg=set(row["fx_roles"]["sfx_fg"]); fx=set(row["fx_ids"])
        if keys(row)&train_val_keys or fg&previous_fx or fx&previous_fg:
            raise ValueError("Prospective supplement leaks known split/foreground family")
        if row["files"]!=entry["files"] or sum(x["bytes"] for x in row["files"].values())!=entry["compressed_bytes"] or len(row["fg_events"])!=entry["foreground_annotations"] or fg!=set(entry["foreground_recording_ids"]):
            raise ValueError("Supplement differs from independently pinned metadata audit")
        supplements.append(scene); selected.append(row); previous_fg |= fg; previous_fx |= fx
    primary=audit["primary_scene_ids"]
    if len(primary)!=30 or len(set(primary))!=30 or set(primary)-set(secondary+supplements) or set(supplements)-set(primary):
        raise ValueError("Invalid prospective primary physical-cluster panel")
    used_fg=set()
    for r in selected:
        if r["split"]=="test" and r["scene"] in primary:
            fg=set(r["fx_roles"]["sfx_fg"])
            if not fg or fg&used_fg: raise ValueError("Primary foreground family overlap")
            used_fg |= fg
    payload = {"scope":"metadata-only candidate plan; known cross-split families disjoint, unidentified families/recording rights and actual quiet-event coverage require independent validation",
               "revision":REVISION,"netflix_metadata_sha256":META_SHA,
               "hf_metadata_sha256":HF_SHA,"source_manifest_sha256":SOURCE_SHA,"counts":COUNTS,"scenes":selected,
               "primary_test_scenes":primary,"secondary_test_scenes":secondary,"supplement_test_scenes":supplements,
               "test_partition_note":"primary physical-family panel overlaps original frozen challenge; not independent replication or all-source iid"}
    payload["compressed_bytes"] = sum(f["bytes"] for r in selected for f in r["files"].values())
    if payload["compressed_bytes"]!=audit["compressed_105_candidate_bytes"]:
        raise ValueError("Prospective total compressed size differs from audit")
    validate_plan_shape(payload)
    frozen_digest=verify_frozen_payload(payload)
    if observed is not None:
        observed.update({"actual_hf_snapshot_sha256":actual_hf_sha,
                         "historical_hf_snapshot_sha256":HF_SHA,
                         "verified_frozen_candidate_sha256":frozen_digest,
                         "snapshot_envelope_differs":actual_hf_sha!=HF_SHA})
    return payload


def validate_plan_shape(manifest):
    if manifest["revision"] != REVISION or manifest.get("netflix_metadata_sha256") != META_SHA or manifest.get("hf_metadata_sha256") != HF_SHA or manifest.get("source_manifest_sha256") != SOURCE_SHA:
        raise ValueError("Incorrect metadata identity")
    if manifest.get("counts") != COUNTS or not isinstance(manifest.get("scenes"), list):
        raise ValueError("Incorrect declared split counts")
    if len(manifest["scenes"]) != sum(COUNTS.values()):
        raise ValueError("Incorrect total scene count; no partial gate pass")
    keys = set()
    count = Counter()
    total_bytes = 0
    for row in manifest["scenes"]:
        split, scene = row["split"], row["scene"]
        if split not in COUNTS or not isinstance(scene,str) or not re.fullmatch(r"[0-9]{6}",scene):
            raise ValueError("Invalid split or scene identity")
        if (split,scene) in keys:
            raise ValueError("Duplicate official scene identity")
        keys.add((split,scene))
        count[split] += 1
        if not isinstance(row["files"],dict) or set(row["files"]) != set(STEMS):
            raise ValueError("Incomplete or extra stem manifest")
        for stem,item in row["files"].items():
            if item["path"] != f"flac/{split}/{scene}/{stem}.flac" or type(item["bytes"]) is not int or item["bytes"] <= 0 or not isinstance(item["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",item["sha256"]):
                raise ValueError("Invalid stem path, size or hash")
            total_bytes += item["bytes"]
    if dict(count) != COUNTS or manifest.get("compressed_bytes") != total_bytes:
        raise ValueError("Incorrect actual split counts or total bytes")
    primary,secondary,supplements=[manifest.get(k) for k in ("primary_test_scenes","secondary_test_scenes","supplement_test_scenes")]
    if not all(isinstance(v,list) and all(isinstance(x,str) for x in v) for v in (primary,secondary,supplements)):
        raise ValueError("Missing primary/secondary/supplement identities")
    if len(primary)!=30 or len(set(primary))!=30 or len(secondary)!=30 or len(set(secondary))!=30 or len(supplements)!=3 or len(set(supplements))!=3 or set(secondary)&set(supplements) or set(primary)-set(secondary+supplements) or set(supplements)-set(primary) or {x[1] for x in keys if x[0]=="test"}!=set(secondary+supplements):
        raise ValueError("Incorrect prospective test panel identities")


def bound_plan(args, *, observed=None):
    manifest = read_json(args.manifest)
    validate_plan_shape(manifest)
    expected = build_plan(args.netflix_metadata, args.hf_metadata, observed=observed)
    canonical = lambda value: json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)
    if canonical(manifest) != canonical(expected):
        raise ValueError("Manifest does not exactly match independently regenerated pinned panel")
    if sha(args.manifest)!=FROZEN_CANDIDATE_SHA:
        raise ValueError("Manifest bytes differ from exact historical frozen candidate")
    return manifest


def file_rows(manifest):
    for row in manifest["scenes"]:
        for stem, item in row["files"].items():
            yield {"split":row["split"], "scene":row["scene"], "stem":stem, **item}


def select(args):
    observed={}
    payload = build_plan(args.netflix_metadata,args.hf_metadata,observed=observed)
    write_json_new(args.output,payload)
    print("Metadata snapshot provenance:",observed)
    if args.checklist:
        with args.checklist.open("x",encoding="utf-8",newline="") as f:
            w = csv.DictWriter(f, fieldnames=("split","scene","stem","path","bytes","sha256"))
            w.writeheader()
            w.writerows(file_rows(payload))
    print("Metadata-only candidates",COUNTS,"bytes",payload["compressed_bytes"],"no acquisition/rights/training clearance")


def verify_scene(root, record):
    import numpy as np
    pcm, info = {}, {}
    for stem, item in record["files"].items():
        p = local_path(root,item["path"])
        with p.open("rb") as f:
            blob=f.read(item["bytes"]+1)
        if len(blob)!=item["bytes"] or hashlib.sha256(blob).hexdigest()!=item["sha256"]:
            raise ValueError(f"{p}: official compressed digest/size mismatch")
        stream = json.loads(subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","pipe","-select_streams","a:0","-show_entries","stream=codec_name,sample_rate,channels,duration,bits_per_raw_sample","-of","json","-i","pipe:0"],input=blob,timeout=60))["streams"][0]
        if (stream["codec_name"],stream["sample_rate"],stream["channels"],stream["bits_per_raw_sample"]) != ("flac","48000",1,"24") or float(stream["duration"])!=60:
            raise ValueError(f"{p}: format mismatch")
        raw = subprocess.check_output(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","pipe","-i","pipe:0","-f","s32le","-acodec","pcm_s32le","-"],input=blob,timeout=60)
        a = np.frombuffer(raw,dtype="<i4")
        if len(a)!=2880000 or bool(np.any(a & 255)):
            raise ValueError(f"{p}: invalid 24-bit PCM size or precision")
        pcm[stem] = (a >> 8).astype(np.int64)
        info[stem] = {"bytes":item["bytes"],"sha256":item["sha256"],"pcm_sha256":hashlib.sha256(raw).hexdigest(),"frames":len(a)}
    residual = pcm["mixture"]-pcm["speech"]-pcm["music"]-pcm["sfx"]
    fg_residual = pcm["sfx"]-pcm["sfx_fg"]-pcm["sfx_bg"]
    max_mix, max_fx = int(np.max(np.abs(residual))), int(np.max(np.abs(fg_residual)))
    if max_mix>2 or max_fx>1:
        raise ValueError(f"Unaligned/other residual {max_mix}, {max_fx}; review before use")
    # These are measured aggregate foreground-window acoustic energies. They
    # are not isolated event ground truth or proof of tactile perceptibility.
    # A separately locked development baseline supplies quiet/overlap cutoffs.
    windows = []
    for index,event in enumerate(record["fg_events"]):
        start = event["start_sample"]
        end = event["end_sample"]
        if end <= start:
            raise ValueError("Invalid foreground event interval")
        def rms(stem,a=start,b=end):
            values = pcm[stem][a:b].astype(np.float64)/(1<<23)
            return float(np.sqrt(np.mean(values*values)))
        concurrent=[i for i,x in enumerate(record["fg_events"]) if i!=index and x["start_sample"]<end and x["end_sample"]>start]
        # Fixed 20 ms simultaneous acoustic diagnostics; this is not a 20 ms
        # end-to-end latency assumption or exact tactile target. Only complete
        # bins are included; development cutoffs must use this same definition.
        bins=[[rms("sfx_fg",a,a+960),rms("speech",a,a+960),rms("music",a,a+960),rms("sfx_bg",a,a+960)]
              for a in range(start,end-959,960)]
        windows.append({"event":index,"source_id":event["source_id"],"start_sample":start,"end_sample":end,
                        "concurrent_fg_events":concurrent,"individual_fg_attributable":not concurrent,
                        "foreground_rms":rms("sfx_fg"),"speech_rms":rms("speech"),"music_rms":rms("music"),
                        "simultaneous_20ms_rms_bins":bins})
    # Exact metadata occupancy intervals for separately observable nuisance
    # sources; measure actual decrypted local stem energies within each.
    timelines={role:record[role+"_events"] for role in ("speech","music","fg","bg")}
    boundaries=sorted({0,2880000}|{x[k] for events in timelines.values() for x in events for k in ("start_sample","end_sample")})
    occupancy=[]
    for start,end in zip(boundaries,boundaries[1:]):
        if end-start<4800: continue  # preregistered metadata occupancy floor (100ms), not renderer latency.
        active={role:[i for i,x in enumerate(events) if x["start_sample"]<end and x["end_sample"]>start] for role,events in timelines.items()}
        def rms_interval(stem):
            values=pcm[stem][start:end].astype(np.float64)/(1<<23)
            return float(np.sqrt(np.mean(values*values)))
        occupancy.append({"start_sample":start,"end_sample":end,"active":active,"speech_rms":rms_interval("speech"),
                          "music_rms":rms_interval("music"),"foreground_rms":rms_interval("sfx_fg"),"background_rms":rms_interval("sfx_bg")})
    return {"split":record["split"],"scene":record["scene"],"files":info,"max_mix_lsb24":max_mix,"max_fx_lsb24":max_fx,
            "rms_mix_lsb24":float(np.sqrt(np.mean(residual.astype(float)**2))),"foreground_windows":windows,
            "occupancy_windows":occupancy}


def safe_root(path):
    mode=path.lstat()
    if stat.S_ISLNK(mode.st_mode) or getattr(mode,"st_file_attributes",0) & getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0) or not path.is_dir():
        raise ValueError("Local recording root must be a regular directory, not a symlink/reparse point")
    return path.resolve(strict=True)


def local_path(root, official_path):
    # Called only with an independently bound official path, but reject local
    # symlink/reparse traversal and non-regular files as a second boundary.
    p = root
    relative = pathlib.PurePosixPath(official_path).parts
    if len(relative) != 4 or relative[0] != "flac":
        raise ValueError("Invalid official file path")
    for part in relative[1:]:
        if part in ("", ".", "..") or "/" in part or "\\" in part or ":" in part:
            raise ValueError("Unsafe local path component")
        p /= part
        mode = p.lstat()
        if stat.S_ISLNK(mode.st_mode) or getattr(mode,"st_file_attributes",0) & getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0):
            raise ValueError("Local symlink/reparse point rejected")
    if not p.resolve(strict=True).is_relative_to(root) or not p.is_file():
        raise ValueError("Local file not a regular contained recording")
    return p


def status_rows(root, manifest):
    for row in file_rows(manifest):
        status = "verified"
        try:
            p = local_path(root,row["path"])
            if p.stat().st_size != row["bytes"] or sha(p) != row["sha256"]:
                status = "digest_or_size_mismatch"
        except FileNotFoundError:
            status = "missing"
        except (OSError,ValueError):
            status = "unreadable_or_unsafe"
        yield {**row,"status":status}


def validate(args, *, decode=True):
    receipt = {"scope":"technical integrity only; no rights, dataset diversity or training gate certification",
               "revision":REVISION, "technical_integrity_pass":False,
               "manifest_sha256":None,"checked":[],"failed":[]}
    try:
        observed={}
        manifest = bound_plan(args,observed=observed)
        receipt["metadata_snapshot"]=observed
        receipt["manifest_sha256"] = sha(args.manifest)
        receipt["expected_counts"] = COUNTS
        root = safe_root(args.root)
        rows = list(status_rows(root,manifest))
        receipt["files"] = rows
        receipt["verified_files"] = sum(row["status"]=="verified" for row in rows)
        receipt["verified_bytes"] = sum(row["bytes"] for row in rows if row["status"]=="verified")
        receipt["expected_files"] = len(rows)
        receipt["expected_bytes"] = manifest["compressed_bytes"]
        receipt["failed"] = [row for row in rows if row["status"]!="verified"]
        if decode and not receipt["failed"]:
            for row in manifest["scenes"]:
                try:
                    receipt["checked"].append(verify_scene(root,row))
                except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as err:
                    receipt["failed"].append({"split":row["split"],"scene":row["scene"],"error":str(err)})
            receipt["technical_integrity_pass"] = not receipt["failed"] and len(receipt["checked"])==sum(COUNTS.values())
        if not decode:
            receipt["scope"] = "offline size/digest checklist only; no decode or gate certification"
            receipt["checklist_complete"] = not receipt["failed"] and receipt["verified_files"] == receipt["expected_files"]
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as err:
        receipt["failed"].append({"manifest_or_root_error":str(err)})
    write_json_new(args.output,receipt)
    print("Verified files:",receipt.get("verified_files",0),"of",receipt.get("expected_files",sum(COUNTS.values())*len(STEMS)),
          "decoded complete scenes:",len(receipt["checked"]),"failed:",len(receipt["failed"]),
          "technical integrity pass:",receipt["technical_integrity_pass"])
    # Even a complete status/checklist is not a decode gate pass.
    return (not receipt["technical_integrity_pass"] if decode else not receipt.get("checklist_complete",False))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    actions=p.add_subparsers(dest="action",required=True)
    s=actions.add_parser("select")
    s.add_argument("--netflix-metadata",type=pathlib.Path,required=True)
    s.add_argument("--hf-metadata",type=pathlib.Path,required=True)
    s.add_argument("--output",type=pathlib.Path,required=True)
    s.add_argument("--checklist",type=pathlib.Path,help="New CSV with exact official paths, bytes and hashes (no downloads)")
    for action in ("status","validate"):
        v=actions.add_parser(action)
        v.add_argument("--manifest",type=pathlib.Path,required=True)
        v.add_argument("--netflix-metadata",type=pathlib.Path,required=True)
        v.add_argument("--hf-metadata",type=pathlib.Path,required=True)
        v.add_argument("--root",type=pathlib.Path,required=True)
        v.add_argument("--output",type=pathlib.Path,required=True)
    args=p.parse_args()
    if args.action=="select":
        select(args)
    else:
        raise SystemExit(validate(args, decode=args.action=="validate"))
