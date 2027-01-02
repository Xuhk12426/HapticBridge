"""Offline LiteCASS-K8 DnR v3 data baseline, arXiv:2609.23453v1.

The paper's documented operations are implemented; numerical distributions and
STFT/segment conventions that are absent from the paper are explicit local
reproduction assumptions. This module has no downloader and never substitutes
other audio. A representative training gate is not a production/renderer gate.
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter, OrderedDict
from dataclasses import asdict, dataclass
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import stat
import sys
import tarfile
import zipfile
from typing import Iterable

import numpy as np
import soundfile as sf
import torch
from torch.utils.data import Dataset

RATE = 48000
FFT = 2048
HOP = 512
SEGMENT_FRAMES = 512
# Paper omits centering convention; coordinated with centered Hann in model.py.
SEGMENT_SAMPLES = (SEGMENT_FRAMES - 1) * HOP
SCENE_SAMPLES = 60 * RATE
SEGMENTS_PER_SCENE = SCENE_SAMPLES // SEGMENT_SAMPLES
ROLES = ("speech", "music", "sfx")
STEMS = ("mixture", *ROLES, "sfx_fg", "sfx_bg")
COUNTS = {"train": 60, "val": 12, "test": 33}
REVISION = "24b089134ed926a364e4d165c47938cc76afbbd1"
CANDIDATE_SHA = "3205cc1a3f4811167a17f109288940f8b4a4b4372331aeef6fbfc77b67535298"
V2_CANDIDATE_SHA = "718c087e1ce4ceb3536e7b7eae894dd2686ec85134272662f7476d6c753522cf"
V2_PROOF_SHA = "b46268e8d16d93305738cda2d5b72b4a7a9148f9440fdb3b17d62a3ad16012e1"
V2_PROOF_NAME = "DNR_105_PROSPECTIVE_V2_INDEPENDENT_PROOF.private.json"
PRIVATE_RIGHTS_V2_SHA = "e65e13bb78a7603095b9af6ed7074a59f9381b27b278d59fb99e44ea22c70d6f"
PRIVATE_RIGHTS_V2_VALIDATION_SHA = "8c16742fb1c27446400da016472982212bcf85c848d39d5cda05b6160aad5ace"
PRIVATE_RIGHTS_V2_VALIDATION_NAME = "DNR_105_V2_PRIVATE_RESEARCH_RIGHTS_VALIDATION_V2.private.json"
PRIVATE_RIGHTS_V3_SHA = "74ba34839cf28084eea3aaa5ebfd260fc0988e02f75e94341ca46b5ca429213e"
PRIVATE_RIGHTS_V3_VALIDATION_SHA = "76c81eb0f9610158139cda7e56589911388b37b2489b6f8c2ff3265a43b4948a"
PRIVATE_RIGHTS_V3_VALIDATION_NAME = "DNR_105_V2_PRIVATE_RESEARCH_RIGHTS_VALIDATION_V3.private.json"
PRIVATE_RIGHTS_V3_IMPORT_SHA = "a948c2c4726ce65503b1639f16ba542a71b5765f348fd90b655ff6b19c528b2c"

CHECKLIST_SHA = "fe06b676c39e51bb55b503e47e9c5ebd45ba6de20bb76492af6179ed7a87824c"
HF_DATASET = "https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual"
SCOPE = "representative prototype only (no production)"


def sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def research_path() -> Path:
    """Find the pinned existing review utilities in scratch or repository layout."""
    here = Path(__file__).resolve().parent
    for parent in (here, *here.parents):
        for candidate in (parent, parent / "HapticBridge/neural/research", parent / "neural/research"):
            if (candidate / "dnr_subset_manifest.py").is_file() and (candidate / "dnr_local_poc.py").is_file():
                return candidate
    raise RuntimeError("Pinned DnR metadata/review tools not found")


def existing_tools():
    path = research_path()
    # Existing modules use sibling absolute imports; only insert known repo path.
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    import dnr_subset_manifest as subset
    import dnr_local_poc as local
    if subset.FROZEN_CANDIDATE_SHA != CANDIDATE_SHA or subset.REVISION != REVISION:
        raise ValueError("Unexpected DnR panel/revision in existing review tools")
    return subset, local


def bound_manifest(manifest_path, netflix_metadata, hf_metadata):
    """Exact reviewed V2 panel; V1 remains historical, rejected for independence."""
    subset, local = existing_tools()
    path = Path(manifest_path)
    digest = sha(path)
    if digest == CANDIDATE_SHA:
        raise ValueError("Historical V1 panel has confirmed narrator leakage; use reviewed exact V2")
    if digest != V2_CANDIDATE_SHA:
        raise ValueError("Unapproved candidate: only exact independently reviewed V2 accepted")
    proof_path = path.parent / V2_PROOF_NAME
    if sha(proof_path) != V2_PROOF_SHA:
        raise ValueError("V2 independent proof digest mismatch")
    proof = subset.read_json(proof_path)
    manifest = subset.read_json(path)
    subset.validate_plan_shape(manifest)
    if (proof["v1_sha256"] != CANDIDATE_SHA or proof["v2_sha256"] != V2_CANDIDATE_SHA
            or proof["publisher_revision"] != REVISION or proof["scene_counts"] != COUNTS
            or proof["publisher_file_hash_and_size_rows"] != 630
            or proof["test_scenes_unchanged"] != 33 or proof["primary_fg_scene_clusters"] != 30
            or proof["primary_fg_id_and_title_alias_intersections"] != 0
            or sha(Path(netflix_metadata)) != proof["netflix_metadata_sha256"]
            or sha(Path(hf_metadata)) != proof["hf_metadata_sha256"]
            or proof["changes"] != manifest["correction"]):
        raise ValueError("V2 independent metadata/checklist proof mismatch")
    if any(v for k in proof["split_intersections"].values() for key,v in k.items()
           if key != "fx_uploader"):
        raise ValueError("V2 source or narrator/alias independence proof failed")
    if proof["split_intersections"]["train_test"]["fx_uploader"] or proof["split_intersections"]["val_test"]["fx_uploader"]:
        raise ValueError("V2 held physical uploader-family overlap")
    # Exact publisher rows, not an asserted count, all 630; independent source
    # identity review is additionally pinned above. Original V1 full checklist
    # in the existing tool remains untouched.
    publisher = subset.publisher_files(subset.read_json(Path(hf_metadata)))
    for row in file_rows(manifest):
        raw = publisher[row["path"]]
        if raw["size"] != row["bytes"] or raw["lfs"]["size"] != row["bytes"] or raw["lfs"]["sha256"] != row["sha256"]:
            raise ValueError("V2 publisher file size/hash mismatch")
    if len(list(file_rows(manifest))) != 630:
        raise ValueError("V2 full checklist incomplete")
    keys={(x["split"],x["scene"]) for x in manifest["scenes"]}
    added={(x["split"],x["scene"]) for x in proof["changes"]["added"]}
    removed={(x["split"],x["scene"]) for x in proof["changes"]["removed"]}
    if not added <= keys or removed & keys or len(added)!=26 or len(removed)!=26 or any(s=="test" for s,_ in added|removed):
        raise ValueError("V2 prospective correction identity mismatch")
    split_rows = {s: [r for r in manifest["scenes"] if r["split"] == s] for s in COUNTS}
    known = {s: set().union(*(local.known_keys(r) for r in rows)) for s, rows in split_rows.items()}
    if any(known[a] & known[b] for i, a in enumerate(known) for b in list(known)[i+1:]):
        raise ValueError("Known source-family keys overlap across splits")
    primary = [r for r in split_rows["test"] if r["scene"] in manifest["primary_test_scenes"]]
    independent_fg_groups = local.components(primary, local.fg_keys)
    if independent_fg_groups < 30:
        raise ValueError("Prospectively independent physical foreground clusters insufficient")
    return manifest


def _regular_no_symlink(path: Path) -> bool:
    try:
        m = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(m.st_mode) or getattr(m, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise ValueError(f"Symlink or reparse point rejected: {path}")
    return stat.S_ISREG(m.st_mode)


def _local_file(root: Path, official_path: str, *, may_be_missing=False) -> Path:
    """Safe path below a real flac root; optionally permit absent directory components."""
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Expected regular directory for the private flac root")
    parts = PurePosixPath(official_path).parts
    if len(parts) != 4 or parts[0] != "flac" or parts[1] not in COUNTS or len(parts[2]) != 6 or not parts[2].isdigit() or parts[3] not in {s+".flac" for s in STEMS}:
        raise ValueError("Invalid official relative path")
    p = root.resolve(strict=True)
    for part in parts[1:]:
        p /= part
        try:
            m = p.lstat()
        except FileNotFoundError:
            if may_be_missing:
                continue
            raise
        if stat.S_ISLNK(m.st_mode) or getattr(m,"st_file_attributes",0) & getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0):
            raise ValueError(f"Unsafe symlink/reparse path: {official_path}")
        if part != parts[-1] and not stat.S_ISDIR(m.st_mode):
            raise ValueError(f"Not directory: {official_path}")
        if part == parts[-1] and not stat.S_ISREG(m.st_mode):
            raise ValueError(f"Not regular file: {official_path}")
    if not p.resolve(strict=False).is_relative_to(root.resolve(strict=True)):
        raise ValueError("Path escape")
    return p


def file_rows(manifest):
    for scene in manifest["scenes"]:
        for stem, record in scene["files"].items():
            yield {"split": scene["split"], "scene": scene["scene"], "stem": stem, **record}


def verify_hash(record: dict, path: Path) -> None:
    if not _regular_no_symlink(path) or path.stat().st_size != record["bytes"] or sha(path) != record["sha256"]:
        raise ValueError(f"Official size/SHA mismatch: {record['path']}")


def scan(root, manifest):
    """Hash-only status; never opens any waveform decoder, including test."""
    root = Path(root)
    rows = []
    for r in file_rows(manifest):
        try:
            p = _local_file(root, r["path"], may_be_missing=True)
            if not p.exists():
                state = "missing"
            else:
                verify_hash(r, p)
                state = "verified"
            err = None
        except (OSError, ValueError) as e:
            state, err = "invalid", str(e)
        rows.append({**r,"status":state,"paper_required":r["stem"] in ROLES,"error":err})
    return rows


def scoped_private_review(path, manifest, review):
    """V2 paper research only: exact independent documentary evidence and known-family proof.

    User approved private NC study; this explicitly does not replace the original
    integrated rights_check, grant external media retrieval, clear distribution,
    or invent unknown near-duplicate/composition/performer evidence. The current
    older V2 artifact has a material conditional source and still fails. V3 is
    the exact independent private-use disposition after authorized local supply.
    """
    path=Path(path)
    review_sha=sha(path)
    if review_sha==PRIVATE_RIGHTS_V2_SHA:
        validation_name,validation_sha=PRIVATE_RIGHTS_V2_VALIDATION_NAME,PRIVATE_RIGHTS_V2_VALIDATION_SHA
    elif review_sha==PRIVATE_RIGHTS_V3_SHA:
        validation_name,validation_sha=PRIVATE_RIGHTS_V3_VALIDATION_NAME,PRIVATE_RIGHTS_V3_VALIDATION_SHA
    else:raise ValueError("Unexpected private V2 source review; independent approval/pin needed")
    check_path=path.parent/validation_name
    if sha(check_path)!=validation_sha:raise ValueError("Private V2 independent validation digest mismatch")
    check=json.loads(check_path.read_bytes())
    if review_sha==PRIVATE_RIGHTS_V3_SHA:
        scope=check.get('source_specific_scoped_resolution',{})
        if (review.get('supersedes_sha256')!=PRIVATE_RIGHTS_V2_SHA or check.get('prior_review_sha256')!=PRIVATE_RIGHTS_V2_SHA
            or check.get('authorized_import_receipt_sha256')!=PRIVATE_RIGHTS_V3_IMPORT_SHA
            or scope.get('source_id')!='fsd:366419' or scope.get('scene')!='train005745' or not scope.get('authorized_exact_supply')
            or scope.get('source_specific_disposition_receipt_sha256')!=PRIVATE_RIGHTS_V3_IMPORT_SHA
            or not check.get('all_315_role_files_independently_sha256_verified') or check.get('role_file_count')!=315
            or check.get('role_file_bytes')!=1360402215 or check.get('test_scenes_unchanged')!=33
            or check.get('held_test_decode') is not False or check.get('extra_external_retrieval_hold_scenes')!=['train005745','test001053']):
            raise ValueError('V3 private disposition not bound to exact authorized supply and sealed test')
    if (review.get('source_manifest_sha256')!=V2_CANDIDATE_SHA or review.get('known_family_proof_sha256')!=V2_PROOF_SHA
        or check.get('review_sha256')!=review_sha or check.get('manifest_sha256')!=V2_CANDIDATE_SHA
        or check.get('known_family_proof_sha256')!=V2_PROOF_SHA or not check.get('all_music_external_fetch_prohibited')
        or not check.get('no_synthetic_near_duplicate_keys')):
        raise ValueError("Source review not bound to exact V2 candidate/known-family and external-media policy")
    expected=set()
    for row in manifest['scenes']:
        split,scene=row['split'],row['scene']
        expected.update(('fma:'+x,split,scene,'music') for x in row['music_ids'])
        expected.update(('speech:'+x,split,scene,'speech') for x in row['speech_paths'])
        for role,ids in row['fx_roles'].items():expected.update(('fsd:'+x,split,scene,role) for x in ids)
    got=set();seen=set();statuses=Counter()
    for src in review['sources']:
        identity=src['source_id']
        if identity in seen or not isinstance(src.get('evidence_tier'),str) or not src['evidence_tier'].strip():raise ValueError('Duplicate or unbound source evidence')
        seen.add(identity);statuses[src['private_study_status']]+=1
        for usage in src['scene_usage']:
            item=(identity,usage['split'],usage['scene'],usage['role'])
            if item in got:raise ValueError('Duplicate reviewed scene-role source')
            got.add(item)
    if got!=expected or seen!={x[0] for x in expected} or len(got)!=check['exact_scene_role_uses'] or len(seen)!=check['exact_source_ids'] or dict(statuses)!=check['status_counts']:
        raise ValueError('Private review does not exactly cover official manifest source uses')
    if review['remaining_material_holds'] or set(statuses)!={'candidate_private'} or not check.get('training_authorization'):
        unresolved=[h['source_id'] for h in review['remaining_material_holds']]
        raise ValueError('Private NC evidence review conditional, not clearance: '+', '.join(unresolved)+'; missing exact role files separately checked')
    return {'scope':'private NC POC only, not production/distribution or external retrieval rights','review_sha256':review_sha,'validation_sha256':validation_sha,'source_count':len(seen),'source_use_count':len(got)}

def read_review(review_evidence, manifest_path, manifest):
    """Require existing independent per-source recording/content rights + alias evidence.

    The original HapticBridge all-stems/quiet/native stereo evidence remains
    a later acceptance gate, not required training inputs for the paper.
    Reuse original policy for documentary evidence, source families and rights.
    """
    if review_evidence is None:
        raise ValueError("Independent source-rights and family review not supplied")
    subset, local = existing_tools()
    p = Path(review_evidence)
    review = subset.read_json(p)
    digest = sha(Path(manifest_path))
    if review.get('schema')=='hb.dnr.private_research_review.v2.proposed':
        if digest!=V2_CANDIDATE_SHA:raise ValueError('Private scope allowed only exact V2')
        return scoped_private_review(p,manifest,review)
    if (review.get("scope") != SCOPE or review.get("manifest_sha256") != digest
            or not isinstance(review.get("reviewer"),str) or not review["reviewer"].strip()
            or not isinstance(review.get("review_reference"),str) or not review["review_reference"].strip()):
        raise ValueError("Independent review not bound to exact prototype panel")
    directory = p.resolve(strict=True).parent
    rights_artifact, evidence_dir = local.evidence_record(directory, review["artifacts"]["rights"], digest)
    result = local.rights_check(rights_artifact, evidence_dir, manifest)
    return result


def gate_status(root_flac, manifest_path, netflix_metadata, hf_metadata, review_evidence=None):
    """Baseline acquisition/rights preflight; no training and no waveform decode."""
    manifest = bound_manifest(manifest_path, netflix_metadata, hf_metadata)
    rows = scan(root_flac, manifest)
    required = [r for r in rows if r["paper_required"]]
    bad = [r for r in required if r["status"] != "verified"]
    # Any optional corrupt file is reported but is not a paper input.
    checks = {"exact_frozen_metadata_and_known_families":True,"all_315_role_stems_verified":not bad,
              "independent_rights_and_families":False}
    review_error = None
    try:
        read_review(review_evidence, manifest_path, manifest)
        checks["independent_rights_and_families"] = True
    except (KeyError, OSError, TypeError, ValueError) as e:
        review_error = str(e)
    status = {"ready":all(checks.values()), "all_splits_verified":not bad, "scope":"paper-faithful DnR-only preliminary training availability; original HapticBridge acceptance unchanged", 
              "candidate_sha256":sha(Path(manifest_path)),"candidate_version":"prospective-v2","independent_proof_sha256":V2_PROOF_SHA,"netflix_metadata_sha256":sha(Path(netflix_metadata)),
              "hf_metadata_sha256":sha(Path(hf_metadata)),"review_evidence_sha256":sha(Path(review_evidence)) if review_evidence is not None and Path(review_evidence).is_file() else None,"split_counts":COUNTS,
              "checks":checks,"gate_pass":all(checks.values()),"review_error":review_error,
              "role_required_files":len(required),"role_verified_files":sum(r["status"]=="verified" for r in required),
              "role_missing_or_invalid_bytes":sum(r["bytes"] for r in bad),
              "full_optional_and_required_files":len(rows), "full_verified_files":sum(r["status"]=="verified" for r in rows),"rows":rows}
    return status, manifest


def _decode(record, path):
    """Decode only after reviewed gate; exact bytes used for hash and decode."""
    with path.open("rb") as f:
        blob = f.read(record["bytes"] + 1)
    if len(blob) != record["bytes"] or hashlib.sha256(blob).hexdigest() != record["sha256"]:
        raise ValueError(f"Source changed after preflight: {record['path']}")
    with sf.SoundFile(io.BytesIO(blob)) as f:
        if f.format != "FLAC" or f.subtype != "PCM_24" or f.samplerate != RATE or f.channels != 1 or f.frames != SCENE_SAMPLES:
            raise ValueError(f"Not exact official DnR mono 48k 60-s PCM24 FLAC: {record['path']}")
        pcm = f.read(dtype="int32", always_2d=False)
    if pcm.shape != (SCENE_SAMPLES,) or np.any(pcm & 255):
        raise ValueError("Unexpected decoded PCM size/precision")
    return (pcm >> 8).astype(np.int32)


def decode_scene(root, scene):
    """Role stems exact aligned 60 s; audit original mix/FG/BG if present (optional)."""
    root = Path(root)
    p = {s: _local_file(root, r["path"], may_be_missing=True) for s,r in scene["files"].items()}
    pcm = {s: _decode(scene["files"][s],p[s]) for s in ROLES}
    alignment = {"official_mono_role_geometry":True,"original_mix_audited":False,"fg_bg_audited":False}
    if p["mixture"].is_file():
        mix = _decode(scene["files"]["mixture"],p["mixture"])
        residual = mix.astype(np.int64) - pcm["speech"] - pcm["music"] - pcm["sfx"]
        if np.max(np.abs(residual)) > 2:
            raise ValueError("Official mixture minus aligned role stems exceeds 2 PCM24 LSB")
        alignment["original_mix_audited"] = True
    if p["sfx_fg"].is_file() and p["sfx_bg"].is_file():
        fg = _decode(scene["files"]["sfx_fg"],p["sfx_fg"])
        bg = _decode(scene["files"]["sfx_bg"],p["sfx_bg"])
        if np.max(np.abs(pcm["sfx"].astype(np.int64)-fg-bg)) > 1:
            raise ValueError("Official combined FX not aligned with FG+BG")
        alignment["fg_bg_audited"] = True
    return np.stack([pcm[s] for s in ROLES]).astype(np.float32)/(1<<23), alignment


@dataclass(frozen=True)
class Spatial:
    pan: float
    delay_samples: int
    delayed_side: int
    width: float


# Local numeric interpretation of paper Sec. 3.1, NOT author code. These ranges
# are fixed prospectively and disclosed in receipt; exact values undocumented.
# panning [-1,1], delay in integer samples (seconds below expressed in ms),
# final M/S width. Speech near center, music near-balanced and wider, SFX
# distributed over frontal/lateral positions. Positive width does not alter mid.
SPATIAL_ASSUMPTIONS = {
    "speech":{"pan":(-.15,.15),"delay_ms":(0.,.3),"width":(.95,1.05)},
    "music":{"pan":(-.35,.35),"delay_ms":(2.,10.),"width":(1.2,1.6)},
    "sfx":{"pan":(-1.,1.),"delay_ms":(0.,3.),"width":(.8,1.2)},
}
PEAK_TARGET = 1.0
DEFAULT_SCENE_CACHE_BYTES = 512 * 1024**2


def seeded(master_seed:int, *parts) -> np.random.Generator:
    payload = json.dumps([int(master_seed),*parts], separators=(",",":"))
    return np.random.default_rng(int.from_bytes(hashlib.sha256(payload.encode()).digest()[:16],"little"))


def spatial_params(split, scene, epoch, master_seed=20270101):
    if split not in COUNTS or epoch < 0:
        raise ValueError("Invalid split/epoch")
    fixed_epoch = epoch if split == "train" else 0
    out = []
    for role in ROLES:
        r = seeded(master_seed, "spatial-params-v1", split, scene, fixed_epoch, role)
        q = SPATIAL_ASSUMPTIONS[role]
        p = float(r.uniform(*q["pan"]))
        d = int(round(r.uniform(*q["delay_ms"])*RATE/1000.))
        # Haas delays the quieter/far ear; ties resolved independently.
        side = 0 if p > 0 else 1 if p < 0 else int(r.integers(0,2))
        out.append(Spatial(p,d,side,float(r.uniform(*q["width"]))))
    return tuple(out)


def spatialize_mono(x: np.ndarray, p: Spatial) -> np.ndarray:
    """Constant-power pan -> one-sided Haas (causal zero-fill) -> M/S width."""
    if x.ndim != 1 or not np.isfinite(x).all() or not -1 <= p.pan <= 1 or p.delay_samples < 0 or p.delayed_side not in (0,1) or p.width < 0 or not math.isfinite(p.width):
        raise ValueError("Invalid waveform/spatial parameters")
    theta = (p.pan+1.0)*math.pi/4.0
    x = np.asarray(x,dtype=np.float32)
    y = np.stack((x*np.float32(math.cos(theta)),x*np.float32(math.sin(theta))))
    if p.delay_samples:
        d = min(len(x),p.delay_samples)
        side = y[p.delayed_side].copy()
        y[p.delayed_side,:d] = 0
        y[p.delayed_side,d:] = side[:-d]
    mid = (y[0]+y[1])*np.float32(.5)
    side = (y[0]-y[1])*np.float32(.5*p.width)
    return np.stack((mid+side,mid-side)).astype(np.float32,copy=False)


def make_stereo(mono_roles: np.ndarray, params: Iterable[Spatial]):
    """All role references kept sample-aligned, shared normalization never per stem.

    Input official 48 kHz already: no needless resampling. The paper states
    joint peak normalization; a shared scalar computed over mixture AND all
    references avoids clipping any target, unlike independent normalization.
    Full-scene normalization precedes cropping; this convention is local.
    """
    ps = tuple(params)
    if mono_roles.ndim != 2 or mono_roles.shape[0] != 3 or len(ps) != 3:
        raise ValueError("Expected 3 aligned mono role stems")
    stems = np.stack([spatialize_mono(x,p) for x,p in zip(mono_roles,ps)])
    mix = stems.sum(axis=0, dtype=np.float32)
    peak = max(float(np.max(np.abs(stems))),float(np.max(np.abs(mix))))
    gain = PEAK_TARGET / peak if peak > 0 else 1.0
    stems *= np.float32(gain)
    # Recompute EXACT sum of the stored float32 references, no independent mastering.
    mix = stems.sum(axis=0,dtype=np.float32)
    # Allow FP32 roundoff only, protect clip bound for all stored tensors.
    rounded_peak = max(float(np.max(np.abs(stems))),float(np.max(np.abs(mix))))
    if rounded_peak > 1+4*np.finfo(np.float32).eps:
        raise ValueError("Joint normalization overflow")
    if rounded_peak > 1:
        correction = np.nextafter(np.float32(1./rounded_peak), np.float32(0.))
        stems *= correction
        gain *= float(correction)
        mix = stems.sum(axis=0,dtype=np.float32)
    if max(float(np.max(np.abs(stems))),float(np.max(np.abs(mix)))) > 1:
        raise ValueError("Shared peak rounding correction failed")
    return mix, stems, {"shared_gain":gain,"pre_normalization_peak":peak,"parameters":[asdict(p) for p in ps]}


def segment_starts(split, scene, epoch, master_seed=20270101):
    """11 contiguous full 512-frame examples/60 s, no scene-crossing overlap.
    Paper only specifies 512 frames; local train offset covers discarded tail
    with deterministic epoch variation; held splits fixed crop schedule.
    """
    if split not in COUNTS or epoch < 0:
        raise ValueError("Invalid split/epoch")
    leftover = SCENE_SAMPLES - SEGMENTS_PER_SCENE*SEGMENT_SAMPLES
    off = int(seeded(master_seed, "crop-offset-v1", split, scene, epoch).integers(0,leftover+1)) if split=="train" else leftover//2
    return tuple(off+i*SEGMENT_SAMPLES for i in range(SEGMENTS_PER_SCENE))


class PaperDNrDataset(Dataset):
    """Reviewed DnR-only dataset. Never instantiate test before explicit unlock.

    Returns CPU float32 torch tensors mixture [2,N], roles [3,2,N]. Role order
    speech/music/sfx. Non-speech target is roles[1]+roles[2] in user's model.
    Byte-budget LRU of deterministic whole-scene stereo references per epoch;
    no disk cache or test leakage. Transient decode/augmentation buffers are
    separate from persistent LRU byte accounting. Gate checks raw hashes before decoder.
    """
    def __init__(self, root_flac, manifest_path, netflix_metadata, hf_metadata,
                 review_evidence, *, split="train", epoch=0, master_seed=20270101,
                 allow_test=False, scene_cache_bytes=DEFAULT_SCENE_CACHE_BYTES):
        if not isinstance(scene_cache_bytes,int) or scene_cache_bytes < 0:
            raise ValueError("scene_cache_bytes must be nonnegative integer bytes")
        if split not in COUNTS or (split=="test" and allow_test is not True):
            raise ValueError("Test remains sealed; explicit final-evaluation unlock required")
        status, manifest = gate_status(root_flac,manifest_path,netflix_metadata,hf_metadata,review_evidence)
        if status["gate_pass"] is not True:
            failed = [k for k,v in status["checks"].items() if not v]
            raise ValueError("Representative paper baseline NO-GO: "+", ".join(failed))
        self.root = Path(root_flac)
        self.split = split
        self.master_seed = int(master_seed)
        self.scenes = tuple(sorted((r for r in manifest["scenes"] if r["split"]==split),key=lambda x:x["scene"]))
        self.gate = status
        # Bind exact training inputs and review, never optional integrity files,
        # local path, time or availability error strings (stable for checkpoint resume).
        receipt_keys = ("ready","all_splits_verified","candidate_sha256","candidate_version","independent_proof_sha256","netflix_metadata_sha256",
                        "hf_metadata_sha256","review_evidence_sha256","split_counts","checks",
                        "role_required_files","role_verified_files")
        self.gate_receipt = {k:status[k] for k in receipt_keys}
        role_rows = [{k:r[k] for k in ("split","scene","stem","path","bytes","sha256")} for r in status["rows"] if r["paper_required"]]
        self.gate_receipt["role_files_sha256"] = hashlib.sha256(json.dumps(role_rows,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        self.scene_cache_bytes = scene_cache_bytes
        self._cache = OrderedDict()
        self._cache_bytes = 0
        self._cache_peak_bytes = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._cache_evictions = 0
        self.set_epoch(epoch)

    def set_epoch(self, epoch):
        if not isinstance(epoch,int) or epoch < 0:
            raise ValueError("Expected nonnegative integer epoch")
        e = epoch if self.split == "train" else 0
        if getattr(self,"epoch",None) != e:
            self._cache.clear()
            self._cache_bytes = 0
        self.epoch = e

    @property
    def scene_cache_stats(self):
        """Cumulative counters, current/peak persistent array bytes; not timing evidence."""
        return {"capacity_bytes":self.scene_cache_bytes,"current_bytes":self._cache_bytes,
                "peak_bytes": self._cache_peak_bytes,"hits":self._cache_hits,
                "misses":self._cache_misses,"evictions":self._cache_evictions,
                "cached_scenes":len(self._cache)}

    def _evict_to_fit(self, new_bytes):
        while self._cache and self._cache_bytes+new_bytes > self.scene_cache_bytes:
            _,old=self._cache.popitem(last=False)
            self._cache_bytes -= old[0].nbytes+old[1].nbytes
            self._cache_evictions += 1

    def __len__(self):
        return len(self.scenes)*SEGMENTS_PER_SCENE

    def __getitem__(self,index):
        if not 0 <= index < len(self):
            raise IndexError(index)
        i,j = divmod(int(index), SEGMENTS_PER_SCENE)
        scene = self.scenes[i]
        key = (scene["scene"],self.epoch)
        if key in self._cache:
            self._cache_hits += 1
            self._cache.move_to_end(key)
            mix,stems,receipt,alignment = self._cache[key]
        else:
            self._cache_misses += 1
            # Evict before building a cacheable scene; transient working arrays
            # still add to process RSS. Cache contents cannot change data draws.
            budget_hint = SCENE_SAMPLES * 8 * np.dtype(np.float32).itemsize
            if budget_hint <= self.scene_cache_bytes:
                self._evict_to_fit(budget_hint)
            mono,alignment = decode_scene(self.root,scene)
            mix,stems,receipt = make_stereo(mono,spatial_params(self.split,scene["scene"],self.epoch,self.master_seed))
            size = mix.nbytes+stems.nbytes
            if size <= self.scene_cache_bytes and self.scene_cache_bytes > 0:
                self._evict_to_fit(size)
                self._cache[key] = (mix,stems,receipt,alignment)
                self._cache_bytes += size
                self._cache_peak_bytes = max(self._cache_peak_bytes,self._cache_bytes)
            assert 0 <= self._cache_bytes <= self.scene_cache_bytes

        start = segment_starts(self.split,scene["scene"],self.epoch,self.master_seed)[j]
        end = start+SEGMENT_SAMPLES
        # Copies prevent dataset users from mutating cached audio and targets.
        return torch.from_numpy(mix[:,start:end].copy()), torch.from_numpy(stems[:,:,start:end].copy())


def import_authorized_archive(archive, root_flac, manifest, *, split):
    """Import only exact, already user-supplied official paths (tar/tar.gz/ZIP).

    No fetching, symlink/traversal, replacement of existing data, extra contents,
    or waveform decoding. Split is explicit so test material may remain sealed
    and can be hash-verified separately. All selected members are exact publisher
    bytes. A failed import is no approval/training clearance.
    """
    root = Path(root_flac)
    if split not in COUNTS:
        raise ValueError("Explicit frozen split required")
    expected = {r["path"]:r for r in file_rows(manifest) if r["split"]==split}
    allowed_dirs = {str(PurePosixPath(n).parent) for n in expected}|{"flac",f"flac/{split}"}
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Unsafe destination flac root")
    archive = Path(archive)
    seen = set()
    receipts=[]
    def one(name,size,stream):
        if name not in expected or name in seen:
            raise ValueError(f"Unexpected or duplicate archive path: {name}")
        seen.add(name)
        r=expected[name]
        if size != r["bytes"]:
            raise ValueError(f"Wrong official member length: {name}")
        blob=stream.read(size+1)
        if len(blob)!=size or hashlib.sha256(blob).hexdigest()!=r["sha256"]:
            raise ValueError(f"Wrong publisher hash: {name}")
        p=_local_file(root,name,may_be_missing=True)
        if p.exists():
            verify_hash(r,p)
        else:
            p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            p=_local_file(root,name,may_be_missing=True)
            # File mode private; x avoids replacing an existing partial/file.
            with p.open("xb") as f:
                f.write(blob)
            os.chmod(p,0o600)
            verify_hash(r,p)
        receipts.append(name)
    metadata_seen=set()
    def preflight_member(name,size):
        if name not in expected or name in metadata_seen:
            raise ValueError(f"Unexpected or duplicate archive path: {name}")
        if size != expected[name]["bytes"]:
            raise ValueError(f"Wrong official member length: {name}")
        metadata_seen.add(name)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            members=[]
            for m in z.infolist():
                mode=(m.external_attr>>16)&0xffff
                if m.is_dir():
                    if m.filename.rstrip("/") not in allowed_dirs or stat.S_ISLNK(mode): raise ValueError("Unexpected ZIP directory")
                    continue
                if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0,stat.S_IFREG)) or m.flag_bits & 1:
                    raise ValueError("Nonregular/encrypted ZIP member")
                preflight_member(m.filename,m.file_size)
                members.append(m)
            for m in members:
                with z.open(m) as f: one(m.filename,m.file_size,f)
    else:
        with tarfile.open(archive,mode="r:*") as t:
            members=[]
            for m in t:
                if m.isdir():
                    if m.name.rstrip("/") not in allowed_dirs: raise ValueError("Unexpected TAR directory")
                    continue
                if not m.isfile(): raise ValueError("Nonregular TAR member")
                preflight_member(m.name,m.size)
                members.append(m)
            for m in members:
                with t.extractfile(m) as f: one(m.name,m.size,f)
    if not receipts: raise ValueError("No official files imported")
    return receipts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root-flac",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--netflix-metadata",type=Path,required=True)
    p.add_argument("--hf-metadata",type=Path,required=True)
    p.add_argument("--review-evidence",type=Path)
    p.add_argument("--output",type=Path,required=True,help="New hash-only status JSON")
    p.add_argument("--import-archive",type=Path,help="Already provided official recording archive; never a URL")
    p.add_argument("--import-split",choices=list(COUNTS))
    a=p.parse_args()
    if bool(a.import_archive)!=bool(a.import_split): p.error("Provide both --import-archive and --import-split")
    if a.import_archive:
        m=bound_manifest(a.manifest,a.netflix_metadata,a.hf_metadata)
        imported=import_authorized_archive(a.import_archive,a.root_flac,m,split=a.import_split)
        print("Hash-verified official imported files",len(imported))
    status,_=gate_status(a.root_flac,a.manifest,a.netflix_metadata,a.hf_metadata,a.review_evidence)
    with a.output.open("x",encoding="utf-8") as f: json.dump(status,f,indent=2); f.write("\n")
    print(json.dumps({k:v for k,v in status.items() if k!="rows"},indent=2))
    return 0 if status["gate_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
