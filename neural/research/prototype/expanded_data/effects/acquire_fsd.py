#!/usr/bin/env python3
"""Selective pinned-original-WAV acquisition. Phase 1 uses first recording per source family plus full dev."""
import concurrent.futures,hashlib,json,pathlib,threading,urllib.request,urllib.error,wave,os,collections
ROOT=pathlib.Path(__file__).resolve().parent
plan=json.load(open(ROOT/'fsd_plan.json'))['records']; families=set(); selected=[]
for r in plan:
 if r['split']=='dev' or r['family'] not in families:
  selected.append(r);families.add(r['family'])
# No artificially tiny subset: use all eligible uploader families once, all 117 independent development recordings.
# Remaining same-uploader clips preserved in metadata for a later phase, after actual learning/convergence assessment.
print('phase1 records',len(selected),'families',len(families),'bytes',sum(r['provenance']['publisher_bytes'] for r in selected),flush=True)
stop=threading.Event()
def acquire(r):
 p=pathlib.Path(r['path']);v=r['provenance'];p.parent.mkdir(parents=True,exist_ok=True)
 if stop.is_set() and not p.is_file():return None,{'id':r['id'],'error':'host rate limit; no request'}
 try:
  if p.is_file():b=p.read_bytes()
  else:
   req=urllib.request.Request(v['source_url'],headers={'User-Agent':'HapticBridge research (metadata-selected nonmusic verification)'})
   with urllib.request.urlopen(req,timeout=45) as f:
    expected=v['publisher_bytes']; b=f.read(expected+1)
   if len(b)!=expected or hashlib.sha256(b).hexdigest()!=r['sha256']:raise ValueError('publisher byte/SHA mismatch')
   tmp=p.with_suffix('.partial');tmp.write_bytes(b); tmp.replace(p)
  if len(b)!=v['publisher_bytes'] or hashlib.sha256(b).hexdigest()!=r['sha256']:raise ValueError('cached publisher byte/SHA mismatch')
  with wave.open(str(p),'rb') as w:
   n=w.getnframes();c=w.getnchannels();sr=w.getframerate();fmt=w.getsampwidth()
   if n<=0 or c not in (1,2) or sr!=44100 or fmt!=2:raise ValueError(f'unexpected source format {n} {c} {sr} {fmt}')
   if len(w.readframes(n))!=n*c*fmt:raise ValueError('incomplete decoded PCM')
  out=dict(r,samples=n,channels=c,sample_rate=sr)
  return out,None
 except urllib.error.HTTPError as e:
  if e.code==429:stop.set()
  return None,{'id':r['id'],'error':f'HTTP {e.code}'}
 except Exception as e:return None,{'id':r['id'],'error':str(e)}
records=[];errors=[]
# Publish incrementally under a single atomic rename so trainer can begin a frozen stage while later acquisitions continue.
def save():
 out=ROOT/'fsd_index.json';tmp=out.with_suffix('.partial')
 tmp.write_text(json.dumps({'records':records,'failures':errors,'planned':len(selected),'phase':'one original recording per eligible uploader family + all independent dev'},indent=2));tmp.replace(out)
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
 for i,(r,e) in enumerate(ex.map(acquire,selected),1):
  if r:records.append(r)
  else:errors.append(e)
  if i%20==0 or i==len(selected):
   save();print(i,'actual',len(records),'fail',len(errors),'train families',len({x['family'] for x in records if x['split']=='train'}),'dev families',len({x['family'] for x in records if x['split']=='dev'}),'minutes',sum(x['samples']/x['sample_rate'] for x in records)/60,'errors',errors[-3:],flush=True)
