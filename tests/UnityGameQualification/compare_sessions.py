#!/usr/bin/env python3
"""Distinct actual sessions and exact profile/package binding; not semantic scoring."""
import argparse,hashlib,json,pathlib,datetime
if not __debug__:raise RuntimeError('Run without -O')
p=argparse.ArgumentParser();p.add_argument('training',type=pathlib.Path);p.add_argument('sealed_panel',type=pathlib.Path);p.add_argument('profile_report',type=pathlib.Path);p.add_argument('heldout',type=pathlib.Path);a=p.parse_args()
get=lambda p:json.loads(p.read_bytes());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
t,panel,m,h=get(a.training),get(a.sealed_panel/'trace.json'),get(a.profile_report),get(a.heldout);seal=get(a.sealed_panel/'receipt.json')
assert [t['Mode'],panel['Mode'],h['Mode']]==['observe','panel','heldout']
for k in ('Id','Build','Identity'):assert t[k]==panel[k]==h[k],f'session {k} mismatch'
assert m['Build']==t['Build'] and m['RuntimeAdapter']==t['Identity'] and m['Exited'] and m['persisted'] and m['Failure'] is None and m['CandidateFingerprint']==h['StoredProfile']
assert len({t['FeedSha256'],panel['FeedSha256'],h['FeedSha256']})==3
parse=lambda s:datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
assert parse(seal['sealedAtUtc'])<parse(m['StartedAtUtc'])<parse(m['FinishedAtUtc'])
assert m['InitialObservations']==t['samples'] and m['InitialHistories']==t['histories'] and set(m['EventIds'])==set(t['storedIds'])
for d in (a.training.parent,a.sealed_panel,a.heldout.parent):
    assert (d/'game-exit').read_text().strip()==(d/'checker-exit').read_text().strip()=='0'
    after=(d/'original-after-check.txt').read_text().splitlines();assert len(after)==2 and all(x.endswith(': OK') for x in after)
    assert sha(d/'original-before.sha256')==seal['originalBeforeSHA']
assert max(r['UtcMilliseconds'] for r in t['Records'])<parse(m['StartedAtUtc']).timestamp()*1000 and min(r['UtcMilliseconds'] for r in h['Records'])>parse(m['FinishedAtUtc']).timestamp()*1000
assert sha(a.sealed_panel/'trace.json')==seal['traceSha256'] and sha(a.sealed_panel/'truth.json')==seal['truthSha256'] and sha(a.sealed_panel/'review.json')==seal['reviewSha256']
assert len({r['route'] for r in h['Routes'] if r['Exit']==0 and 'SPATIAL_LIVE_OK' in r['Stdout']})==3
assert h['ownedActive']>0 and h['FinalSilence'] and h['unownedActive']==0
for x in (t,panel,h):assert not x['timedOut'] and x['omittedRecords']==0 and x['Rejected']==0 and x['positive']>0 and x['GameExit']=='0' and x['Dropped']==0 and x['SequenceGaps']==0 and x['OrphanStops']==0 and x['Closed']==x['Starts']==x['Stops']
stable=lambda x:{r['Id'] for r in x['Records'] if r['Level']>0 and r['Spectrum'] and r['Id'].startswith('unity.') and not r['Id'].startswith('unity.session.')}
train,panelIds,play=map(stable,(t,panel,h));truth=get(a.sealed_panel/'truth.json')
print(json.dumps({'gameBuild':t['Build'],'runtimeIdentity':t['Identity'],'traceDigests':[t['FeedSha256'],panel['FeedSha256'],h['FeedSha256']],'frozenProfile':h['StoredProfile'],'observationDrops':t['ObservationDrops'],'prunedHistories':t['PrunedHistories'],'trainingObservedStable':len(train),'storedTrainingIds':len(t['storedIds']),'panelRepeatedFromRetainedTraining':sorted(set(t['storedIds'])&panelIds),'panelStable':len(panelIds),'panelRepeatedFromTraining':sorted(train&panelIds),'panelNovel':sorted(panelIds-train),'liveStable':len(play),'liveRepeatedFromTraining':sorted(train&play),'liveNovel':sorted(play-train),'labelledPanelIds':len(truth),'notPreviouslyObservedLabels':sorted(set(truth)-train),'note':'Digital provider and identity gates, not semantic acceptance or physical output.'},sort_keys=True,indent=2))
