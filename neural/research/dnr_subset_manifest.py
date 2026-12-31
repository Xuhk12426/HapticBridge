#!/usr/bin/env python3
"""Metadata-only candidate selection + offline validation of locally supplied DnR.
No network access, no audio acquisition, no training authorization implied.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import pathlib
import re
import subprocess
import tarfile

REVISION = "24b089134ed926a364e4d165c47938cc76afbbd1"
META_SHA = "777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05"
COUNTS = {"test": 30, "val": 12, "train": 60}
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


def select(args):
    if sha(args.netflix_metadata) != META_SHA:
        raise ValueError("Incorrect official Netflix metadata archive digest")
    here = pathlib.Path(__file__).resolve().parent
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
            "speech_paths": [], "speech_families": [], "fx_ids": [], "fg_events": [],
            "rights_status": "candidate metadata only; obtain source-rights validation before use",
        }
    meta = json.loads(args.hf_metadata.read_text())
    if meta["sha"] != REVISION:
        raise ValueError("Incorrect HF revision")
    files = {x["rfilename"]:x for x in meta["siblings"] if x["rfilename"].startswith("flac/")}
    with tarfile.open(args.netflix_metadata) as tar:
        for member in tar:
            p = member.name.split("/")
            if len(p)!=5 or p[:2]!=["multi","manifest"] or not member.isfile():
                continue
            row = scenes.get((p[2],p[3]))
            if row is None or p[4] not in ("speech.csv","sfx_fg.csv","sfx_bg.csv"):
                continue
            data = list(csv.DictReader(io.TextIOWrapper(tar.extractfile(member), encoding="utf-8")))
            for event in data:
                path = event["file"]
                if p[4]=="speech.csv":
                    row["speech_paths"].append(path)
                    row["speech_families"].append("/".join(speech_key(path)))
                else:
                    row["fx_ids"].append(pathlib.PurePosixPath(path).stem)
                    if p[4]=="sfx_fg.csv":
                        row["fg_events"].append({k:float(event[k]) for k in ("start_seconds","end_seconds","lufs","submix_lufs")})
    used = set()
    selected = []
    for split, count in COUNTS.items():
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
            best["files"] = {}
            for stem in STEMS:
                path = f"flac/{split}/{best['scene']}/{stem}.flac"
                item = files[path]
                best["files"][stem] = {"path":path,"bytes":item["size"],"sha256":item["lfs"]["sha256"]}
            selected.append(best)
        for r in selected:
            if r["split"]==split:
                used |= keys(r)
    payload = {"scope":"metadata-only candidate plan; known cross-split families disjoint, unidentified families/recording rights and actual quiet-event coverage require independent validation",
               "revision":REVISION,"netflix_metadata_sha256":sha(args.netflix_metadata),
               "hf_metadata_sha256":sha(args.hf_metadata),"counts":COUNTS,"scenes":selected}
    payload["compressed_bytes"] = sum(f["bytes"] for r in selected for f in r["files"].values())
    args.output.write_text(json.dumps(payload,indent=2)+"\n")
    print("Metadata-only candidates",COUNTS,"bytes",payload["compressed_bytes"])


def verify_scene(root, record):
    import numpy as np
    pcm, info = {}, {}
    for stem, item in record["files"].items():
        p = root/item["path"].removeprefix("flac/")
        if p.stat().st_size != item["bytes"] or sha(p) != item["sha256"]:
            raise ValueError(f"{p}: official compressed digest/size mismatch")
        stream = json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","a:0","-show_entries","stream=codec_name,sample_rate,channels,duration,bits_per_raw_sample","-of","json",str(p)]))["streams"][0]
        if (stream["codec_name"],stream["sample_rate"],stream["channels"],stream["bits_per_raw_sample"]) != ("flac","48000",1,"24") or float(stream["duration"])!=60:
            raise ValueError(f"{p}: format mismatch")
        raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(p),"-f","s32le","-acodec","pcm_s32le","-"])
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
    return {"split":record["split"],"scene":record["scene"],"files":info,"max_mix_lsb24":max_mix,"max_fx_lsb24":max_fx,"rms_mix_lsb24":float(np.sqrt(np.mean(residual.astype(float)**2)))}


def validate(args):
    manifest = json.loads(args.manifest.read_text())
    if manifest["revision"] != REVISION:
        raise ValueError("Incorrect revision")
    checked, failed = [], []
    for r in manifest["scenes"]:
        try:
            if set(r["files"])!=set(STEMS):
                raise ValueError("Incomplete stem manifest")
            for stem, item in r["files"].items():
                if item["path"] != f"flac/{r['split']}/{r['scene']}/{stem}.flac" or not re.fullmatch(r"\d{6}",r["scene"]) or r["split"] not in COUNTS:
                    raise ValueError("Invalid scene path")
            checked.append(verify_scene(args.root,r))
        except (OSError,ValueError,subprocess.CalledProcessError) as err:
            failed.append({"split":r["split"],"scene":r["scene"],"error":str(err)})
    args.output.write_text(json.dumps({"scope":"technical integrity only; no rights, dataset diversity or training gate certification","revision":REVISION,"checked":checked,"failed":failed},indent=2)+"\n")
    print("Complete scenes:",len(checked),"failed or missing:",len(failed))
    return bool(failed)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    actions=p.add_subparsers(dest="action",required=True)
    s=actions.add_parser("select")
    s.add_argument("--netflix-metadata",type=pathlib.Path,required=True)
    s.add_argument("--hf-metadata",type=pathlib.Path,required=True)
    s.add_argument("--output",type=pathlib.Path,required=True)
    v=actions.add_parser("validate")
    v.add_argument("--manifest",type=pathlib.Path,required=True)
    v.add_argument("--root",type=pathlib.Path,required=True)
    v.add_argument("--output",type=pathlib.Path,required=True)
    args=p.parse_args()
    if args.action=="select":
        select(args)
    else:
        raise SystemExit(validate(args))
