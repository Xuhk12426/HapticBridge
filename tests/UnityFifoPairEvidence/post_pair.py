#!/usr/bin/env python3
"""Read-only aggregate final matched FIFO diagnostics, no raw data export.
Production packet decoding is independently performed by the C# evidence reader.
"""
import pathlib,json,re,hashlib,sys,collections
base=pathlib.Path.cwd();out={};sets={}
for mode in ('ordinary','spsc'):
 run=base/f'hb-fifo-{mode}-run'; stock=base/f'hb-unity-stock/dfu-fifo-{mode}-private'; scope=json.loads((run/'scope.json').read_text()); assert scope['Mode']==mode and scope['NoRawCapture'] is True
 assert (run/'game-exit').read_text().strip()=='0' and not (run/'enable').exists() and not (run/'isolated-pcm').exists()
 before=json.loads((base/f'hb-unity-stock-downloads/fifo-{mode}-before.json').read_text()); changed=[]
 for path,digest in before.items():
  p=stock/path
  if not p.is_file() or hashlib.file_digest(p.open('rb'),'sha256').hexdigest()!=digest:changed.append(path)
 assert not changed, f'Immutable inventory changed: {changed}'
 checks=(run/'original-after-check.txt').read_text().splitlines();assert len(checks)==2 and all(x.endswith(': OK') for x in checks)
 rows=[line for line in (run/'game.log').read_text(errors='replace').splitlines() if 'producer loss:' in line]; assert len(rows)==1, 'Expected one final direct run writer diagnostic'
 line=rows[0]; counters=dict(re.findall(r'([A-Za-z][A-Za-z0-9.]*)=([A-Za-z0-9-]+)',line)); assert counters['settled']=='True' and counters['failed']=='False'; counters={k:int(v) if v.isdigit() else v for k,v in counters.items()}
 for key in ('attemptedRecords','acceptedRecords','unavailableAdmissions','wrongPublisherCalls','wrongThreadShotCallbacks','recoveredStarts','total'):assert key in counters
 assert counters['acceptedRecords']<=counters['attemptedRecords']; admission_reason=('GateUnavailable','QueueCapacity','TerminalMailboxCapacity','UnavailableRace'); writer_reason=('WriterAge','WriterOrphan','WriterAbandoned')
 dropped_admission=sum(v for k,v in counters.items() if k.split('.')[0] in admission_reason); dropped_writer=sum(v for k,v in counters.items() if k.split('.')[0] in writer_reason)
 assert counters['total']==dropped_admission+dropped_writer, 'Drop matrix mismatch'
 assert counters['attemptedRecords']-counters['acceptedRecords']==dropped_admission+counters['unavailableAdmissions'],'Queue admission accounting mismatch'
 # This is intentionally wire-level provisional only, not the actual production parser.
 feed=run/(scope['Launch']+'.jsonl'); b=feed.read_bytes(); assert len(b)<=8000000 and b.endswith(b'\n'); ids=set();life={};orphans=0;positive=0;positioned=0;seq=0; epochs=0
 for line in b.splitlines():
  j=json.loads(line)
  if 'HapticBridgeEpoch' in j:epochs+=1;continue
  assert not any(k in j for k in ('Pcm','Audio','Samples','Nonce')) and j['Category']=='Unknown'; assert j['Sequence']==seq+1;seq+=1
  key=(j['Id'],j['Instance']); ids.add(j['Id']); phase=j['Phase']; s=life.get(key)
  if phase=='Start':
   if not s:life[key]=s={'closed':False,'positive':0}
   elif s['closed']:orphans+=1
  elif not s or s['closed']:orphans+=1;continue
  if j.get('Level',0)>0 and j.get('Spectrum') is not None and phase!='Stop':positive+=1;s['positive']+=1;positioned+=int('Source' in j)
  if phase=='Stop':s['closed']=True
 assert epochs==1, 'Rolling epochs cannot be compared as complete session'
 sets[mode]=ids;out[mode]={'scope':scope['Fingerprint'],'stockFilesVerified':len(before),'feedBytes':len(b),'feedSha256':hashlib.sha256(b).hexdigest(),'counters':counters,'admissionDrops':dropped_admission,'writerDrops':dropped_writer,'admissionFraction':counters['acceptedRecords']/max(1,counters['attemptedRecords']),'wireProvisional':{'records':seq,'positive':positive,'positioned':positioned,'stableIds':len(ids),'instances':len(life),'closed':sum(s['closed'] for s in life.values()),'closedPositive':sum(s['closed'] and s['positive']>0 for s in life.values()),'orphans':orphans},'planSha256':hashlib.sha256((run/'pair-plan.json').read_bytes()).hexdigest()}
assert out['ordinary']['planSha256']==out['spsc']['planSha256']
out['stableOverlapProvisional']={'intersection':len(sets['ordinary']&sets['spsc']),'ordinaryOnly':len(sets['ordinary']-sets['spsc']),'spscOnly':len(sets['spsc']-sets['ordinary'])}
print(json.dumps(out,indent=2,sort_keys=True))
