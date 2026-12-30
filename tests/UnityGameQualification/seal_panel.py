#!/usr/bin/env python3
"""Seal independently observed semantics before profiling (no inference)."""
import argparse, hashlib, json, pathlib, datetime
if not __debug__:raise RuntimeError('Run without -O')
p=argparse.ArgumentParser();p.add_argument('trace',type=pathlib.Path);p.add_argument('review',type=pathlib.Path);p.add_argument('dest',type=pathlib.Path);a=p.parse_args()
raw=a.trace.read_bytes();d=json.loads(raw);review=json.loads(a.review.read_bytes());assert d['Mode']=='panel'
assert d['samples']==d['histories']==0 and d['positive']>0 and d['Rejected']==d['Dropped']==d['omittedRecords']==0 and not d['timedOut']
assert not d['Routes'] and d['owned']==0 and d['GameExit']=='0' and isinstance(review,dict) and review
assert d['SequenceGaps']==0 and d['OrphanStops']==0 and d['Starts']==d['Closed']==d['Stops']
for name in ('game-exit','checker-exit'):assert (a.trace.parent/name).read_text().strip()=='0'
assert all(line.endswith(': OK') for line in (a.trace.parent/'original-after-check.txt').read_text().splitlines()) and len((a.trace.parent/'original-after-check.txt').read_text().splitlines())==2
rows=d['Records'];assert all(r['Category']=='Unknown' for r in rows)
identity=lambda r:(r['Id'],r['Instance'],r['Generation'],r['Provenance'])
starts={identity(r) for r in rows if r['Phase']=='Start'};stops={identity(r) for r in rows if r['Phase']=='Stop'};positive={identity(r) for r in rows if r['Level']>0 and r['Spectrum']}
measured={i[0] for i in positive};complete={i[0] for i in starts&stops&positive}
allowed={'Impact','Engine','Bright','Dig','Dialogue','Music','Ui','Ambient'};truth={}
for key,value in review.items():
    assert key in complete and key.startswith('unity.') and not key.startswith('unity.session.')
    assert all(i in starts&stops for i in positive if i[0]==key),'all labeled positive lifecycles must be complete'
    assert isinstance(value,dict) and set(value)=={'category','evidence'} and value['category'] in allowed and isinstance(value['evidence'],str) and len(value['evidence'].strip())>=25
    truth[key]=value['category']
assert set(truth.values())&{'Impact','Engine','Bright','Dig'} and set(truth.values())&{'Dialogue','Music','Ui','Ambient'}
a.dest.mkdir(parents=True,exist_ok=False);sha=lambda x:hashlib.sha256(x).hexdigest()
truth_bytes=json.dumps(truth,sort_keys=True,indent=2).encode()+b'\n';(a.dest/'truth.json').write_bytes(truth_bytes);(a.dest/'review.json').write_bytes(a.review.read_bytes());(a.dest/'trace.json').write_bytes(raw)
for name in ('game-exit','checker-exit','original-before.sha256','original-after-check.txt','package-receipt.json'):(a.dest/name).write_bytes((a.trace.parent/name).read_bytes())
receipt={'sealedAtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'originalBeforeSHA':sha((a.dest/'original-before.sha256').read_bytes()),'traceSha256':sha(raw),'truthSha256':sha(truth_bytes),'reviewSha256':sha(a.review.read_bytes()),'gameId':d['Id'],'gameBuild':d['Build'],'runtimeIdentity':d['Identity'],'feedSha256':d['FeedSha256'],'measuredIds':len(measured),'labeledIds':len(truth),'unscoredIds':sorted(measured-set(truth)),'note':'Independent actual game observation panel; references remain outside profiler cache. Script validates structure, NOT truth correctness.'}
(a.dest/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n');print(json.dumps(receipt,sort_keys=True))
