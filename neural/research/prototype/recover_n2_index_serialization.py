"""Explicit recovery of one missing ragtime index serialization; no training.
Never modify the original checkpoint, historic QA database or history.
"""
from pathlib import Path
import argparse, copy, json, sqlite3, shutil, hashlib
import torch
from on_demand_curriculum import SourceBank, canonical, digest
from n2_level_plan import load_qa, build_plan, private_plan_bytes, sha
from recording_deck_curriculum import recording_identity
from continue_expanded_curriculum import load_exact_checkpoint, atomic_checkpoint
from verify_n2_zero_baseline import exact_tree_equal
OLD_INDEX="e9fb44375df0f114a632d4c6094f84dbb2da1661446bf4cb5d54a7ad938952ce"
NEW_INDEX="928f409776af88be2e4d40b3593084e492a41fd2f2dfbfd8aabf3cb508dbfd64"
OLD_QA="a4d0dca571c26b5a1fbe88e2ff01fa2710a4faf81b66debd9db791ead6de729b"
OLD_PLAN="fac96728c284532ec273beefe370d18f479450cae5f65c99067452cafa2d10ab"
OLD_CHECKPOINT="88d0f1e8d0d82f804e9c5c28fbe51f169ceed974a8bb037f88186632cc0e3292"
FULL_INDEX="1c0cc2c8e890bfb2a56f6ecc93ae4f1d5e26720dc6305c9bc446de1e8faf9527"
ROWS="d95d0e29a9fc7414d0b6d97d7e65907baee0b7a251e47e612550ae2812f5a448"
def read_db(p):
    p=p.resolve(strict=True)
    if p.with_name(p.name+"-wal").exists(): raise ValueError("Active database WAL")
    with sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True) as c:
        meta=dict(c.execute("select key,value from metadata"))
        payload=dict(c.execute("select source_id,payload from results"))
    return meta,payload
def old_format(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def recover(indexes,qa,checkpoint,source_dir,output):
    torch.set_num_threads(1)
    bank=SourceBank.from_indexes(indexes,cache_bytes=0)
    actual=[i["sha256"] for i in bank.indexes]
    if len(actual)!=8 or actual[-1]!=NEW_INDEX or sha(qa)!=OLD_QA or sha(checkpoint)!=OLD_CHECKPOINT:
        raise ValueError("Unexpected exact restoration input")
    r=json.loads(indexes[-1].read_bytes())
    if (r["restoration"]["combined_original_sha256"]!=FULL_INDEX or
        digest(old_format(r["records"]))!=ROWS or len(r["records"])!=8):
        raise ValueError("Restored row evidence differs")
    for row in r["records"]:
        if row["split"]!="train" or sha(Path(row["path"]))!=row["sha256"]:
            raise ValueError("Restored exact audio mismatch")
    m,raw=read_db(qa);binding=json.loads(m["binding"])
    if binding["index_sha256"]!=actual[:-1]+[OLD_INDEX]:raise ValueError("Historic ordered hashes differ")
    st=load_exact_checkpoint(checkpoint,OLD_CHECKPOINT);cfg=st["config"]
    if (cfg["base_index_sha256"]+cfg["additive_train_index_sha256"]!=binding["index_sha256"]
        or cfg["qa_db_sha256"]!=OLD_QA or cfg["level_plan_sha256"]!=OLD_PLAN
        or cfg["qa_binding_sha256"]!=digest(canonical(binding)) or cfg["train_census"]!=bank.census()
        or st["step"]!=150 or cfg["design"]!="balanced"):
        raise ValueError("Historic checkpoint mismatch")
    original={k:json.loads(v) for k,v in raw.items()}
    p0=build_plan(bank,original,OLD_QA,binding)
    if p0.plan_sha256!=OLD_PLAN:raise ValueError("Historical plan exact reconstruction failed")
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    newqa=output/"qa-migrated.sqlite";shutil.copyfile(qa,newqa);newqa.chmod(0o600)
    bnew={**binding,"index_sha256":actual}
    with sqlite3.connect(newqa) as c:c.execute("update metadata set value=? where key='binding'",(canonical(bnew).decode(),))
    nm,nr=read_db(newqa)
    if raw!=nr or nm!={**m,"binding":canonical(bnew).decode()} or sha(qa)!=OLD_QA:
        raise ValueError("Migrated database changed measured result bytes")
    qhash=sha(newqa);d,b=load_qa(newqa,qhash,bank)
    for k,x in d.items():
        rr=bank.by_id[k]
        if x["sampling_component"]!=bank.component[k] or x["raw_family_component"]!=bank.leakage_component[k]:
            raise ValueError("QA component drift")
    p1=build_plan(bank,d,qhash,b)
    a,z=json.loads(private_plan_bytes(p0)),json.loads(private_plan_bytes(p1))
    if {**a,"qa_sha256":qhash}!=z:raise ValueError("Shared plan substantive drift")
    (output/"level-plan-private.json").write_bytes(private_plan_bytes(p1));(output/"level-plan-private.json").chmod(0o600)
    (output/"level-plan.json").write_bytes(canonical(p1.receipt))
    newcfg={**cfg,"additive_train_index_sha256":actual[5:],"qa_db_sha256":qhash,
            "level_plan_sha256":p1.plan_sha256,"qa_binding_sha256":p1.receipt["qa_binding_sha256"]}
    newst={**st,"config":newcfg}
    for fn in ("dev-plan.json","prior-exposures.json","preflight.json"):
        shutil.copyfile(source_dir/fn,output/fn);(output/fn).chmod(0o600)
    if digest((output/"dev-plan.json").read_bytes())!=st["panel_sha256"]:raise ValueError("Frozen plan bytes drift")
    (output/"config.json").write_bytes(canonical(newcfg))
    h=atomic_checkpoint(output/"current.pt",newst)
    post=load_exact_checkpoint(output/"current.pt",h)
    count=exact_tree_equal({k:v for k,v in st.items() if k!="config"},{k:v for k,v in post.items() if k!="config"})
    exact_tree_equal({"config":newcfg},{"config":post["config"]})
    report={"schema":"HB-EXPLICIT-N2-RAGTIME-SERIALIZATION-RECOVERY-1","old_checkpoint_sha256":OLD_CHECKPOINT,
      "migrated_checkpoint_sha256":h,"historical_step":st["step"],"historical_attempts":st["attempts"],
      "historical_history_sha256":digest(canonical(st["history"])),"historical_history_length":len(st["history"]),
      "tensor_byte_equal_count":count,"original_qa_sha256":OLD_QA,"migrated_qa_sha256":qhash,
      "historical_level_plan_sha256":OLD_PLAN,"migrated_level_plan_sha256":p1.plan_sha256,
      "exact_result_payload_count":len(raw),"exact_result_payload_sha256":digest(canonical(raw)),
      "old_index_sha256":OLD_INDEX,"restored_index_sha256":NEW_INDEX,
      "config_only_keys_changed":sorted(k for k in cfg if cfg[k]!=newcfg[k]),
      "frozen_dev_plan_sha256":st["panel_sha256"],"scope":"metadata-only; original history/optimizer/RNG/evaluations exact; no inference/training"}
    (output/"migration-receipt.json").write_bytes(canonical(report));print(json.dumps(report,indent=2))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index",action="append",type=Path,required=True);p.add_argument("--qa",type=Path,required=True)
    p.add_argument("--checkpoint",type=Path,required=True);p.add_argument("--source-dir",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();recover(a.index,a.qa,a.checkpoint,a.source_dir,a.output)
if __name__=="__main__":main()
