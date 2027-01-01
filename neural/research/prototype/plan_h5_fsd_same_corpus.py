"""Recovery-only targeted metadata verification; no audio fetch or decoding."""
import csv,gzip,hashlib,io,json,re,tarfile,zipfile
from pathlib import Path
from collections import defaultdict,Counter
from on_demand_curriculum import SourceBank, canonical, digest
from probe_train_history import train_groups,write
from audit_n1_residual_mechanism import sha
B=Path(__file__).resolve().parents[4]
OUT=B/'role-feature-source'
REV="ccf1acaff12f3f4a4c10052dddafbb6d22152c9b"
CFG=B/'handoff-input/n1-tactile-control-cadence25-recovery200/config.json'
IDX=[B/'handoff-input/expanded-first'/n for n in ('dnr-speech.json','effects.json','legacy.json','libri.json','music.json')]+[B/'speech-expansion/dnr_speech_index.train-delta-ordered.json',B/'effects-work/hb-effects-train-addon-500plus-20270101.json',B/'music-expansion-2/ragtime-bank-train-only-restored.json']
PAIRS={"168560":"350979","93391":"108788","122204":"124184","174273":"166293","209413":"67479","235031":"264165","236522":"218980"}
PICKS={
 "168560":"Self-recorded generic phrase for uploader project; direct microphone and editing details.",
 "93391":"Original microphone recording of uploader collaborator speaking generic screen-reader word; prior exact train receipt.",
 "122204":"Uploader's own informal Spanish farewell with named microphone/recorder; prior exact train receipt.",
 "174273":"Creator's German spoken stock construction kit about vegetables/cooking, CC0 original source; prior exact train receipt.",
 "209413":"Uploader direct microphone-recorded requested generic spoken phrase; explicitly claims CC BY attribution with recording/editor details.",
 "235031":"Uploader describes own pronunciation in elementary Japanese self-voice stock recording; no game capture in this item; prior exact train receipt.",
 "236522":"Generic spoken letter from original recorded crossword project with recording location/software; prior exact train receipt; short diagnostic.",
 "203060":"Uploader explicitly recorded own generic number; prior exact train receipt.",
 "86429":"Direct recorded generic phrase with specified headset microphone; original voiced sample and prior exact train receipt.",
 "429037":"Creator's own NPC pack generic phrase recorded with specified microphone, CC0; prior exact train receipt.",
 "93870":"Generic calculator words from uploader's own application sound set; prior exact train receipt.",
 "345466":"Uploader explicitly describes mouth-recorded generic human utterance; CC0 and two predominant labels."
}
ALLOWED={"Speech","Human_voice","Male_speech_and_man_speaking","Female_speech_and_woman_speaking","Conversation","Narration_and_monologue","Whispering"}
LIC={"http://creativecommons.org/publicdomain/zero/1.0/":"CC0-1.0","http://creativecommons.org/licenses/by/3.0/":"CC-BY-3.0"}
def key(*a):return digest(canonical([2027010196,*a]))
def uploader(s):return s.strip().casefold()
def main():
    cfg=json.loads(CFG.read_bytes());assert sha(CFG)=="bd6c5ee7fda1c121ff62a5afd04306fce804d8952a7402fb3b80f5841d8ad043"
    bank=SourceBank.from_indexes(IDX);assert [v["sha256"] for v in bank.indexes]==cfg["base_index_sha256"]+cfg["additive_train_index_sha256"]
    groups,_=train_groups(bank)
    meta=B/'effects-work/meta';zfile=meta/'metadata.zip';assert hashlib.md5(zfile.read_bytes()).hexdigest()=="b9ea0c829a411c1d42adb9da539ed237"
    z=zipfile.ZipFile(zfile);md=json.loads(z.read("FSD50K.metadata/dev_clips_info_FSD50K.json"));allmd=md|json.loads(z.read("FSD50K.metadata/eval_clips_info_FSD50K.json"))
    labs=defaultdict(set)
    for r in csv.DictReader(io.TextIOWrapper(z.open("FSD50K.metadata/collection/collection_dev.csv"),encoding="utf-8")):labs[r["fname"]].update(r["labels"].split(","))
    ratings=json.loads(z.read("FSD50K.metadata/pp_pnp_ratings_FSD50K.json"))
    hf=json.loads((meta/'fsd-hf.json').read_bytes());assert hf["sha"]==REV
    pins={r["rfilename"]:r for r in hf["siblings"]};raw=(OUT/'fsd-official-dev-groundtruth.csv').read_bytes()
    assert digest(raw)=="ce4ab5f01baa5a52b0ec892edaf137a7560743fce3a70155f8bf975c197ded1b"
    assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==pins["labels/dev.csv"]["blobId"]
    gt={r["fname"]:r for r in csv.DictReader(io.StringIO(raw.decode()))}
    dnr=B/'handoff-input/dnr-frozen-metadata/netflix-metadata.tar.gz';assert sha(dnr)=="777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05"
    hold_ids=set(); hold_u=set()
    with tarfile.open(dnr) as t:
        for m in t:
            p=m.name.split("/")
            if len(p)==5 and p[:2]==["multi","manifest"] and p[2] in ("val","test") and p[4] in ("sfx_fg.csv","sfx_bg.csv"):
                for r in csv.DictReader(io.TextIOWrapper(t.extractfile(m),encoding="utf-8")):
                    i=Path(r["file"]).stem;hold_ids.add(i)
                    if i in allmd:hold_u.add(uploader(allmd[i]["uploader"]))
    active_ids=set(); prior=defaultdict(list); history_pins={}
    for r in bank.rows:
        p=r.provenance.get("provenance",{});p=p if isinstance(p,dict) else {}
        for k in ("fsd_clip_id","original_freesound_id"):
            if k in p:
                i=str(p[k]);active_ids.add(i)
                if r.split!="train":
                    hold_ids.add(i)
                    if i in allmd:hold_u.add(uploader(allmd[i]["uploader"]))
        if r.split!="train" and p.get("uploader"):hold_u.add(uploader(p["uploader"]))
    evidence=B/'HapticBridge/neural/evidence'
    for fp in sorted(evidence.rglob("*manifest*.jsonl.gz")):
        history_pins[str(fp.relative_to(evidence))]=sha(fp)
        for line in gzip.open(fp,"rt"):
            r=json.loads(line)
            if r.get("source")=="FSD50K":prior[r["dataset_id"].removeprefix("fsd-")].append(r)
    for name in ("fsd-speech-acquisition.json.gz","fsd50k-acquisition.json.gz"):
        fp=evidence/"source-conditioned"/name;history_pins[str(fp.relative_to(evidence))]=sha(fp)
        for r in json.load(gzip.open(fp))["rows"]:
            if r.get("source")=="FSD50K":prior[r["dataset_id"].removeprefix("fsd-")].append(r)
    for i,rs in prior.items():
        if any(r.get("split")!="train" or not r.get("eligible") or r.get("reasons") for r in rs):
            hold_ids.add(i)
            if i in allmd:hold_u.add(uploader(allmd[i]["uploader"]))
    esc_receipt=B/'HapticBridge/neural/research/DATA_EXPANSION_20270101_RECEIPT.json'; esc=json.loads(esc_receipt.read_bytes())
    for r in esc["esc10"]["sealed"]["files"]:
        hold_ids.add(str(r["original_freesound_id"]));hold_u.add(uploader(r["attribution"]))
    fx_plan=B/'effects-work/fsd_plan.json'; fplan=json.loads(fx_plan.read_bytes()); assert fplan["metadata_pins"]["dnr_metadata_sha256"]==sha(dnr)
    plan={r["id"]:r for r in fplan["records"]};hold_u|={r["family"].removeprefix("fsd-uploader:") for r in plan.values() if r["split"]!="train"}
    fx_pool={}
    for group,rs in groups["effects"]:
        for r in rs:
            p=r.provenance.get("provenance",{});i=str(p.get("original_freesound_id",""));v=plan.get("fsd:"+i)
            if not v or v["split"]!="train" or r.sha256!=v["sha256"] or i not in gt or gt[i]["split"]!="train" or r.channels!=1:continue
            u=uploader(md[i]["uploader"])
            if u in hold_u or i in hold_ids:continue
            if not r.path.is_file():continue
            fx_pool[i]={"id":r.id,"fsd_id":i,"group":group,"uploader_group":u,"sha256":r.sha256,"native_channels":r.channels,
                        "title":md[i]["title"],"path":str(r.path),"source_specific_license":md[i]["license"]}
    speech=[]
    for i,reason in PICKS.items():
        m=md[i];g=gt[i];gl=set(g["labels"].split(","));cl=labs[i];u=uploader(m["uploader"])
        assert g["split"]=="train" and "Speech" in gl and gl<=ALLOWED and cl and cl<=ALLOWED
        assert i not in active_ids and i not in hold_ids and u not in hold_u and m["license"] in LIC
        pin=pins["clips/dev/"+i+".wav"];lfs=pin["lfs"];assert pin["size"]==lfs["size"] and len(lfs["sha256"])==64
        prior_exact=[{k:r.get(k) for k in ("dataset_id","label","sha256","split","duration","channels","rate","eligible","reasons","distribution")} for r in prior[i] if r.get("split")=="train" and r.get("sha256")==lfs["sha256"]]
        assert all(r["label"]=="dialogue" for r in prior_exact)
        lm=dict(zip(g["labels"].split(","),g["mids"].split(",")))
        speech.append(dict(fsd_id=i,uploader_group=u,uploader=m["uploader"],source_title=m["title"],source_description=m["description"],source_tags=m["tags"],exact_license=m["license"],license=LIC[m["license"]],
              groundtruth_labels=sorted(gl),collection_labels=sorted(cl),predominance_ratings={a:ratings.get(i,{}).get(mid,[]) for a,mid in lm.items()},
              publisher_bytes=pin["size"],publisher_sha256=lfs["sha256"],prior_train_exact=prior_exact,
              source_page=f"https://freesound.org/people/{m['uploader']}/sounds/{i}/",source_url=f"https://huggingface.co/datasets/fhrozen/FSD50K/resolve/{REV}/clips/dev/{i}.wav",
              metadata_review=reason,paired_fx_id=PAIRS.get(i)))
    used=set(); fx=[]
    for r in speech:
        if not r["paired_fx_id"]:continue
        v=fx_pool[r["paired_fx_id"]]
        assert v["uploader_group"]==r["uploader_group"] and v["group"] not in used and sha(v["path"])==v["sha256"];used.add(v["group"])
        fx.append(v|{"paired_speech_id":r["fsd_id"]})
    used_u={r["uploader_group"] for r in speech}
    # Additional same-corpus-only effect groups, fixed metadata hash order.
    for v in sorted(fx_pool.values(),key=lambda v:key("unpaired-fx",v["group"],v["id"])):
        if len(fx)==len(speech):break
        if v["group"] in used or v["uploader_group"] in used_u:continue
        assert sha(v["path"])==v["sha256"]
        fx.append(v|{"paired_speech_id":None});used.add(v["group"]);used_u.add(v["uploader_group"])
    assert len(fx)==len(speech)
    fold={}
    for rr in ([r for r in speech if r["paired_fx_id"]],[r for r in speech if not r["paired_fx_id"]],[r for r in fx if not r["paired_speech_id"]]):
        for j,r in enumerate(sorted(rr,key=lambda r:key("fold",r["uploader_group"]))):
            assert r["uploader_group"] not in fold;fold[r["uploader_group"]]=j%3
    for r in speech+fx:r["fold"]=fold[r["uploader_group"]]
    assert bank.decode_count==0
    result=dict(scope="predeclared supplementary train-only source diagnostic; no actual retrieval or fit",selected_speech=speech,existing_train_fx=fx,paired_uploader_groups=len(PAIRS),unique_uploader_groups=len(fold),
                requested_audio_bytes=sum(r["publisher_bytes"] for r in speech),requested_audio_files=len(speech),prior_exact_train_speech_files=sum(bool(r["prior_train_exact"]) for r in speech),
                source_index_sha256=[v["sha256"] for v in bank.indexes],config_sha256=sha(CFG),history_manifest_sha256=history_pins,dnr_metadata_sha256=sha(dnr),fx_plan_sha256=sha(fx_plan),official_groundtruth_sha256=digest(raw),code_sha256=sha(__file__),
                recovery_scope="Original 12 IDs preselected before reset and passed prior old-bank embargo. Old-bank archive not recovered here; targeted verification repeats DnR, active index, official FSD train, historical train/holdout/quarantine manifests & acquisition receipts and sealed ESC IDs, prior project FX-plan dev uploader embargo.",note="Same uploader does not ensure matched microphone or room; weak metadata requires source-level audio validation. All groups wholly fold-disjoint across roles; do not train or fit until independent reviewed revised diagnostic protocol. No corpus selection broadening/replacement after audio QA.")
    write(OUT/'fsd-same-corpus-selected-plan.json',result)
if __name__=="__main__":main()
