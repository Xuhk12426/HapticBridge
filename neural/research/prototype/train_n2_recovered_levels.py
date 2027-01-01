"""Explicit wrapper for the one recovered N2 run; original runner unchanged.

The migrated checkpoint uses new true index, QA and plan hashes. Its historical
history retains old plan IDs. Only the reporting adapter may translate those
old IDs, on a separately authenticated exact historical prefix, in a temporary
copy. All actual optimizer/source selection and resume checks stay original.
"""
import argparse,copy,json
from pathlib import Path
import train_n2_rollback_levels as runner
from continue_expanded_curriculum import load_exact_checkpoint
from on_demand_curriculum import canonical,digest
from n2_level_plan import sha
from recover_n2_index_serialization import OLD_CHECKPOINT,OLD_PLAN,OLD_QA,NEW_INDEX
from verify_n2_zero_baseline import exact_tree_equal

def reporting_history(history,old_history,report,new_plan):
    n=report["historical_history_length"]
    if len(history)<n or digest(canonical(history[:n]))!=report["historical_history_sha256"]:
        raise ValueError("Recovered historical history prefix differs")
    exact_tree_equal(history[:n],old_history)
    if new_plan.plan_sha256!=report["migrated_level_plan_sha256"]:
        raise ValueError("Recovered active plan differs")
    transformed=copy.deepcopy(history[:n])
    for h in transformed:
        for e in h.get("exposure",[]):
            d=e["metadata"].get("selection_deck",{})
            if "shared_plan_sha256" in d:
                if d["shared_plan_sha256"]!=OLD_PLAN:
                    raise ValueError("Historical shared plan identity differs")
                d["shared_plan_sha256"]=new_plan.plan_sha256
    # Original reporter rejects any old plan ID appearing in new entries.
    return transformed+history[n:]

def main(argv=None):
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--migration-receipt",type=Path,required=True)
    p.add_argument("--migration-receipt-sha256",required=True)
    p.add_argument("--historic-checkpoint",type=Path,required=True)
    a,remaining=p.parse_known_args(argv)
    if sha(a.migration_receipt)!=a.migration_receipt_sha256:raise ValueError("Migration receipt bytes differ")
    report=json.loads(a.migration_receipt.read_bytes())
    if (report["schema"]!="HB-EXPLICIT-N2-RAGTIME-SERIALIZATION-RECOVERY-1"
        or report["old_checkpoint_sha256"]!=OLD_CHECKPOINT
        or report["historical_level_plan_sha256"]!=OLD_PLAN
        or report["original_qa_sha256"]!=OLD_QA
        or report["restored_index_sha256"]!=NEW_INDEX):
        raise ValueError("Unexpected explicit recovery lineage")
    old=load_exact_checkpoint(a.historic_checkpoint,OLD_CHECKPOINT)
    if digest(canonical(old["history"]))!=report["historical_history_sha256"]:
        raise ValueError("Historical checkpoint history digest differs")
    # Check actual current resume and true QA/index/plan inputs before delegating.
    def arg(name):
        if remaining.count(name)!=1:raise ValueError("Exactly one recovery arg required: "+name)
        return remaining[remaining.index(name)+1]
    if (arg("--design")!="balanced" or arg("--qa-sha256")!=report["migrated_qa_sha256"]
        or arg("--level-plan-sha256")!=report["migrated_level_plan_sha256"]):
        raise ValueError("New QA/plan inputs differ from explicit migration")
    current=load_exact_checkpoint(Path(arg("--output"))/"current.pt",arg("--resume-sha256"))
    if (current["step"]<report["historical_step"] or
        current["config"]["qa_db_sha256"]!=report["migrated_qa_sha256"] or
        current["config"]["level_plan_sha256"]!=report["migrated_level_plan_sha256"] or
        current["config"]["additive_train_index_sha256"][-1]!=NEW_INDEX):
        raise ValueError("Recovered checkpoint config differs")
    n=report["historical_history_length"]
    exact_tree_equal(current["history"][:n],old["history"])
    if current["step"]==report["historical_step"]:
        if arg("--resume-sha256")!=report["migrated_checkpoint_sha256"]:
            raise ValueError("Exact first recovered checkpoint required")
        exact_tree_equal({k:v for k,v in current.items() if k!="config"},
                         {k:v for k,v in old.items() if k!="config"})
    original=runner.actual_balance_receipt
    def recovery_receipt(history,bank,plan,previous_step=0):
        if [i["sha256"] for i in bank.indexes][-1]!=NEW_INDEX:raise ValueError("Restored actual bank bytes differ")
        return original(reporting_history(history,old["history"],report,plan),bank,plan,previous_step)
    runner.actual_balance_receipt=recovery_receipt
    try:runner.main(remaining)
    finally:runner.actual_balance_receipt=original
if __name__=="__main__":main()
