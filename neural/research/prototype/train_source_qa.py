"""Train-only natural level/activity census for the existing isolated generator.

Research utility: no training/model/renderer, no held-out media decoding, no
normalization or new gain. Uses the exact SourceBank decoder and a fixed-source
view of the unchanged OnDemandGenerator. Resumable private SQLite result rows.
"""
from __future__ import annotations
import argparse
from collections import defaultdict, Counter
from dataclasses import asdict, replace
import hashlib
import json
import math
import os
import stat
import io
from pathlib import Path
import sqlite3
import time

import numpy as np

from on_demand_curriculum import (
    SourceBank, OnDemandGenerator, GeneratorConfig, RATE, HOP, ROLES,
    canonical, digest, _role, _split,
)
from recording_deck_curriculum import recording_identity

SCHEMA = "HB-TRAIN-SOURCE-LEVEL-QA-1"
DEFAULT_SEED = 20270102
DEFAULT_WINDOWS = 8


def corpus_identity(row):
    p=row.provenance.get("provenance",{})
    if not isinstance(p,dict):p={}
    if p.get("corpus") or p.get("upstream_corpus"):
        return str(p.get("corpus") or p.get("upstream_corpus"))
    if p.get("archive_sha256") and str(p.get("member","")).startswith("LibriSpeech/"):
        return "LibriSpeech"
    if p.get("original_freesound_id") is not None or p.get("fsd_clip_id") is not None:
        return "FSD50K/Freesound"
    for key in ("collection","dataset","provider","type"):
        if p.get(key):return str(p[key])
    return "unresolved-corpus-provenance"


def asset_key(row):
    return (str(row.path),row.sha256,row.sample_rate,row.samples,row.channels)


def interval_key(row):
    return (*asset_key(row),row.start,row.end)


def dbfs(value):
    return 20*math.log10(value) if value>0 and math.isfinite(value) else None


def quant(values):
    a=np.asarray([x for x in values if x is not None],np.float64)
    if not len(a):return {"known":0}
    return {"known":len(a),"min":float(a.min()),"p10":float(np.percentile(a,10)),
            "median":float(np.median(a)),"p90":float(np.percentile(a,90)),"max":float(a.max())}


def full_interval_stats(wave,cfg):
    """Chunked direct statistics on the actual decoded 48k source waveform."""
    if wave.ndim!=2 or wave.shape[0]!=2 or wave.shape[1]<=0:
        raise ValueError("Unexpected SourceBank decoded geometry")
    length=wave.shape[1];energy=0.;peak=0.;blocks=[]
    # Align chunks to the existing renderer hop; trailing partial block counted
    # in the exact whole-interval RMS/peak, explicitly excluded from occupancy.
    chunk=RATE*4
    for i in range(0,length,chunk):
        a=wave[:,i:i+chunk].astype(np.float64)
        if not np.isfinite(a).all():raise ValueError("Nonfinite audio")
        energy+=float(np.sum(a*a));peak=max(peak,float(np.abs(a).max()))
        n=a.shape[1]//HOP*HOP
        if n:blocks.append(np.sqrt(np.mean(a[:,:n].reshape(2,-1,HOP)**2,axis=(0,2))))
    rms=math.sqrt(energy/max(1,wave.size))
    block=np.concatenate(blocks) if blocks else np.empty(0)
    limit=max(cfg.min_active_rms,.01*float(block.max(initial=0.)))
    active=int((block>=limit).sum())
    return {"samples_48k":length,"duration_seconds":length/RATE,
            "rms":rms,"rms_dbfs":dbfs(rms),"peak":peak,"peak_dbfs":dbfs(peak),
            "complete_5ms_blocks":int(len(block)),"unscored_partial_tail_samples":length%HOP,
            "active_relative_threshold_rms":limit,"active_5ms_blocks":active,
            "active_5ms_fraction":active/len(block) if len(block) else None,
            "block_rms_dbfs_quantiles":quant([dbfs(float(v)) for v in block]),
            "zero_5ms_blocks":int((block==0).sum())}


class FixedSourceView:
    """The original scene generator operates unchanged, but on one exact row."""
    def __init__(self,base,row,wave):
        if row.split!="train":raise ValueError("QA media access is train-only")
        self.base=base;self.row=row;self.wave=wave
        self.decoded_hashes={row.id:digest(wave.tobytes())}
    def __getattr__(self,k):return getattr(self.base,k)
    def decode(self,row):
        if row.id!=self.row.id or row.split!="train":
            raise ValueError("QA fixed view cannot decode another source")
        return self.wave
    def sample_family(self,split,role,draw,seed,*,excluded=(),excluded_leakage=(),family=None):
        r=self.row
        if (_split(split)!="train" or _role(role)!=r.role or family is not None
            or self.base.component[r.id] in excluded or self.base.leakage_component[r.id] in excluded_leakage):
            raise ValueError("QA fixed source incompatible with request")
        return r,self.base.component[r.id]


def window_stats(base,row,wave,seed,count,cfg):
    # Source-specific deterministic seed; geometry distributions exactly those
    # of OnDemandGenerator, with no semantic/role-specific gain or crop rule.
    derived=int.from_bytes(hashlib.sha256(canonical([int(seed),row.id])).digest()[:8],"big")
    gen=OnDemandGenerator(FixedSourceView(base,row,wave),seed=derived,config=cfg)
    result=[]
    for n in range(count):
        try:
            s=gen.sample(1,"train",n,roles=(row.role,))
        except ValueError as exc:
            # Failed geometry is evidence; never substitute another source.
            result.append({"window":n,"error":str(exc).split(":")[-1].strip()})
            continue
        meta=s.metadata;r=meta["sources"][0]
        gain=r["source_gain"]*meta["common_mastering_gain"]
        target=s.targets[ROLES.index(row.role),:,s.score_start:s.score_stop]
        # Inverse scale is a scalar measurement only; no amplified waveform is
        # produced or passed to any renderer/model. Float32 roundoff is explicit.
        postpeak=float(np.abs(target).max())
        npeak=postpeak/gain if gain>0 else None
        rms=float(r["native_scored_rms"])
        score_blocks=(s.score_stop-s.score_start)//HOP
        result.append({"window":n,"geometry_attempt":meta["attempt"],
                       "native_scored_rms":rms,"native_scored_rms_dbfs":dbfs(rms),
                       "native_scored_peak_estimate":npeak,"native_scored_peak_dbfs_estimate":dbfs(npeak) if npeak is not None else None,
                       "post_gain_scored_rms_dbfs":dbfs(rms*gain),
                       "source_gain_db":dbfs(r["source_gain"]),"common_mastering_gain":meta["common_mastering_gain"],
                       "source_crop_samples_48k":r["source_crop_48k"][1]-r["source_crop_48k"][0],
                       "score_samples":meta["score_samples"],"active_scored_blocks":r["active_scored_blocks"],
                       "active_scored_fraction":r["active_scored_blocks"]/score_blocks})
    return result


class NativePCMUnavailable(Exception):
    """Optimizer-only path unsupported; original verified decoder may proceed."""


def read_verified_pcm(row,max_file_bytes):
    """Exact local PCM read, crop-before-resample, same semantics as SourceBank.

    No network or implicit source fallback. Restrict libsndfile to integer PCM
    WAV/FLAC. Validate compressed/raw bytes and native geometry independently.
    """
    if row.split!="train":raise ValueError("Native QA decoding is train-only")
    if row.path.suffix.lower() not in (".wav",".flac"):
        raise NativePCMUnavailable("Non-PCM-container fallback")
    try:import soundfile as sf
    except ImportError as e:raise NativePCMUnavailable("libsndfile unavailable") from e
    p=row.path;st=p.lstat()
    if p.is_symlink() or not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=max_file_bytes:
        raise ValueError("Invalid source file")
    with p.open("rb") as f:
        opened=os.fstat(f.fileno())
        if (opened.st_dev,opened.st_ino,opened.st_size)!=(st.st_dev,st.st_ino,st.st_size):
            raise ValueError("Source changed during open")
        raw=f.read(max_file_bytes+1)
    if len(raw)!=st.st_size or digest(raw)!=row.sha256:
        raise ValueError("Raw source hash mismatch")
    try:
        with sf.SoundFile(io.BytesIO(raw)) as f:
            fmt,subtype=f.format,f.subtype
            if fmt not in ("WAV","WAVEX","RF64","FLAC") or subtype not in ("PCM_16","PCM_24","PCM_32","PCM_U8","PCM_S8"):
                raise NativePCMUnavailable("Non-integer PCM format")
            if (f.samplerate,f.channels,len(f))!=(row.sample_rate,row.channels,row.samples):
                raise NativePCMUnavailable("Native geometry mismatch")
            if f.seek(row.start)!=row.start:
                raise NativePCMUnavailable("Native seek mismatch")
            a=f.read(row.end-row.start,dtype="float32",always_2d=True).T.copy()
    except (RuntimeError,OSError) as e:
        raise NativePCMUnavailable("Native parser unavailable") from e
    if a.shape!=(row.channels,row.end-row.start):
        raise NativePCMUnavailable("Native interval geometry mismatch")
    if row.sample_rate!=RATE:
        from scipy.signal import resample_poly
        g=math.gcd(row.sample_rate,RATE)
        a=np.asarray(resample_poly(a,RATE//g,row.sample_rate//g,axis=-1),dtype=np.float32)
    if row.channels==1:a=np.repeat(a,2,axis=0)
    a=np.ascontiguousarray(a,dtype=np.float32)
    if not np.isfinite(a).all():raise NativePCMUnavailable("Nonfinite native waveform")
    a.flags.writeable=False
    return a,(fmt,subtype,row.sample_rate,row.channels)


class VerifiedNativeDecoder:
    """Opt-in faster QA PCM path with exact per-codec-geometry runtime parity.

    First real file in every integer-PCM format/subtype/rate/channel group is
    decoded independently by the unchanged FFmpeg SourceBank and compared
    bit-for-bit. A failed group uses only the original decoder. Subsequent eligible
    sources retain exact SHA/geometry checks and the same crop/resampler; unsupported
    WAV variants, MP3, Ogg or parser/geometry mismatches fall back. This is a
    QA-only fast path, not a production decoder or claim of all-file parity.
    """
    def __init__(self,base):
        self.base=base;self.groups={}
    def decode(self,row):
        if row.split!="train":raise ValueError("QA decoding is train-only")
        native_calls=0;ffmpeg_calls=0;parity=None;combo=None
        if row.path.suffix.lower() in (".wav",".flac"):
            native_calls=1
            try:wave,combo=read_verified_pcm(row,self.base.max_file_bytes)
            except NativePCMUnavailable:
                wave=self.base.decode(row);ffmpeg_calls=1;mode="native_unavailable_original_fallback"
            else:
                if combo not in self.groups:
                    direct=self.base.decode(row);ffmpeg_calls=1
                    exact=(wave.shape==direct.shape and np.array_equal(wave,direct)
                           and digest(wave.tobytes())==digest(direct.tobytes()))
                    self.groups[combo]=(exact,digest(direct.tobytes()))
                    parity=self.groups[combo][1]
                    if exact:mode="native_first_combo_exact_parity"
                    else:wave=direct;mode="native_combo_mismatch_original_fallback"
                else:
                    ok,parity=self.groups[combo]
                    if ok:mode="native_verified_combo"
                    else:wave=self.base.decode(row);ffmpeg_calls=1;mode="native_combo_mismatch_original_fallback"
        else:
            wave=self.base.decode(row);ffmpeg_calls=1;mode="original_non_pcm_fallback"
        return wave,{"mode":mode,"native_format_key":list(combo) if combo else None,
                     "native_combo_parity_sha256":parity,"native_attempts":native_calls,
                     "original_ffmpeg_decode_calls":ffmpeg_calls,
                     "decode_calls":native_calls+ffmpeg_calls}


class AssetDecoder:
    """Reuse only exact native-rate intervals or proven native-48k whole assets.

    DnR stems commonly contain distinct source intervals with the same raw SHA.
    For multi-interval groups at native 48k, SourceBank.decode on a synthetic
    full-interval view retains the exact raw verify/PCM/mono duplication. Crop
    commutes with mono duplication and *no resampling*. A direct SourceBank
    interval on each reused asset must be bit-identical before reuse is allowed.
    Non-48k sources retain original crop-before-resample exactly and are decoded
    directly. All rows must refer to the same verified path/native geometry.
    """
    def __init__(self,base,fast_native=False):
        self.base=base;self.original_decode_calls=0
        self.fast=VerifiedNativeDecoder(base) if fast_native else None
    def decode_group(self,rows):
        if not rows or any(x.split!="train" for x in rows):
            raise ValueError("Only training rows may enter QA decode")
        if len({asset_key(x) for x in rows})!=1:
            raise ValueError("Raw group geometry mismatch")
        group=rows[0];unique=len({interval_key(x) for x in rows})
        # Parity costs one extra decode; use whole-asset reuse only if it saves
        # at least one direct decode over 3+ distinct intervals.
        reuse_whole=(not self.fast and group.sample_rate==RATE and unique>=3)
        full=None;parity=None;start_key=None;start_wave=None
        asset_decode_seconds=0.;asset_decode_calls=0
        if reuse_whole:
            t=time.monotonic()
            whole=replace(group,id="qa-native-asset:"+group.sha256,start=0,end=group.samples)
            full=self.base.decode(whole);self.original_decode_calls+=1;asset_decode_calls+=1
            direct=self.base.decode(group);self.original_decode_calls+=1;asset_decode_calls+=1
            candidate=np.ascontiguousarray(full[:,group.start:group.end])
            if not np.array_equal(candidate,direct) or digest(candidate.tobytes())!=digest(direct.tobytes()):
                raise ValueError("Native raw-asset crop parity failed; no reuse")
            parity=digest(direct.tobytes())
            start_key=interval_key(group);start_wave=direct
            asset_decode_seconds=time.monotonic()-t
        previous_key=None;previous_wave=None
        for i,r in enumerate(rows):
            t=time.monotonic();calls=0;mode="direct";extra={}
            key=interval_key(r)
            if full is not None:
                if key==start_key:
                    wave=start_wave
                else:
                    wave=np.ascontiguousarray(full[:,r.start:r.end])
                    wave.flags.writeable=False
                mode="native48k_verified_asset_slice"
            elif key==previous_key:
                # Exact same path, publisher hash, native format and interval.
                wave=previous_wave;mode="identical_verified_interval"
            elif self.fast:
                wave,extra=self.fast.decode(r);mode=extra.pop("mode")
                calls=extra.pop("decode_calls")
                self.original_decode_calls+=extra["original_ffmpeg_decode_calls"]
            else:
                wave=self.base.decode(r);self.original_decode_calls+=1;calls=1
            previous_key=key;previous_wave=wave
            count=calls+(asset_decode_calls if i==0 else 0)
            yield r,wave,{"mode":mode,"verified_native48k_parity_sha256":parity,
                          "decode_calls":count,
                          "decode_verified_raw_bytes":r.path.stat().st_size*count,
                          "decode_seconds":time.monotonic()-t+(asset_decode_seconds if i==0 else 0),
                          **extra}


def config_binding(bank,seed,windows,cfg,fast_native=False):
    code=Path(__file__).resolve().parent
    versions={}
    if fast_native:
        try:
            import soundfile as sf
            versions={"soundfile":sf.__version__,"libsndfile":sf.__libsndfile_version__}
        except ImportError:versions={"soundfile":"unavailable_original_fallback"}
    return {"schema":SCHEMA,"seed":int(seed),"windows":int(windows),"generator_config":asdict(cfg),
            "fast_native":bool(fast_native),"native_decoder_versions":versions,
            "index_sha256":[x["sha256"] for x in bank.indexes],
            "code_sha256":{n:digest((code/n).read_bytes()) for n in
                ("train_source_qa.py","on_demand_curriculum.py","recording_deck_curriculum.py")}}


def initialize_db(path,binding):
    # Private result file. Use SQLite per-record transaction so crashes cannot
    # leave a partially written result row. Retain exact config across resume.
    path.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(path)
    path.chmod(0o600)
    con.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS results (source_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    canonical_binding=canonical(binding).decode()
    existing=con.execute("SELECT value FROM metadata WHERE key='binding'").fetchone()
    if existing is None:
        if con.execute("SELECT COUNT(*) FROM results").fetchone()[0]:
            raise ValueError("Unbound QA results")
        con.execute("INSERT INTO metadata VALUES ('binding',?)",(canonical_binding,));con.commit()
    elif existing[0]!=canonical_binding:
        con.close();raise ValueError("QA resume changed index/config/code")
    return con


def select_missing(bank,done,seed,limit_per_role,roles=ROLES):
    """Deterministic train-only scope; cap controls *this invocation*, not bank eligibility."""
    selected=[]
    for role in roles:
        by_corpus=defaultdict(list)
        for r in bank.rows:
            if r.split=="train" and r.role==role and r.id not in done:
                by_corpus[corpus_identity(r)].append(r)
        for c,rows in by_corpus.items():
            rows.sort(key=lambda r:digest(canonical([seed,r.id])))
        order=sorted(by_corpus,key=lambda c:digest(canonical([seed,role,c])))
        picks=[]
        while order and (limit_per_role is None or len(picks)<limit_per_role):
            next_order=[]
            for c in order:
                if limit_per_role is not None and len(picks)>=limit_per_role:break
                picks.append(by_corpus[c].pop())
                if by_corpus[c]:next_order.append(c)
            order=next_order
        selected.extend(picks)
    groups=defaultdict(list)
    for row in selected:groups[asset_key(row)].append(row)
    # Asset locality only affects processing order, not selected identities or
    # per-record geometry. Sort equal intervals together for exact reuse.
    return [sorted(g,key=interval_key) for _,g in sorted(groups.items())]


def record_row(base,row,wave,meta,seed,windows,cfg):
    t=time.monotonic();stats=full_interval_stats(wave,cfg);full_seconds=time.monotonic()-t
    t=time.monotonic();v=window_stats(base,row,wave,seed,windows,cfg)
    return {"source_id":row.id,"source_sha256":row.sha256,
            "native_geometry":[row.sample_rate,row.samples,row.channels,row.start,row.end],
            "original_recording_identity":recording_identity(row),"role":row.role,"corpus":corpus_identity(row),
            "sampling_component":base.component[row.id],"raw_family_component":base.leakage_component[row.id],
            "full_interval":stats,"windows":v,"cost":meta|{"full_stats_seconds":full_seconds,
                                                           "geometry_seconds":time.monotonic()-t}}


def aggregate(bank,records):
    rows=[r for r in bank.rows if r.split=="train"]
    ok=[x for x in records if "error" not in x];errors=[x for x in records if "error" in x]
    # Report recording keys, not duplicated crop IDs. Source interval and raw
    # asset counts stay visible. Corpus estimates use per-recording medians,
    # rather than weighting a recording by how many intervals it contributed.
    def level_bin(x):
        if x is None:return "unknown"
        return "<-45" if x<-45 else "-45..-35" if x<-35 else "-35..-25" if x<-25 else "-25..-15" if x<-15 else ">=-15"
    def one(pop,observed):
        by_recording=defaultdict(list)
        for x in observed:by_recording[x["original_recording_identity"]].append(x)
        windows=[w for x in observed for w in x.get("windows",[]) if "error" not in w]
        def per_recording(fun):
            values=[]
            for rr in by_recording.values():
                v=[q for x in rr for q in fun(x) if q is not None]
                if v:values.append(float(np.median(v)))
            return quant(values)
        return {"eligible_source_intervals":len(pop),
                "eligible_raw_assets":len({r.sha256 for r in pop}),
                "eligible_original_recordings":len({recording_identity(r) for r in pop}),
                "measured_intervals":len(observed),
                "measured_unique_raw_assets":len({x["source_sha256"] for x in observed}),
                "measured_original_recordings":len(by_recording),
                "measured_sampling_components":len({x["sampling_component"] for x in observed}),
                "windows_success":len(windows),
                "windows_failed":sum("error" in w for x in observed for w in x.get("windows",[])),
                "native_scored_rms_window_strata":dict(Counter(level_bin(w.get("native_scored_rms_dbfs")) for w in windows)),
                "post_gain_scored_rms_window_strata":dict(Counter(level_bin(w.get("post_gain_scored_rms_dbfs")) for w in windows)),
                "full_rms_dbfs_per_recording_median":per_recording(lambda x:[x["full_interval"]["rms_dbfs"]]),
                "full_peak_dbfs_per_recording_median":per_recording(lambda x:[x["full_interval"]["peak_dbfs"]]),
                "full_active5ms_fraction_per_recording_median":per_recording(lambda x:[x["full_interval"]["active_5ms_fraction"]]),
                "native_scored_rms_dbfs_per_recording_median":per_recording(lambda x:[w.get("native_scored_rms_dbfs") for w in x["windows"]]),
                "post_gain_scored_rms_dbfs_per_recording_median":per_recording(lambda x:[w.get("post_gain_scored_rms_dbfs") for w in x["windows"]]),
                "scored_active_fraction_per_recording_median":per_recording(lambda x:[w.get("active_scored_fraction") for w in x["windows"]]),
                "native_scored_peak_dbfs_per_recording_median":per_recording(lambda x:[w.get("native_scored_peak_dbfs_estimate") for w in x["windows"]])}
    out={"all":one(rows,ok),"roles":{},"errors":len(errors),
         "cost":{"decode_calls":sum(x["cost"]["decode_calls"] for x in ok),
                 "decode_seconds":sum(x["cost"]["decode_seconds"] for x in ok),
                 "decode_verified_raw_bytes":sum(x["cost"].get("decode_verified_raw_bytes",0) for x in ok),
                 "decoded_source_interval_seconds":sum(x["full_interval"]["duration_seconds"] for x in ok),
                 "native_decode_attempts":sum(x["cost"].get("native_attempts",0) for x in ok),
                 "original_ffmpeg_decode_calls":sum(x["cost"].get("original_ffmpeg_decode_calls",x["cost"]["decode_calls"]) for x in ok),
                 "full_stats_seconds":sum(x["cost"]["full_stats_seconds"] for x in ok),
                 "geometry_seconds":sum(x["cost"]["geometry_seconds"] for x in ok),
                 "decode_modes":dict(Counter(x["cost"]["mode"] for x in ok))}}
    for role in ROLES:
        pop=[r for r in rows if r.role==role];observed=[x for x in ok if x["role"]==role]
        out["roles"][role]=one(pop,observed)|{"corpora":{c:one([r for r in pop if corpus_identity(r)==c],
            [x for x in observed if x["corpus"]==c]) for c in sorted({corpus_identity(r) for r in pop})}}
    return out


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index",type=Path,action="append",required=True)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--summary",type=Path,required=True)
    p.add_argument("--seed",type=int,default=DEFAULT_SEED)
    p.add_argument("--windows",type=int,default=DEFAULT_WINDOWS)
    p.add_argument("--max-new-per-role",type=int)
    p.add_argument("--fast-native",action="store_true",
                   help="Opt-in verified integer PCM WAV/FLAC decode; other formats use original")
    p.add_argument("--role",choices=ROLES,action="append",
                   help="Optional invocation scope; whole bank split closure remains verified")
    a=p.parse_args(argv)
    if a.windows<=0 or a.max_new_per_role is not None and a.max_new_per_role<=0:
        raise ValueError("Positive QA window/optional invocation limit required")
    cfg=GeneratorConfig()
    # Read source metadata to enforce exact global split closures; never decode
    # dev/test/reserve media. Cache one asset in this utility, not full bank.
    bank=SourceBank.from_indexes(a.index,cache_bytes=0)
    bind=config_binding(bank,a.seed,a.windows,cfg,a.fast_native)
    con=initialize_db(a.db,bind)
    done={x[0] for x in con.execute("SELECT source_id FROM results")}
    selected_roles=tuple(dict.fromkeys(a.role or ROLES))
    groups=select_missing(bank,done,a.seed,a.max_new_per_role,selected_roles)
    decoder=AssetDecoder(bank,fast_native=a.fast_native);started=time.monotonic()
    new_count=0
    for group in groups:
        try:
            for row,wave,meta in decoder.decode_group(group):
                result=record_row(bank,row,wave,meta,a.seed,a.windows,cfg)
                con.execute("INSERT INTO results VALUES (?,?)",(row.id,json.dumps(result,allow_nan=False)))
                con.commit();new_count+=1
        except Exception as exc:
            # Fail closed; no unverified source can enter the QA census.
            # Keep already committed records and report the explicit blocker.
            print("QA stopped:",type(exc).__name__,str(exc),flush=True)
            raise
    records=[json.loads(v[0]) for v in con.execute("SELECT payload FROM results ORDER BY source_id")]
    con.close()
    report={"binding":bind,"scope":"train-only measured source QA; no model/inference or heldout media decode",
            "invocation":{"new_intervals":new_count,"wall_seconds":time.monotonic()-started,
                          "max_new_per_role":a.max_new_per_role,"roles":list(selected_roles)},
            "coverage":aggregate(bank,records)}
    tmp=a.summary.with_suffix(a.summary.suffix+".partial")
    tmp.parent.mkdir(parents=True,exist_ok=True);tmp.write_bytes(canonical(report));tmp.chmod(0o600);tmp.replace(a.summary)
    print(json.dumps(report["invocation"]),json.dumps(report["coverage"]["all"]),flush=True)


if __name__=="__main__":main()
