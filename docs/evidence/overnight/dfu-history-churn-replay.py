#!/usr/bin/env python3
"""Metadata-only retention stress proxy from actual source packet identities.
No semantic truth, audio processing, or qualification. Packet completion order
approximates asynchronous writer completion, not its exact execution.
"""
import argparse,json,collections,hashlib,pathlib
p=argparse.ArgumentParser();p.add_argument('trace');p.add_argument('--out',required=True);a=p.parse_args()
raw=pathlib.Path(a.trace).read_bytes();events=[];epoch=0;malformed=0
for line in raw.splitlines():
 try:r=json.loads(line)
 except (ValueError,UnicodeDecodeError):malformed+=1;continue
 if 'HapticBridgeEpoch' in r:epoch=int(r['HapticBridgeEpoch']);continue
 if 'Id' in r:events.append((epoch,r))
active={};completed=[];allids=collections.defaultdict(set);positive=collections.Counter()
for order,(epoch,r) in enumerate(events):
 identity=(r.get('Adapter'),r['Id']);instance=(epoch,*identity,r.get('Instance'),r.get('Generation',0))
 d=r.get('Discovery') or {};family=(r.get('Adapter'),d.get('Bus') or '',d.get('SourceHint') or '',d.get('Spatial'))
 allids[family].add(identity)
 if r.get('Level',0)>0 and r.get('Spectrum'):positive[family]+=1
 if r.get('Phase')=='Start':active[instance]=[identity,family,False,0]
 if instance in active and r.get('Level',0)>0 and r.get('Spectrum'):
  active[instance][2]=True;active[instance][3]=max(active[instance][3],r.get('Level',0))
 if r.get('Phase')=='Stop' and instance in active:
  id,fam,measured,peak=active.pop(instance)
  if measured:completed.append(dict(id=id,family=fam,order=order,peak=peak))
def prune_old(rows,limit):
 groups=collections.defaultdict(list)
 for r in sorted(rows,key=lambda x:-x['order']):groups[r['id']].append(r)
 chosen=[]
 def add(candidates):
  for r in candidates:
   if len(chosen)>=limit:break
   if r not in chosen:chosen.append(r)
 add(g[0] for g in groups.values())
 add(min(g,key=lambda r:(r['peak']<=0,r['peak'],-r['order'])) for g in groups.values())
 add(max(g,key=lambda r:(r['peak'],r['order'])) for g in groups.values())
 add(sorted(rows,key=lambda r:-r['order']))
 return chosen
def prune_candidate(rows,limit):
 groups=collections.defaultdict(list)
 for r in sorted(rows,key=lambda x:-x['order']):groups[r['id']].append(r)
 chosen=[]
 def add(candidates,max_count):
  for r in candidates:
   if len(chosen)>=max_count:break
   if r not in chosen:chosen.append(r)
 recurring=[g for g in groups.values() if len(g)>=2]
 recurring.sort(key=lambda g:(-len(g),-g[0]['order']))
 add((g[0] for g in recurring),limit//2)
 add((min((r for r in g if r is not g[0]),key=lambda r:(r['peak']<=0,r['peak'],-r['order'])) for g in recurring if len(g)>=2),limit//2)
 add((max(g,key=lambda r:(r['peak'],r['order'])) for g in recurring),limit//2)
 families=collections.defaultdict(list)
 for g in groups.values():
  if g[0] not in chosen:families[g[0]['family']].append(g[0])
 while families and len(chosen)<limit:
  for family in sorted(families,key=lambda f:-families[f][0]['order']):
   add([families[family].pop(0)],limit)
   if not families[family]:del families[family]
 add(prune_old(rows,limit),limit)
 return chosen
old=[];proposed=[];stats=collections.Counter()
for r in completed:
 stats[r['id']]+=1;old=prune_old(old+[r],64);proposed=prune_candidate(proposed+[r],64)
def describe(rows):
 ids={r['id'] for r in rows};families=collections.Counter(r['family'] for r in rows);groups=collections.defaultdict(list)
 for r in rows:groups[r['id']].append(r)
 window=sorted(groups.values(),key=lambda g:(-len(g),g[0]['id']))[:12]
 return dict(histories=len(rows),identities=len(ids),recurrentIdentities=sum(stats[i]>=2 for i in ids),singletonIdentities=sum(stats[i]==1 for i in ids),
  contextFamilies=len(families),byReportedContext={str(k):v for k,v in families.items()},
  currentFirstClassifierWindowRecurrent=sum(stats[g[0]['id']]>=2 for g in window),
  currentFirstClassifierWindowContexts={str(k):v for k,v in collections.Counter(g[0]['family'] for g in window).items()})
stress_order=sorted(completed,key=lambda r:(stats[r['id']]<2,r['order']))
old_stress=[];new_stress=[]
for order,r in enumerate(stress_order):
 r=dict(r,order=order);old_stress=prune_old(old_stress+[r],64);new_stress=prune_candidate(new_stress+[r],64)
summary=dict(scope='Actual packet metadata proxy; not actual cache qualification or category evidence.',
 sourceSha256=hashlib.sha256(raw).hexdigest(),records=len(events),malformedLines=malformed,completedMeasured=len(completed),
 completedDistinctIdentities=len(stats),completedRecurrentIdentities=sum(v>=2 for v in stats.values()),
 contextCounts={str(k):{'distinct':len(v),'positiveFrames':positive[k]} for k,v in allids.items()},
 oldPolicy=describe(old),proposedPolicy=describe(proposed),
 counterfactualRecurrentFirstOld=describe(old_stress),counterfactualRecurrentFirstProposed=describe(new_stress),
 limitations=['Packet order is proxy for writer completion; incomplete/timeout excluded.','Proposal uses only retained completed instances; no unbounded ledger.','Context families only affect retention diversity, not category.'])
pathlib.Path(a.out).write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
