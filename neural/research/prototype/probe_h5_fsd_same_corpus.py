"""Frozen N1 role-label localization on exact FSD-only 12+12 train-source plan."""
import argparse,json,math
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from on_demand_curriculum import SourceBank, OnDemandGenerator, GeneratorConfig, canonical, digest
from probe_train_history import FixedRowBank,write,corpus
from audit_n1_residual_mechanism import ckpt,sha
from plan_h5_fsd_same_corpus import IDX,CFG,B
PINS={"parent":"d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9",
"control":"eb61292f5514161845c2fc8b0d725b3cb3415555074ae292c5c243dbc09d536d",
"candidate":"40bb1980cb62390e32af12b85467b12a770df318f601f35e999ab2372bebd3e6"}
PLAN_SHA="2f631c0fb0e1f7f24fccb4c5a9de5be3ba3d3edee73a1bf27bacfe3c55809132"
SEED=2027010196; DIM=24; MAX_FRAMES=16; NULLS=19; ROLES=("speech","effects")
KEYS=("input","entry","encoder","bottleneck","pre_output")
def stable(*v):return digest(canonical([SEED,*v]))
def run_plan(plan,bank,acquired):
    out=[];present={r["id"] for r in acquired["records"]}
    paired={v["paired_speech_id"]:v for v in plan["existing_train_fx"] if v["paired_speech_id"]}
    for role,rows in (("speech",plan["selected_speech"]),("effects",plan["existing_train_fx"])):
        for r in rows:
            i=r["fsd_id"]; ident="h5-fsd-speech:"+i if role=="speech" else r["id"]
            expected=r["publisher_sha256"] if role=="speech" else r["sha256"]
            if role=="speech" and ident not in present:
                out.append(dict(role=role,id=ident,fsd_id=i,uploader_group=r["uploader_group"],
                    fold=r["fold"],pair=i if i in paired else None,status="unavailable_numeric_qa"));continue
            row=bank.by_id[ident]
            if row.split!="train" or row.role!=role or row.sha256!=expected or row.channels!=1:
                raise ValueError("exact train source drift")
            out.append(dict(role=role,id=ident,fsd_id=i,uploader_group=r["uploader_group"],fold=r["fold"],
                pair=(i if i in paired else None) if role=="speech" else r["paired_speech_id"],
                status="available",raw_sha256=expected,closure=bank.leakage_component[ident]))
    for field in ("uploader_group","closure"):
        d=defaultdict(set)
        for r in out:
            if field in r:d[r[field]].add(r["fold"])
        if any(len(v)>1 for v in d.values()):raise ValueError("Group closure crosses fold")
    return out
def frame_support(x,lo,hi,span,energy):
    out=[]
    for idx,q in enumerate(energy):
        a=128*idx-384
        if a<0 or a+512>x.shape[-1] or a>=hi or a+512<=lo or not np.isfinite(q) or q<=0:continue
        v=x[:,a:a+512].astype(np.float64);rms=float(np.sqrt(np.mean(v*v)))
        if rms<1e-6 or max(a,span[0])>=min(a+512,span[1]) or a<512:continue
        hist=x[:,a-512:a+512].astype(np.float64);p=np.mean(v*v,axis=1)
        ild=10*math.log10(max(p[1],1e-20)/max(p[0],1e-20))
        occ=int(span[0]<=a-512 and span[1]>=a+512)
        activity=int(np.mean(np.sqrt(np.mean(hist.reshape(2,-1,128)**2,axis=(0,2)))>=1e-6)>=.75)
        level=20*math.log10(rms)
        st=(int(np.searchsorted([-60,-48,-36,-24,-12],level)),int(np.searchsorted([-1,1],ild)),occ,activity)
        out.append(dict(frame=idx,rms=rms,level_db=level,ild_db=ild,occupancy=occ,activity=activity,stratum=st))
    return out
def project(t,ids,tag):
    from torch.nn.functional import adaptive_avg_pool1d
    q=t[0,:,ids,:].permute(1,0,2).contiguous()
    v=adaptive_avg_pool1d(q,8).reshape(len(ids),-1).double().numpy()
    rng=np.random.default_rng(int(stable("project",tag)[:16],16))
    return v@ (rng.choice([-1.,1.],(v.shape[1],DIM))/np.sqrt(v.shape[1]))
def trace(head,z,ids):
    import torch
    caps={}
    def pre(k):
        def h(m,a):caps[k]=a[0].detach()
        return h
    def after(k):
        def h(m,a,v):caps[k]=v.detach()
        return h
    hooks=[head.entry.register_forward_pre_hook(pre("input")),
           head.entry.register_forward_hook(after("entry")),
           head.temporal.register_forward_pre_hook(pre("context")),
           head.temporal.register_forward_hook(after("temporal")),
           head.out.register_forward_pre_hook(pre("pre_output"))]
    try:
        with torch.inference_mode():
            a,_,mask=head(z,return_mask=True); enc=caps["context"][:,:,4:,:]
            caps["encoder"]=enc;caps["bottleneck"]=enc+torch.nn.functional.silu(caps["temporal"])
            def history(v):return torch.cat([v[:,:,k:v.shape[2]-4+k,:] for k in range(5)],dim=1)
            if any(i<4 for i in ids):raise ValueError("insufficient causal history")
            f={k:project(history(caps[k]),[i-4 for i in ids],k) for k in KEYS[:3]}
            f.update({k:project(caps[k],ids,k) for k in KEYS[3:]})
            p=z[0,ids].abs().square().sum((1,2));r=(z[0,ids]-a[0,ids,0]).abs().square().sum((1,2))
            if any(p<=0):raise ValueError("zero exact STFT support")
            ratio=(r/p).double().numpy()
            if not np.isfinite(ratio).all() or any(not np.isfinite(v).all() for v in f.values()):raise ValueError("nonfinite trace")
            return f,ratio
    finally:
        for h in hooks:h.remove()
def collect(bank,pl,heads):
    import torch
    from train_expanded_curriculum import analyse,ROLE_INDEX
    coverage=[];rows=[]
    for draw,item in enumerate(pl):
        if item["status"]!="available":coverage.append(item);continue
        row=bank.by_id[item["id"]];gen=OnDemandGenerator(FixedRowBank(bank,row),seed=SEED,config=GeneratorConfig())
        try:s=gen.sample(1,"train",draw,roles=(row.role,))
        except (ValueError,RuntimeError,OSError) as e:coverage.append(item|{"error":str(e)});continue
        x=s.mixture
        if not np.array_equal(x,s.targets[ROLE_INDEX[row.role]]) or not np.array_equal(x,s.targets.sum(0)):
            raise ValueError("not exact isolated target")
        if not np.array_equal(x[0],x[1]):raise ValueError("unexpected nonmono generator geometry")
        with torch.inference_mode():z=analyse(torch.from_numpy(x[None]));energy=z[0].abs().square().sum((1,2)).double().numpy()
        src=s.metadata["sources"][0];span=src["scene_interval_48k"]
        support=frame_support(x,s.score_start,s.score_stop,span,energy)
        chosen=sorted(support,key=lambda q:stable("frame",item["id"],q["frame"]))[:MAX_FRAMES]
        if not chosen:coverage.append(item|{"error":"no positive actual windows"});continue
        ids=[r["frame"] for r in chosen];ts={k:trace(h,z,ids) for k,h in heads.items()};b=ts["parent"][0]["input"]
        if any(not np.array_equal(v[0]["input"],b) for v in ts.values()):raise ValueError("input differs across checkpoints")
        for j,q in enumerate(chosen):
            gain=20*math.log10(src["source_gain"]*s.metadata["common_mastering_gain"])
            rel=(q["frame"]*128-384-s.score_start)/(s.score_stop-s.score_start)
            f={"input":b[j],"nuisance_only":np.asarray([q["level_db"],q["ild_db"],q["occupancy"],q["activity"],gain,rel])}
            for arm,(v,r) in ts.items():
                f.update({arm+"/"+k:v[k][j] for k in KEYS[1:]});f[arm+"/ratio"]=float(r[j])
            rows.append(item|q|{"features":f})
        coverage.append(item|{"score_start":s.score_start,"score_stop":s.score_stop,"scene_samples":x.shape[-1],
            "source_metadata":src,"mixture_sha256":digest(x.tobytes()),"generator_metadata_sha256":digest(canonical(s.metadata)),
            "eligible_frames":len(support),"selected_frames":len(chosen)})
    return rows,coverage
def match(rows,labels,paired=False):
    bins=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for q in rows:
        if paired and q["pair"] is None:continue
        key=(q["fold"],q["stratum"],q["uploader_group"] if paired else "")
        bins[key][labels[q["id"]]][q["uploader_group"]].append(q)
    out=[]
    for k,v in sorted(bins.items()):
        n=min(sum(map(len,v[r].values())) for r in ROLES)
        if not n:continue
        for r in ROLES:
            queues=[sorted(q,key=lambda z:stable("match-frame",z["id"],z["frame"])) for g,q in
                    sorted(v[r].items(),key=lambda x:stable("match-group",k,x[0]))]
            ordered=[q[j] for j in range(max(map(len,queues))) for q in queues if len(q)>j]
            out.extend(ordered[:n])
    return out
def fit_predict(tr,te,labels,key):
    from scipy.optimize import minimize
    from scipy.special import expit
    x=np.stack([r["features"][key] for r in tr]);xx=np.stack([r["features"][key] for r in te])
    y=np.array([labels[r["id"]]=="speech" for r in tr],float)
    c=Counter((labels[r["id"]],r["uploader_group"]) for r in tr);per=Counter(a for a,b in c)
    w=np.array([1/(2*per[labels[r["id"]]]*c[labels[r["id"]],r["uploader_group"]]) for r in tr]);w/=w.sum()
    mu=np.average(x,axis=0,weights=w);sd=np.maximum(np.sqrt(np.average((x-mu)**2,axis=0,weights=w)),1e-8)
    z=np.clip((x-mu)/sd,-8,8);zz=np.clip((xx-mu)/sd,-8,8)
    def fun(b):
        q=z@b[:-1]+b[-1];e=w*(expit(q)-y)
        return np.dot(w,np.logaddexp(0,q)-y*q)+.5*np.dot(b[:-1],b[:-1]),np.r_[z.T@e+b[:-1],e.sum()]
    opt=minimize(fun,np.zeros(z.shape[1]+1),jac=True,method="L-BFGS-B",options={"maxiter":100,"gtol":1e-7})
    if not opt.success:raise ValueError("fixed readout fit failure")
    return (zz@opt.x[:-1]+opt.x[-1])>=0
def summarize(rows,pred,labels):
    by=defaultdict(list)
    for r,y in zip(rows,pred):by[(labels[r["id"]],r["uploader_group"])].append(bool(y)==(labels[r["id"]]=="speech"))
    a={role:{g:float(np.mean(v)) for (r,g),v in by.items() if r==role} for role in ROLES}
    role={r:float(np.mean(list(a[r].values()))) for r in ROLES}
    return {"balanced_accuracy":float(np.mean(list(role.values()))),"role_macro":role,"family_accuracy":a}
def crossfit(rows,labels,paired=False,audit=False):
    m=match(rows,labels,paired)
    supported={r:len({q["uploader_group"] for q in m if labels[q["id"]]==r}) for r in ROLES}
    folds={str(j):{r:len({q["uploader_group"] for q in m if q["fold"]==j and labels[q["id"]]==r}) for r in ROLES} for j in range(3)}
    receipt={"matched_frames":len(m),"groups":supported,"folds":folds}
    if audit:
        receipt["matched_identity"]=[{k:q[k] for k in ("id","frame","uploader_group","fold","role","pair","stratum")} for q in m]
        receipt["all_selected_support"]={r:len({q["uploader_group"] for q in rows if labels[q["id"]]==r and (not paired or q["pair"] is not None)}) for r in ROLES}
        receipt["all_selected_frame_counts"]={r:sum(labels[q["id"]]==r and (not paired or q["pair"] is not None) for q in rows) for r in ROLES}
        receipt["matched_frames_by_role"]={r:sum(labels[q["id"]]==r for q in m) for r in ROLES}
        receipt["actual_residual_ratio_by_role"]={}
        for arm in PINS:
            receipt["actual_residual_ratio_by_role"][arm]={r:{g:float(np.mean([q["features"][arm+"/ratio"] for q in m if labels[q["id"]]==r and q["uploader_group"]==g])) for g in {q["uploader_group"] for q in m if labels[q["id"]]==r}} for r in ROLES}
    if any(min(v.values())<1 for v in folds.values()):
        return receipt|{"status":"insufficient_matched_fold_support"}
    keys=["input","nuisance_only"]+[arm+"/"+k for arm in PINS for k in (*KEYS[1:],"decision")]
    result={}
    for key in keys:
        pred=[];ordered=[]
        for j in range(3):
            tr=[q for q in m if q["fold"]!=j];te=[q for q in m if q["fold"]==j]
            if {q["uploader_group"] for q in tr}&{q["uploader_group"] for q in te}:raise ValueError("uploader leakage")
            if key.endswith("/decision"):y=[q["features"][key.split("/")[0]+"/ratio"]<.5 for q in te]
            else:y=fit_predict(tr,te,labels,key)
            pred.extend(y);ordered.extend(te)
        result[key]=summarize(ordered,pred,labels)
    return receipt|{"status":"diagnostic_scored","scores":result}
def permute(rows,labels,i):
    info={r["id"]:r for r in rows};out={}
    for j in range(3):
        g=defaultdict(list)
        for s,r in info.items():
            if r["fold"]==j:g[r["uploader_group"]].append(s)
        rng=np.random.default_rng(int(stable("null",i,j)[:16],16));single=[]
        for ids in g.values():
            if len(ids)==2:
                if {labels[x] for x in ids}!=set(ROLES):raise ValueError("unexpected mixed uploader roles")
                out.update(zip(ids,rng.permutation([labels[x] for x in ids]).tolist()))
            elif len(ids)==1:single.extend(ids)
            else:raise ValueError("unexpected multiple sources per role/uploader")
        out.update(zip(single,rng.permutation([labels[x] for x in single]).tolist()))
    return out
def score(rows):
    labels={r["id"]:r["role"] for r in rows};res={}
    for paired in (False,True):
        main=crossfit(rows,labels,paired,audit=True); null=[]
        if main["status"]=="diagnostic_scored":
            for i in range(NULLS):null.append(crossfit(rows,permute(rows,labels,i),paired))
        res["paired_uploader" if paired else "all_same_corpus"]={"actual":main,"family_label_permutation":null}
    return res
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("plan","run"))
    for k in ("source-plan","acquired-index","receipt","output"):p.add_argument("--"+k,required=True,type=Path)
    p.add_argument("--plan",type=Path);p.add_argument("--plan-sha256");p.add_argument("--approved-by-root",action="store_true")
    for k in PINS:p.add_argument("--"+k,type=Path)
    a=p.parse_args()
    if sha(a.source_plan)!=PLAN_SHA:raise ValueError("source plan SHA drift")
    splan=json.loads(a.source_plan.read_bytes());acq=json.loads(a.acquired_index.read_bytes());receipt=json.loads(a.receipt.read_bytes())
    if receipt["plan_sha256"]!=PLAN_SHA or len(receipt["rows"])!=12:raise ValueError("incomplete source QA receipt")
    expected={r["fsd_id"]:r["publisher_sha256"] for r in splan["selected_speech"]}
    if {r["fsd_id"] for r in receipt["rows"]}!=set(expected):raise ValueError("QA receipt ID drift")
    eligible={r["fsd_id"] for r in receipt["rows"] if r["status"]=="exact_verified" and r["numeric_qa"]["eligible_numeric"]}
    if len(acq["records"])!=len(eligible) or {r["id"] for r in acq["records"]}!={"h5-fsd-speech:"+i for i in eligible}:
        raise ValueError("numeric QA/index membership drift")
    for r in acq["records"]:
        if r["sha256"]!=expected[r["id"].split(":")[-1]]:raise ValueError("speech index SHA drift")
    bank=SourceBank.from_indexes([*IDX,a.acquired_index],cache_bytes=64*1024*1024)
    if [v["sha256"] for v in bank.indexes[:-1]]!=splan["source_index_sha256"]:raise ValueError("base indexes drift")
    rows=run_plan(splan,bank,acq);plan=dict(source_plan_sha256=PLAN_SHA,index_sha256=sha(a.acquired_index),receipt_sha256=sha(a.receipt),
        code_sha256=sha(__file__),protocol_sha256=sha(Path(__file__).with_name("H5_FSD_SAME_CORPUS_PROTOCOL.md")),
        checkpoints=PINS,rows=rows,seed=SEED,dim=DIM,permutations=NULLS,frames_per_source=MAX_FRAMES)
    if a.mode=="plan":write(a.output,plan);return
    if not a.approved_by_root or not a.plan or not a.plan_sha256 or sha(a.plan)!=a.plan_sha256 or canonical(json.loads(a.plan.read_bytes()))!=canonical(plan):
        raise ValueError("exact independent-reviewed plan and authorization required")
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    paths={k:getattr(a,k) for k in PINS}
    if any(v is None for v in paths.values()):raise ValueError("exact checkpoint paths required")
    heads={k:ckpt(v,PINS[k]) for k,v in paths.items()}
    traces,coverage=collect(bank,rows,heads);res=score(traces)
    if any(sha(paths[k])!=PINS[k] for k in PINS):raise ValueError("checkpoint SHA drift")
    write(a.output,dict(scope="same-corpus supplementary train-only diagnostic; not independent generalization or qualification",
        run_plan_sha256=a.plan_sha256,coverage=coverage,scores=res,model_updates=0,probe_fit="fixed linear only"))
if __name__=="__main__":main()
