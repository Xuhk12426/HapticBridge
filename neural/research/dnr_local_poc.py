#!/usr/bin/env python3
"""User-run offline DnR validation and conditional, bounded Stage-2 separation POC.

No network acquisition, no weight installation, no production training or
activation. A real technical receipt is necessary, never sufficient.
"""
import argparse
from collections import defaultdict
import csv
import json
import math
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import time
from types import SimpleNamespace

import dnr_subset_manifest as subset
from dnr_license_guard import guard
import prototype_storage as storage


SCOPE = "representative prototype only (no production)"
GATE_VERSION = 2
SOURCE_KEYS = ("music_ids","music_artists","music_albums","speech_families","speech_paths","fx_ids")


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def components(rows, keys):
    """Connected recording-family graph; overlap is not independent replication."""
    parent = list(range(len(rows)))
    seen = {}
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i,row in enumerate(rows):
        for kind,key in keys(row):
            if (kind,key) in seen:
                parent[find(i)] = find(seen[kind,key])
            else:
                seen[kind,key] = i
    return len({find(i) for i in range(len(rows))})


def canonical_recording_families(resolved):
    """Collapse transitive reviewed recording/near-duplicate aliases, not scene IDs."""
    parent={identity:identity for identity in resolved}
    def find(identity):
        while parent[identity]!=identity:
            parent[identity]=parent[parent[identity]]
            identity=parent[identity]
        return identity
    seen={}
    for identity in sorted(resolved):
        for key in sorted(resolved[identity]):
            if not key.startswith(("recording:","near_duplicate:")): continue
            if key in seen:
                a,b=find(identity),find(seen[key])
                parent[max(a,b)]=min(a,b)
            else:seen[key]=identity
    return {identity:find(identity) for identity in sorted(resolved)}


def known_keys(row):
    return {(key, value) for key in SOURCE_KEYS for value in row[key]}


def fg_keys(row):
    return {("fg", value) for value in row["fx_roles"]["sfx_fg"]}


def reference_file(directory, record):
    """Only local reviewer evidence, never download or execute an evidence URL."""
    if not isinstance(record,dict) or set(record)!={"path","sha256"}:
        raise ValueError("Evidence reference must name a local file and exact SHA256")
    raw = record["path"]
    if not isinstance(raw,str) or "\\" in raw or ":" in raw:
        raise ValueError("Evidence reference must be relative")
    rel = pathlib.PurePosixPath(raw)
    if rel.is_absolute() or any(p in ("..",".","") for p in rel.parts) or not rel.parts:
        raise ValueError("Unsafe evidence path")
    p = directory
    for part in rel.parts:
        p /= part
        mode=p.lstat()
        if stat.S_ISLNK(mode.st_mode) or getattr(mode,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0):
            raise ValueError("Evidence symlink/reparse point rejected")
    resolved = p.resolve(strict=True)
    if not resolved.is_relative_to(directory) or not resolved.is_file() or p.is_symlink():
        raise ValueError("Evidence file escapes authorized review directory")
    if not re.fullmatch(r"[0-9a-f]{64}",record["sha256"]) or subset.sha(resolved)!=record["sha256"]:
        raise ValueError("Evidence artifact digest mismatch")
    return resolved


def evidence_record(directory, reference, manifest_sha):
    path = reference_file(directory, reference)
    record = subset.read_json(path)
    if record["manifest_sha256"]!=manifest_sha:
        raise ValueError("Review artifact is not bound to this candidate manifest")
    return record,path.parent


def rights_check(review, directory, manifest):
    """Reuse the existing per-recording and underlying-content rights guard."""
    refs = review["documentary_evidence"]
    if not refs:
        raise ValueError("No rights documentary evidence")
    for ref in refs.values():
        reference_file(directory,ref)
    def license_record(value):
        result = guard.License(**value)
        if result.evidence_ref not in refs:
            raise ValueError("Unbound source/license documentary evidence")
        return result
    registry = []
    for source in review["sources"]:
        source = dict(source)
        source["roles"] = frozenset(source["roles"])
        source["aliases"] = tuple(source.get("aliases",()))
        source["recording"] = license_record(source["recording"])
        source["content"] = license_record(source["content"])
        if source["review_ref"] not in refs:
            raise ValueError("Unbound underlying recording/ML review")
        registry.append(guard.Source(**source))
    provenance = dict(review["provenance"])
    provenance["code_license"] = license_record(provenance["code_license"])
    provenance["dataset_license"] = license_record(provenance["dataset_license"])
    provenance = guard.Provenance(**provenance)
    events = []
    for row in manifest["scenes"]:
        events += [guard.Event("music","fma:"+x) for x in row["music_ids"]]
        events += [guard.Event("speech","speech:"+x) for x in row["speech_paths"]]
        for role,identities in row["fx_roles"].items():
            events += [guard.Event(role,"fsd:"+x) for x in identities]
    sources = guard.build_registry(registry)
    decision = guard.preflight(events,sources,provenance,guard.Policy.MIXTURE_BY_SA_4)
    if not decision.legal_candidate:
        raise ValueError("Source rights guard rejected: "+"; ".join(decision.reasons[:8]))
    # Check independently reviewed recording families across official splits,
    # including aliases beyond the known publisher metadata keys.
    families = defaultdict(set)
    independently_reviewed_keys=review["independent_family_keys"]
    resolved={}
    for event in events:
        identity=event.source_id
        if identity in resolved: continue
        record=independently_reviewed_keys[identity]
        if record["evidence_ref"] not in refs: raise ValueError("Unbound independent source-family evidence")
        keys=record["keys"]
        if not isinstance(keys,list) or not keys or any(not isinstance(k,str) or not k.strip() for k in keys):
            raise ValueError("Missing independent source-family keys")
        prefixes={k.split(":",1)[0] for k in keys if ":" in k and k.split(":",1)[1].strip()}
        necessary={"recording","near_duplicate"} | ({"artist","album"} if identity.startswith("fma:") else {"speaker"} if identity.startswith("speech:") else set())
        if not necessary<=prefixes:
            raise ValueError("Recording/speaker/artist/album/near-duplicate evidence incomplete")
        resolved[identity]=set(keys)|{"recording:"+sources[identity].recording_family}
    for row in manifest["scenes"]:
        ids = ["fma:"+x for x in row["music_ids"]] + ["speech:"+x for x in row["speech_paths"]] + ["fsd:"+x for x in row["fx_ids"]]
        families[row["split"]].update(set().union(*(resolved[x] for x in ids)))
    canonical_families=canonical_recording_families(resolved)
    primary_seen=set()
    primary_canonical=set()
    for row in manifest["scenes"]:
        if row["split"]=="test" and row["scene"] in manifest["primary_test_scenes"]:
            current=set().union(*(resolved["fsd:"+x] for x in row["fx_roles"]["sfx_fg"]))
            if current&primary_seen: raise ValueError("Independently reviewed primary physical foreground families overlap")
            primary_seen |= current
            canonical_current={canonical_families["fsd:"+x] for x in row["fx_roles"]["sfx_fg"]}
            if canonical_current&primary_canonical: raise ValueError("Transitive reviewed primary foreground families overlap")
            primary_canonical |= canonical_current
    splits = list(families)
    if any(families[a]&families[b] for i,a in enumerate(splits) for b in splits[i+1:]):
        raise ValueError("Independently reviewed recording families overlap across official splits")
    physical={x:canonical_families["fsd:"+x] for row in manifest["scenes"] for x in row["fx_roles"]["sfx_fg"]}
    speakers={}
    music_artists={}
    music_recordings={}
    for row in manifest["scenes"]:
        for x in row["speech_paths"]:
            role={k for k in resolved["speech:"+x] if k.startswith("speaker:")}
            if len(role)!=1: raise ValueError("Independent canonical speaker family unresolved")
            speakers[x]=next(iter(role))
        for x in row["music_ids"]:
            role={k for k in resolved["fma:"+x] if k.startswith("artist:")}
            if len(role)!=1: raise ValueError("Independent canonical artist family unresolved")
            music_artists[x]=next(iter(role));music_recordings[x]=canonical_families["fma:"+x]
    return {"source_records":len(registry),"events_checked":len(events),
            "families_by_split":{k:len(v) for k,v in families.items()},
            "reviewed_foreground_families":physical,"reviewed_speakers":speakers,
            "reviewed_music_artists":music_artists,"reviewed_music_recordings":music_recordings,
            "legal_candidate_only":True,"model_distribution_reviewed":decision.model_distribution_reviewed}


def validate_integrity(manifest, receipt, manifest_path, root, *, recompute=True):
    if receipt.get("technical_integrity_pass") is not True or receipt.get("failed") or receipt.get("revision")!=subset.REVISION or receipt.get("manifest_sha256")!=subset.sha(manifest_path):
        raise ValueError("Missing full actual technical integrity receipt for exact plan")
    expected = list(subset.file_rows(manifest))
    if receipt.get("expected_counts") != subset.COUNTS or receipt.get("expected_files")!=len(expected) or receipt.get("verified_files")!=len(expected) or receipt.get("expected_bytes")!=manifest["compressed_bytes"] or receipt.get("verified_bytes")!=manifest["compressed_bytes"]:
        raise ValueError("Integrity receipt incomplete")
    if receipt.get("files") != [{**item,"status":"verified"} for item in expected]:
        raise ValueError("Integrity file evidence differs from exact official manifest")
    checked = receipt.get("checked")
    if not isinstance(checked,list) or len(checked)!=len(manifest["scenes"]):
        raise ValueError("Missing actual complete scene decode evidence")
    by_scene = {}
    for actual,planned in zip(checked,manifest["scenes"]):
        key = (actual["split"],actual["scene"])
        if key != (planned["split"],planned["scene"]) or key in by_scene:
            raise ValueError("Integrity scene identity mismatch")
        if set(actual["files"])!=set(subset.STEMS) or not (0<=actual["max_mix_lsb24"]<=2 and 0<=actual["max_fx_lsb24"]<=1):
            raise ValueError("Invalid stem/alignment integrity evidence")
        for stem,item in planned["files"].items():
            found = actual["files"][stem]
            if found["sha256"]!=item["sha256"] or found["bytes"]!=item["bytes"] or found["frames"]!=2880000 or not re.fullmatch(r"[0-9a-f]{64}",found["pcm_sha256"]):
                raise ValueError("Invalid decoded stem identity")
        windows = actual["foreground_windows"]
        if len(windows)!=len(planned["fg_events"]):
            raise ValueError("Foreground-window evidence incomplete")
        for index,(window,event) in enumerate(zip(windows,planned["fg_events"])):
            start=event["start_sample"]; end=event["end_sample"]
            concurrent=[i for i,x in enumerate(planned["fg_events"]) if i!=index and x["start_sample"]<end and x["end_sample"]>start]
            if window["event"]!=index or window["source_id"]!=event["source_id"] or window["start_sample"]!=start or window["end_sample"]!=end or window["concurrent_fg_events"]!=concurrent or window["individual_fg_attributable"] is not (not concurrent):
                raise ValueError("Foreground-window source/identity/timing mismatch")
            def valid_energy(v): return type(v) in (int,float) and math.isfinite(v) and 0<=v<=1
            if any(not valid_energy(window[k]) for k in ("foreground_rms","speech_rms","music_rms")):
                raise ValueError("Invalid measured foreground-window energy")
            bins=window["simultaneous_20ms_rms_bins"]
            if len(bins)!=(end-start)//960 or any(len(b)!=4 or not all(valid_energy(v) for v in b) for b in bins):
                raise ValueError("Missing or invalid simultaneous acoustic energy evidence")
        timelines={role:planned[role+"_events"] for role in ("speech","music","fg","bg")}
        boundaries=sorted({0,2880000}|{x[k] for events in timelines.values() for x in events for k in ("start_sample","end_sample")})
        intervals=[(a,b) for a,b in zip(boundaries,boundaries[1:]) if b-a>=4800]
        occupancy=actual["occupancy_windows"]
        if len(occupancy)!=len(intervals): raise ValueError("Missing actual role occupancy measurement")
        for interval,(a,b) in zip(occupancy,intervals):
            active={role:[i for i,x in enumerate(events) if x["start_sample"]<b and x["end_sample"]>a] for role,events in timelines.items()}
            if interval["start_sample"]!=a or interval["end_sample"]!=b or interval["active"]!=active or any(not valid_energy(interval[k]) for k in ("speech_rms","music_rms","foreground_rms","background_rms")):
                raise ValueError("Role occupancy measurement identity mismatch")
        # The trainer's independent gate check recomputes all measurements
        # from identical hashed source bytes, not a self-attested JSON receipt.
        # The launcher may reuse only its own just-produced exact receipt
        # in the same invocation; it is always rechecked by the trainer.
        if recompute and canonical(subset.verify_scene(root,planned))!=canonical(actual):
            raise ValueError("Actual decoded/waveform-window receipt mismatch")
        by_scene[key]=actual
    if not recompute and any(item["status"]!="verified" for item in subset.status_rows(root,manifest)):
        raise ValueError("Local official recordings missing, changed or unsafe")
    return by_scene


def quiet_coverage(review,directory,manifest,checked,rights):
    """Use frozen, independent development-derived cutoffs, never tune on test."""
    baseline=subset.read_json(reference_file(directory,review["development_baseline_receipt"]))
    if baseline.get("manifest_sha256")!=review["manifest_sha256"] or baseline.get("calibration_split")!="val" or baseline.get("cutoffs")!=review["cutoffs"] or baseline.get("window_ms")!=20 or not baseline.get("actual_renderer_receipt"):
        raise ValueError("Development baseline receipt does not bind the exact cutoff and actual renderer evidence")
    renderer=subset.read_json(reference_file(directory,baseline["actual_renderer_receipt"]))
    if renderer.get("manifest_sha256")!=review["manifest_sha256"] or renderer.get("split")!="val" or not re.fullmatch(r"[0-9a-f]{40}",renderer.get("renderer_commit","")) or not renderer.get("command") or not renderer.get("measured_validation_events"):
        raise ValueError("Actual development renderer evidence missing exact source, command and measured validation events")
    if review["calibration_split"]!="val" or review["window_ms"]!=20 or not review["threshold_rationale"].strip():
        raise ValueError("Quiet/overlap cutoff not locked from development baseline")
    cut = review["cutoffs"]
    def finite(k):
        value=cut[k]
        if type(value) not in (int,float) or not math.isfinite(value): raise ValueError("Invalid quiet cutoff")
        return value
    fg_min, nuisance_min, quiet_db, bg_max = finite("min_foreground_rms"),finite("min_nuisance_rms"),finite("max_foreground_to_nuisance_db"),finite("max_background_rms")
    if not 0<fg_min<=1 or not 0<nuisance_min<=1 or not 0<=bg_max<fg_min or quiet_db>=0:
        raise ValueError("Inconsistent independently measured quiet/overlap/background cutoffs")
    primary=set(manifest["primary_test_scenes"])
    groups={key:set() for key in ("unseen_physical","unseen_dialogue","unseen_music","dialogue_only_no_fx",
                "music_only_no_fx","dialogue_only_overlap","music_only_overlap","joint_overlap","quiet",
                "quiet_dialogue_overlap","quiet_music_overlap","quiet_joint_overlap")}
    scene_groups={key:set() for key in groups}
    def observe(key,family,scene): groups[key].add(family); scene_groups[key].add(scene)
    source_rows={r["scene"]:r for r in manifest["scenes"] if r["split"]=="test"}
    actual_speakers=set(); actual_music_tracks=set(); actual_music_artists=set()
    quiet_joint_speakers=set();quiet_joint_tracks=set();quiet_joint_artists=set()
    for scene in primary:
        planned=source_rows[scene]
        for win in checked["test",scene]["occupancy_windows"]:
            active=win["active"]
            if len(active["speech"])==1 and win["speech_rms"]>=nuisance_min:
                identity=planned["speech_events"][active["speech"][0]]["source_id"]
                speaker=rights["reviewed_speakers"][identity]
                observe("unseen_dialogue",speaker,scene); actual_speakers.add(speaker)
                if not active["music"] and not active["fg"] and not active["bg"] and win["music_rms"]<nuisance_min and win["foreground_rms"]<fg_min and win["background_rms"]<=bg_max:
                    observe("dialogue_only_no_fx",speaker,scene)
            if len(active["music"])==1 and win["music_rms"]>=nuisance_min:
                identity=planned["music_events"][active["music"][0]]["source_id"]
                observed_artist=rights["reviewed_music_artists"][identity]
                observe("unseen_music",observed_artist,scene)
                actual_music_tracks.add(rights["reviewed_music_recordings"][identity]); actual_music_artists.add(observed_artist)
                if not active["speech"] and not active["fg"] and not active["bg"] and win["speech_rms"]<nuisance_min and win["foreground_rms"]<fg_min and win["background_rms"]<=bg_max:
                    observe("music_only_no_fx",observed_artist,scene)
        for win in checked["test",scene]["foreground_windows"]:
            # No event attribution from concurrent foreground mixtures.
            if win["individual_fg_attributable"] is not True: continue
            family=rights["reviewed_foreground_families"][win["source_id"]]
            for index,(fg,dx,mx,bg) in enumerate(win["simultaneous_20ms_rms_bins"]):
                a=win["start_sample"]+index*960; b=a+960
                speech_active=[e for e in planned["speech_events"] if e["start_sample"]<b and e["end_sample"]>a]
                music_active=[e for e in planned["music_events"] if e["start_sample"]<b and e["end_sample"]>a]
                dx_on,mx_on=dx>=nuisance_min and bool(speech_active),mx>=nuisance_min and bool(music_active)
                if fg<fg_min or bg>bg_max: continue
                observe("unseen_physical",family,scene)
                if dx_on and not mx_on: observe("dialogue_only_overlap",family,scene)
                if mx_on and not dx_on: observe("music_only_overlap",family,scene)
                if dx_on and mx_on: observe("joint_overlap",family,scene)
                if (dx_on or mx_on) and 20*math.log10(fg/math.hypot(dx,mx))<=quiet_db:
                    observe("quiet",family,scene)
                    if dx_on and not mx_on: observe("quiet_dialogue_overlap",family,scene)
                    if mx_on and not dx_on: observe("quiet_music_overlap",family,scene)
                    if dx_on and mx_on:
                        observe("quiet_joint_overlap",family,scene)
                        # For nuisance-family claims require both single sources
                        # to span the entire measured 20ms bin. The foreground
                        # count itself remains valid for general joint overlap.
                        if len(speech_active)==len(music_active)==1 and all(e["start_sample"]<=a and e["end_sample"]>=b for e in (speech_active[0],music_active[0])):
                            speech_id=speech_active[0]["source_id"];music_id=music_active[0]["source_id"]
                            quiet_joint_speakers.add(rights["reviewed_speakers"][speech_id])
                            quiet_joint_tracks.add(rights["reviewed_music_recordings"][music_id])
                            quiet_joint_artists.add(rights["reviewed_music_artists"][music_id])
    minima=review["minimum_role_families"]
    # 30 independently reviewed physical foreground recording-family groups,
    # including genuine measured quiet-under-both, not all 30 scenes or
    # assumed IID windows. Other role coverage is independently preregistered.
    if set(minima)!=set(groups) or any(type(v)is not int or v<=0 for v in minima.values()) or any(minima[k]<30 for k in ("quiet","quiet_joint_overlap","unseen_physical")):
        raise ValueError("Missing/relaxed predeclared physical, quiet-under-both, single nuisance or overlap family minima")
    result={k:len(v) for k,v in groups.items()}
    if any(result[k]<minima[k] for k in groups):
        raise ValueError(f"Measured isolated-foreground/nuisance role-family coverage insufficient: {result} vs {minima}; scenes { {k:len(v) for k,v in scene_groups.items()} }")
    nuisance_families={"speech_reviewed_families":len(actual_speakers),"music_recording_families":len(actual_music_tracks),"music_artist_families":len(actual_music_artists),
                       "quiet_joint_speech_reviewed_families":len(quiet_joint_speakers),
                       "quiet_joint_music_recording_families":len(quiet_joint_tracks),
                       "quiet_joint_music_artist_families":len(quiet_joint_artists)}
    declared=review["minimum_nuisance_families"]
    if set(declared)!=set(nuisance_families) or any(type(v)is not int or v<=0 for v in declared.values()) or any(nuisance_families[k]<v for k,v in declared.items()) or not review["coverage_rationale"].strip():
        raise ValueError(f"Separate unseen nuisance family coverage insufficient: {nuisance_families}")
    return {"measured_role_families":result,"scene_counts":{k:len(v) for k,v in scene_groups.items()},"minima":minima,"cutoffs":cut,"window_ms":20,
            "measured_single_source_nuisance_reviewed_families":nuisance_families,"minimum_nuisance_families":declared,
            "scope":"actual same-window measured single foreground with bounded background under separate unseen nuisance stems; no IID scene or tactile ground truth claim"}


def stereo_check(review,directory):
    """Verify exact independently authorized stereo source data and alignment."""
    import numpy as np
    refs=review["documentary_evidence"]
    if not refs: raise ValueError("No stereo rights/source review evidence")
    for ref in refs.values(): reference_file(directory,ref)
    rows=review["recordings"]
    if not isinstance(rows,list) or not rows:
        raise ValueError("No actual independent stereo reference recordings")
    families=set(); split_families=defaultdict(set)
    measured=[]
    for row in rows:
        if row["kind"]!="genuine_stereo" or row["rights_evidence_ref"] not in refs or row["context_evidence_ref"] not in refs or row["split"] not in ("val","test"):
            raise ValueError("Stereo reference lacks genuine provenance, rights or separate held-out context")
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in ("recording_license","underlying_content_license","training_rights_basis","spatial_reference_description")):
            raise ValueError("Stereo source-specific recording/content/training rights or spatial evidence unresolved")
        family=row["recording_family"]
        if not isinstance(family,str) or not family.strip() or family in families:
            raise ValueError("Stereo recording-family evidence ambiguous/repeated")
        families.add(family); split_families[row["split"]].add(family)
        if set(row["files"])!={"mixture","speech","music","sfx"}:
            raise ValueError("Stereo reference must include aligned separated sources")
        frames=[]; signals={}; precisions=[]
        for role,record in row["files"].items():
            path=reference_file(directory,record)
            # Bounded local reference clip decode from the exact independently
            # hash-verified bytes; no file/network protocol inside decoders.
            if path.stat().st_size>128*1024*1024: raise ValueError("Stereo reference clip exceeds bounded private validation size")
            blob=path.read_bytes()
            if __import__("hashlib").sha256(blob).hexdigest()!=record["sha256"]:
                raise ValueError("Stereo file changed during validation")
            stream=json.loads(subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","pipe","-select_streams","a:0","-show_entries","stream=sample_rate,channels,duration_ts,time_base,bits_per_raw_sample,bits_per_sample","-of","json","-i","pipe:0"],input=blob,timeout=60))["streams"][0]
            if (int(stream["channels"]),int(stream["sample_rate"]),stream["time_base"])!=(2,48000,"1/48000"):
                raise ValueError("Stereo reference format/clock mismatch")
            count=int(stream["duration_ts"]);frames.append(count)
            bits=int(stream.get("bits_per_raw_sample") or stream.get("bits_per_sample") or 0)
            if bits not in (16,24,32) or count<=0 or count>120*48000:
                raise ValueError("Use bounded, precision-declared 48k stereo reference clips up to 120 seconds")
            precisions.append(bits)
            decoded=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","pipe","-i","pipe:0","-f","s32le","-acodec","pcm_s32le","-"],input=blob,timeout=60)
            samples=np.frombuffer(decoded,dtype="<i4")
            if len(samples)!=2*count: raise ValueError("Stereo decoded frame count mismatch")
            signals[role]=samples.reshape(-1,2).astype(np.int64)
        if len(set(frames))!=1: raise ValueError("Stereo reference frame alignment mismatch")
        sfx=signals["sfx"]; mix=signals["mixture"]
        if not np.any(sfx[:,0]!=sfx[:,1]) or not np.any(mix[:,0]!=mix[:,1]):
            raise ValueError("Duplicated mono is not independent stereo evidence")
        maximum=int(np.max(np.abs(mix-signals["speech"]-signals["music"]-sfx)))
        quantization_bound=2*(1<<(32-min(precisions)))
        if maximum>quantization_bound:
            raise ValueError("Stereo clean sources do not reconstruct actual aligned mixture within two source LSB")
        measured.append({"family":family,"split":row["split"],"frames":frames[0],"max_mix_residual_pcm32":maximum,
                         "quantization_bound_pcm32":quantization_bound,"effect_l_r_distinct":True})
    if not split_families["val"] or not split_families["test"]:
        raise ValueError("Separate stereo development/test evidence required")
    return {"recording_families":len(families),"splits":{k:len(v) for k,v in split_families.items()},
            "actual_decoded":measured,"scope":"actual local stereo file hashes, channel distinction, aligned source reconstruction plus independent rights and spatial context review"}


def evaluate_gate(manifest_path,integrity_path,review_evidence_path,netflix_metadata_path,hf_metadata_path,root,*,_just_validated=False):
    args=SimpleNamespace(manifest=manifest_path,netflix_metadata=netflix_metadata_path,hf_metadata=hf_metadata_path)
    manifest=subset.bound_plan(args)
    manifest_hash=subset.sha(manifest_path)
    receipt_hash=subset.sha(integrity_path)
    result={"gate_schema_version":GATE_VERSION,"scope":SCOPE,"manifest_sha256":manifest_hash,
            "integrity_sha256":receipt_hash,"review_evidence_sha256":None,
            "primary_test_scenes":manifest["primary_test_scenes"],"counts":subset.COUNTS,"checks":{},"gate_pass":False}
    def check(name,fn):
        try:
            detail=fn()
            result["checks"][name]={"pass":True,"detail":detail}
            return detail
        except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as err:
            result["checks"][name]={"pass":False,"detail":str(err)}
            return None
    rows=manifest["scenes"]
    split_rows={s:[r for r in rows if r["split"]==s] for s in subset.COUNTS}
    def family_check():
        combined={s:components(rs,known_keys) for s,rs in split_rows.items()}
        known={s:set().union(*(known_keys(r) for r in rs)) for s,rs in split_rows.items()}
        if any(known[a]&known[b] for i,a in enumerate(known) for b in list(known)[i+1:]):
            raise ValueError("Known source-family keys overlap across splits")
        primary=[r for r in split_rows["test"] if r["scene"] in result["primary_test_scenes"]]
        fg=components(primary,fg_keys)
        if fg<30 or len(primary)!=len(result["primary_test_scenes"]):
            raise ValueError(f"Prospective primary physical foreground clusters insufficient: {fg}")
        return {"known_cross_split_disjoint":True,"combined_within_split_components":combined,
                "primary_fg_components":fg,"primary_note":"shared nuisance does not establish independent all-source repetitions"}
    check("frozen_family_plan",family_check)
    checked=check("technical_integrity",lambda:validate_integrity(manifest,subset.read_json(integrity_path),manifest_path,subset.safe_root(root),recompute=not _just_validated))
    if checked is not None:
        # Avoid writing giant duplicate receipt to gate output.
        result["checks"]["technical_integrity"]["detail"]={"decoded_scenes":len(checked)}
    def review_check():
        if review_evidence_path is None:
            raise ValueError("No independent representative source/rights/quiet/stereo review supplied")
        result["review_evidence_sha256"]=subset.sha(review_evidence_path)
        review=subset.read_json(review_evidence_path)
        if review["scope"]!=SCOPE or review["manifest_sha256"]!=manifest_hash or not review["reviewer"].strip() or not review["review_reference"].strip():
            raise ValueError("Independent review not bound to exact prototype panel")
        directory=review_evidence_path.resolve(strict=True).parent
        # Each independent evidence artifact is byte-bound and local.
        if set(review["artifacts"])!={"rights","quiet_overlap","stereo"}:
            raise ValueError("Missing required independent review artifacts")
        return {name:evidence_record(directory,ref,manifest_hash) for name,ref in review["artifacts"].items()}
    evidence=check("independent_review",review_check)
    if evidence is not None:
        result["checks"]["independent_review"]["detail"]={"artifact_categories":sorted(evidence)}
        rights=check("source_rights_and_families",lambda:rights_check(*evidence["rights"],manifest))
        check("stereo_evidence",lambda:stereo_check(*evidence["stereo"]))
        if checked is not None and rights is not None:
            check("quiet_overlap_coverage",lambda:quiet_coverage(*evidence["quiet_overlap"],manifest,checked,rights))
        else:
            result["checks"]["quiet_overlap_coverage"]={"pass":False,"detail":"Actual complete decode and independently reviewed rights/families are required first"}
    else:
        for key in ("source_rights_and_families","quiet_overlap_coverage","stereo_evidence"):
            result["checks"][key]={"pass":False,"detail":"Independent evidence absent"}
    result["gate_pass"]=all(check["pass"] for check in result["checks"].values())
    return result,manifest


def require_gate(manifest_path, integrity_path, gate_path, review_evidence_path, netflix_metadata_path, hf_metadata_path, root):
    actual,manifest=evaluate_gate(manifest_path,integrity_path,review_evidence_path,netflix_metadata_path,hf_metadata_path,root)
    supplied=subset.read_json(gate_path)
    if canonical(supplied)!=canonical(actual) or not actual["gate_pass"]:
        failed=[key for key,value in actual["checks"].items() if not value["pass"]]
        raise ValueError("Representative gate not valid; no prototype training. Blocked: "+", ".join(failed))
    return manifest


def run_paths(workdir, resume_run=None):
    """Only the existing exact private run can resume; never retest a completed panel."""
    if resume_run is not None:
        match=re.fullmatch(r"prototype-([0-9]+)",resume_run)
        if not match: raise ValueError("Resume requires exact printed prototype-<id>")
        stem=match.group(1);output=workdir/resume_run
        subset.safe_root(output)
        if (output/"result.json").exists(): raise ValueError("Result already frozen; do not rerun heldout")
        if not (output/"run.json").is_file(): raise ValueError("Exact trainer run configuration unavailable")
        return workdir/("integrity-"+stem+".json"),workdir/("gate-"+stem+".json"),output
    if any(workdir.glob("prototype-*")):
        raise ValueError("Existing private prototype run: resume its exact ID, do not start another frozen-panel trial")
    stem=str(time.time_ns())
    return workdir/("integrity-"+stem+".json"),workdir/("gate-"+stem+".json"),workdir/("prototype-"+stem)


def storage_preflight(workdir,root,review_path,manifest,policy=storage.LOCAL,output=None,
                      models=("cascade","direct","complex"),rendered=True,owned_path=None):
    """Bound the exact selected files and private outputs; never copy data."""
    workdir=subset.safe_root(workdir);root=subset.safe_root(root)
    owned=workdir if owned_path is None else pathlib.Path(owned_path).absolute()
    if owned.is_relative_to(root) or root.is_relative_to(owned):
        raise ValueError("Use separate recording and private output directories")
    if policy == storage.CLOUD and workdir.stat().st_dev != root.stat().st_dev:
        raise ValueError("Cloud POC data and output must share one measured volume")
    if output is not None and not pathlib.Path(output).absolute().is_relative_to(owned):
        raise ValueError("Resume output is outside the exact owned run")
    # Existing owned bytes are included in the allocation. On exact resume,
    # only canonical full-sized streams are credited against remaining bytes.
    scenes=[r["scene"] for r in manifest["scenes"] if r["split"]=="test"]
    if len(scenes)!=manifest["counts"]["test"]:
        raise ValueError("Expected output estimate disagrees with scene count")
    estimated=storage.remaining_output_bytes(output,scenes,models,rendered)
    existing=storage.regular_bytes(owned)
    # Local stereo review files remain separately owned and aren't copied.
    review_bytes=0
    if review_path is not None:
        review=subset.read_json(review_path)
        stereo,directory=evidence_record(review_path.resolve().parent,review["artifacts"]["stereo"],str(review["manifest_sha256"]))
        refs={reference_file(directory,v) for row in stereo["recordings"] for v in row["files"].values()}
        review_bytes=sum(p.stat().st_size for p in refs if not p.is_relative_to(owned) and not p.is_relative_to(root))
    limits=storage.volume_check(workdir,policy,manifest["compressed_bytes"]+existing+review_bytes,estimated)
    return {"selected_compressed_bytes":manifest["compressed_bytes"],"private_existing_bytes":existing,
            "review_stereo_bytes":review_bytes,"output_estimate_bytes":estimated,**limits}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workdir",type=pathlib.Path,required=True,help="New or existing private run directory; never a Git checkout")
    p.add_argument("--root",type=pathlib.Path,required=True,help="Authorized local recording root containing train/val/test")
    p.add_argument("--netflix-metadata",type=pathlib.Path,required=True)
    p.add_argument("--hf-metadata",type=pathlib.Path,required=True)
    p.add_argument("--review-evidence",type=pathlib.Path)
    p.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    p.add_argument("--storage-policy",choices=storage.POLICIES,default=storage.LOCAL,help="Explicit cloud-poc for a measured small cloud research volume; local 200 GB/25 GB remains default")
    p.add_argument("--renderer-dll",type=pathlib.Path,help="Exact-source built NeuralLab DLL; required before any prototype launch")
    p.add_argument("--renderer-profile",type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[2]/"tests/NeuralLab/static.json")
    p.add_argument("--dotnet",default="dotnet")
    p.add_argument("--plan-only",action="store_true",help="Build/check exact metadata and print official owner-run instructions; do not decode or launch")
    p.add_argument("--validate-only",action="store_true",help="Validate exact local evidence and write gate receipt, without training")
    p.add_argument("--resume-run",help="Resume exact printed prototype-<id>, including original integrity/gate receipts; no new heldout attempt")
    args=p.parse_args()
    if args.resume_run is not None and (args.plan_only or args.validate_only): p.error("--resume-run is for a previously started bounded prototype only")
    args.workdir.mkdir(parents=True,exist_ok=True)
    args.workdir=subset.safe_root(args.workdir)
    manifest_path=args.workdir/"candidate.json"
    checklist=args.workdir/"official-files.csv"
    if not manifest_path.exists():
        subset.select(SimpleNamespace(netflix_metadata=args.netflix_metadata,hf_metadata=args.hf_metadata,output=manifest_path,checklist=checklist))
    manifest=subset.bound_plan(SimpleNamespace(manifest=manifest_path,netflix_metadata=args.netflix_metadata,hf_metadata=args.hf_metadata))
    if not checklist.exists():
        with checklist.open("x",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=("split","scene","stem","path","bytes","sha256"));w.writeheader();w.writerows(subset.file_rows(manifest))
    # This is an instruction for the owner to supply independently authorized
    # local files. The agent never invokes HF CLI or any download action.
    def quote(s): return "'"+str(s).replace("'","''")+"'"
    root_parent=args.root.resolve().parent if args.root.name=="flac" else args.root.resolve()
    patterns=[f"flac/{r['split']}/{r['scene']}/*.flac" for r in manifest["scenes"]]
    print("Exact official file checklist:",checklist)
    print("Official source: https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual")
    print("Owner must independently obtain only authorized recordings; this program never downloads media.")
    try:
        if args.review_evidence is None: raise ValueError("source rights review not supplied")
        review=subset.read_json(args.review_evidence)
        if review["manifest_sha256"]!=subset.sha(manifest_path) or review["scope"]!=SCOPE:
            raise ValueError("source review does not bind exact manifest")
        rights_record,rights_dir=evidence_record(args.review_evidence.resolve().parent,review["artifacts"]["rights"],subset.sha(manifest_path))
        rights_check(rights_record,rights_dir,manifest)
        print("Owner-only official selective CLI (not executed here; independently authorized local destination):")
        print("hf download kwatcharasupat/dnr-v3-multilingual --repo-type dataset --revision "+subset.REVISION+
              " --local-dir "+quote(root_parent)+" --include "+" ".join(quote(x) for x in patterns))
        if args.root.name!="flac": print("After owner acquisition use --root "+quote(root_parent/"flac"))
    except (OSError,ValueError,KeyError,TypeError) as err:
        print("Acquisition instruction withheld pending exact source-rights evidence:",err)
    if args.plan_only:
        print("Metadata plan only. No prototype authorization.")
        return 0
    if args.validate_only:
        stem=str(time.time_ns())
        integrity=args.workdir/("integrity-"+stem+".json");gate=args.workdir/("gate-"+stem+".json");output=None
    else:integrity,gate,output=run_paths(args.workdir,args.resume_run)
    if args.resume_run is None:
        subset.validate(SimpleNamespace(manifest=manifest_path,netflix_metadata=args.netflix_metadata,hf_metadata=args.hf_metadata,root=args.root,output=integrity))
        result,_=evaluate_gate(manifest_path,integrity,args.review_evidence,args.netflix_metadata,args.hf_metadata,args.root,_just_validated=True)
        subset.write_json_new(gate,result)
        print("Gate receipt:",gate)
        if not result["gate_pass"]:
            print("NO-GO: representative gate unresolved; no trainer launched.")
            return 1
    else:
        # Recompute exact old gate from unchanged source bytes and its original
        # evidence. The trainer also independently checks this before loading.
        require_gate(manifest_path,integrity,gate,args.review_evidence,args.netflix_metadata,args.hf_metadata,args.root)
    if args.validate_only:
        print("Local representative evidence gate only; no trainer launched or proof-of-concept qualification.")
        return 0
    if args.renderer_dll is None or not args.renderer_dll.is_file() or not args.renderer_profile.is_file() or not shutil.which(args.dotnet):
        raise ValueError("Exact-source built NeuralLab and validated renderer profile/.NET runtime required; no heldout consumed")
    print("Prototype disk preflight:",storage_preflight(args.workdir,args.root,args.review_evidence,manifest,args.storage_policy,output if args.resume_run else None))
    trainer=pathlib.Path(__file__).parent/"prototype"/"train_dnr_prototype.py"
    if not trainer.is_file(): raise ValueError("Verified bounded causal prototype trainer missing")
    print("Prototype private run:",output.name,"(resume this exact ID if interrupted)",flush=True)
    return subprocess.run([sys.executable,str(trainer),"--manifest",str(manifest_path),"--integrity",str(integrity),
        "--gate",str(gate),"--review-evidence",str(args.review_evidence),"--netflix-metadata",str(args.netflix_metadata),
        "--hf-metadata",str(args.hf_metadata),"--root",str(args.root),"--output",str(output),
        "--device",args.device,"--storage-policy",args.storage_policy,"--renderer-dll",str(args.renderer_dll),"--renderer-profile",str(args.renderer_profile),"--dotnet",args.dotnet,"--export-renderer-inputs"]+(["--resume"] if args.resume_run is not None else []),check=False).returncode


if __name__=="__main__":
    try: raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as err:
        print("NO-GO:",err,file=sys.stderr);raise SystemExit(1)
