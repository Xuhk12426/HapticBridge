#!/usr/bin/env python3
"""Metadata-selected nonmusic Oculus Audio Pack training only; no mixed archive."""
import collections,concurrent.futures,hashlib,json,pathlib,re,subprocess,urllib.request,wave
ROOT=pathlib.Path(__file__).resolve().parent
M=ROOT/'meta'; RAW=ROOT/'raw'/'meta'; BANK=ROOT/'bank'/'meta'
RAW.mkdir(parents=True,exist_ok=True);BANK.mkdir(parents=True,exist_ok=True)
REV=(M/'meta-revision.txt').read_text().strip()
manifest=json.loads((M/'meta-manifest.json').read_bytes()); T=json.loads((M/'meta-tree.json').read_bytes())
assert T['sha']==REV and not T['truncated'] and manifest['license']=='CC-BY-4.0'
tree={i['path']:i for i in T['tree'] if i['type']=='blob'}
assert len(tree)>0
base='corpora/oculus-audio-pack/'
for filename in ('manifest.json','README.md','LICENSE','ATTRIBUTION.md'):
 b=(M/f'meta-{filename}').read_bytes(); e=tree[base+filename]
 assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==e['sha'],filename
attribution=manifest['attribution']
exclude=re.compile(r'music|(^|_)sting|mag(ic|spel)|^UI|^MUSC|^VOX|^CRWD|^TOON|_city|_farm_generic|construction_site|restaurant',re.I)
plan=[]
for row in manifest['samples']:
 name=row['file']; original=row['original_name']; prefix=original[:2]
 if prefix not in {'02','03','04','07','09','10'} or exclude.search(name) or exclude.search(original):continue
 # Exclude incidental-music urban/farm/construction crowd settings; closed foley, named nature effects, machinery and car recordings remain.
 p=base+'ogg/'+pathlib.Path(name).with_suffix('.ogg').name;e=tree[p]
 assert e['size']>0
 family=re.sub(r'_(?:OS|LOOP)_\d+$','',pathlib.Path(name).stem)
 # All takes from an obvious source object/session conservatively grouped. All Meta files are train only;
 # shared creator provenance means no Meta recording can count as independent development evidence.
 family=re.sub(r'(Walk|Run|Land|Open|Close|Start|Off|On|High|Slow|Knob|Lock|Knock|Harder|Hardest|Regular)$','',family)
 plan.append(dict(id='meta-oculus:'+pathlib.Path(name).stem,role='effects',family='meta-oculus:'+family,split='train',
  path=str(BANK/pathlib.Path(name).name),rights=manifest['license'],provenance={'collection':'Oculus Audio Pack 01','creator':'Oculus VR, LLC','attribution':attribution,
  'uploader_family':'meta-oculus-2015','revision':REV,'original_name':original,'git_path':p,'git_blob':e['sha'],'publisher_bytes':e['size'],
  'source_url':f'https://raw.githubusercontent.com/facebookincubator/Meta-open-sound/{REV}/{p}'},nominal=row))
(ROOT/'meta_plan.json').write_text(json.dumps(plan,indent=2))
print('planned',len(plan),'families',len(set(r['family'] for r in plan)),'publisher bytes',sum(r['provenance']['publisher_bytes'] for r in plan),flush=True)
def acquire(r):
 try:
  pv=r['provenance']; raw=RAW/pathlib.Path(pv['git_path']).name
  if raw.exists(): b=raw.read_bytes()
  else:
   req=urllib.request.Request(pv['source_url'],headers={'User-Agent':'HapticBridge research (metadata-selected nonmusic verification)'})
   with urllib.request.urlopen(req,timeout=45) as f:
    if int(f.headers.get('content-length',pv['publisher_bytes']))!=pv['publisher_bytes']:raise ValueError('content-length mismatch')
    b=f.read(pv['publisher_bytes']+1)
   if len(b)!=pv['publisher_bytes'] or hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()!=pv['git_blob']:raise ValueError('publisher blob mismatch')
   raw.write_bytes(b)
  if len(b)!=pv['publisher_bytes'] or hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()!=pv['git_blob']:raise ValueError('cached blob mismatch')
  dst=pathlib.Path(r['path'])
  # Ogg preview is already lossily encoded; preserve raw verified asset and explicitly identify decoded PCM derivative.
  if not dst.exists():
   tmp=dst.with_suffix('.partial.wav')
   subprocess.run(['ffmpeg','-v','error','-nostdin','-i',str(raw),'-c:a','pcm_s16le','-f','wav',str(tmp),'-y'],check=True,timeout=45)
   tmp.replace(dst)
  with wave.open(str(dst),'rb') as w: n=w.getnframes(); c=w.getnchannels(); sr=w.getframerate(); assert w.getsampwidth()==2
  assert c==r['nominal']['channels'] and sr==r['nominal']['sample_rate'] and n>0
  out={k:v for k,v in r.items() if k!='nominal'}
  out.update(sha256=hashlib.sha256(dst.read_bytes()).hexdigest(),sample_rate=sr,samples=n,channels=c)
  out['provenance'].update(source_sha256=hashlib.sha256(b).hexdigest(),source_format='publisher OGG preview',transform='ffmpeg PCM16 WAV, native channels/rate')
  return out,None
 except Exception as e:return None,{'id':r['id'],'error':str(e)}
records=[];errors=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
 for i,(r,e) in enumerate(ex.map(acquire,plan),1):
  if r:records.append(r)
  else:errors.append(e)
  if i%20==0 or i==len(plan):
   (ROOT/'meta_index.json').write_text(json.dumps({'records':records,'failures':errors},indent=2));print(i,len(records),len(errors),flush=True)
print('actual',len(records),'families',len({r['family'] for r in records}),'minutes',sum(r['samples']/r['sample_rate'] for r in records)/60,'native_stereo',sum(r['channels']==2 for r in records),'errors',errors[:5],flush=True)
