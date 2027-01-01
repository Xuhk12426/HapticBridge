"""Read-only result audit of fixed H5 diagnostic; no forward or fitting."""
import argparse,json
from collections import Counter
from pathlib import Path
import numpy as np
from probe_h5_fsd_same_corpus import permute,ROLES,NULLS
from audit_n1_residual_mechanism import sha
from probe_train_history import write

def fold_metrics(value,fold):
    by=value["family_accuracy"];out={}
    for j in range(3):
        v={role:[float(a) for g,a in by[role].items() if fold[g]==j] for role in ROLES}
        out[str(j)]={"groups":{r:len(v[r]) for r in ROLES},
                     "role_macro":{r:float(np.mean(v[r])) if v[r] else None for r in ROLES},
                     "balanced_accuracy":float(np.mean([np.mean(v[r]) for r in ROLES])) if all(v.values()) else None}
    return out
def summarize(result):
    rows=[r for r in result["coverage"] if r.get("selected_frames",0)>0]
    labels={r["id"]:r["role"] for r in rows};fold={r["uploader_group"]:r["fold"] for r in rows}
    nulls=[permute(rows,labels,i) for i in range(NULLS)]
    report={}
    for mode,b in result["scores"].items():
        actual=b["actual"];paired=mode=="paired_uploader";scope=[r for r in rows if not paired or r["pair"] is not None]
        pattern=[tuple((r["id"],n[r["id"]]) for r in sorted(scope,key=lambda r:r["id"])) for n in nulls[:len(b["family_label_permutation"])]]
        identical=sum(all(labels[i]==r for i,r in q) for q in pattern)
        counters=Counter(pattern);passed=[i for i,n in enumerate(b["family_label_permutation"]) if n["status"]=="diagnostic_scored"]
        scoped_unique=len(counters)
        scored_matched_patterns=[]
        for i in passed:
            value=b["family_label_permutation"][i]["scores"]["input"]["family_accuracy"]
            included={(r,g) for r,gs in value.items() for g in gs}
            scored_matched_patterns.append(tuple((q["id"],nulls[i][q["id"]]) for q in sorted(scope,key=lambda r:r["id"])
                if (nulls[i][q["id"]],q["uploader_group"]) in included))
        outcome={"actual_status":actual["status"],"matched_frames":actual["matched_frames"],"groups":actual["groups"],
                 "fold_group_support":actual["folds"],"all_selected_support":actual.get("all_selected_support"),
                 "all_selected_frames":actual.get("all_selected_frame_counts"),
                 "matched_role_frames":actual.get("matched_frames_by_role"),
                 "null_attempts":len(b["family_label_permutation"]),"null_scored":len(passed),
                 "null_unique_total_label_assignments":scoped_unique,
                 "null_identical_to_actual_label_assignments":identical,
                 "null_duplicate_count":len(pattern)-scoped_unique,
                 "null_unique_scored_assignments":len({pattern[i] for i in passed}),
                 "null_unique_scored_matched_source_assignments":len(set(scored_matched_patterns)),
                 "null_support":[{"index":i,"status":v["status"],"groups":v["groups"],"folds":v["folds"],"matched_frames":v["matched_frames"]} for i,v in enumerate(b["family_label_permutation"])]}
        if actual["status"]=="diagnostic_scored":
            outcome["readouts"]={}
            for k,v in actual["scores"].items():
                nn=[b["family_label_permutation"][i]["scores"][k]["balanced_accuracy"] for i in passed]
                outcome["readouts"][k]={"balanced_accuracy":v["balanced_accuracy"],"role_macro":v["role_macro"],
                     "family_accuracy":v["family_accuracy"],"fold_macro":fold_metrics(v,fold),
                     "null_median":float(np.median(nn)) if nn else None,"null_max":float(np.max(nn)) if nn else None,
                     "null_all":nn}
            outcome["actual_residual_ratio_by_role"]=actual["actual_residual_ratio_by_role"]
        outcome["interpretation"]="exploratory, limited source/uploader groups, no actionable architecture/training choice or semantic qualification; insufficient/unstable controls inconclusive"
        report[mode]=outcome
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("result",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    x=json.loads(a.result.read_bytes());write(a.output,{"result_sha256":sha(a.result),"code_sha256":sha(__file__),"report":summarize(x)})
