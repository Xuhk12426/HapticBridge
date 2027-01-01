"""Resume an evaluated experimental Phase-1 N1/N2 checkpoint with mixed exposure.

No production training, phase progression, renderer/loss/model changes, or new
development panel. Any additive index must contain only training rows. The old
generator is used unchanged for the exact parent development-panel bytes.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from fractions import Fraction
import json
import io
import math
import os
from pathlib import Path
import random
import time

import numpy as np
import torch

import train_expanded_curriculum as old
from on_demand_curriculum import SourceBank, OnDemandGenerator, GeneratorConfig, _records, _split
from recording_deck_curriculum import RecordingDeckOnDemandGenerator, recording_identity, SCHEMA
from subband import Head

SCHEMA_VERSION = "HB-EXPANDED-PHASE1-CONTINUATION-1"
PARENT_SCOPE = "preliminary phase 1 expanded ordinary learning; not representative official DnR or deployed model"
PARENT_LOSS = "existing clean-relative spectral+WOLA waveform+PCM20, real score-overlap spectral weights, clip5; no per-step monotonic gate"
PARENT_FILES = ("train_expanded_curriculum.py", "on_demand_curriculum.py",
                "causal_separator.py", "subband.py")
DEPENDENCIES = (*PARENT_FILES, "continue_expanded_curriculum.py",
                "recording_deck_curriculum.py", "n1_mixture_objective_audit.py",
                "n1_n2_poc.py", "digital_replay.py", "train_preliminary.py")


def history_check(history, attempts, step):
    if len(history) != attempts:
        raise ValueError("History attempts mismatch")
    if [h.get("attempt") for h in history] != list(range(1, attempts+1)):
        raise ValueError("History attempt chronology mismatch")
    successes = [h for h in history if "step" in h]
    if [h["step"] for h in successes] != list(range(1, step+1)):
        raise ValueError("History optimizer-step chronology mismatch")
    if any(("failed" in h) == ("step" in h) for h in history):
        raise ValueError("History success/failure ambiguity")
    if any(not h.get("exposure") for h in successes):
        raise ValueError("Missing actual successful exposure receipt")


def contract_parent(state, stage, panel_bytes, base_hashes, file_hashes, renderer_pin):
    """Exact metadata contract; no evaluation or audio decoding."""
    cfg = state["config"]
    if cfg.get("stage") != stage or cfg.get("phase") != 1 or cfg.get("scope") != PARENT_SCOPE:
        raise ValueError("Parent is not the requested original Phase-1 trainer")
    if cfg.get("loss") != PARENT_LOSS or cfg.get("quiet_rms") != old.QUIET_RMS:
        raise ValueError("Parent loss or quiet gate differs")
    if cfg.get("seed") != old.SEED or cfg.get("dev_seed") != old.SEED+79:
        raise ValueError("Parent seed/development seed drift")
    if cfg.get("music_replay_every") != (4 if stage == "n1" else 1):
        raise ValueError("Parent music replay schedule differs")
    if cfg.get("parent_checkpoint_sha256") != (old.PARENT_N1 if stage == "n1" else old.PARENT_N2):
        raise ValueError("Unexpected parent model ancestry")
    if cfg.get("parent_step") != (720 if stage == "n1" else 200):
        raise ValueError("Unexpected optimizer ancestry step")
    if cfg.get("index_sha256") != base_hashes:
        raise ValueError("Exact ordered parent base index list required")
    if cfg.get("source_files") != {f:file_hashes[f] for f in PARENT_FILES}:
        raise ValueError("Parent original model/trainer/generator code drift")
    if cfg.get("renderer") != renderer_pin:
        raise ValueError("Parent renderer/profile/core bytes differ")
    if old.digest(panel_bytes) != state.get("panel_sha256"):
        raise ValueError("Exact parent frozen development plan bytes required")
    panel = json.loads(panel_bytes)
    if not isinstance(panel,list) or not panel or panel_bytes != old.canonical(panel):
        raise ValueError("Development plan is not the original canonical parent plan")
    step, attempts = state["step"], state["attempts"]
    if not isinstance(step,int) or step <= 0:
        raise ValueError("Require a positive evaluated parent update count")
    history_check(state["history"],attempts,step)
    matched = [v for v in state["evaluations"] if v["step"] == step]
    if len(matched) != 1 or state["evaluations"][-1]["step"] != step:
        raise ValueError("Require the exact evaluated parent checkpoint, not a later checkpoint")
    ev = matched[0]["evaluation"]
    if not {"summary","rows","unavailable","phase1_component_checks","phase1_component_pass"}.issubset(ev):
        raise ValueError("Missing evaluated parent gate receipt")
    checks=ev["phase1_component_checks"]
    required={"independent_support","physical_retention","quiet_retention","nuisance_attenuation",
              "no_invented_output","onsets","direction_if_supported","no_invalid_or_missing"}
    if not ev["summary"] or set(checks)!=required or any(type(x) is not bool for x in checks.values()):
        raise ValueError("Incomplete evaluated parent gate receipt")
    if ev["phase1_component_pass"]!=all(checks.values()):
        raise ValueError("Parent gate receipt inconsistent")
    known=lambda r:(r["role"],r["family"],r["index"])
    expected=[known(r) for r in panel if "unavailable" not in r]
    actual=[known(r) for r in ev["rows"]]
    if actual!=expected or ev["unavailable"]!=[r for r in panel if "unavailable" in r]:
        raise ValueError("Parent evaluation does not cover the frozen panel")
    if "torch_rng" not in state or "python_rng" not in state:
        raise ValueError("Missing parent replay state")
    return cfg, panel, ev


def validate_expansions(paths):
    """A new index may add reviewed train rows only; never alter the dev panel."""
    hashes=[]
    for path in paths:
        raw, records = _records(path)
        if any(_split(row["split"]) != "train" for row in records):
            raise ValueError("Additive index must be training-only, not dev/test/reserve")
        hashes.append(old.digest(raw))
    return hashes


def corpus_identity(row):
    p = row.provenance.get("provenance", {})
    if not isinstance(p,dict): p = {}
    if p.get("corpus") or p.get("upstream_corpus"):
        return str(p.get("corpus") or p.get("upstream_corpus"))
    if p.get("archive_sha256") and p.get("member","").startswith("LibriSpeech/"):
        return "LibriSpeech"
    if p.get("original_freesound_id") is not None or p.get("fsd_clip_id") is not None:
        return "FSD50K/Freesound"
    if p.get("collection"):
        return str(p["collection"])
    if p.get("dataset"):
        return str(p["dataset"])
    if p.get("provider"):
        return str(p["provider"])
    if p.get("type"):
        return str(p["type"])
    return "unresolved-corpus-provenance"


def iter_exposures(history, bank):
    for h in history:
        if "step" not in h or "failed" in h:
            continue
        for item in h["exposure"]:
            meta = item["metadata"]
            if meta.get("phase") != 1 or meta.get("split") != "train" or len(meta["sources"]) != 1:
                raise ValueError("Non-isolated or non-training history cannot enter exposure accounting")
            source = meta["sources"][0]
            row = bank.by_id.get(source["id"])
            if row is None or row.split != "train" or row.role != source["role"] or row.role != item["role"]:
                raise ValueError("History source is outside the exact training bank")
            if row.sha256 != source["source_sha256"]:
                raise ValueError("History source raw bytes changed")
            rec = recording_identity(row)
            deck = meta.get("selection_deck", {})
            if deck and deck.get("recording_identity") != rec:
                raise ValueError("History original recording identity changed")
            seconds = float(item["score_seconds"])
            if not math.isfinite(seconds) or seconds <= 0:
                raise ValueError("Nonfinite/invalid scored duration")
            crop=source.get("source_crop_48k")
            scene=source.get("scene_interval_48k")
            n=((row.end-row.start)*48000+row.sample_rate-1)//row.sample_rate
            score_start,score_len=meta["context_samples"],meta["score_samples"]
            total=score_start+score_len+meta["tail_samples"]
            if (not isinstance(crop,(tuple,list)) or len(crop)!=2
                    or not all(type(v) is int for v in crop)
                    or not 0<=crop[0]<crop[1]<=n):
                raise ValueError("History source crop interval invalid")
            if (not isinstance(scene,(tuple,list)) or len(scene)!=2
                    or not all(type(v) is int for v in scene)
                    or not 0<=scene[0]<scene[1]<=total or scene[1]-scene[0]!=crop[1]-crop[0]
                    or not math.isclose(seconds,score_len/48000,rel_tol=0,abs_tol=1e-9)):
                raise ValueError("History scene/scored interval geometry invalid")
            overlap=max(0,min(scene[1],score_start+score_len)-max(scene[0],score_start))
            yield row, rec, deck.get("deck", "legacy-family"), seconds, tuple(crop), overlap


def exposure_keys(history, bank):
    ids, families = set(), set()
    for row, _, _, _, _, _ in iter_exposures(history, bank):
        ids.add(row.id)
        families.update(row.families)
    return {"ids":sorted(ids), "families":sorted(families)}


def union_seconds(intervals):
    """Exact rational union of half-open time intervals."""
    merged=[]
    for lo,hi in sorted(intervals):
        if lo>=hi:continue
        if merged and lo<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(merged[-1][1],hi))
        else:merged.append((lo,hi))
    return sum((hi-lo for lo,hi in merged),Fraction(0))


def raw_time_interval(row,crop):
    # Resample output duration is ceil rounded. Clamp the mapped end to the
    # declared native interval; these are time coordinates, not exact FIR taps.
    start=Fraction(row.start,row.sample_rate);end=Fraction(row.end,row.sample_rate)
    return (min(end,start+Fraction(crop[0],48000)),
            min(end,start+Fraction(crop[1],48000)))


def original_time_interval(row,rec,crop):
    """Return (coordinate scope, coordinate identity, interval) or None.

    Never equate a DnR cleaned/resampled upstream coordinate with a raw
    publisher waveform unless exact provenance establishes the correspondence.
    Mapped DnR upstream intervals are reported separately from publisher ones.
    """
    p=row.provenance.get("provenance",{})
    if not isinstance(p,dict):return None
    def exact_offset(offset):
        if type(offset) is not int or offset<0 or row.sample_rate!=48000:return None
        a,b=raw_time_interval(row,crop)
        return (a+Fraction(offset,48000),b+Fraction(offset,48000))
    if rec.startswith("dnr-original-speech:"):
        off=p.get("source_segment_start");a=p.get("annotation_start");b=p.get("annotation_end")
        if type(off) is int and off>=0 and a==row.start and b==row.end and row.sample_rate==48000:
            interval=(Fraction(off+crop[0],48000),Fraction(off+crop[1],48000))
            return "dnr-upstream-annotated-48k",rec,interval
        return None # legacy event_seconds is not an original source offset
    if rec.startswith("freesound:"):
        full=p.get("publisher_sha256")
        if full==row.sha256:
            return "publisher-original",f"fsd:{full}",raw_time_interval(row,crop)
        # Existing legacy crop receipt identifies exact publisher recording
        # bytes and original 48k interval. Reject artificial zero-padding.
        span=p.get("source_interval_samples_48k")
        full=p.get("full_fsd_clip_sha256")
        if (isinstance(full,str) and len(full)==64 and p.get("event_crop_sha256")==row.sha256
                and p.get("zero_padded_to_minimum_frames")==0
                and isinstance(span,(list,tuple)) and len(span)==2
                and all(type(x) is int for x in span)
                and span[1]-span[0]==row.samples and row.start==0 and row.end==row.samples
                and p.get("type")=="exact DnR-selected source event crop from original FSD50K effect recording"):
            interval=exact_offset(span[0])
            if interval is not None:return "publisher-original",f"fsd:{full}",interval
        # Modern DnR stem crop: source-specific annotated offset in cleaned
        # 48k recording, but no verified mapping to raw FSD50K waveform.
        span=p.get("dnr_exclusive_sample_interval")
        if (p.get("same_recording_family_as_original_FSD") is True
                and isinstance(span,(list,tuple)) and len(span)==2
                and all(type(x) is int for x in span) and span[1]-span[0]==row.samples
                and row.start==0 and row.end==row.samples):
            interval=exact_offset(p.get("source_start_sample_48k"))
            if interval is not None:return "dnr-upstream-annotated-48k",rec,interval
        return None
    # Full verified publisher recordings, not unspecified derived clips.
    verified=(p.get("publisher_sha256")==row.sha256
              or (p.get("publisher_bytes") and (p.get("publisher_md5") or p.get("publisher_etag_md5") or p.get("publisher_sha1")))
              or (p.get("archive_sha256") and str(p.get("member","")).startswith("LibriSpeech/"))
              or (p.get("audio_sha256")==row.sha256 and p.get("provider")=="OpenAI Sound"))
    if verified and rec=="raw:"+row.sha256:
        return "publisher-original",rec,raw_time_interval(row,crop)
    return None


def interval_stats(items):
    indexed=defaultdict(list);raw=defaultdict(list);original=defaultdict(list)
    crop_total=Fraction(0);scored_overlap=Fraction(0)
    for row,rec,deck,seconds,crop,overlap in items:
        a,b=map(lambda v:Fraction(v,48000),crop)
        crop_total+=b-a;scored_overlap+=Fraction(overlap,48000)
        indexed[row.id].append((a,b))
        raw[(row.sha256,row.sample_rate)].append(raw_time_interval(row,crop))
        original[rec].append(original_time_interval(row,rec,crop))
    # Only contribute an original identity's union if all its observed draws
    # map to the same verified coordinate scope/identity. Otherwise it stays
    # unresolved; don't add overlapping or incomparable coordinate systems.
    union_by_scope=defaultdict(Fraction);fully_mapped_by_scope=defaultdict(int)
    per_original=[];unknown=0;unmapped_only=0;partially_mapped=0;mixed_coordinates=0
    for rec,intervals in sorted(original.items()):
        valid=[v for v in intervals if v is not None]
        identities={(v[0],v[1]) for v in valid}
        if len(valid)!=len(intervals) or len(identities)!=1:
            unknown+=1
            if not valid:unmapped_only+=1
            elif len(identities)>1:mixed_coordinates+=1
            else:partially_mapped+=1
            continue
        scope,coor=next(iter(identities))
        u=union_seconds([v[2] for v in valid])
        union_by_scope[scope]+=u;fully_mapped_by_scope[scope]+=1
        per_original.append({"recording_identity":rec,"coordinate_scope":scope,
                             "unique_seconds":float(u)})
    return {"actual_source_crop_seconds_total":float(crop_total),
            "source_crop_overlapping_score_seconds_total":float(scored_overlap),
            "unique_index_interval_seconds":float(sum(map(union_seconds,indexed.values()),Fraction(0))),
            "unique_raw_asset_interval_seconds":float(sum(map(union_seconds,raw.values()),Fraction(0))),
            "publisher_original_unique_seconds_verified_subset":float(union_by_scope["publisher-original"]),
            "publisher_original_fully_mapped_recordings":fully_mapped_by_scope["publisher-original"],
            "dnr_upstream_annotated_unique_seconds_verified_subset":float(union_by_scope["dnr-upstream-annotated-48k"]),
            "dnr_upstream_annotated_fully_mapped_recordings":fully_mapped_by_scope["dnr-upstream-annotated-48k"],
            "unresolved_or_mixed_coordinate_recordings":unknown,
            "unmapped_only_recordings":unmapped_only,
            "partially_mapped_recordings":partially_mapped,
            "mixed_coordinate_recordings":mixed_coordinates,
            "original_coordinate_unions":per_original}


def conservative_components(bank):
    """Join existing raw/family closure with reviewed original recording identity.

    Distinct DnR original files can be separate exposure keys while remaining
    correlated through their official stem; multiple prepared versions of one
    original recording cannot inflate independent family counts.
    """
    parents={r.id:r.id for r in bank.rows}
    def find(x):
        while parents[x]!=x:
            parents[x]=parents[parents[x]];x=parents[x]
        return x
    owners={}
    for row in bank.rows:
        for key in (("raw-family",bank.leakage_component[row.id]),("original",recording_identity(row))):
            prev=owners.setdefault(key,row.id)
            a,b=find(row.id),find(prev)
            parents[max(a,b)]=min(a,b)
    return {r.id:find(r.id) for r in bank.rows}


def exposure_receipt(parent_history, continuation_history, bank):
    """Actual successful steps only. Deduplicate across arms and deck types.

    All component counts use the conservative *current* bank closure; distinct
    recordings remain explicitly separate from independent leakage components.
    Parent and continuation counts are provided alongside their union.
    """
    independent=conservative_components(bank)
    def summarize(items):
        result = {}
        for row, rec, deck, seconds, crop, overlap in items:
            for key in (row.role, f"{row.role}/deck:{deck}", f"{row.role}/corpus:{corpus_identity(row)}"):
                a=result.setdefault(key, {"draws":0,"seconds":0.0,"recording_keys":set(),"source_ids":set(),
                    "raw_assets":set(),"sampling_components":set(),"independent_components":set(),"interval_items":[]})
                a["draws"] += 1
                a["seconds"] += seconds
                a["recording_keys"].add(rec)
                a["source_ids"].add(row.id)
                a["raw_assets"].add(row.sha256)
                a["sampling_components"].add(bank.component[row.id])
                a["independent_components"].add(independent[row.id])
                a["interval_items"].append((row,rec,deck,seconds,crop,overlap))
        return {k:{"successful_draws":v["draws"],"scored_scene_seconds":v["seconds"],
                **interval_stats(v["interval_items"]),
                **{a:len(v[a]) for a in ("recording_keys","source_ids","raw_assets",
                                         "sampling_components","independent_components")}}
                for k,v in sorted(result.items())}
    before=list(iter_exposures(parent_history,bank))
    after=list(iter_exposures(continuation_history,bank))
    prior={(row.role,rec) for row,rec,_,_,_,_ in before}
    fresh=defaultdict(set)
    for row,rec,_,_,_,_ in after:
        if (row.role,rec) not in prior:fresh[row.role].add(rec)
    by_recording={}
    by_source={}
    for arm,items in (("parent",before),("continuation",after)):
        for row,rec,deck,seconds,crop,overlap in items:
            r=by_recording.setdefault((row.role,rec),{"role":row.role,"recording_identity":rec,
                "corpora":set(),"source_ids":set(),"independent_components":set(),
                "parent_draws":0,"continuation_draws":0,"draws_by_deck":defaultdict(int),
                "scored_scene_seconds":0.0,"interval_items":[]})
            r["corpora"].add(corpus_identity(row));r["source_ids"].add(row.id)
            r["independent_components"].add(independent[row.id])
            r[arm+"_draws"]+=1;r["draws_by_deck"][deck]+=1;r["scored_scene_seconds"]+=seconds
            r["interval_items"].append((row,rec,deck,seconds,crop,overlap))
            v=by_source.setdefault(row.id,{"role":row.role,"source_id":row.id,"source_sha256":row.sha256,
                "recording_identity":rec,"corpus":corpus_identity(row),
                "sampling_component":bank.component[row.id],"independent_component":independent[row.id],
                "parent_draws":0,"continuation_draws":0,"draws_by_deck":defaultdict(int),"scored_scene_seconds":0.0,"interval_items":[]})
            v[arm+"_draws"]+=1;v["draws_by_deck"][deck]+=1;v["scored_scene_seconds"]+=seconds
            v["interval_items"].append((row,rec,deck,seconds,crop,overlap))
    for r in by_recording.values():
        for key in ("corpora","source_ids","independent_components"):r[key]=sorted(r[key])
    for r in [*by_recording.values(),*by_source.values()]:
        r.update(interval_stats(r.pop("interval_items")))
    return {"counting_scope":"successful optimizer updates, original publisher identity dedup across decks",
            "interval_scope":"Scored scene duration includes silence; source crop duration includes context and tail. Source/scored overlap is geometric, not necessarily active audio. Index union joins repeated crops of each indexed row; raw union additionally joins exact same verified raw asset native time coordinates. Original union is only the subset of recording identities whose every observed crop maps to one verified coordinate system; DnR annotated upstream offsets are not assumed equal to raw publisher time.",
            "parent":summarize(before),"continuation":summarize(after),"combined":summarize(before+after),
            "new_recording_keys_vs_parent":{k:len(v) for k,v in sorted(fresh.items())},
            "by_original_recording":[v for _,v in sorted(by_recording.items())],
            "by_source":[v for _,v in sorted(by_source.items())]}


def model_and_optimizer(parent, cfg):
    head=Head(48,1,phase=True,signed=True,frequency_layout="ordered")
    head.load_state_dict(parent["model"],strict=True)
    groups=parent["optimizer"]["param_groups"]
    if len(groups)!=1 or groups[0]["lr"]!=cfg["lr"]:
        raise ValueError("Parent Adam group/LR drift")
    opt=torch.optim.Adam(head.parameters(),lr=cfg["lr"])
    opt.load_state_dict(parent["optimizer"])
    old.verify_opt(head,opt,cfg["parent_step"]+parent["step"])
    return head,opt


def contract_resume(state, config, local_panel_bytes, expected_panel_bytes,
                    local_prior_bytes, expected_prior_bytes, updates):
    if state["config"]!=config:
        raise ValueError("Resume changed data, parent, code or config")
    if local_panel_bytes!=expected_panel_bytes:
        raise ValueError("Continuation frozen dev plan bytes drift")
    if local_prior_bytes!=expected_prior_bytes:
        raise ValueError("Immutable prior exposure input drift")
    step,attempts=state["step"],state["attempts"]
    if not 0<=step<=updates:
        raise ValueError("Resume optimizer step outside budget")
    history_check(state["history"],attempts,step)
    if state["panel_sha256"]!=old.digest(expected_panel_bytes):
        raise ValueError("Resume parent panel binding drift")
    return step,attempts


def load_exact_checkpoint(path,expected_sha):
    raw=exact_checkpoint_bytes(path,expected_sha)
    return torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True)


def evaluated_due(step,budget,cadence):
    """A nonmultiple final budget is an evaluation boundary exactly once."""
    return cadence>0 and 0<step<=budget and (step%cadence==0 or step==budget)


def exact_checkpoint_bytes(path,expected_sha):
    raw=path.read_bytes()
    if old.digest(raw)!=expected_sha:
        raise ValueError("Exact checkpoint SHA mismatch")
    return raw


def atomic_bytes(path,data,expected_sha):
    """Publish exact private bytes, never expose a partially copied snapshot."""
    if old.digest(data)!=expected_sha:
        raise ValueError("Atomic byte publication source SHA mismatch")
    temp=path.with_name(path.name+".partial")
    with temp.open("wb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    temp.chmod(0o600)
    if old.sha(temp)!=expected_sha:
        raise ValueError("Atomic byte publication temporary SHA mismatch")
    temp.replace(path)
    if old.sha(path)!=expected_sha:
        raise ValueError("Atomic byte publication final SHA mismatch")
    # Preserve committed rename across a host/process interruption.
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def atomic_checkpoint(path,state):
    temp=path.with_name(path.name+".partial")
    torch.save(state,temp);temp.chmod(0o600)
    with temp.open("rb") as f:os.fsync(f.fileno())
    expected=old.sha(temp)
    temp.replace(path)
    if old.sha(path)!=expected:
        raise ValueError("Current checkpoint publication SHA mismatch")
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    return expected


def publish_evaluated_checkpoint(output,expected_current_sha):
    """Idempotently publish snapshot+metrics from a verified evaluated current state.

    Crash recovery never trusts the presence of a snapshot or metrics file.
    The caller supplies the verified current checkpoint digest. If the same-step
    snapshot is absent or corrupt, atomically restore the exact bytes from current.
    Metrics are reconstructed from the checkpoint evaluation, without running
    model evaluation again or changing model/optimizer/RNG state.
    """
    current=output/"current.pt"
    raw=exact_checkpoint_bytes(current,expected_current_sha)
    state=torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True)
    cfg=state["config"]
    step,attempts=state["step"],state["attempts"]
    if not evaluated_due(step,cfg["additional_update_budget"],cfg["check_every"]):
        raise ValueError("Checkpoint is not at a scheduled/final evaluation boundary")
    evs=state["evaluations"]
    expected_global=cfg["parent_global_step"]+step
    matches=[v for v in evs if v["step"]==step]
    if len(matches)!=1 or evs[-1] is not matches[0] or matches[0]["global_step"]!=expected_global:
        raise ValueError("Current checkpoint does not contain the exact latest evaluation")
    history_check(state["history"],attempts,step)
    expected_metrics={"config":cfg,"verified_updates":step,"global_step":expected_global,
        "attempts":attempts,"evaluations":[{"step":v["step"],"global_step":v["global_step"],
            "summary":v["evaluation"]["summary"],"unavailable":len(v["evaluation"]["unavailable"]),
            "phase1_component_checks":v["evaluation"]["phase1_component_checks"],
            "phase1_component_pass":v["evaluation"]["phase1_component_pass"]} for v in evs],
        "checkpoint_sha256":expected_current_sha}
    snapshot=output/f"evaluated-{step:06d}.pt"
    existing=old.sha(snapshot) if snapshot.exists() else None
    if existing!=expected_current_sha:
        atomic_bytes(snapshot,raw,expected_current_sha)
        if existing is not None:
            print("recovered mismatched evaluated snapshot",step,"old_sha256",existing,flush=True)
    # Detect corruption or unexpected concurrent change before claiming completion.
    if old.sha(snapshot)!=expected_current_sha or old.sha(current)!=expected_current_sha:
        raise ValueError("Evaluated/current checkpoint hash mismatch")
    metrics=output/"metrics.json";payload=old.canonical(expected_metrics)
    if not metrics.exists() or metrics.read_bytes()!=payload:
        atomic_bytes(metrics,payload,old.digest(payload))
    if metrics.read_bytes()!=payload or old.sha(snapshot)!=expected_current_sha or old.sha(current)!=expected_current_sha:
        raise ValueError("Evaluated publication did not verify")
    return expected_metrics


def source_hashes():
    root=Path(__file__).resolve().parent
    return {n:old.sha(root/n) for n in DEPENDENCIES}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-index",type=Path,action="append",required=True)
    p.add_argument("--train-index",type=Path,action="append",default=[])
    p.add_argument("--stage",choices=("n1","n2"),required=True)
    p.add_argument("--parent",type=Path,required=True)
    p.add_argument("--parent-sha256",required=True)
    p.add_argument("--parent-dev-plan",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--updates",type=int,required=True,help="Additional successful Adam updates")
    p.add_argument("--check-every",type=int,default=200)
    p.add_argument("--resume-sha256")
    p.add_argument("--validate-only",action="store_true",help="Verify checkpoint, metadata, split closure; no training/inference")
    p.add_argument("--renderer-dll",type=Path,required=True)
    p.add_argument("--renderer-profile",type=Path,required=True)
    p.add_argument("--dotnet",required=True)
    a=p.parse_args(argv)
    if a.updates <= 0 or a.check_every <= 0:
        raise ValueError("Positive continuation budget and evaluation cadence required")
    parent=load_exact_checkpoint(a.parent,a.parent_sha256)
    files=source_hashes()
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=old.renderer_identity(renderer)
    panel_bytes=a.parent_dev_plan.read_bytes()
    cfg,panel,parent_eval=contract_parent(parent,a.stage,panel_bytes,
                                          [old.sha(x) for x in a.base_index],files,pin)
    train_index_hashes=validate_expansions(a.train_index)
    # Frozen dev generator uses exact parent index *bytes and order*; never the
    # additive training bank, even if new training rows merge family components.
    base=SourceBank.from_indexes(a.base_index,cache_bytes=256*1024*1024)
    train=SourceBank.from_indexes([*a.base_index,*a.train_index],cache_bytes=256*1024*1024)
    if [i["sha256"] for i in base.indexes]!=cfg["index_sha256"] or [i["sha256"] for i in train.indexes]!=cfg["index_sha256"]+train_index_hashes:
        raise ValueError("Source index bytes changed during validation")
    if base.census()!=cfg["bank_census"]:
        raise ValueError("Parent base source census drift")
    roles=old.stages_roles(a.stage,train,"train")
    if roles!=cfg["roles"]:
        raise ValueError("Training role schedule changed")
    prior=exposure_keys(parent["history"],train)
    gen=RecordingDeckOnDemandGenerator(train,seed=cfg["seed"],config=GeneratorConfig(),
                                       prior_exposed_ids=prior["ids"],prior_exposed_families=prior["families"])
    dev=OnDemandGenerator(base,seed=cfg["dev_seed"],config=GeneratorConfig())
    # Original recording split closure also checked across all indexes by the
    # recording deck bank, in addition to SourceBank family+raw closures.
    torch.set_num_threads(cfg["threads"]);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    head,opt=model_and_optimizer(parent,cfg)
    global_parent=cfg["parent_step"]+parent["step"]
    config={"schema":SCHEMA_VERSION,"scope":"supplemental Phase-1 research continuation only",
            "stage":a.stage,"phase":1,"parent_checkpoint_sha256":a.parent_sha256,
            "parent_global_step":global_parent,"original_parent_config":cfg,
            "parent_panel_sha256":old.digest(panel_bytes),"base_index_sha256":cfg["index_sha256"],
            "additive_train_index_sha256":train_index_hashes,
            "train_census":train.census(),"prior_exposure_sha256":old.digest(old.canonical(prior)),
            "selection_schema":SCHEMA,"roles":roles,"seed":cfg["seed"],"dev_seed":cfg["dev_seed"],
            "renderer":pin,"source_files":files,"additional_update_budget":a.updates,
            "check_every":a.check_every,"loss":cfg["loss"],"lr":cfg["lr"],"threads":cfg["threads"],
            "quiet_rms":cfg["quiet_rms"],"music_replay_every":cfg["music_replay_every"]}
    if a.validate_only:
        validated_resume=None
        if a.resume_sha256:
            state=load_exact_checkpoint(a.output/"current.pt",a.resume_sha256)
            step,attempts=contract_resume(state,config,(a.output/"dev-plan.json").read_bytes(),panel_bytes,
                                            (a.output/"prior-exposures.json").read_bytes(),old.canonical(prior),a.updates)
            head.load_state_dict(state["model"],strict=True);opt.load_state_dict(state["optimizer"])
            old.verify_opt(head,opt,global_parent+step)
            validated_resume={"step":step,"attempts":attempts,"sha256":a.resume_sha256}
        print(json.dumps({"validated":True,"config":config,"parent_phase1_checks":parent_eval["phase1_component_checks"],
                          "validated_resume":validated_resume,
                          "parent_exposure":exposure_receipt(parent["history"],[],train)},indent=2))
        return
    if a.resume_sha256:
        cp=a.output/"current.pt"
        state=load_exact_checkpoint(cp,a.resume_sha256)
        step,attempts=contract_resume(state,config,(a.output/"dev-plan.json").read_bytes(),panel_bytes,
                                        (a.output/"prior-exposures.json").read_bytes(),old.canonical(prior),a.updates)
        head.load_state_dict(state["model"],strict=True)
        opt.load_state_dict(state["optimizer"])
        old.verify_opt(head,opt,global_parent+step)
        history,evals=state["history"],state["evaluations"]
        torch.set_rng_state(state["torch_rng"]);random.setstate(state["python_rng"])
    else:
        a.output.mkdir(mode=0o700,parents=True,exist_ok=False)
        (a.output/"dev-plan.json").write_bytes(panel_bytes)
        old.save_json(a.output/"config.json",config)
        old.save_json(a.output/"prior-exposures.json",prior)
        step=0;attempts=0;history=[]
        evals=[{"step":0,"global_step":global_parent,"evaluation":parent_eval,
                "receipt":"exact evaluated parent checkpoint, unchanged dev panel/renderer"}]
        torch.set_rng_state(parent["torch_rng"]);random.setstate(parent["python_rng"])
        # Same original trainer WOLA parity on a single training draw; no
        # regenerated dev panel and no repeated parent full evaluation.
        s=gen.sample(1,"train",0,roles=(roles[0],))
        x=torch.from_numpy(s.mixture[None])
        with torch.inference_mode():
            _,_,v=old.predict(head,x);legacy=old.full_sequence(old.SoloStage(head,a.stage),x)
            y=legacy[:,:2] if a.stage=="n1" else legacy[:,1:]
            if not torch.equal(v,y) and (v-y).abs().max()>2e-6:
                raise ValueError("Actual WOLA parity")
        old.save_json(a.output/"preflight.json",{"full_wola_max_abs":float((v-y).abs().max()),
                      "legal_input":old.valid_pcm(s.mixture),"parent_panel_sha256":old.digest(panel_bytes)})
    def checkpoint():
        old.verify_opt(head,opt,global_parent+step)
        # Link exact parent checkpoint rather than duplicating private parent media/weights.
        z={"config":config,"panel_sha256":old.digest(panel_bytes),"step":step,"attempts":attempts,
           "model":head.state_dict(),"optimizer":opt.state_dict(),"history":history,
           "evaluations":evals,"torch_rng":torch.get_rng_state(),"python_rng":random.getstate()}
        h=atomic_checkpoint(a.output/"current.pt",z)
        old.save_json(a.output/"exposure.json",exposure_receipt(parent["history"],history,train))
        return h
    def finish_eval():
        ev=old.evaluate(head,dev,panel,a.stage,renderer)
        evals.append({"step":step,"global_step":global_parent+step,"evaluation":ev})
        h=checkpoint()
        publish_evaluated_checkpoint(a.output,h)
        print("evaluated",step,"global",global_parent+step,json.dumps(ev["summary"]),h,flush=True)
    if not a.resume_sha256:checkpoint()
    else:
        # Current may have committed just before exposure/metrics publication.
        # Restore derived receipts from its verified history, never rewrite it.
        old.save_json(a.output/"exposure.json",exposure_receipt(parent["history"],history,train))
    if evaluated_due(step,a.updates,a.check_every):
        if not any(v["step"]==step for v in evals):finish_eval()
        else:
            publish_evaluated_checkpoint(a.output,a.resume_sha256)
    start_time=time.monotonic()
    while step<a.updates:
        head.train();opt.zero_grad(set_to_none=True);attempts+=1
        # Same semantic role mix and update logic as the evaluated parent.
        examples=[];bad=[]
        active=[r for r in roles if not (a.stage=="n1" and r=="music" and (attempts-1)%4)]
        for role in active:
            draw=(attempts-1)//4 if a.stage=="n1" and role=="music" else attempts-1
            try:s=gen.sample(1,"train",draw,roles=(role,));examples.append((role,s))
            except ValueError as e:bad.append({"role":role,"error":str(e)})
        if bad:
            history.append({"attempt":attempts,"failed":bad})
            if attempts>max(50,a.updates*3):raise ValueError("Too many actual generation failures")
            continue
        vals=np.zeros(3);exposure=[]
        for role,s in examples:
            losses=old.terms(head,s,a.stage);loss=losses[0]+losses[1]+20*losses[2]
            if not torch.isfinite(loss):raise ValueError("Nonfinite actual loss")
            (loss/len(examples)).backward();vals+=np.array([float(v.detach()) for v in losses])/len(examples)
            exposure.append({"role":role,"score_seconds":(s.score_stop-s.score_start)/48000,"metadata":s.metadata})
        norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();step+=1
        history.append({"attempt":attempts,"step":step,"loss":vals.tolist(),"raw_gradient_norm":norm,"exposure":exposure})
        if step%20==0:print("step",step,"global",global_parent+step,"loss",vals.tolist(),"seconds",round(time.monotonic()-start_time,2),flush=True)
        if step%50==0:checkpoint()
        if evaluated_due(step,a.updates,a.check_every):checkpoint();finish_eval()
    old.save_json(a.output/"result.json",{"config":config,"step":step,"global_step":global_parent+step,
                  "attempts":attempts,"census":train.census(),"evaluations":evals,
                  "checkpoint_sha256":old.sha(a.output/"current.pt"),
                  "exposure_sha256":old.sha(a.output/"exposure.json")})


if __name__=="__main__":
    main()
