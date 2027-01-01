"""Input-only Phase 1 DX replacement preflight; not a training runner.

Control generator and every non-DX sample pass through unchanged. Candidate
replacement is permitted only on a frozen successful isolated speech draw.
Rights, prior exposure and development exclusions remain external requirements.
"""
from copy import deepcopy
from collections import Counter
import math
import numpy as np
from on_demand_curriculum import Sample, _activity, _rng, digest, canonical
from recording_deck_curriculum import recording_identity

SCHEMA = "HB-DX-PAIRED-REPLACEMENT-1"
QUIET_LO, QUIET_HI = 10**(-70/20), 10**(-35/20)


class PairedIntegrityError(RuntimeError):
    """Frozen plan failure; must abort, never be treated as a skipped draw."""


def _master(wave, cfg):
    peak = float(np.abs(wave).max())
    return min(1., cfg.common_peak_limit/peak) if peak else 1.


def _history(x, stop, frames, cfg):
    # Model-local 128-sample history bins, not 5ms renderer output.
    n = frames*128
    if stop < n:
        raise ValueError("Control context below prospective history requirement")
    rms = np.sqrt(np.mean(x[:, stop-n:stop].astype(np.float64).reshape(2, frames, 128)**2,
                          axis=(0, 2)))
    return float((rms >= max(cfg.min_active_rms, .01*rms.max(initial=0.))).mean())


def _support(x, lo, hi, cfg):
    score = x[:, lo:hi]
    active, rms = _activity(score, cfg)
    past, _ = _activity(x[:, :lo], cfg)
    quiet = active & (rms >= QUIET_LO) & (rms <= QUIET_HI)
    return {"rms": float(np.sqrt(np.mean(score.astype(np.float64)**2))),
            "peak": float(np.abs(score).max()),
            "active": int(active.sum()), "occ": float(active.mean()),
            "quiet_occ": float(quiet.mean()), "history": float(past.mean()),
            "recent_history": _history(x, lo, 4, cfg),
            "long_history": _history(x, lo, 32, cfg),
            "score_seconds": (hi-lo)/48000}


def _fingerprint(s):
    return {"mixture": digest(s.mixture.tobytes()), "target": digest(s.targets.tobytes()),
            "metadata": digest(canonical(s.metadata)), "score": [s.score_start, s.score_stop]}


def _size48(row):
    return ((row.end-row.start)*48000 + row.sample_rate-1)//row.sample_rate


def _window(s, oldrow, row, bank, start, cfg):
    m = s.metadata
    if (len(m["sources"]) != 1 or m["roles"] != ["speech"] or m["phase"] != 1
            or m["split"] != "train" or m["static_stereo"]):
        raise ValueError("Require ordinary isolated DX")
    r = m["sources"][0]
    if r["spatial"] is not None:
        raise ValueError("Unexpected spatial placement")
    lo, hi = s.score_start, s.score_stop
    a, b = r["source_crop_48k"]
    u, v = r["scene_interval_48k"]
    length = b-a
    if (row.role != "speech" or row.split != "train" or oldrow.channels != row.channels
            or oldrow.native_stereo != row.native_stereo or row.sha256 == oldrow.sha256):
        return None
    native = bank.decode(row)
    n = native.shape[-1]
    if v-u != length or not 0 <= start <= n-length:
        return None
    if bool(start) != bool(a) or (start+length < n) != (b < _size48(oldrow)):
        return None
    crop = native[:, start:start+length].copy()
    fade = r["edge_fade_samples"]
    if fade and start:
        crop[:, :fade] *= np.linspace(0., 1., fade, dtype=np.float32)
    if fade and start+length < n:
        crop[:, -fade:] *= np.linspace(1., 0., fade, dtype=np.float32)
    wave = np.zeros_like(s.mixture)
    wave[:, u:v] = crop
    native_active, _ = _activity(wave[:, lo:hi], cfg)
    if not native_active.any():
        return None
    native_score_rms = float(np.sqrt(np.mean(wave[:, lo:hi].astype(np.float64)**2)))
    wave *= np.float32(r["source_gain"])
    master = _master(wave, cfg)
    if master != m["common_mastering_gain"]:
        return None
    target = np.zeros_like(s.targets)
    target[0] = wave
    target *= np.float32(master)
    mixture = target.sum(axis=0)
    if not np.isfinite(mixture).all() or float(np.abs(mixture).max()) > cfg.common_peak_limit+1e-6:
        return None
    z = deepcopy(m)
    z["sources"][0].update(id=row.id,component=bank.component[row.id],families=row.families,
                           leakage_component=bank.leakage_component[row.id],source_sha256=row.sha256,
                           decoded_sha256=bank.decoded_hashes[row.id],native_rate=row.sample_rate,
                           native_interval=[row.start,row.end],source_crop_48k=[start,start+length],
                           native_stereo=row.native_stereo,native_scored_rms=native_score_rms,
                           active_scored_blocks=int(native_active.sum()))
    z.update(mixture_sha256=digest(mixture.tobytes()),target_sha256=digest(target.tobytes()),
             mixture_peak=float(np.abs(mixture).max()),overlapping_active_blocks=int(native_active.sum()),
             bank_index_sha256=[i["sha256"] for i in bank.indexes])
    if "selection_deck" in z:
        # Nominal old draw index is not candidate deck exposure.
        z["selection_deck"] = {"schema":SCHEMA,"deck":"dx-replacement",
            "role_draw":m["selection_deck"]["role_draw"],"recording_identity":recording_identity(row)}
    z["replacement"] = {"schema":SCHEMA,"old_id":oldrow.id,"old_sha256":oldrow.sha256,"old_draw":m["index"]}
    return Sample(mixture,target,lo,hi,z)


def _candidate_starts(s, oldrow, row, seed, windows):
    a,b=s.metadata["sources"][0]["source_crop_48k"]
    length=b-a
    n=_size48(row)
    left,right=bool(a),b<_size48(oldrow)
    low=1 if left else 0
    high=n-length-(1 if right else 0)
    if not left:
        high=min(high,0)
    if not right:
        low=max(low,n-length)
    if low>high:
        return []
    rng=_rng(seed,SCHEMA,s.metadata["index"],row.id)
    return rng.sample(range(low,high+1),min(windows,high-low+1))


def _bank_guard(old, combined, candidate_ids):
    if any(combined.by_id.get(r.id)!=r for r in old.rows):
        raise ValueError("Original bank row modified or missing")
    if set(combined.by_id)-set(old.by_id)!=set(candidate_ids):
        raise ValueError("Combined bank contains unreviewed or missing additive rows")
    rows=[combined.by_id[i] for i in sorted(set(candidate_ids))]
    if len(rows)!=len(candidate_ids) or any(r.split!="train" or r.role!="speech" for r in rows):
        raise ValueError("Unique train-only DX required")
    old_hashes={r.sha256 for r in old.rows}
    old_recordings={recording_identity(r) for r in old.rows}
    new_recordings=[recording_identity(r) for r in rows]
    if (any(r.id in old.by_id or r.sha256 in old_hashes for r in rows)
            or old_recordings.intersection(new_recordings) or len(set(new_recordings))!=len(new_recordings)):
        raise ValueError("Duplicate candidate original")
    # Combined SourceBank validates family+raw split closure; original deck
    # remains independent of added rows even if TRAIN uploader families overlap.
    from recording_deck_curriculum import RecordingDeckSourceBank
    RecordingDeckSourceBank(combined)
    return rows


def freeze_pairs(gen, combined, candidate_ids, indices, *, seed, max_db, max_occ,
                 max_history, max_peak_db, max_quiet_occ, windows=8):
    """One deterministic recording pass; unmatched successful DX stays identical.
    All tolerances supplied prospectively. No model output or heldout decode.
    Indices must be exact successful control attempts from preflight.
    """
    vals=(max_db,max_occ,max_history,max_peak_db,max_quiet_occ)
    if not all(math.isfinite(v) and v>0 for v in vals) or max(max_occ,max_history,max_quiet_occ)>1 or windows<1:
        raise ValueError("Prospective support limits")
    rows=_bank_guard(gen.bank,combined,candidate_ids)
    ids=list(indices)
    if len(set(ids))!=len(ids) or ids!=sorted(ids):
        raise ValueError("Chronological unique attempts required")
    groups={};reverse={};counts=Counter();used=set();used_control=set();slots=[]
    for i in ids:
        s=gen.sample(1,"train",i,roles=("speech",))
        src=s.metadata["sources"][0]
        oldrow=gen.bank.by_id[src["id"]]
        crecord=recording_identity(oldrow)
        cg=combined.leakage_component[oldrow.id]
        st=_support(s.mixture,s.score_start,s.score_stop,gen.config)
        item={"index":i,"control":_fingerprint(s),"control_group":cg,"control_recording":crecord,
              "control_support":st,"replacement":None}
        if crecord not in used_control:
            ordered=sorted(rows,key=lambda r:(counts[combined.leakage_component[r.id]],digest(f"{seed}:{i}:{r.id}".encode())))
            for row in ordered:
                rec=recording_identity(row);g=combined.leakage_component[row.id]
                if rec in used or (cg in groups and groups[cg]!=g) or (g in reverse and reverse[g]!=cg):
                    continue
                for start in _candidate_starts(s,oldrow,row,seed,windows):
                    out=_window(s,oldrow,row,combined,start,gen.config)
                    if out is None:
                        continue
                    t=_support(out.mixture,out.score_start,out.score_stop,gen.config)
                    if min(t["rms"],st["rms"],t["peak"],st["peak"])<=0:
                        continue
                    delta=abs(20*math.log10(t["rms"]/st["rms"]))
                    peak_delta=abs(20*math.log10(t["peak"]/st["peak"]))
                    if (delta>max_db or peak_delta>max_peak_db or abs(t["occ"]-st["occ"])>max_occ
                            or abs(t["quiet_occ"]-st["quiet_occ"])>max_quiet_occ
                            or any(abs(t[key]-st[key])>max_history for key in ("history","recent_history","long_history"))):
                        continue
                    item["replacement"]={"id":row.id,"source_sha256":row.sha256,"recording_identity":rec,"group":g,
                                         "crop_start":start,"support":t,"sample":_fingerprint(out),
                                         "rms_difference_db":delta,"peak_difference_db":peak_delta}
                    groups[cg]=g;reverse[g]=cg;counts[g]+=1;used.add(rec);used_control.add(crecord)
                    break
                if item["replacement"] is not None:
                    break
        slots.append(item)
    return {"schema":SCHEMA,"seed":seed,"tolerances":{"max_db":max_db,"max_occ":max_occ,"max_history":max_history,
            "max_peak_db":max_peak_db,"max_quiet_occ":max_quiet_occ,"windows":windows},
            "old_index_hashes":[x["sha256"] for x in gen.bank.indexes],
            "combined_index_hashes":[x["sha256"] for x in combined.indexes],
            "candidate_ids":sorted(candidate_ids),"group_pairs":groups,"replacement_group_counts":dict(counts),"slots":slots}


class PairedDXGenerator:
    def __init__(self, original, combined, plan, arm):
        if arm not in ("control","candidate") or plan["schema"]!=SCHEMA:
            raise ValueError("Arm/plan")
        if (plan["old_index_hashes"]!=[x["sha256"] for x in original.bank.indexes]
                or plan["combined_index_hashes"]!=[x["sha256"] for x in combined.indexes]):
            raise ValueError("Bank changed")
        if len({s["index"] for s in plan["slots"]})!=len(plan["slots"]):
            raise ValueError("Duplicate slots")
        _bank_guard(original.bank,combined,plan["candidate_ids"])
        self.original=original;self.combined=combined;self.arm=arm
        self.slots={s["index"]:s for s in plan["slots"]}

    def __getattr__(self,name):
        return getattr(self.original,name)

    def sample(self,phase,split,index,**kw):
        frozen_dx=(phase==1 and split=="train" and kw.get("roles")==("speech",)
                   and kw.get("family") is None and index in self.slots)
        try:
            s=self.original.sample(phase,split,index,**kw)
        except ValueError as exc:
            if frozen_dx:
                raise PairedIntegrityError("Previously successful frozen DX draw failed") from exc
            raise
        if phase!=1 or split!="train" or s.metadata["roles"]!=["speech"]:
            return s
        if kw.get("roles")!=("speech",) or kw.get("family") is not None:
            raise PairedIntegrityError("Frozen explicit DX scheduling required")
        v=self.slots.get(index)
        if v is None or _fingerprint(s)!=v["control"]:
            raise PairedIntegrityError("Unplanned or changed control draw")
        r=v["replacement"]
        if self.arm=="control" or r is None:
            return s
        oldrow=self.original.bank.by_id[s.metadata["sources"][0]["id"]]
        row=self.combined.by_id[r["id"]]
        if row.sha256!=r["source_sha256"] or recording_identity(row)!=r["recording_identity"]:
            raise PairedIntegrityError("Candidate bytes changed")
        try:
            out=_window(s,oldrow,row,self.combined,r["crop_start"],self.original.config)
        except ValueError as exc:
            raise PairedIntegrityError("Frozen candidate source validation failed") from exc
        if out is None or _fingerprint(out)!=r["sample"]:
            raise PairedIntegrityError("Frozen candidate draw changed")
        return out
