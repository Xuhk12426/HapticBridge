"""Bounded *local only* DnR source-separation POC; no acquisition or deployment.

The independently reviewed representative gate is required before torch import,
model initialization, or audio decoding. Existing causal joint-stereo models
are fitted on exact user-supplied official mono stems (identical L/R inputs).
No stereo/generalization qualification or tactile claim follows from this run.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import stat
import subprocess
import sys
import time

RATE = 48000
FRAMES = 60 * RATE
HOP = 240
SCORE = 48000                    # 1 s scored, 100 ms causal warm-up
CONTEXT = 4800
SPAN = CONTEXT + SCORE
STEMS = ("mixture", "speech", "music", "sfx", "sfx_fg", "sfx_bg")
CANDIDATES = ("cascade", "direct", "complex")
SCHEMA = "HB-DNR-PROTOTYPE-1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()


def unique_json(data):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("Duplicate JSON key")
            result[k] = v
        return result
    return json.loads(data, object_pairs_hook=pairs)


def exact_bytes(path, expected_size=None, expected_sha=None, cap=32*1024*1024):
    path = Path(path)
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or path.is_symlink() or getattr(st, "st_file_attributes", 0) & 0x400:
        raise ValueError("Expected ordinary local file, not link or reparse point")
    if not 0 < st.st_size <= cap or expected_size is not None and st.st_size != expected_size:
        raise ValueError("Unexpected file size")
    with path.open("rb") as f:
        opened = os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_size != st.st_size or (opened.st_dev,opened.st_ino)!=(st.st_dev,st.st_ino):
            raise ValueError("Local file changed during open")
        data = f.read(cap+1)
    if len(data)!=st.st_size or expected_sha is not None and sha(data)!=expected_sha:
        raise ValueError("Local file digest mismatch")
    return data


def scoped_path(root, relative):
    # Do not walk a linked intermediate directory or resolve outside the
    # supplied local dataset. Exact compressed bytes are checked after open.
    relative = Path(relative)
    if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
        raise ValueError("Invalid local dataset path")
    root = Path(root).absolute()
    st=root.lstat()
    if not stat.S_ISDIR(st.st_mode) or root.is_symlink() or getattr(st,"st_file_attributes",0)&0x400:
        raise ValueError("Invalid local dataset root")
    path = root
    for part in relative.parts:
        path /= part
        st=path.lstat()
        if path.is_symlink() or getattr(st,"st_file_attributes",0)&0x400:
            raise ValueError("Linked local dataset path")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Local dataset path escaped root")
    return path


def load_scene(root, record, decoded_hashes, foreground=True):
    """One bounded scene at a time; verify compressed AND decoded bytes.

    No network or filename reopening by ffmpeg. Only exact local user-supplied
    bytes enter the pipe. No disk PCM cache or per-scene gain normalization.
    """
    import numpy as np
    rows = []
    for stem in STEMS if foreground else STEMS[:4]:
        item=record["files"][stem]
        rel=f"{record['split']}/{record['scene']}/{stem}.flac"
        if item["path"]!="flac/"+rel:
            raise ValueError("Unexpected official stem path")
        data=exact_bytes(scoped_path(root,rel),item["bytes"],item["sha256"])
        raw=subprocess.run(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","pipe",
            "-threads","1","-f","flac","-i","pipe:0","-map","0:a:0","-vn","-sn","-dn",
            "-c:a","pcm_s32le","-f","s32le","pipe:1"],input=data,capture_output=True,check=True,timeout=60).stdout
        if len(raw)!=FRAMES*4 or sha(raw)!=decoded_hashes[stem]:
            raise ValueError("Decoded bytes differ from verified technical receipt")
        a=np.frombuffer(raw,dtype="<i4")
        if np.any(a & 255):
            raise ValueError("Invalid native PCM24 precision")
        rows.append(a.astype(np.float32)/float(2**31))
    scene=np.stack(rows)
    if scene.shape!=((6 if foreground else 4),FRAMES) or not np.isfinite(scene).all() or np.max(np.abs(scene))>1:
        raise ValueError("Invalid native mono scene")
    # All raw samples retain the integer PCM24 scale; residual tolerance
    # is the original verified official two-LSB quantization bound.
    residual=scene[0].astype(np.float64)-scene[1:4].astype(np.float64).sum(axis=0)
    if np.max(np.abs(residual))>2/(2**23):
        raise ValueError("Official mixture/stem alignment mismatch")
    if foreground and np.max(np.abs(scene[3].astype(np.float64)-scene[4].astype(np.float64)-scene[5].astype(np.float64)))>1/(2**23):
        raise ValueError("Official foreground/background alignment mismatch")
    return scene


def event_bounds(event):
    a=int(event["start_sample"]) if "start_sample" in event else int(float(event["start_seconds"])*RATE)
    b=int(event["end_sample"]) if "end_sample" in event else math.ceil(float(event["end_seconds"])*RATE)
    if not 0<=a<b<=FRAMES:raise ValueError("Invalid official event sample range")
    return a,b


def schedule(record, seed, epoch, count):
    """Deterministic segment positions, never inspect model outputs or test labels.

    One or more event-centered starts from published foreground timing and
    uniform starts, rotating across epochs. Same order for all candidates.
    Aligned 5 ms boundaries; fixed context is actual preceding audio.
    """
    token=f"{seed}/{record['split']}/{record['scene']}/{epoch}"
    rng=random.Random(int.from_bytes(hashlib.sha256(token.encode()).digest()[:8],"big"))
    events=record.get("fg_events",[])
    positions=[]
    for i in range(count):
        if i%2==0 and events:
            event=events[rng.randrange(len(events))]
            a,b=event_bounds(event);pos=(a+b)//2-CONTEXT-SCORE//2
        else:
            pos=rng.randrange(0,FRAMES-SPAN+1)
        pos=max(0,min(FRAMES-SPAN,pos))//HOP*HOP
        positions.append(pos)
    return positions


def example(scene, pos, stage, index):
    import numpy as np
    target=scene[1:4,pos:pos+SPAN].copy()
    if stage=="isolated":
        role=index%3
        target[np.arange(3)!=role]=0
        x=target[role]
    elif stage=="pairs":
        # Explicitly separate speech+FX and music+FX. Original supplied
        # source waveforms only. No re-leveling, clipping or reconstruction
        # of missing audio. Reject sums outside normalized PCM range.
        target[1 if index%2==0 else 0]=0
        x=target.sum(axis=0)
    elif stage=="full":
        x=scene[0,pos:pos+SPAN]
    else:
        raise ValueError("Unknown curriculum stage")
    if np.max(np.abs(x))>1:
        return None
    # Native mono duplicated identically, no artificial spatial targets.
    return np.repeat(x[None,:],2,axis=0),np.repeat(target[:,None,:],2,axis=1)


def normalized_loss(torch, pred, target):
    # Per-role scale only inside objective, never signal normalization.
    # A finite absolute floor stops silence from dominating. Retain timing
    # and scale via waveform + 20ms envelope. Same objective all candidates.
    pred,target=pred[...,CONTEXT:],target[...,CONTEXT:]
    denom=target.abs().mean(dim=(-1,-2)).clamp_min(0.001)
    wave=(pred-target).abs().mean(dim=(-1,-2))/denom
    p=(pred.reshape(*pred.shape[:-1],-1,960).square().mean(dim=-1)+1e-10).sqrt()
    t=(target.reshape(*target.shape[:-1],-1,960).square().mean(dim=-1)+1e-10).sqrt()
    env=(p-t).abs().mean(dim=(-1,-2))/denom
    weights=pred.new_tensor([1.,1.,2.])
    role=((wave+0.5*env)*weights).mean()
    # In cascade this supervises the actual N1 residual (MX+FX); direct
    # comparisons get exactly the same arithmetic target and loss.
    residual=(pred[:,1:,:].sum(1)-target[:,1:,:].sum(1)).abs().mean()
    scale=target[:,1:,:].sum(1).abs().mean().clamp_min(.001)
    return role+0.5*residual/scale


def metrics(pred, target, mixture, context=CONTEXT, foreground=None, background=None, events=(), offset=0, cutoffs=None, speech_events=(), music_events=()):
    """Scale-dependent diagnostic metrics, NOT physical event recall.

    20 ms target/nuisance windows; quiet criterion is FX present and at
    least 6 dB below the combined nuisance on the actual supplied stems.
    Report denominators and relative errors, never coincidental thresholds.
    """
    import numpy as np
    p=np.asarray(pred,dtype=np.float64)[...,context:]; t=np.asarray(target,dtype=np.float64)[...,context:]
    x=np.asarray(mixture,dtype=np.float64)[...,context:]
    if p.shape!=t.shape or p.ndim!=3 or p.shape[:2]!=(3,2) or p.shape[-1]<=0 or p.shape[-1]%960 or x.shape!=(2,p.shape[-1]) or not np.isfinite(p).all():
        raise ValueError("Invalid metric tensors")
    axes=(-1,-2)
    def rms(v): return np.sqrt(np.mean(v.reshape(2,-1,960)**2,axis=(0,2)))
    def role_err(v): return (np.abs(v-t).mean(axis=axes)/np.maximum(np.abs(t).mean(axis=axes),.001)).tolist()
    c=cutoffs or {"min_foreground_rms":10**(-70/20),"min_nuisance_rms":1e-3,"max_foreground_to_nuisance_db":-6.0,"max_background_rms":1e-4}
    fg_min=float(c["min_foreground_rms"]); nuisance_min=float(c["min_nuisance_rms"]); quiet_ratio=10**(float(c["max_foreground_to_nuisance_db"])/20);bg_max=float(c["max_background_rms"])
    f=rms(t[2]); n=rms(x-t[2]); dx=rms(t[0]); mx=rms(t[1]); both_energy=np.hypot(dx,mx)
    # Separate clean role energies; opposite polarity cancellation cannot
    # hide interference during eligibility selection.
    dx_on=dx>=nuisance_min; mx_on=mx>=nuisance_min
    roles={"speech_only":dx_on&~mx_on,"music_only":mx_on&~dx_on,"speech_and_music":dx_on&mx_on}
    fg_signal=t[2] if foreground is None else np.repeat(np.asarray(foreground,dtype=np.float64)[None,context:],2,axis=0)
    fg=rms(fg_signal); bg=np.zeros_like(fg) if background is None else rms(np.repeat(np.asarray(background,dtype=np.float64)[None,context:],2,axis=0))
    starts=offset+context+np.arange(len(f))*960;ends=starts+960
    memberships=[]; concurrency=np.zeros(len(f),dtype=np.int32)
    for event in events:
        a,b=event_bounds(event)
        overlap=(starts<b)&(ends>a);concurrency+=overlap
        memberships.append((event,(starts>=a)&(ends<=b)))
    # Concurrent FG events remain aggregate evidence, not individual
    # source targets. For phase diagnostics without metadata use actual FG.
    single=concurrency==1 if events else np.ones(len(f),dtype=bool)
    physical=(fg>=fg_min)&single
    # Only an individually annotated FG with negligible measured BG may
    # be compared to the actual FG reference. Other windows are aggregate
    # FX evidence and cannot prove quiet individual-source retention.
    attributable=physical&(bg<=bg_max)
    quiet_aggregate=physical&(dx_on|mx_on)&(fg<=quiet_ratio*both_energy)
    quiet=quiet_aggregate&attributable
    absent=(f<=min(1e-4,fg_min*.1))&(dx_on|mx_on)
    out=rms(p[2]);baseline=rms(x);fx_error=rms(p[2]-t[2]);base_error=rms(x-t[2]);ratio=np.maximum(f,1e-12)
    fg_error=rms(p[2]-fg_signal);fg_base_error=rms(x-fg_signal);fg_ratio=np.maximum(fg,1e-12)
    def quiet_stats(mask,aggregate=False):
        target_rms,err,base,den=(f,fx_error,base_error,ratio) if aggregate else (fg,fg_error,fg_base_error,fg_ratio)
        return {"count":int(mask.sum()),"error_sum":float(np.sum((err/den)[mask])),
            "baseline_error_sum":float(np.sum((base/den)[mask])),
            "envelope_error_sum":float(np.sum((np.abs(out-target_rms)/den)[mask])),
            "baseline_envelope_error_sum":float(np.sum((np.abs(baseline-target_rms)/den)[mask]))}
    def unwanted(mask):
        return {"count":int(mask.sum()),"output_energy_sum":float(np.sum(out[mask]**2)),
            "baseline_energy_sum":float(np.sum(baseline[mask]**2))}
    q=quiet_stats(quiet)
    events_out=[]
    for event,mask in memberships:
        valid=mask&physical;isolated=mask&attributable
        events_out.append({"source_id":event.get("source_id"),"start_seconds":event["start_seconds"],"end_seconds":event["end_seconds"],
            "single_foreground_eligible_windows":int(valid.sum()),"concurrent_foreground_windows":int((mask&(concurrency>1)).sum()),
            "aggregate_fx_error_sum":float(np.sum(fx_error[valid])),"baseline_fx_error_sum":float(np.sum(base_error[valid])),
            "aggregate_fx_target_sum":float(np.sum(f[valid])),"attributable_fg_windows":int(isolated.sum()),
            "attributable_fg_error_sum":float(np.sum(fg_error[isolated])),"attributable_fg_baseline_error_sum":float(np.sum(fg_base_error[isolated])),
            "quiet_aggregate":{key:quiet_stats(quiet_aggregate&valid&rmask,True) for key,rmask in roles.items()},"quiet":{key:quiet_stats(quiet&valid&rmask) for key,rmask in roles.items()}})
    nuisance_events={}
    for role,idx,evs in (("speech",0,speech_events),("music",1,music_events)):
        member=[]; overlap_count=np.zeros(len(f),dtype=np.int32)
        for event in evs:
            a,b=event_bounds(event)
            overlap_count+=(starts<b)&(ends>a)
            member.append((event,(starts>=a)&(ends<=b)))
        role_rms=rms(t[idx]); role_error=rms(p[idx]-t[idx]); records=[]
        for event,mask in member:
            valid=mask&(overlap_count==1)&(role_rms>=nuisance_min)
            records.append({"source_id":event.get("source_id"),"family":event.get("speaker_family") if role=="speech" else event.get("artist"),"album":event.get("album"),"single_source_windows":int(valid.sum()),
                "target_rms_sum":float(np.sum(role_rms[valid])),"error_sum":float(np.sum(role_error[valid])),
                "unwanted_fx":unwanted(absent&valid)})
        nuisance_events[role]=records
    return {"role_relative_mae":role_err(p),"fx_error_sum":float(np.sum(fx_error)),"baseline_fx_error_sum":float(np.sum(base_error)),
        "fx_target_sum":float(np.sum(f)),"quiet_count":q["count"],"quiet_error_sum":q["error_sum"],"quiet_baseline_error_sum":q["baseline_error_sum"],
        "quiet_envelope_error_sum":q["envelope_error_sum"],"quiet_baseline_envelope_error_sum":q["baseline_envelope_error_sum"],
        "quiet_retained_envelope_count":int(np.sum(quiet&(out>=.5*fg)&(out<=1.5*fg))),
        "absent_count":int(absent.sum()),"absent_energy_sum":float(np.sum(out[absent]**2)),"absent_baseline_energy_sum":float(np.sum(baseline[absent]**2)),
        "physical_single_foreground_windows":int(physical.sum()),"physical_attributable_foreground_windows":int(attributable.sum()),
        "physical_attributable_error_sum":float(np.sum(fg_error[attributable])),"physical_attributable_baseline_error_sum":float(np.sum(fg_base_error[attributable])),"physical_concurrent_windows":int(((fg>=fg_min)&(concurrency>1)).sum()),
        "physical_single_fg_error_sum":float(np.sum(fx_error[physical])),"physical_single_fg_baseline_error_sum":float(np.sum(base_error[physical])),
        "quiet_strata":{key:quiet_stats(quiet&mask) for key,mask in roles.items()},"quiet_aggregate_strata":{key:quiet_stats(quiet_aggregate&mask,True) for key,mask in roles.items()},"nuisance_absent_strata":{key:unwanted(absent&mask) for key,mask in roles.items()},
        "foreground_events":events_out,"nuisance_events":nuisance_events,"mixture_consistency_max":float(np.max(np.abs(p.sum(axis=0)-x))),
        "overrange_fx_samples":int(np.sum((p[2]<-1)|(p[2]>32767/32768)))}


def event_anchored_metrics(pred, scene, record, verified, cutoffs):
    """Exact gate-anchored 20ms bins and ≥100ms nuisance occupancy.

    Use the already independently decoded receipt's source identity, bin
    times and actual clean role energies, rechecked against same exact PCM.
    No alternate global time grid can silently change gate eligibility.
    """
    import numpy as np
    x=scene[0];fg_min=cutoffs["min_foreground_rms"];nuis=cutoffs["min_nuisance_rms"];bgmax=cutoffs["max_background_rms"];qratio=10**(cutoffs["max_foreground_to_nuisance_db"]/20)
    def rms(x):return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))
    def active(role,a,b):return sorted(e["source_id"] for e in record[role+"_events"] if e["start_sample"]<b and e["end_sample"]>a)
    def single_full(role,ids,a,b):return len(ids)==1 and any(e["source_id"]==ids[0] and e["start_sample"]<=a and e["end_sample"]>=b for e in record[role+"_events"])
    roles=("speech_only","music_only","speech_and_music")
    def emptyq():return {"count":0,"error_sum":0.,"baseline_error_sum":0.,"envelope_error_sum":0.,"baseline_envelope_error_sum":0.}
    physical=[];eligible=[]
    for index,w in enumerate(verified["foreground_windows"]):
        ev=record["fg_events"][index];a,b=event_bounds(ev)
        if w["source_id"]!=ev["source_id"] or a!=w["start_sample"] or b!=w["end_sample"]:raise ValueError("Foreground gate identity changed")
        out={"source_id":ev["source_id"],"start_seconds":ev["start_seconds"],"end_seconds":ev["end_seconds"],"single_foreground_eligible_windows":0,
             "concurrent_foreground_windows":0,"aggregate_fx_error_sum":0.,"baseline_fx_error_sum":0.,"aggregate_fx_target_sum":0.,
             "attributable_fg_windows":0,"attributable_fg_error_sum":0.,"attributable_fg_baseline_error_sum":0.,"quiet":{k:emptyq() for k in roles},"quiet_aggregate":{k:emptyq() for k in roles}}
        for i,(fg,dx,mx,bg) in enumerate(w["simultaneous_20ms_rms_bins"]):
            lo=a+i*960;hi=lo+960
            if hi>b or any(abs(v-rms(scene[j,lo:hi]))>1e-8 for v,j in zip((fg,dx,mx,bg),(4,1,2,5))):raise ValueError("Gate native energy bin changed")
            if fg<fg_min:continue
            fx=scene[3,lo:hi];fgr=scene[4,lo:hi];estimate=pred[2,:,lo:hi];mixed=x[lo:hi]
            concurrent=not w["individual_fg_attributable"]
            if concurrent:out["concurrent_foreground_windows"]+=1;continue
            out["single_foreground_eligible_windows"]+=1;out["aggregate_fx_error_sum"]+=rms(estimate-fx);out["baseline_fx_error_sum"]+=rms(mixed-fx);out["aggregate_fx_target_sum"]+=rms(fx)
            dx_ids=active("speech",lo,hi) if dx>=nuis else []
            mx_ids=active("music",lo,hi) if mx>=nuis else []
            dx_on,mx_on=bool(dx_ids),bool(mx_ids)
            role="speech_and_music" if dx_on and mx_on else "speech_only" if dx_on else "music_only" if mx_on else None
            quiet=role is not None and fg<=qratio*math.hypot(dx,mx)
            def add(q,target,den):
                q["count"]+=1;q["error_sum"]+=rms(estimate-target)/den;q["baseline_error_sum"]+=rms(mixed-target)/den
                q["envelope_error_sum"]+=abs(rms(estimate)-den)/den;q["baseline_envelope_error_sum"]+=abs(rms(mixed)-den)/den
            if quiet:add(out["quiet_aggregate"][role],fx,max(rms(fx),1e-12))
            if bg>bgmax:continue
            out["attributable_fg_windows"]+=1;out["attributable_fg_error_sum"]+=rms(estimate-fgr);out["attributable_fg_baseline_error_sum"]+=rms(mixed-fgr)
            if quiet:add(out["quiet"][role],fgr,fg)
            eligible.append({"source_id":ev["source_id"],"role":role or "no_measured_nuisance","quiet":quiet,
                "speech_ids":dx_ids,"music_ids":mx_ids,"single_speech_full":single_full("speech",dx_ids,lo,hi),
                "single_music_full":single_full("music",mx_ids,lo,hi),"start":lo,"end":hi})
        physical.append(out)
    nuisance={"speech":[],"music":[]};pure=[]
    for w in verified["occupancy_windows"]:
        a,b=w["start_sample"],w["end_sample"];active_roles=w["active"]
        for role,j in (("speech",0),("music",1)):
            if len(active_roles[role])!=1 or w[role+"_rms"]<nuis:continue
            ev=record[role+"_events"][active_roles[role][0]];target=scene[j+1,a:b];estimate=pred[j,:,a:b]
            other="music" if role=="speech" else "speech"
            no_fx=not active_roles[other] and not active_roles["fg"] and not active_roles["bg"] and w[other+"_rms"]<nuis and w["foreground_rms"]<fg_min and w["background_rms"]<=bgmax
            e=float(np.sum(estimate.astype(np.float64)**2)); fx_e=float(np.sum(pred[2,:,a:b].astype(np.float64)**2)); baseline_e=float(2*np.sum(x[a:b].astype(np.float64)**2))
            nuisance[role].append({"source_id":ev["source_id"],"family":ev.get("speaker_family") if role=="speech" else ev.get("artist"),"album":ev.get("album"),
                "single_source_windows":1,"sample_count":b-a,"target_rms_sum":rms(target),"error_sum":rms(estimate-target),
                "unwanted_fx":{"count":1 if no_fx else 0,"output_energy_sum":fx_e if no_fx else 0.,"baseline_energy_sum":baseline_e if no_fx else 0.}})
            if no_fx:pure.append({"source_id":ev["source_id"],"role":role,"start":a,"end":b})
    return physical,nuisance,eligible,pure


def combine(records):
    if not records: raise ValueError("No evaluation segments")
    totals={k:sum(r[k] for r in records) for k,v in records[0].items() if isinstance(v,(int,float)) and k!="mixture_consistency_max"}
    for group in ("quiet_strata","quiet_aggregate_strata","nuisance_absent_strata"):
        totals[group]={name:{k:sum(r[group][name][k] for r in records) for k in entry} for name,entry in records[0][group].items()}
    totals["role_relative_mae"]=[sum(r["role_relative_mae"][j] for r in records)/len(records) for j in range(3)]
    totals["segments"]=len(records); totals["mixture_consistency_max"]=max(r["mixture_consistency_max"] for r in records)
    def ratio(a,b): return totals[a]/totals[b] if totals[b]>0 else None
    totals["fx_error_ratio_to_baseline"]=ratio("fx_error_sum","baseline_fx_error_sum")
    totals["quiet_error_ratio_to_baseline"]=ratio("quiet_error_sum","quiet_baseline_error_sum")
    totals["quiet_envelope_error_ratio_to_baseline"]=ratio("quiet_envelope_error_sum","quiet_baseline_envelope_error_sum")
    q=ratio("absent_energy_sum","absent_baseline_energy_sum")
    totals["target_absent_output_db_vs_baseline"]=10*math.log10(max(q,1e-12)) if q is not None else None
    for group in ("quiet_strata","quiet_aggregate_strata"):
        for q in totals[group].values():q["error_ratio_to_baseline"]=q["error_sum"]/q["baseline_error_sum"] if q["baseline_error_sum"]>0 else None
    for q in totals["nuisance_absent_strata"].values():
        q["output_db_vs_baseline"]=10*math.log10(max(q["output_energy_sum"]/q["baseline_energy_sum"],1e-12)) if q["baseline_energy_sum"]>0 else None
    return totals


def blocked_source_report(rows, source_records, families=None):
    """Known source grouping only: no IID confidence from repeated windows.

    Physical event attribution is conditional on one FG active; nuisance
    source errors use single-source event metadata and actual stem energy.
    Repeated nuisance scene conditions are connected by known families.
    """
    fg={};nuis={"speech":{},"music":{}}
    for row in rows:
        metrics=row["metrics"]
        for event in metrics["foreground_events"]:
            identity=event.get("source_id")
            if not identity:raise ValueError("Missing verified foreground source identity")
            key=families["reviewed_foreground_families"][identity] if families else identity
            group=fg.setdefault(key,{"recording_ids":set(),"scenes":set(),"eligible_windows":0,"attributable_windows":0,"attributable_error_sum":0.,"attributable_baseline_error_sum":0.,"error_sum":0.,"baseline_error_sum":0.,"quiet_windows":{"speech_only":0,"music_only":0,"speech_and_music":0},"quiet_errors":{}})
            group["recording_ids"].add(identity);group["scenes"].add(row["scene"]);group["eligible_windows"]+=event["single_foreground_eligible_windows"]
            group["attributable_windows"]+=event["attributable_fg_windows"];group["attributable_error_sum"]+=event["attributable_fg_error_sum"];group["attributable_baseline_error_sum"]+=event["attributable_fg_baseline_error_sum"]
            group["error_sum"]+=event["aggregate_fx_error_sum"];group["baseline_error_sum"]+=event["baseline_fx_error_sum"]
            for k,v in event["quiet"].items():
                group["quiet_windows"][k]+=v["count"]
                acc=group["quiet_errors"].setdefault(k,{n:0. for n in ("error_sum","baseline_error_sum","envelope_error_sum","baseline_envelope_error_sum")})
                for n in acc:acc[n]+=v[n]
        for role,events in metrics["nuisance_events"].items():
            for event in events:
                identity=event.get("source_id")
                key=(families["reviewed_speakers" if role=="speech" else "reviewed_music_artists"][identity] if families else event.get("family") or identity)
                if not key:raise ValueError("Missing verified nuisance source identity")
                group=nuis[role].setdefault(key,{"recording_ids":set(),"scenes":set(),"eligible_windows":0,"target_rms_sum":0.,"error_sum":0.,"unwanted_fx_count":0,"unwanted_fx_energy":0.,"baseline_energy":0.})
                group["recording_ids"].add(identity);group["scenes"].add(row["scene"]);group["eligible_windows"]+=event["single_source_windows"]
                group["target_rms_sum"]+=event["target_rms_sum"];group["error_sum"]+=event["error_sum"]
                u=event["unwanted_fx"];group["unwanted_fx_count"]+=u["count"];group["unwanted_fx_energy"]+=u["output_energy_sum"];group["baseline_energy"]+=u["baseline_energy_sum"]
    for groups in (fg,*nuis.values()):
        for group in groups.values():group["scenes"]=sorted(group["scenes"]);group["recording_ids"]=sorted(group["recording_ids"])
    # Scene dependency graph: shared speech or music families connect
    # nuisance conditions. We report components, never pretend the scenes
    # or 20ms windows are IID independent trials.
    ids=[row["scene"] for row in rows];parent={i:i for i in ids};first={}
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for i in ids:
        rec=source_records[i]
        keys={(k,v) for k in ("music_artists","music_ids","music_albums","speech_families","speech_paths") for v in rec[k]}
        if families:
            keys|={("reviewed_speaker",families["reviewed_speakers"][v]) for v in rec["speech_paths"]}
            keys|={("reviewed_artist",families["reviewed_music_artists"][v]) for v in rec["music_ids"]}
            keys|={("reviewed_music_recording",families["reviewed_music_recordings"][v]) for v in rec["music_ids"]}
        for key in keys:
            if key in first:parent[find(i)]=find(first[key])
            else:first[key]=i
    components={}
    by_scene={row["scene"]:row for row in rows}
    for i in ids:components.setdefault(find(i),[]).append(i)
    return {"physical_recording_ids":fg,"nuisance_source_families":nuis,
        "physical_families_with_single_fg":sum(v["eligible_windows"]>0 for v in fg.values()),
        "quiet_physical_families_by_stratum":{k:sum(v["quiet_windows"][k]>0 for v in fg.values()) for k in ("speech_only","music_only","speech_and_music")},
        "nuisance_connected_components":[{"scenes":sorted(v),"summary":combine([by_scene[i]["metrics"] for i in v])} for v in components.values()],
        "scope":"Known recording/source keys, not verified IID trials. Concurrent effects are aggregate, no individual tactile recall."}


def progress_gate(initial, current, stage):
    # Bounded developmental gate, not the final production targets. Require
    # simultaneous scale-dependent FX and quiet improvement over pass-through,
    # better than this candidate's initial dev error, and actual reduction of
    # unwanted output where clean FX is absent. Unknown denominators fail closed.
    if stage=="isolated":
        checks={"isolated_fx":current["fx_target_sum"]>0 and current["fx_error_sum"]<.5*current["fx_target_sum"],
            "speech_only":current["nuisance_absent_strata"]["speech_only"]["output_db_vs_baseline"] is not None and current["nuisance_absent_strata"]["speech_only"]["output_db_vs_baseline"]<=-3,
            "music_only":current["nuisance_absent_strata"]["music_only"]["output_db_vs_baseline"] is not None and current["nuisance_absent_strata"]["music_only"]["output_db_vs_baseline"]<=-3,
            "initial_learning":current["fx_error_sum"]<.99*initial["fx_error_sum"],"no_overrange":current["overrange_fx_samples"]==0}
        return all(checks.values()),checks
    checks={"effect_error": current["fx_error_ratio_to_baseline"] is not None and current["fx_error_ratio_to_baseline"]<.95,
        "quiet_error": current["quiet_count"]>0 and current["quiet_error_ratio_to_baseline"] is not None and current["quiet_error_ratio_to_baseline"]<.95,
        "quiet_envelope": current["quiet_envelope_error_ratio_to_baseline"] is not None and current["quiet_envelope_error_ratio_to_baseline"]<.95,
        "unwanted":current["absent_count"]>0 and current["target_absent_output_db_vs_baseline"] is not None and current["target_absent_output_db_vs_baseline"]<=-3,
        "initial_learning":current["fx_error_sum"]<.99*initial["fx_error_sum"],
        "beats_silence":current["fx_error_sum"]<current["fx_target_sum"] and current["quiet_error_sum"]<current["quiet_count"],
        "no_overrange":current["overrange_fx_samples"]==0}
    for key in (("speech_only","music_only") if stage=="pairs" else ("speech_and_music",)):
        q=current["quiet_strata"][key];checks["quiet_"+key]=q["count"]>0 and q["error_ratio_to_baseline"] is not None and q["error_ratio_to_baseline"]<.95 and q["error_sum"]<q["count"]
    return all(checks.values()),checks


def private_write(path, data, replace=False):
    path=Path(path)
    if path.exists() or path.is_symlink():
        if not replace: raise FileExistsError(path)
        if not path.is_file() or path.is_symlink(): raise ValueError("Invalid checkpoint destination")
    import tempfile
    fd,temp_name=tempfile.mkstemp(prefix=path.name+".",suffix=".part",dir=path.parent)
    temp=Path(temp_name)
    with os.fdopen(fd,"wb") as f:
        if os.name=="posix": os.fchmod(f.fileno(),0o600)
        f.write(data);f.flush();os.fsync(f.fileno())
    if not replace and path.exists():
        temp.unlink(); raise FileExistsError(path)
    os.replace(temp,path)


def renderer_family_report(rows):
    """Marginal canonical memberships; repeated source/nuisance conditions are not IID."""
    groups={}
    missing=[]
    for row in rows:
        render=row.get("actual_renderer")
        if not render:
            missing.append(row["scene"]);continue
        for entry in render["blocked_family_measurements"]:
            key=entry["axis"],entry["family"],entry["role"],entry["target"]
            g=groups.setdefault(key,{"axis":key[0],"family":key[1],"role":key[2],"target":key[3],"scenes":set(),
                "eligible_blocks":0,"clean_active_blocks":0,"clean_sum":0.,"candidate_sum":0.,"baseline_sum":0.,
                "candidate_error_sum":0.,"baseline_error_sum":0.,"candidate_energy":0.,"baseline_energy":0.})
            g["scenes"].add(row["scene"])
            for k in ("eligible_blocks","clean_active_blocks","clean_sum","candidate_sum","baseline_sum","candidate_error_sum","baseline_error_sum","candidate_energy","baseline_energy"):
                g[k]+=entry[k]
    for g in groups.values():
        g["scenes"]=sorted(g["scenes"]);den=g["clean_sum"]
        if g["target"]=="pure_nuisance":
            g["attenuation_db"]=10*math.log10(max(g["baseline_energy"],1e-30)/max(g["candidate_energy"],1e-30)) if g["baseline_energy"]>0 else None
        else:
            g["amplitude_ratio"]=g["candidate_sum"]/den if den>0 else None
            g["relative_envelope_error"]=g["candidate_error_sum"]/den if den>0 else None
            g["baseline_relative_envelope_error"]=g["baseline_error_sum"]/den if den>0 else None
            g["strict_retention"]=None if den<=0 else .9<=g["amplitude_ratio"]<=1.1 and g["relative_envelope_error"]<=.10
    return {"groups":list(groups.values()),"missing_renderer_scenes":missing,
        "scope":"Marginal canonical family memberships of actual eligible rendered blocks. Multiple active nuisance family memberships can overlap; single_* requires one active event of that role spanning the complete gate bin. Not additive or IID, no qualification."}


def renderer_family_measurements(rendered, eligible, pure, families):
    """Exact actual renderer envelopes; no inference or IID claims."""
    import numpy as np
    out,clean,base=rendered["candidate"],rendered["foreground"],rendered["baseline"]
    # Same measured bins, grouped independently by canonical physical,
    # actual single/multiple overlapping speech families and music artists
    # or recordings. Union masks within each scene/family avoid repeated
    # counting of the same 5ms block. Marginal groups can overlap.
    masks={}
    def add_mask(key,w):
        mask=masks.setdefault(key,np.zeros(len(out),dtype=bool))
        mask[math.ceil(w["start"]/HOP):w["end"]//HOP]=True
    for w in eligible:
        role=w["role"]
        keys={("foreground",families["reviewed_foreground_families"][w["source_id"]])}
        keys|={("speech",families["reviewed_speakers"][i]) for i in w["speech_ids"]}
        if w["single_speech_full"]:keys.add(("single_speech",families["reviewed_speakers"][w["speech_ids"][0]]))
        keys|={("music_artist",families["reviewed_music_artists"][i]) for i in w["music_ids"]}
        keys|={("music_recording",families["reviewed_music_recordings"][i]) for i in w["music_ids"]}
        if w["single_music_full"]:
            keys.add(("single_music_artist",families["reviewed_music_artists"][w["music_ids"][0]]))
            keys.add(("single_music_recording",families["reviewed_music_recordings"][w["music_ids"][0]]))
        for axis,family in keys:
            add_mask((axis,family,role,"attributable_physical"),w)
            if w["quiet"]:
                add_mask((axis,family,role,"quiet_physical"),w)
                if role=="speech_and_music" and w["single_speech_full"] and w["single_music_full"]:
                    add_mask((axis,family,role,"quiet_joint_single_nuisance"),w)
    for w in pure:
        identity=w["source_id"];role=w["role"]
        keys={("speech",families["reviewed_speakers"][identity])} if role=="speech" else {
            ("music_artist",families["reviewed_music_artists"][identity]),
            ("music_recording",families["reviewed_music_recordings"][identity])}
        for axis,family in keys:add_mask((axis,family,role,"pure_nuisance"),w)
    blocked=[]
    for (axis,family,role,target),mask in sorted(masks.items()):
        reference=rendered["clean"] if target=="pure_nuisance" else clean
        if target=="pure_nuisance":mask=mask&(reference==0)
        blocked.append({"axis":axis,"family":family,"role":role,"target":target,
            "eligible_blocks":int(mask.sum()),"clean_active_blocks":int((mask&(reference>0)).sum()),
            "clean_sum":float(np.sum(reference[mask])),"candidate_sum":float(np.sum(out[mask])),
            "baseline_sum":float(np.sum(base[mask])),
            "candidate_error_sum":float(np.sum(np.abs(out[mask]-reference[mask]))),
            "baseline_error_sum":float(np.sum(np.abs(base[mask]-reference[mask]))),
            "candidate_energy":float(np.sum(out[mask]**2)),"baseline_energy":float(np.sum(base[mask]**2))})
    return blocked


def render_reference_triplet(paths, folder, dotnet, dll, profile, eligible, pure, families):
    """Run unchanged actual NeuralLab reference renderer on exact PCM inputs.

    Offline aligned input, not live latency or physical provider test. FG-only
    clean reference is evaluation-only (never a model input). Score quiet FG
    only in single-FG intervals with negligible measured BG and actual clean
    speech/music energy. Concurrent effects remain aggregate/unknown.
    """
    import numpy as np
    rendered={};receipts={}
    for name,item in paths.items():
        src=folder/item["file"];data=exact_bytes(src,item["frames"]*4,item["sha256"],cap=32*1024*1024)
        target=src.with_suffix(".rendered.raw")
        if target.is_symlink():raise ValueError("Invalid linked renderer output")
        if target.exists():
            import tempfile
            fd,tmp=tempfile.mkstemp(prefix=target.name+".",suffix=".verify",dir=folder);os.close(fd)
            try:
                subprocess.run([dotnet,str(dll),"reference",str(src),tmp,str(profile)],check=True,timeout=180)
                observed=exact_bytes(tmp,len(data),cap=32*1024*1024)
                raw=exact_bytes(target,len(data),sha(observed),cap=32*1024*1024)
            finally:Path(tmp).unlink(missing_ok=True)
        else:
            subprocess.run([dotnet,str(dll),"reference",str(src),str(target),str(profile)],check=True,timeout=180)
            raw=exact_bytes(target,len(data),cap=32*1024*1024)
        values=np.frombuffer(raw,dtype="<i2").reshape(-1,2).astype(np.float32)/32768
        rendered[name]=np.sqrt(np.mean(values.reshape(-1,HOP,2)**2,axis=(1,2)))
        if os.name=="posix":target.chmod(0o600)
        receipts[name]={"sha256":sha(raw),"bytes":len(raw),"file":target.name}
    # Use exactly the independently gated event-anchored bins. A 5ms
    # renderer block is included only when entirely inside a valid bin.
    out=rendered["candidate"]; clean=rendered["foreground"];base=rendered["baseline"]
    grouped={}
    for w in eligible:
        if not w["quiet"]:continue
        key=(w["source_id"],w["role"]);mask=grouped.setdefault(key,np.zeros(len(clean),dtype=bool))
        mask[math.ceil(w["start"]/HOP):w["end"]//HOP]=True
    events=[]
    for (identity,role),region in grouped.items():
        support=region&(clean>0)
        if not support.any():continue
        den=float(np.sum(clean[region]));ratio=float(np.sum(out[region])/den)
        error=float(np.sum(np.abs(out[region]-clean[region]))/den)
        baseline_error=float(np.sum(np.abs(base[region]-clean[region]))/den)
        events.append({"source_id":identity,"nuisance":role,"eligible_5ms_blocks":int(region.sum()),"actual_clean_active_5ms":int(support.sum()),
            "amplitude_ratio":ratio,"relative_envelope_error":error,"baseline_relative_envelope_error":baseline_error,
            "strict_amplitude_envelope_retained":.9<=ratio<=1.1 and error<=.10,
            "scope":"Attributable gate-anchored FG source windows; onset not established when partial event coverage"})
    nuisance={}
    for w in pure:
        key=(w["source_id"],w["role"]);v=nuisance.setdefault(key,{"source_id":key[0],"role":key[1],"eligible_5ms_blocks":0,"baseline_energy":0.,"candidate_energy":0.})
        a=math.ceil(w["start"]/HOP);b=w["end"]//HOP;mask=rendered["clean"][a:b]==0
        v["eligible_5ms_blocks"]+=int(mask.sum());v["baseline_energy"]+=float(np.sum(base[a:b][mask]**2));v["candidate_energy"]+=float(np.sum(out[a:b][mask]**2))
    for v in nuisance.values():v["attenuation_db"]=10*math.log10(max(v["baseline_energy"],1e-30)/max(v["candidate_energy"],1e-30)) if v["baseline_energy"]>0 else None
    blocked=renderer_family_measurements(rendered,eligible,pure,families)
    aggregate_error=float(np.sum(np.abs(out-rendered["clean"])));base_error=float(np.sum(np.abs(base-rendered["clean"])))
    return {"outputs":receipts,"aggregate_envelope_error":aggregate_error,"baseline_aggregate_envelope_error":base_error,
        "quiet_attributable_events":events,"target_absent_nuisance":list(nuisance.values()),"blocked_family_measurements":blocked,
        "scope":"Actual deterministic reference renderer, exact source-aligned dual mono; no individual concurrent retention, real-time or physical/provider qualification"}


def parse():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("root","manifest","integrity","gate","review-evidence","netflix-metadata","hf-metadata","output"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    p.add_argument("--storage-policy",choices=("local-200gb","cloud-poc"),default="local-200gb",help="Explicit small-volume cloud research policy; local reserve unchanged")
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--seed",type=int,default=17021)
    p.add_argument("--epochs-per-stage",type=int,default=3)
    p.add_argument("--windows-per-scene",type=int,default=4)
    p.add_argument("--models",nargs="+",choices=CANDIDATES,default=list(CANDIDATES))
    p.add_argument("--resume",action="store_true")
    p.add_argument("--export-renderer-inputs",action="store_true",help="Private aligned heldout PCM; separate actual NeuralLab evaluation required")
    p.add_argument("--renderer-dll",type=Path,help="Local exact-source compiled NeuralLab.dll; invoke actual reference renderer automatically")
    p.add_argument("--renderer-profile",type=Path,default=Path(__file__).resolve().parents[3]/"tests/NeuralLab/static.json")
    p.add_argument("--dotnet",default="dotnet")
    return p.parse_args()


def run(args):
    # Shared independently reviewed gate implementation is deliberately a
    # prerequisite, not self-attested JSON bool. The launcher and trainer
    # must invoke exactly the same gate, before any Torch/model/data work.
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
    from dnr_local_poc import require_gate
    manifest=require_gate(args.manifest,args.integrity,args.gate,args.review_evidence,args.netflix_metadata,args.hf_metadata,args.root)
    from dnr_local_poc import storage_preflight
    import prototype_storage as storage
    integrity=unique_json(args.integrity.read_bytes());gate=unique_json(args.gate.read_bytes())
    if gate.get("manifest_sha256")!=sha(args.manifest.read_bytes()) or gate.get("integrity_sha256")!=sha(args.integrity.read_bytes()) or gate.get("review_evidence_sha256")!=sha(args.review_evidence.read_bytes()):
        raise ValueError("Gate/manifest/technical receipt changed after validation")
    primary={str(x).removeprefix("test/") for x in gate["primary_test_scenes"]}
    secondary=set(manifest["secondary_test_scenes"])
    cutoffs=gate["checks"]["quiet_overlap_coverage"]["detail"]["cutoffs"]
    families=gate["checks"]["source_rights_and_families"]["detail"]
    if len(set(args.models))!=len(args.models) or not 1<=args.threads<=16 or not 1<=args.epochs_per_stage<=5 or not 2<=args.windows_per_scene<=8:
        raise ValueError("Bounded prototype configuration required")
    # Preserve exact private aligned predictions even if the renderer is
    # unavailable, so heldout evaluation never consumes the only evidence.
    args.export_renderer_inputs=True
    if args.renderer_dll is not None:
        args.renderer_dll=args.renderer_dll.resolve(strict=True);args.renderer_profile=args.renderer_profile.resolve(strict=True)
        renderer_pin={"dll_sha256":sha(exact_bytes(args.renderer_dll)),"profile_sha256":sha(exact_bytes(args.renderer_profile))}
        args.export_renderer_inputs=True
    else:renderer_pin=None
    import numpy as np
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG",":4096:8")
    import torch
    from causal_separator import Cascade,Direct,full_sequence,Stream,pcm16_checked
    from bounded_complex import BoundedComplex
    if args.device=="cuda" and not torch.cuda.is_available(): raise ValueError("CUDA explicitly requested but unavailable")
    device=torch.device("cuda" if args.device=="cuda" or args.device=="auto" and torch.cuda.is_available() else "cpu")
    torch.set_num_threads(args.threads);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    if device.type=="cuda":
        torch.backends.cuda.matmul.allow_tf32=False
        torch.backends.cudnn.allow_tf32=False
    checked={(x["split"],x["scene"]):x for x in integrity["checked"]}
    def decoded(split,scene):return {k:v["pcm_sha256"] for k,v in checked[(split,scene)]["files"].items()}
    records={s:[r for r in manifest["scenes"] if r["split"]==s] for s in ("train","val","test")}
    if not primary or not secondary or not (primary|secondary) <= {r["scene"] for r in records["test"]} or any(not v for v in records.values()) or set(checked)!={(r["split"],r["scene"]) for r in manifest["scenes"]}:
        raise ValueError("Technical receipt and complete scene plan differ")
    output=args.output.absolute()
    if args.resume and (output.is_symlink() or not output.is_dir()):
        raise ValueError("Resume requires exact owned run directory")
    if not args.resume and output.exists():
        raise ValueError("New private run directory already exists")
    # Both direct and launcher entry points apply the same storage policy.
    # Never create a run receipt for a budget failure.
    budget=storage_preflight(output.parent,args.root,args.review_evidence,manifest,args.storage_policy,
        output if args.resume else None,models=args.models,rendered=bool(renderer_pin),owned_path=output)
    storage_limits={key:budget[key] for key in ("storage_policy","allocation_bytes","free_reserve_bytes")}
    review_bytes=budget["review_stereo_bytes"]
    def recheck_storage():
        estimate=storage.remaining_output_bytes(output,[r["scene"] for r in records["test"]],args.models,bool(renderer_pin))
        storage.volume_check(output.parent,args.storage_policy,
            manifest["compressed_bytes"]+review_bytes+storage.regular_bytes(output),estimate,storage_limits)
    config={"schema":SCHEMA,"manifest_sha256":sha(args.manifest.read_bytes()),"integrity_sha256":sha(args.integrity.read_bytes()),
        "gate_sha256":sha(args.gate.read_bytes()),"review_evidence_sha256":sha(args.review_evidence.read_bytes()),
        "models":args.models,"seed":args.seed,"epochs_per_stage":args.epochs_per_stage,"windows_per_scene":args.windows_per_scene,
        "device":str(device),"torch_version":str(torch.__version__),"numpy_version":np.__version__,"threads":args.threads,
        "hidden":16,"rho":0.5,"sample_rate":RATE,"context_frames":CONTEXT,"score_frames":SCORE,
        "scope":"authorized local DnR mono, exact dual mono; no stereo, physical or production claim",
        "source_sha256":{n:sha((Path(__file__).parent/n).read_bytes()) for n in (Path(__file__).name,"causal_separator.py","bounded_complex.py","../dnr_local_poc.py","../dnr_subset_manifest.py","../dnr_license_guard/guard.py","../prototype_storage.py")},
        "export_renderer_inputs":args.export_renderer_inputs,"renderer_pin":renderer_pin,"storage_limits":storage_limits,"primary_test_scenes":sorted(primary),"secondary_test_scenes":sorted(secondary),"cutoffs":cutoffs}
    if args.resume:
        if output.is_symlink() or not output.is_dir() or unique_json(exact_bytes(output/"run.json"))!=config:
            raise ValueError("Resume requires exact owned run configuration/provenance")
    else:
        output.mkdir(mode=0o700,parents=False,exist_ok=False)
        private_write(output/"run.json",json_bytes(config))
    heldout_marker=output/"heldout-started.json"
    resumed_holdout=heldout_marker.exists()
    if (output/"result.json").exists() or resumed_holdout and not args.resume:
        raise ValueError("Result frozen or explicit exact resume required; do not rerun this panel")
    if args.export_renderer_inputs:
        (output/"renderer-inputs").mkdir(mode=0o700,exist_ok=args.resume)
    def inputs(pair):
        return (torch.from_numpy(pair[0][None]).to(device),torch.from_numpy(pair[1][None]).to(device))
    def predict(model,x,stream=False):
        if not stream: return full_sequence(model,x)
        # Holdout uses actual carried streaming state and complete flush.
        state=Stream(model); parts=[]; emitted=0
        for a in range(0,x.shape[-1],4800):
            b=state.push(x[...,a:a+4800]); assert b.start==emitted
            parts.append(b.samples);emitted+=b.samples.shape[-1]
        b=state.flush();assert b.start==emitted;parts.append(b.samples);emitted+=b.samples.shape[-1]
        if emitted!=x.shape[-1]: raise ValueError("Streaming timeline mismatch")
        return torch.cat(parts,dim=-1)
    def export_triplet(export, scene_id, index, x, y, fg, pred):
        files={}; payloads={}
        try:
            for name,v in (("baseline",x),("clean",y),("foreground",fg),("candidate",pred)):
                data=pcm16_checked(v).cpu().numpy().transpose(0,2,1).astype("<i2",copy=False).tobytes()
                leaf=f"{export}-{scene_id}-{index}-{name}.pcm";payloads[leaf]=data
                files[name]={"file":leaf,"sha256":sha(data),"frames":v.shape[-1]}
        except ValueError as e:return {"error":str(e)}
        for leaf,data in payloads.items():
            path=output/"renderer-inputs"/leaf
            if path.exists():exact_bytes(path,len(data),sha(data),cap=32*1024*1024)
            else:private_write(path,data)
        return files
    def evaluate(model,stage,split,export=None,checkpoint_sha=None):
        model.eval(); rows=[]; skipped=0
        with torch.no_grad():
            for r in records[split]:
                if split=="test":recheck_storage()
                scene_receipt=output/f"heldout-{export}-{r['scene']}.json" if split=="test" else None
                if scene_receipt is not None and scene_receipt.exists():
                    saved=unique_json(exact_bytes(scene_receipt,cap=32*1024*1024))
                    if saved["checkpoint_sha256"]!=checkpoint_sha or saved["manifest_sha256"]!=config["manifest_sha256"] or saved["row"]["scene"]!=r["scene"]:raise ValueError("Frozen per-scene evaluation receipt mismatch")
                    for key,item in saved["row"].get("renderer_inputs",{}).items():
                        if key!="error":exact_bytes(output/"renderer-inputs"/item["file"],item["frames"]*4,item["sha256"],cap=32*1024*1024)
                    for item in saved["row"].get("actual_renderer",{}).get("outputs",{}).values():exact_bytes(output/"renderer-inputs"/item["file"],item["bytes"],item["sha256"],cap=32*1024*1024)
                    rows.append(saved["row"]);continue
                scene=load_scene(args.root,r,decoded(split,r["scene"]))
                if split=="test":
                    # Complete official scenes, state carried across all 60s.
                    # No target-based selection of easier snippets. Chunk
                    # size is not deployment timing; streaming same frames.
                    x=torch.from_numpy(np.repeat(scene[0][None,None,:],2,axis=1)).to(device)
                    y=np.repeat(scene[1:4,None,:],2,axis=1)
                    pred=predict(model,x,stream=True)
                    measured=metrics(pred[0].detach().cpu().numpy(),y,x[0].cpu().numpy(),context=0,foreground=scene[4],background=scene[5],events=r["fg_events"],cutoffs=cutoffs,speech_events=r["speech_events"],music_events=r["music_events"])
                    physical,nuisance,eligible,pure=event_anchored_metrics(pred[0].detach().cpu().numpy(),scene,r,checked[(split,r["scene"])],cutoffs)
                    measured["foreground_events"]=physical;measured["nuisance_events"]=nuisance
                    row={"scene":r["scene"],"gate_anchored_attributable_bins":eligible,"gate_anchored_quiet_bins":[w for w in eligible if w["quiet"]],"gate_anchored_pure_nuisance_intervals":pure,"primary_physical_fg_disjoint":r["scene"] in primary,"secondary_original_challenge":r["scene"] in secondary,"start_frame":0,"frames":FRAMES,"metrics":measured}
                    if export is not None:
                        # Full-scene exact aligned mono-duplicated PCM triplet,
                        # private for separate actual renderer event scoring.
                        row["renderer_inputs"]=export_triplet(export,r["scene"],0,x,torch.from_numpy(y[None,2]).to(device),torch.from_numpy(np.repeat(scene[4][None,None,:],2,axis=1)).to(device),pred[:,2])
                        if renderer_pin and "error" not in row["renderer_inputs"]:
                            if sha(exact_bytes(args.renderer_dll))!=renderer_pin["dll_sha256"] or sha(exact_bytes(args.renderer_profile))!=renderer_pin["profile_sha256"]:raise ValueError("Renderer pin changed")
                            row["actual_renderer"]=render_reference_triplet(row["renderer_inputs"],output/"renderer-inputs",args.dotnet,args.renderer_dll,args.renderer_profile,eligible,pure,families)
                    private_write(scene_receipt,json_bytes({"checkpoint_sha256":checkpoint_sha,"manifest_sha256":config["manifest_sha256"],"created_unix_ns":time.time_ns(),"row":row}))
                    rows.append(row);continue
                for i,pos in enumerate(schedule(r,args.seed,-1,6 if stage=="isolated" else 4)):
                    pair=example(scene,pos,stage,i)
                    if pair is None: skipped+=1;continue
                    x,y=inputs(pair);pred=predict(model,x)
                    measured=metrics(pred[0].detach().cpu().numpy(),pair[1],pair[0],foreground=scene[4,pos:pos+SPAN] if stage!="isolated" or i%3==2 else None,background=scene[5,pos:pos+SPAN] if stage!="isolated" or i%3==2 else None,events=r["fg_events"],offset=pos,cutoffs=cutoffs)
                    rows.append({"scene":r["scene"],"start_frame":pos,"window":i,"metrics":measured})
        result={"summary":combine([row["metrics"] for row in rows]),"skipped_overrange":skipped,
            "expected_segments":len(records[split])*(1 if split=="test" else 6 if stage=="isolated" else 4),"rows":rows}
        if split=="test":
            result["primary_physical_subset"]=combine([row["metrics"] for row in rows if row["primary_physical_fg_disjoint"]])
            result["primary_unit_count"]=len(primary)
            result["secondary_original_challenge"]=combine([row["metrics"] for row in rows if row["secondary_original_challenge"]])
            result["secondary_unit_count"]=len(secondary)
            result["primary_blocked_source_report"]=blocked_source_report([row for row in rows if row["primary_physical_fg_disjoint"]],{r["scene"]:r for r in records[split]},families)
            result["secondary_blocked_source_report"]=blocked_source_report([row for row in rows if row["secondary_original_challenge"]],{r["scene"]:r for r in records[split]},families)
            result["primary_renderer_family_report"]=renderer_family_report([row for row in rows if row["primary_physical_fg_disjoint"]])
            result["secondary_renderer_family_report"]=renderer_family_report([row for row in rows if row["secondary_original_challenge"]])
            result["uncertainty_scope"]="Physical foreground source IDs disjoint per external gate; all-source nuisance families may connect scenes. Scene totals and primary vs complete frozen challenge reported, no IID frame confidence or production threshold certification. Independent blocked/cluster scoring required."
        return result
    def read_checkpoint(name, device):
        import io
        pointer=unique_json(exact_bytes(output/f"{name}-current.json"))
        leaf=pointer["file"]
        if Path(leaf).name!=leaf or not leaf.startswith(name+"-") or not leaf.endswith(".pt"):raise ValueError("Invalid owned checkpoint pointer")
        data=exact_bytes(output/leaf,expected_sha=pointer["sha256"],cap=128*1024*1024)
        return pointer,torch.load(io.BytesIO(data),map_location=device,weights_only=True)
    if resumed_holdout:
        frozen_dev=unique_json(exact_bytes(output/"dev-frozen.json",cap=128*1024*1024))
        reports=frozen_dev["reports"];frozen=frozen_dev["qualified_for_heldout"]
        for name in frozen:
            pointer,_=read_checkpoint(name,device)
            if pointer["sha256"]!=reports[name]["checkpoint_sha256"]:raise ValueError("Frozen checkpoint changed before resume")
    else:
        frozen=[]; reports={}
        for name in args.models:
            torch.manual_seed(args.seed)
            if device.type=="cuda":torch.cuda.manual_seed_all(args.seed)
            model={"cascade":Cascade,"direct":Direct,"complex":BoundedComplex}[name](16).to(device)
            opt=torch.optim.Adam(model.parameters(),lr=.001)
            pointer_path=output/f"{name}-current.json"; history=[]; stage_index=0; start_epoch=0; initial=None
            if args.resume and pointer_path.exists():
                pointer,restored=read_checkpoint(name,device)
                if restored["config_sha256"]!=sha(json_bytes(config)) or restored["name"]!=name:raise ValueError("Checkpoint provenance mismatch")
                model.load_state_dict(restored["model"]);opt.load_state_dict(restored["optimizer"])
                history=restored["history"];stage_index=restored["stage_index"];start_epoch=restored["next_epoch"];initial=restored["initial"]
            def save(stage_index,next_epoch,initial):
                recheck_storage()
                import io
                mem=io.BytesIO();torch.save({"config_sha256":sha(json_bytes(config)),"name":name,"model":model.state_dict(),
                    "optimizer":opt.state_dict(),"history":history,"stage_index":stage_index,"next_epoch":next_epoch,"initial":initial},mem)
                data=mem.getvalue();digest=sha(data);leaf=f"{name}-{len(history):04d}-{digest[:16]}.pt"
                target=output/leaf
                if target.exists():exact_bytes(target,expected_sha=digest,cap=128*1024*1024)
                else:private_write(target,data)
                # The previous immutable checkpoint survives a crash before the
                # pointer publication. Resume only from the exact hash pointer.
                private_write(pointer_path,json_bytes({"file":leaf,"sha256":digest}),replace=pointer_path.exists())
            failed=False
            for si,stage in enumerate(("isolated","pairs","full")):
                if si<stage_index:continue
                if si>stage_index:start_epoch=0;initial=None
                if initial is None:initial=evaluate(model,stage,"val")["summary"]
                stage_pass=False
                for epoch in range(start_epoch,args.epochs_per_stage):
                    model.train(); losses=[];skipped=0
                    order=records["train"].copy();random.Random(args.seed+10000*si+epoch).shuffle(order)
                    for r in order:
                        scene=load_scene(args.root,r,decoded("train",r["scene"]),foreground=False)
                        for i,pos in enumerate(schedule(r,args.seed,10000*si+epoch,6 if stage=="isolated" else args.windows_per_scene)):
                            pair=example(scene,pos,stage,i)
                            if pair is None:skipped+=1;continue
                            x,y=inputs(pair);opt.zero_grad(set_to_none=True);pred=full_sequence(model,x)
                            loss=normalized_loss(torch,pred,y)
                            if not torch.isfinite(loss): raise ValueError("Nonfinite separation loss")
                            loss.backward()
                            if any(p.grad is None or not torch.isfinite(p.grad).all() for p in model.parameters()):raise ValueError("Missing/nonfinite trainable gradient")
                            torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True);opt.step();losses.append(float(loss.detach()))
                    if not losses:raise ValueError("No valid training segment")
                    dev=evaluate(model,stage,"val");stage_pass,checks=progress_gate(initial,dev["summary"],stage)
                    if dev["skipped_overrange"]:stage_pass=False;checks["complete_dev"]=False
                    entry={"stage":stage,"epoch":epoch,"mean_train_loss":sum(losses)/len(losses),"updates":len(losses),"skipped_overrange":skipped,
                        "dev":dev,"initial_dev":initial,"progress_gate":checks,"stage_pass":stage_pass}
                    history.append(entry);save(si+1 if stage_pass else si,0 if stage_pass else epoch+1,None if stage_pass else initial)
                    print(name,stage,"epoch",epoch+1,"updates",len(losses),"dev gate",stage_pass,flush=True)
                    if stage_pass:break
                if not stage_pass:
                    failed=True;break
                start_epoch=0;initial=None
            # A resumed fully completed checkpoint has no additional updates.
            if stage_index>=3:failed=False
            pointer,restored=read_checkpoint(name,device)
            reports[name]={"history":history,"full_dev_pass":not failed,"checkpoint_file":pointer["file"],"checkpoint_sha256":pointer["sha256"]}
            if not failed:frozen.append(name)
    freeze=json_bytes({"reports":reports,"qualified_for_heldout":frozen})
    if (output/"dev-frozen.json").exists():
        if exact_bytes(output/"dev-frozen.json",cap=128*1024*1024)!=freeze:raise ValueError("Existing dev freeze differs; no overwrite")
    else:private_write(output/"dev-frozen.json",freeze)
    if not frozen:
        private_write(output/"result.json",json_bytes({"scope":config["scope"],"result":"NO-GO: no candidate passed developmental gate; final heldout untouched","reports":reports}))
        return 2
    marker=json_bytes({"candidates":frozen,"checkpoint_hashes":{n:reports[n]["checkpoint_sha256"] for n in frozen},"manifest_sha256":config["manifest_sha256"]})
    if resumed_holdout:
        if exact_bytes(heldout_marker)!=marker:raise ValueError("Frozen heldout marker changed")
    else:private_write(heldout_marker,marker)
    results={}
    for name in frozen:
        model={"cascade":Cascade,"direct":Direct,"complex":BoundedComplex}[name](16).to(device)
        pointer,restored=read_checkpoint(name,device)
        if pointer["sha256"]!=reports[name]["checkpoint_sha256"] or pointer["file"]!=reports[name]["checkpoint_file"]:raise ValueError("Frozen checkpoint changed")
        model.load_state_dict(restored["model"])
        results[name]=evaluate(model,"full","test",export=name,checkpoint_sha=pointer["sha256"])
    private_write(output/"result.json",json_bytes({"scope":config["scope"],"result":"NO-QUALIFICATION: heldout acoustic diagnostics; "+("actual reference renderer diagnostics present where eligible; " if renderer_pin else "actual renderer not executed; ")+"independent source cluster review, stereo, provider/physical and other original acceptance remain required","reports":reports,"heldout":results}))
    return 2  # diagnostic result is not an accepted POC / production GO


if __name__=="__main__":
    raise SystemExit(run(parse()))
