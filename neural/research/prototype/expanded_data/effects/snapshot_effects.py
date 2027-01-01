#!/usr/bin/env python3
"""Build a named, immutable actual-media snapshot from independent acquisition lanes."""
import argparse,collections,hashlib,json,pathlib,wave
ROOT=pathlib.Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('--require-complete-dev',action='store_true');p.add_argument('--min-fsd-train-families',type=int,default=0);a=p.parse_args()
if a.output.exists():raise FileExistsError(a.output)
records={};errors=[]
for name in ('meta_index.json','fsd_index.json','fsd_dev_index.json','dnr_fx_index.json'):
 i=ROOT/name
 if not i.is_file():continue
 d=json.loads(i.read_bytes());errors.extend(d.get('failures',[]))
 for r in d['records']:
  old=records.get(r['id'])
  if old is not None:assert old==r,(r['id'],old,r)
  records[r['id']]=r
# Re-scan completed atomically renamed original files because a slow HTTP transfer
# can delay the ordered downloader's summary despite later completed requests.
for r in json.loads((ROOT/'fsd_plan.json').read_bytes())['records']:
 q=pathlib.Path(r['path'])
 if r['id'] in records or not q.is_file():continue
 if q.stat().st_size!=r['provenance']['publisher_bytes'] or hashlib.sha256(q.read_bytes()).hexdigest()!=r['sha256']:continue
 with wave.open(str(q),'rb') as w:
  n,c,sr,fmt=w.getnframes(),w.getnchannels(),w.getframerate(),w.getsampwidth()
  if n<=0 or c not in (1,2) or sr!=44100 or fmt!=2 or len(w.readframes(n))!=n*c*fmt:continue
 records[r['id']]=dict(r,samples=n,channels=c,sample_rate=sr)
record_list=sorted(records.values(),key=lambda r:(r['split'],r['family'],r['id']))
families=collections.defaultdict(set);stats=collections.defaultdict(lambda:{'records':0,'seconds':0.,'families':set(),'native_stereo':0,'source_ids':set(),'categories':collections.Counter()})
source_splits=collections.defaultdict(set)
for r in record_list:
 q=pathlib.Path(r['path'])
 assert hashlib.sha256(q.read_bytes()).hexdigest()==r['sha256'],r['id']
 with wave.open(str(q),'rb') as w:
  assert (w.getnframes(),w.getnchannels(),w.getframerate())==(r['samples'],r['channels'],r['sample_rate']),r['id']
 f=r['family'];s=r['split'];families[f].add(s)
 prov=r['provenance'];source=prov.get('original_freesound_id',r['id']);source_splits[str(source)].add(s)
 kind='dnr-fx' if r['id'].startswith('dnr-fx-') else r['id'].split(':')[0]
 if kind=='meta-oculus':
  r['category']={'02':'footstep_movement_and_impact','03':'water_environment','04':'tools_appliance','07':'mechanical_controls','09':'engine_transport','10':'interaction_material'}[prov['original_name'][:2]]
 if kind=='dnr-fx':
  # Released stem transformation adds dataset attribution/share-alike context.
  prov['derived_dataset_license']='CC-BY-SA-4.0'
  prov['derived_dataset_attribution']='Divide and Remaster v3 authors, official release https://github.com/kwatcharasupat/divide-and-remaster-v3/tree/main/dnr-v3'
 v=stats[(s,kind)];v['records']+=1;v['seconds']+=r['samples']/r['sample_rate'];v['families'].add(f);v['native_stereo']+=r['channels']==2;v['source_ids'].add(str(source));v['categories'][r.get('category','publisher_named_effect')]+=1
assert all(len(v)==1 for v in families.values()),'family split collision'
assert all(len(v)==1 for v in source_splits.values()),'recording split collision'
dev_expected={r['id'] for r in json.loads((ROOT/'fsd_plan.json').read_bytes())['records'] if r['split']=='dev'}
dev_actual={r['id'] for r in record_list if r['split']=='dev' and r['id'].startswith('fsd:')}
fsd_train_families={r['family'] for r in record_list if r['split']=='train' and r['id'].startswith('fsd:')}
if a.require_complete_dev:assert dev_actual==dev_expected,(len(dev_actual),len(dev_expected))
assert len(fsd_train_families)>=a.min_fsd_train_families,len(fsd_train_families)
receipt={'records':len(record_list),'family_keys_including_meta_variant_groups':len(families),'train_independent_fsd_uploader_families_including_dnr':len({r['family'] for r in record_list if r['split']=='train' and r['family'].startswith('fsd-uploader:')}),'dev_independent_fsd_uploader_families':len({r['family'] for r in record_list if r['split']=='dev' and r['family'].startswith('fsd-uploader:')}),'dev_complete':len(dev_actual)==len(dev_expected),'dev_actual':len(dev_actual),'dev_planned':len(dev_expected),'fsd_train_families':len(fsd_train_families),'unique_source_identities':len(source_splits),'total_seconds':sum(r['samples']/r['sample_rate'] for r in record_list),'stats':{':'.join(k):dict(v,families=len(v['families']),source_ids=len(v['source_ids'])) for k,v in stats.items()}}
a.output.write_text(json.dumps({'records':record_list,'receipt':receipt},indent=2))
print(json.dumps(receipt,indent=2));print('index sha256',hashlib.sha256(a.output.read_bytes()).hexdigest())
