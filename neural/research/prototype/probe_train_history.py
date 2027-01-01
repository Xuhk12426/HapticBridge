"""H3 isolated train-bank history information probe. No separator/model training.

Metadata-only 'plan' freezes train-only independent groups before audio decode.
'run' requires exact plan SHA and explicit approval flag, and uses only frozen
train sources, ordinary Phase1 geometry, paired current-frame sparse taps.
This is not an independent development/POC gate or deployment claim.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, subprocess
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
from on_demand_curriculum import SourceBank, OnDemandGenerator, GeneratorConfig, digest, canonical
from recording_deck_curriculum import recording_identity

SCHEMA="HB-H3-TRAIN-HISTORY-1"
ROLES=("speech","effects")
SEED=2027010193
CAP=64 # actual conservative groups/role, before decode; no replacements
FRAMES_PER_DRAW=24
FRAME=512
HOP=128
PREFIX=384
FLOOR=1e-6
# Exact FFT-bin groups, non-Nyquist, include DC. Shared 48k geometry.
BANDS=(0,2,4,8,12,20,32,48,72,108,160,256)
SHORT=(0,1,2,3,4)
LONG=(0,1,2,8,32)
SUMMARY_SHORT=4
SUMMARY_LONG=32

def stable(*p):
    return hashlib.sha256(canonical([SEED,*p])).hexdigest()

def corpus(row):
    p=row.provenance.get("provenance",{})
    if not isinstance(p,dict):p={}
    if p.get("corpus") or p.get("upstream_corpus"):return str(p.get("corpus") or p.get("upstream_corpus"))
    if p.get("archive_sha256") and p.get("member","").startswith("LibriSpeech/"):return "LibriSpeech"
    if p.get("original_freesound_id") is not None or p.get("fsd_clip_id") is not None:return "FSD50K/Freesound"
    return str(p.get("collection") or p.get("dataset") or p.get("provider") or p.get("type") or "unresolved")

def train_groups(bank):
    """Conservative family/asset closure AND upstream recording identity.
    Cross-role groups are reported and excluded pre-decode, never split."""
    train=[r for r in bank.rows if r.split=="train"]
    parent={r.id:r.id for r in train};owners={}
    def find(k):
        while parent[k]!=k:
            parent[k]=parent[parent[k]];k=parent[k]
        return k
    for r in train:
        p=r.provenance if isinstance(r.provenance,dict) else {}
        nested=p.get("provenance",{})
        nested=nested if isinstance(nested,dict) else {}
        keys=[("closure",bank.leakage_component[r.id]),("original",recording_identity(r)),("raw",r.sha256)]
        for d in (p,nested):
            h=d.get("parent_sha256")
            if isinstance(h,str) and len(h)==64:keys.append(("raw",h))
        for key in keys:
            old=owners.setdefault(key,r.id)
            a,b=find(old),find(r.id)
            if a!=b:parent[max(a,b)]=min(a,b)
    groups=defaultdict(list)
    for r in train:groups[find(r.id)].append(r)
    out={r:[] for r in ROLES};mixed=0
    for k,rs in sorted(groups.items()):
        labels={r.role for r in rs}
        if len(labels)>1:mixed+=1;continue
        role=next(iter(labels))
        if role in out:out[role].append((k,rs))
    return out,mixed

def create_plan(bank):
    groups,mixed=train_groups(bank)
    count=min(CAP,*(len(groups[r]) for r in ROLES))
    if count<4:raise ValueError("Insufficient train-only group metadata support")
    rows=[]
    for role in ROLES:
        chosen=sorted(groups[role],key=lambda a:stable("group",role,a[0]))[:count]
        # deterministic group selection, alternating native stereo strata not
        # forced to match at selection; matched common support is measured later.
        for i,(key,rs) in enumerate(chosen):
            # choose one attributable original, then one interval, uniformly by hash
            recs=defaultdict(list)
            for r in rs:recs[recording_identity(r)].append(r)
            rec=min(recs,key=lambda v:stable("recording",key,v))
            row=min(recs[rec],key=lambda v:stable("row",key,v.id))
            partition="probe" if i%3==0 else "fit"
            rows.append(dict(role=role,group=key,partition=partition,id=row.id,
                recording=rec,raw_sha256=row.sha256,declared_native_channels=row.channels,
                corpus=corpus(row),draw=i))
    return dict(schema=SCHEMA,seed=SEED,index_sha256=[x["sha256"] for x in bank.indexes],
        available_groups={r:len(groups[r]) for r in ROLES},excluded_mixed_role_groups=mixed,
        selected_groups_per_role=count,rows=rows,
        design={"frame":FRAME,"hop":HOP,"prefix":PREFIX,"active_floor":FLOOR,
          "short_taps":list(SHORT),"long_taps":list(LONG),"summary_history_hops":[4,32],"frames_per_draw":FRAMES_PER_DRAW,
          "generator":vars(GeneratorConfig()),"max_draws":2*CAP,
          "fit":"fixed weighted ridge logistic; L2=1.0; standardize fit only",
          "allocation":"first each third group probe; otherwise fit; both roles equal",
          "no_dev_media":True,"short_vs_long_primary":"matched active history and level/channel/occupancy strata"})

class FixedRowBank:
    """Read-through adapter selecting only the already frozen named source."""
    def __init__(self,base,row):self.base,self.row=base,row
    def __getattr__(self,name):return getattr(self.base,name)
    def sample_family(self,split,role,*args,**kwargs):
        if split!="train" or self.row.split!="train" or role!=self.row.role:raise ValueError("Train-only fixed selection")
        return self.row,self.base.component[self.row.id]

def frames(x,start,stop,scene_interval):
    if x.ndim!=2 or x.shape[0]!=2 or not np.isfinite(x).all():raise ValueError("Invalid stereo")
    if start%240 or stop%240 or x.shape[-1]-stop<511:raise ValueError("Invalid generator score")
    # Same torch periodic sqrt-Hann (within float rounding) and 512/128
    # causal frame anchor as training. No future dependency beyond full frame.
    w=np.sqrt(.5-.5*np.cos(2*np.pi*np.arange(FRAME)/FRAME))
    f=np.lib.stride_tricks.sliding_window_view(x,FRAME,axis=-1)[:,::HOP,:].transpose(1,0,2)
    starts=np.arange(len(f))*HOP
    rms=np.sqrt(np.mean(f.astype(np.float64)**2,axis=(1,2)))
    within=np.maximum(0,np.minimum(starts+FRAME,scene_interval[1])-np.maximum(starts,scene_interval[0]))/FRAME
    p=np.abs(np.fft.rfft(f*w,axis=-1))[...,:256]**2
    # stereo-channel average, deliberately omit channel difference to reduce
    # mono/stereo source shortcut (channel geometry is used for matching only).
    p=p.mean(axis=1);den=p.sum(axis=-1)
    band=np.stack([p[:,a:b].sum(-1) for a,b in zip(BANDS[:-1],BANDS[1:])],axis=-1)
    shape=np.sqrt(np.divide(band,den[:,None],out=np.zeros_like(band),where=den[:,None]>0))
    active=(rms>=FLOOR)&(within>0)
    overlap=(np.minimum(starts+FRAME,stop)-np.maximum(starts,start))>0
    scored=np.flatnonzero(overlap&active&(np.arange(len(f))>=max(LONG)))
    return shape,rms,within,active,scored

def feature(shape,i,taps):
    x=shape[i-np.asarray(taps)]
    return np.concatenate([x.ravel(),np.abs(x[0]-x[1:]).ravel()])

def summary_feature(shape,active,i,n):
    h=shape[i-n:i][active[i-n:i]]
    if not len(h):raise ValueError("No active real history")
    return np.concatenate([shape[i],h.mean(axis=0),h.std(axis=0)])

def stratum(rms,cur_occupancy,recent,older,channels,native_channels):
    # predeclared coarse bins: measured level, current real support,
    # recent/older activity and source channel geometry. No classifier use.
    db=20*math.log10(max(rms,1e-15))
    level=int(np.searchsorted([-60,-48,-36,-24,-12],db))
    return (level,int(cur_occupancy>=.999),int(recent>=.999),
            int(older>=.75),int(channels),int(native_channels))

def collect(bank,plan):
    samples=[];coverage=[]
    for item in plan["rows"]:
        row=bank.by_id[item["id"]]
        if row.split!="train" or row.sha256!=item["raw_sha256"]:raise ValueError("Frozen train source changed")
        gen=OnDemandGenerator(FixedRowBank(bank,row),seed=SEED,config=GeneratorConfig())
        try:
            s=gen.sample(1,"train",item["draw"],roles=(item["role"],))
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as e:
            coverage.append({**item,"unavailable":type(e).__name__,"failure":str(e)});continue
        meta=s.metadata["sources"][0];span=meta["scene_interval_48k"]
        shape,rms,within,active,scored=frames(s.mixture,s.score_start,s.score_stop,span)
        old=np.arange(5,33)
        rec=np.arange(1,5)
        history_real=np.asarray([np.mean(within[i-old]) for i in scored])
        history_active=np.asarray([np.mean(active[i-old]) for i in scored])
        older_taps=np.asarray([bool(active[i-8] and active[i-32]) for i in scored])
        recent_taps=np.asarray([bool(active[i-rec].all()) for i in scored])
        strong=(history_real>=.999)&older_taps&recent_taps
        # Choose up to 24 uniformly by deterministic hash on full scored
        # active frame set, no model results or context occupancy selection.
        selected=sorted(scored,key=lambda i:stable("frame",item["id"],int(i)))[:FRAMES_PER_DRAW]
        identical=bool(np.array_equal(s.mixture[0],s.mixture[1]))
        cover={**item,"mixture_sha256":digest(s.mixture.tobytes()),
             "target_sha256":digest(s.targets.tobytes()),
             "score_mixture_sha256":digest(s.mixture[:,s.score_start:s.score_stop].tobytes()),
             "score_target_sha256":digest(s.targets[...,s.score_start:s.score_stop].tobytes()),
             "generator_metadata_sha256":digest(canonical(s.metadata)),
             "scene_samples":s.mixture.shape[-1],"score_start":s.score_start,"score_stop":s.score_stop,
             "source_span":span,"source_geometry":meta["source_crop_48k"],
             "scored_active_frames":len(scored),"all_active_frames_older_full_real":int(np.sum(history_real>=.999)),
             "all_active_frames_older_silence":int(np.sum(history_active==0)),
             "all_active_frames_both_long_taps_and_recent_real":int(strong.sum()),
             "all_active_frames_mean_older_occupancy":float(history_active.mean()) if len(scored) else None,
             "sampled_frames":len(selected)}
        coverage.append(cover)
        for i in selected:
            older=float(np.mean(active[i-old]));recent=float(np.mean(active[i-rec]))
            # Strict primary: all chosen tap frames contain genuine source
            # support, both long taps measurable and whole older span real.
            good=bool(np.all(within[i-np.asarray(SHORT)]>=.999) and
                      np.all(within[i-np.asarray(LONG)]>=.999) and
                      np.mean(within[i-old])>=.999 and active[i-np.asarray(SHORT)].all() and
                      active[i-np.asarray(LONG)].all())
            taps=shape[i-np.asarray(LONG)]
            samples.append({**item,"frame":int(i),"stratum":stratum(float(rms[i]),float(within[i]),recent,older,
                          1 if identical else 2,row.channels),"primary":good,
                          "short":feature(shape,i,SHORT),"long":feature(shape,i,LONG),
                          "current_recent":taps[:3],"older_taps":taps[3:],
                          "summary_short":summary_feature(shape,active,i,4) if good else None,
                          "summary_long":summary_feature(shape,active,i,32) if good else None,
                          "level":np.asarray([20*np.log10(max(float(rms[i]),1e-15))]),
                          "rms":float(rms[i]),"older_occupancy":older})
    return coverage,samples

def matched(samples,partition):
    bins=defaultdict(lambda:defaultdict(list))
    for x in samples:
        if x["partition"]==partition and x["primary"]:bins[x["stratum"]][x["role"]].append(x)
    out=[]
    for k,byrole in sorted(bins.items()):
        n=min(len(byrole[r]) for r in ROLES)
        for r in ROLES:
            out.extend(sorted(byrole[r],key=lambda x:stable("match",x["id"],x["frame"]))[:n])
    return sorted(out,key=lambda x:(x["role"],x["group"],x["frame"]))

def donorize(rows):
    by=defaultdict(list)
    for x in rows:by[x["stratum"]].append(x)
    out=[]
    for x in rows:
        candidates=[y for y in by[x["stratum"]] if y["group"]!=x["group"]]
        if not candidates:continue
        # Select donor using only geometry stratum and blind deterministic
        # identifiers, never semantic role. Retain actual same current features.
        d=min(candidates,key=lambda y:stable("donor",x["id"],x["frame"],y["id"],y["frame"]))
        def replace_older(y):
            v=np.concatenate([x["current_recent"],y["older_taps"]])
            return np.concatenate([v.ravel(),np.abs(v[0]-v[1:]).ravel()])
        other_groups=[y for y in candidates if y["group"]!=d["group"]]
        alt=min(other_groups,key=lambda y:stable("donor_alt",x["id"],x["frame"],y["id"],y["frame"])) if other_groups else None
        out.append({**x,"unrelated":replace_older(d),
                    "donor_role":d["role"],"donor_group":d["group"],
                    "unrelated_alt":replace_older(alt) if alt else None,
                    "alt_donor_role":alt["role"] if alt else None,
                    "alt_donor_group":alt["group"] if alt else None})
    return out

def labels(rows):return np.asarray([int(x["role"]=="speech") for x in rows])

def weights(rows):
    # Equal role, family and recording weighting; one original per group.
    groups=Counter((x["role"],x["group"]) for x in rows)
    perrole=Counter(r for r,k in groups)
    w=np.asarray([1/(2*perrole[x["role"]]*groups[x["role"],x["group"]]) for x in rows])
    return w/w.sum()

def fit(rows,key):
    from scipy.optimize import minimize
    from scipy.special import expit
    x=np.stack([v[key] for v in rows]);y=labels(rows);w=weights(rows)
    if len(set(y))!=2:raise ValueError("Both fit roles required")
    mean=np.average(x,axis=0,weights=w)
    std=np.sqrt(np.average((x-mean)**2,axis=0,weights=w));std=np.maximum(std,1e-6)
    z=(x-mean)/std
    # Fixed ridge strength: 1.0 added to normalized family-balanced mean
    # loss. No hyperparameter tuning; intercept never penalized.
    def fun(b):
        q=z@b[:-1]+b[-1]
        loss=np.dot(w,np.logaddexp(0,q)-y*q)+.5*np.dot(b[:-1],b[:-1])
        err=w*(expit(q)-y)
        return loss,np.r_[z.T@err+b[:-1],err.sum()]
    opt=minimize(fun,np.zeros(z.shape[1]+1),jac=True,method="L-BFGS-B",
                 options={"maxiter":100,"ftol":1e-10,"gtol":1e-7})
    if not opt.success:raise ValueError("Fixed logistic convergence: "+str(opt.message))
    return mean,std,opt.x,int(opt.nit)

def predict(model,rows,key):
    mu,sd,b,iters=model
    return ((np.stack([v[key] for v in rows])-mu)/sd@b[:-1]+b[-1])>=0

def cluster_accuracy(rows,pred):
    y=labels(rows);by=defaultdict(list)
    for x,v in zip(rows,pred==y):by[x["role"],x["group"]].append(float(v))
    return {k:float(np.mean(v)) for k,v in by.items()}

def compare(base,candidate):
    if base.keys()!=candidate.keys():raise ValueError("Unpaired group supports")
    arrays=[np.asarray([(base[k],candidate[k]) for k in base if k[0]==r]) for r in ROLES]
    if min(map(len,arrays))<2:return {"status":"inconclusive_cluster_support","groups":[len(a) for a in arrays]}
    a,b=[float(np.mean([v[:,i].mean() for v in arrays])) for i in (0,1)]
    rng=np.random.default_rng(SEED)
    boot=np.mean([np.mean((v[:,1]-v[:,0])[rng.integers(0,len(v),size=(5000,len(v)))],axis=1) for v in arrays],axis=0)
    ci=np.quantile(boot,[.025,.975]).tolist()
    # Zero overlap = inconclusive, no arbitrary practical threshold.
    return {"status":"positive_information_diagnostic" if ci[0]>0 else
            "no_positive_information_at_this_resolution" if ci[1]<=0 else "inconclusive",
            "fit_frozen":True,"groups":{r:len(v) for r,v in zip(ROLES,arrays)},
            "baseline_balanced_accuracy":a,"candidate_balanced_accuracy":b,
            "delta":b-a,"paired_role_stratified_family_bootstrap_ci95":ci}

def descriptive_donor_compare(rows,base,candidate,donor_key):
    """Donors may be shared across target groups. No target-only inferential CI.
    Report correlated dependency support plus paired group macro direction."""
    a,b=cluster_accuracy(rows,base),cluster_accuracy(rows,candidate)
    if a.keys()!=b.keys():raise ValueError("Unpaired donor sensitivity")
    arrays=[np.asarray([(a[k],b[k]) for k in a if k[0]==r]) for r in ROLES]
    if not all(map(len,arrays)):return {"status":"inconclusive_role_support"}
    parent={}
    def find(k):
        parent.setdefault(k,k)
        while parent[k]!=k:
            parent[k]=parent[parent[k]];k=parent[k]
        return k
    for x in rows:
        g,d=find(x["group"]),find(x[donor_key])
        if g!=d:parent[max(g,d)]=min(g,d)
    u,v=[float(np.mean([z[:,i].mean() for z in arrays])) for i in (0,1)]
    return {"status":"descriptive_only_correlated_donors",
            "target_groups":{r:len(z) for r,z in zip(ROLES,arrays)},
            "donor_groups":len({x[donor_key] for x in rows}),
            "target_donor_connected_components":len({find(k) for k in parent}),
            "baseline_balanced_accuracy":u,"candidate_balanced_accuracy":v,
            "delta":v-u,"confidence95":None}

def panel_summary(rows):
    return {r:{"frames":sum(x["role"]==r for x in rows),
               "groups":len({x["group"] for x in rows if x["role"]==r}),
               "corpora_frames":dict(Counter(x["corpus"] for x in rows if x["role"]==r)),
               "corpora_groups":dict(Counter(c for c,g in {(x["corpus"],x["group"]) for x in rows if x["role"]==r})),
               "native_channels":dict(Counter(str(x["declared_native_channels"]) for x in rows if x["role"]==r))}
            for r in ROLES}

def practical_resolution(fit_rows):
    """Three grouped fit-only folds, fixed protocol; not model selection.
    Conservative baseline uncertainty half-width used before probe scoring."""
    byrole={r:sorted({x["group"] for x in fit_rows if x["role"]==r},
                      key=lambda g:stable("cv",r,g)) for r in ROLES}
    fold={g:j%3 for r in ROLES for j,g in enumerate(byrole[r])}
    acc={}
    for j in range(3):
        tr=[x for x in fit_rows if fold[x["group"]]!=j]
        te=[x for x in fit_rows if fold[x["group"]]==j]
        if len(set(labels(tr)))!=2 or len(set(labels(te)))!=2:return None
        acc.update(cluster_accuracy(te,predict(fit(tr,"short"),te,"short")))
    rng=np.random.default_rng(SEED)
    arrays=[np.asarray([v for (r,g),v in acc.items() if r==role]) for role in ROLES]
    if any(len(v)<2 for v in arrays):return None
    draws=np.mean([np.mean(v[rng.integers(0,len(v),size=(5000,len(v)))],axis=1) for v in arrays],axis=0)
    ci=np.quantile(draws,[.025,.975])
    return {"fit_cv_accuracy":float(np.mean([v.mean() for v in arrays])),
            "family_bootstrap_ci95":ci.tolist(),"practical_resolution":float((ci[1]-ci[0])/2),
            "method":"fit-only 3 grouped folds, baseline 95% CI half-width; no hyperparameter tuning"}

def score(samples):
    fit_rows=donorize(matched(samples,"fit"));probe_rows=donorize(matched(samples,"probe"))
    # Fixed shadow-diagnostic support, require meaningful group counts before
    # claiming positive information, otherwise record actual insufficiency.
    result={"all_generated":panel_summary(samples),
            "fit":panel_summary(fit_rows),"probe":panel_summary(probe_rows),
            "scope":"within TRAIN only; no model/renderer/production qualification",
            "support_rule":"minimum 12 actual independent groups per role in fit and probe; otherwise inconclusive",
            "threshold_note":"no practical effect claim from tiny panel or zero-crossing interval"}
    if min(result[p][r]["groups"] for p in ("fit","probe") for r in ROLES)<12:
        return {**result,"status":"inconclusive_matched_group_support"}
    resolution=practical_resolution(fit_rows)
    result["fit_only_baseline_resolution"]=resolution
    if resolution is None:return {**result,"status":"inconclusive_fit_cv"}
    acc={};preds={};iters={}
    for key in ("short","long","unrelated","level","summary_short","summary_long"):
        m=fit(fit_rows,key);iters[key]=m[3]
        preds[key]=predict(m,probe_rows,key)
        acc[key]=cluster_accuracy(probe_rows,preds[key])
    # Secondary true-long model with unrelated older evidence at inference,
    # same fit model, same held group current frames.
    m=fit(fit_rows,"long")
    preds["long_at_unrelated"]=predict(m,probe_rows,"unrelated")
    acc["long_at_unrelated"]=cluster_accuracy(probe_rows,preds["long_at_unrelated"])
    result["short_to_long"]=compare(acc["short"],acc["long"])
    result["summary_short_to_long_exploratory"]=compare(acc["summary_short"],acc["summary_long"])
    result["unrelated_trained_to_long"]=descriptive_donor_compare(probe_rows,preds["unrelated"],preds["long"],"donor_group")
    # Two distinct donor families per retained frame when available.
    # Compare both assignments on the same subset, not selectively per outcome.
    ids=[i for i,x in enumerate(probe_rows) if x["unrelated_alt"] is not None]
    dual=[probe_rows[i] for i in ids]
    result["dual_donor_support"]=panel_summary(dual)
    result["long_at_unrelated_to_true"]=descriptive_donor_compare(
        probe_rows,preds["long_at_unrelated"],preds["long"],"donor_group")
    if dual and len(set(labels(dual)))==2:
        result["same_subset_first_donor_to_true"]=descriptive_donor_compare(
            dual,preds["long_at_unrelated"][ids],preds["long"][ids],"donor_group")
        result["same_subset_second_donor_to_true"]=descriptive_donor_compare(
            dual,predict(m,dual,"unrelated_alt"),preds["long"][ids],"alt_donor_group")
    else:
        result["same_subset_first_donor_to_true"]={"status":"inconclusive_role_support"}
        result["same_subset_second_donor_to_true"]={"status":"inconclusive_role_support"}
    result["level_to_long"]=compare(acc["level"],acc["long"])
    result["iterations"]=iters
    result["donor_role_by_target"]=dict(Counter(x["role"]+"<-"+x["donor_role"] for x in probe_rows))
    # Leave-one-corpus-out score sensitivity without additional fitting;
    # cannot establish true held-corpus generalization from role-confounded data.
    result["probe_leave_corpus_out_sensitivity"]={}
    for c in sorted({x["corpus"] for x in probe_rows}):
        ids=[i for i,x in enumerate(probe_rows) if x["corpus"]!=c]
        rr=[probe_rows[i] for i in ids]
        if len(set(labels(rr)))==2:
            result["probe_leave_corpus_out_sensitivity"][c]=compare(
                cluster_accuracy(rr,preds["short"][ids]),cluster_accuracy(rr,preds["long"][ids]))
    primary=result["short_to_long"]
    robust_donor=(min(result["dual_donor_support"][r]["groups"] for r in ROLES)>=12 and
                  all(result[k].get("delta",0)>0 for k in
                      ("same_subset_first_donor_to_true","same_subset_second_donor_to_true")))
    result["status"]=("positive_additional_history_information_only" if
        primary["paired_role_stratified_family_bootstrap_ci95"][0]>0 and
        primary["delta"]>=resolution["practical_resolution"] and
        robust_donor
        else "inconclusive_or_no_positive_history_at_measured_resolution")
    result["criterion"]="short-vs-long CI above 0, practical resolution from fit CV; positive descriptive true-vs-unrelated same long model on two distinct donor-family assignments, same dual-supported subset (>=12 target groups/role); no donor CI"
    result["scope_limit"]="role and corpus can remain confounded; omit-corpus score sensitivity is not held-corpus training generalization; no architecture verdict"
    return result

def write(path,obj):
    with open(path,"xb") as f:
        os.fchmod(f.fileno(),0o600);f.write(canonical(obj))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("plan","run"));p.add_argument("--index",type=Path,action="append",required=True)
    p.add_argument("--config",type=Path,required=True);p.add_argument("--config-sha256",required=True)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--plan",type=Path)
    p.add_argument("--plan-sha256");p.add_argument("--approved-after-n1-checkpoint",action="store_true")
    a=p.parse_args();raw=a.config.read_bytes()
    if digest(raw)!=a.config_sha256:raise ValueError("Exact active config binding required")
    cfg=json.loads(raw);expected=cfg["base_index_sha256"]+cfg["additive_train_index_sha256"]
    if cfg["stage"]!="n1" or cfg["phase"]!=1:raise ValueError("Unexpected isolated N1 config")
    bank=SourceBank.from_indexes(a.index,cache_bytes=64*1024*1024)
    observed=[x["sha256"] for x in bank.indexes]
    if observed!=expected:raise ValueError("Exact immutable current training indexes required, in order")
    plan=create_plan(bank);plan["config_sha256"]=digest(raw)
    if a.mode=="plan":write(a.output,plan);return
    if not a.approved_after_n1_checkpoint or not a.plan or not a.plan_sha256:raise ValueError("Explicit post-checkpoint root approval required")
    if digest(a.plan.read_bytes())!=a.plan_sha256 or canonical(json.loads(a.plan.read_bytes()))!=canonical(plan):raise ValueError("Plan changed")
    coverage,samples=collect(bank,plan)
    report=dict(schema=SCHEMA,config_sha256=digest(raw),plan_sha256=a.plan_sha256,
       source_files_verified=len(bank.verified_raw),coverage=coverage,diagnostic=score(samples),
       no_dev_or_test_media=True,no_checkpoint_mutation=True)
    write(a.output,report)

if __name__=="__main__":main()
