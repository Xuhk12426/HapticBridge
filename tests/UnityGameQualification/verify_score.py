#!/usr/bin/env python3
"""Check Unity independent panel scope and nonvacuous exact semantic gate."""
import argparse,hashlib,json,pathlib
if not __debug__:raise RuntimeError('Run without -O')
p=argparse.ArgumentParser();p.add_argument('sealed_panel',type=pathlib.Path);p.add_argument('model_report',type=pathlib.Path);p.add_argument('score',type=pathlib.Path);a=p.parse_args()
get=lambda p:json.loads(p.read_bytes());digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest().upper()
seal=get(a.sealed_panel/'receipt.json');m=get(a.model_report);s=get(a.score)
assert seal['runtimeIdentity']==m['RuntimeAdapter'] and seal['gameBuild']==m['Build']==s['Build']
assert digest(a.sealed_panel/'trace.json')==seal['traceSha256'].upper()==s['TraceDigest']
assert digest(a.sealed_panel/'truth.json')==seal['truthSha256'].upper()==s['TruthDigest']
assert s['CandidateStoredFingerprint']==m['CandidateFingerprint'] and m['persisted'] and m['Exited'] and s['Accepted']
assert s['Correct']*10>=9*s['HeldoutSourceIds'] and s['HeldoutSourceIds']>0,'exact semantic gate'
assert s['ReferenceQuietPhysical']>0 and s['QuietRetained']*10>=9*s['ReferenceQuietPhysical'],'nonvacuous quiet gate'
assert s['PhysicalInstances']>0 and s['NuisanceInstances']>0 and s['FalseOutput']==0 and s['AboveReference']==0 and s['DirectionRegressions']==0
print(json.dumps({'exactSemantic':[s['Correct'],s['HeldoutSourceIds']],'quiet':[s['QuietRetained'],s['ReferenceQuietPhysical']],'physical':[s['Retained'],s['PhysicalInstances']],'nuisanceFalse':[s['FalseOutput'],s['NuisanceInstances']],'UnscoredSourceIds':s['UnscoredSourceIds'],'scope':'sealed actual source panel; lateral digital output only; coverage outside labelled panel unqualified'},indent=2))
