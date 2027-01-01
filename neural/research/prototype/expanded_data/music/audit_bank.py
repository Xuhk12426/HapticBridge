import json,pathlib,subprocess,collections,hashlib,os
P=pathlib.Path
r=[]
prior={}
if P("music-bank-audited.json").exists():
 prior={x["id"]:x for x in json.load(open("music-bank-audited.json"))["records"]}
for p in sorted(P('records').glob('*.json')):
 x=json.loads(p.read_text()); b=P(x['path']).read_bytes()
 assert hashlib.sha256(b).hexdigest()==x['sha256']
 if x['id'] in prior and x['sha256']==prior[x['id']]['sha256']:
  r.append(prior[x['id']]);continue
 # Re-decode exact verified bytes, fail on corruption. This is not a source
 # selection by acoustic performance and uses no labels or model scoring.
 q=subprocess.run(['ffmpeg','-v','error','-xerror','-threads','1','-i','pipe:0','-map','0:a:0','-f','f32le','pipe:1'],input=b,capture_output=True)
 if q.returncode or q.stderr or len(q.stdout)!=x['samples']*x['channels']*4:
  print('QUARANTINE',x['id'],q.returncode,q.stderr[:300],len(q.stdout),x['samples']*x['channels']*4,flush=True);continue
 x['provenance']['decode_audit']='ffmpeg -xerror, exact publisher bytes, seekless decode geometry matches'
 if x['id'].startswith('jukebox'):x['provenance']['stereo_note']='Historical mono original transfer; two channel MP3 container is not independently verified native stereo'
 r.append(x)
p=P('music-bank-audited.json')
p.write_text(json.dumps({'records':r},ensure_ascii=False,indent=2));os.chmod(p,0o600)
for split in ('train','dev'):
 rr=[x for x in r if x['split']==split];sets=[]
 for x in rr:
  s=set(x['families'])
  for a in sets.copy():
   if s&a:s|=a;sets.remove(a)
  sets.append(s)
 print(split,len(rr),sum(x['samples']/x['sample_rate'] for x in rr),len({x['family'] for x in rr}),len(sets))
