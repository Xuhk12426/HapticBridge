#!/usr/bin/env python3
"""Independent sealed V2 result scorer. Reads no audio, model or private descriptions.
Use only after predictions freeze; output is aggregate-only, fixed denominator."""
import argparse, collections, hashlib, json, pathlib
ACOUSTIC=("SPEECH","MUSIC","EFFECT","AMBIENT","UNCERTAIN")
RELEVANCE=("INCLUDE","EXCLUDE","DEFER")

def digest(b): return hashlib.sha256(b).hexdigest().upper()
def read(path,sha,jsonl=False):
    p=pathlib.Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_mode&0o077:raise ValueError("Owner-private ordinary receipt required")
    b=p.read_bytes()
    if digest(b)!=sha.upper():raise ValueError("Pinned receipt changed")
    return [json.loads(line) for line in b.splitlines()] if jsonl else json.loads(b)
def schedule(manifest,ids,domain,options):
    ranked=sorted(ids,key=lambda i:(digest(("HB-choice-v2\0"+domain+"\0"+manifest+"\0"+i).encode()),i))
    return {i:[options[(j+rank)%len(options)] for j in range(len(options))] for rank,i in enumerate(ranked)}
def canonical_schedule(a,r):
    return digest(json.dumps([{"Id":i,"Acoustic":a[i],"Relevance":r[i]} for i in sorted(a)],separators=(",",":")).encode())

def score(expected,predicted,options,order,abstain):
    classes=tuple(x for x in options if x!=abstain)
    # Reference ambiguity is separately disclosed, never discarded after
    # seeing predictions. Every independently labeled case is denominator.
    selected=[i for i,v in expected.items() if v is not None]
    if any(expected[i] not in classes for i in selected):raise ValueError("Invalid sealed reference category")
    outcomes=classes+(abstain,"<INVALID>","<MISSING>")
    table={c:{o:0 for o in outcomes} for c in classes}
    positions={c:[0]*len(options) for c in classes}
    for i in selected:
        truth=expected[i];prediction=predicted.get(i,"<MISSING>")
        if prediction not in outcomes:raise ValueError("Invalid frozen prediction token")
        table[truth][prediction]+=1;positions[truth][order[i].index(truth)]+=1
    support={c:sum(table[c].values()) for c in classes};correct=sum(table[c][c] for c in classes)
    recall={c:table[c][c]/support[c] if support[c] else None for c in classes}
    count=len(selected)
    present=[v for v in recall.values() if v is not None]
    return {"expectedCases":len(expected),"scoredReferenceCases":count,"referenceUnresolved":len(expected)-count,
        "confusion":table,"support":support,"accuracy":correct/count if count else None,
        "macroRecallObservedClasses":sum(present)/len(present) if present else None,
        "balancedAccuracyAllClasses":sum(present)/len(classes) if len(present)==len(classes) else None,
        "trueAnswerPositionDistribution":positions,
        "constantChoiceAccuracy":{c:support.get(c,0)/count if count else None for c in options},
        "alwaysFirstOptionAccuracy":sum(order[i][0]==expected[i] for i in selected)/count if count else None,
        "missing":sum(t["<MISSING>"] for t in table.values()),"invalid":sum(t["<INVALID>"] for t in table.values()),
        "abstained":sum(t[abstain] for t in table.values())}

def main():
    p=argparse.ArgumentParser()
    for name in ("sealed","gate","dry","native","metadata"):
        p.add_argument("--"+name,required=True);p.add_argument("--"+name+"-sha",required=True)
    q=p.parse_args()
    gate=read(q.gate,q.gate_sha);dry=read(q.dry,q.dry_sha,True)
    native=read(q.native,q.native_sha);metadata=read(q.metadata,q.metadata_sha)
    manifest=gate["manifestSha256"]
    if gate["schema"]!="HB-INDEPENDENT-ASSET-FAMILY-GATE-2" or gate["sealedReferenceSha256"]!=q.sealed_sha.upper() :
        raise ValueError("Sealed reference and independent gate disagree")
    ids=[x["caseId"] for x in dry];g={x["caseId"]:x for x in gate["cases"]}
    if len(set(ids))!=len(ids) or set(ids)!=set(g) or len(g)!=len(gate["cases"]):
        raise ValueError("Panel/independent reference case IDs differ")
    if len({x["familySha256"] for x in g.values()})!=len(ids):
        raise ValueError("Reference family identities differ")
    for row in dry:
        i=row["caseId"]
        if row["manifestSha256"]!=manifest or row["semanticSha256"]!=g[i]["semanticSha256"] or any(row["binding"][k]!=g[i][k] for k in ("originalSha256","selectedNativeSha256")):
            raise ValueError("Dry-run source binding differs from independent gate")
    a=schedule(manifest,ids,"acoustic",ACOUSTIC);r=schedule(manifest,ids,"relevance",RELEVANCE);schedule_sha=canonical_schedule(a,r)
    output={"schema":"HB-ASSET-CONTENT-RELEVANCE-SCORE-2","manifestSha256":manifest,"scheduleSha256":schedule_sha,
        "sealedReferenceSha256":q.sealed_sha.upper(),"gateSha256":q.gate_sha.upper(),"dryRunSha256":q.dry_sha.upper(),
        "scope":"Blinded asset-only; no runtime/renderer/physical qualification","arms":[]}
    def pred(row,phase,options,order):
        status=row[phase+"Status"];value=row[phase];position=row[phase+"Position"]
        if status=="invalid-final" and value is None and position is None:return "<INVALID>"
        if status!="complete" or value not in options or not isinstance(position,int) or not 0<=position<len(options) or order[position]!=value:
            raise ValueError("Frozen answer does not match scheduled option")
        return value
    verified=[]
    for result,receipt_sha,is_native in ((native,q.native_sha,True),(metadata,q.metadata_sha,False)):
        if (result["Schema"]!="HB-ASSET-CONTENT-RELEVANCE-RESULT-2" or result["ManifestSha256"]!=manifest or
            result["ScheduleSha256"]!=schedule_sha or result["FamilyGate"]["GateSha256"]!=q.gate_sha.upper() or
            result["FamilyGate"]["SealedReferenceSha256"]!=q.sealed_sha.upper() or result["ExpectedCases"]!=len(ids) or
            result["Arm"]!=("Liquid native acoustic and relevance" if is_native else "Qwen metadata-only relevance") or not result["Exited"] or
            result["FamilyGate"]["UniqueFamilies"]!=len(ids) or result["FamilyGate"]["PriorExposureMode"]!=gate["priorExposureMode"] or
            result["FamilyGate"]["PriorFamilyInventorySha256"]!=gate["priorFamilyInventorySha256"] or
            result["FamilyGate"]["OriginEvidenceSha256"]!=gate["originEvidenceSha256"] or
            result["ArchiveSha256"]!="20BC773E5520FD593DF1CD7F51D9845F4B7E565296FBDA940DB739727358BA83" or
            result["ModelSha256"]!=("9A773289BD321ED879CD3A76545F6ACA506E403851A45FB315420AEE45625BE2" if is_native else "00FE7986FF5F6B463E62455821146049DB6F9313603938A70800D1FB69EF11A4") or
            result["ProjectorSha256"]!=("BD0FCE0670C96E405A753F996701DEE6568BC6A1318A80091D74FB58F7510D79" if is_native else None)):
            raise ValueError("Frozen arm doesn't match preregistered panel")
        rows=result["Rows"]
        if len(rows)>len(ids) or (result["Failure"] is None and len(rows)!=len(ids)):
            raise ValueError("Unexpected incomplete arm")
        ap={};rp={}
        for row,reference in zip(rows,dry):
            i=row["CaseId"]
            if i!=reference["caseId"] or row["SemanticSha256"]!=reference["semanticSha256"] or row["Measured"]!=reference["measured"] or row["Binding"]!=reference["binding"] or row["AcousticOrder"]!=a[i] or row["RelevanceOrder"]!=r[i]:
                raise ValueError("Frozen arm differs from exact verified source/order")
            requests=row["Requests"]
            expected_phases=("acoustic","relevance") if is_native else ("relevance",)
            if any(t["Phase"] not in expected_phases or t["HasAudio"] is not is_native for t in requests):
                raise ValueError("Frozen request modality/phase mismatch")
            for phase in expected_phases:
                calls=[t for t in requests if t["Phase"]==phase]
                complete=row[phase.capitalize()+"Status"]=="complete"
                if not 1<=len(calls)<=2 or sum(t["Accepted"] is True for t in calls)!=int(complete) or (complete and calls[-1]["Position"]!=row[phase.capitalize()+"Position"]):
                    raise ValueError("Frozen request count/answer audit mismatch")
            rp[i]=pred(row,"Relevance",RELEVANCE,r[i])
            if is_native:ap[i]=pred(row,"Acoustic",ACOUSTIC,a[i])
            elif row["AcousticStatus"]!="not-applicable-no-waveform" or row["Acoustic"] is not None or row["AcousticPosition"] is not None or any(t["Phase"]=="acoustic" for t in row["Requests"]):
                raise ValueError("Metadata-only arm falsely supplied acoustic score")
        verified.append((result,receipt_sha,is_native,ap,rp))
    # Open sealed truth only after both complete, pinned prediction receipts,
    # source bindings, schedules and worker exit have been independently checked.
    sealed=read(q.sealed,q.sealed_sha)
    if sealed["schema"]!="HB-ASSET-CONTENT-REFERENCE-2" or sealed["manifestSha256"]!=manifest:
        raise ValueError("Sealed reference scope differs")
    truth={x["caseId"]:x for x in sealed["cases"]}
    if len(truth)!=len(sealed["cases"]) or set(truth)!=set(ids) or any(truth[i]["familySha256"]!=g[i]["familySha256"] for i in ids):
        raise ValueError("Sealed reference case/family mismatch")
    for result,receipt_sha,is_native,ap,rp in verified:
        record={"arm":result["Arm"],"frozenReceiptSha256":receipt_sha.upper(),"completedRows":len(result["Rows"]),"failure":result["Failure"],"workerExited":result["Exited"],
            "relevance":score({i:truth[i]["relevance"] for i in ids},rp,RELEVANCE,r,"DEFER")}
        if is_native:record["acoustic"]=score({i:truth[i]["acoustic"] for i in ids},ap,ACOUSTIC,a,"UNCERTAIN")
        else:record["acoustic"]="not-applicable-no-waveform"
        output["arms"].append(record)
    output["comparisonComplete"]=all(a["completedRows"]==len(ids) and a["failure"] is None and a["workerExited"] for a in output["arms"])
    print(json.dumps(output,indent=2))
if __name__=="__main__":main()
