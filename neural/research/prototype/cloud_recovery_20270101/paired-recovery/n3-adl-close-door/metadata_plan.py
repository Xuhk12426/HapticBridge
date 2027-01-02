"""Freeze train-only inspection rows from IDs/timestamps, before decoding any audio/sensor array."""
from pathlib import Path
import sys,json,hashlib,collections
D=Path(__file__).resolve().parent;sys.path.insert(0,str(D.parent/'n3-adl-place-plate/deps'));import h5py,numpy as np
H=lambda x:hashlib.sha256(x).hexdigest()
def obj(o):return (json.dumps(o,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
r=json.loads((D/'acquisition.private.json').read_bytes());assert r['actual_md5']==r['publisher_md5']=='05a9ed2281c3570c81ba053c0118d552'
columns=('timestamp','trial','participant','vibration_sample_rate');by={};schemas={};files={}
for i in range(1,6):
 p=D/f'04_close-door_multisensor-{i}.hdf5';h=H(p.read_bytes());assert h==next(x['sha256'] for x in r['members'] if x['path'].endswith(p.name));files[i]=h
 with h5py.File(p,'r') as f:
  schema={k:{'dtype':str(f[k].dtype),'shape':list(f[k].shape)} for k in f.keys() if isinstance(f[k],h5py.Dataset)};schemas[i]=schema;print(i,schema,flush=True)
  assert set(columns+('audio','vibration-x','vibration-y','vibration-z'))<=set(schema)
  m={k:np.array(f[k]).reshape(-1) for k in columns};assert len(set(map(len,m.values())))==1
  rows={}
  for j in range(len(m['trial'])):
   row=dict(row_index=j,trial=int(m['trial'][j]),participant=int(m['participant'][j]),timestamp=float(m['timestamp'][j]),vibration_sample_rate=float(m['vibration_sample_rate'][j]));assert row['trial'] not in rows and np.isfinite(row['timestamp']) and 1075<=row['vibration_sample_rate']<=1095;rows[row['trial']]=row
  by[i]=rows
assert all(set(x)==set(by[1]) for x in by.values())
for t,row in by[1].items():assert all(x[t]['participant']==row['participant'] for x in by.values())
groups=collections.defaultdict(list)
for t,row in by[1].items():groups[row['participant']].append(t)
participants=sorted(groups,key=lambda x:H(('HB-N3-ADL-subject-split|'+str(x)).encode())); assert len(participants)>=3
# Reserve 2 subjects each validation/test (not opened); select exactly first three training subjects, two trials each by fixed metadata hash. Same five sensor IDs belong to one trial and are never independent sources.
prior_path=D.parent/'n3-adl-place-plate/plan.private.json'; prior=json.loads(prior_path.read_bytes());assert H(prior_path.read_bytes())=='11735776b5c5266115e65ff836b5d353c5da23e474a73375b9d57370400c64c8'
prior_roles={int(p):role for role,ids in prior['participant_splits'].items() for p in ids};assert len(prior_roles)==sum(map(len,prior['participant_splits'].values()))
roles=dict(prior_roles)
for subject in participants:
 if subject not in roles:roles[subject]=('train','train','train','validation','test')[int(H(('HB-N3-ADL-new-subject|'+str(subject)).encode())[:16],16)%5]
splits={role:sorted(p for p in participants if roles[p]==role) for role in ('train','validation','test')};assert len(splits['train'])>=3;chosen=[]
for subject in sorted(splits['train'],key=lambda x:H(('HB-N3-ADL-close-door|'+str(x)).encode()))[:3]:
 for trial in sorted(groups[subject],key=lambda x:H(('HB-N3-ADL-trial|'+str(x)).encode()))[:2]:
  chosen.append(dict(subject=subject,trial=trial,sensors=[dict(sensor=i,**by[i][trial]) for i in range(1,6)]))
plan=dict(scope='Close-door only, metadata-only freeze. 3 train participant groups x 2 trials x 5 correlated sensors; no val/test waveform reading, no new split changes after signal; no independent room/mechanism claim.',license=r['license'],publisher_doi=r['doi'],archive_sha256=r['sha256'],member_sha256=files,schemas=schemas,participant_splits=splits,global_participant_roles=roles,previous_plan_sha256=H(prior_path.read_bytes()),participant_trial_counts={str(x):len(groups[x]) for x in participants},unique_trials=len(by[1]),total_sensor_rows=sum(map(len,by.values())),chosen=chosen,metrics='Native 16kHz PCM16 retained, 48kHz resample without boost/clipping; trim complete 240-sample hops. Exact continuous reference/observe-render parity. Coarse correspondence on source and 3-axis acceleration windows of 100/250ms, not waveform/sensor absolute magnitude matching. Independent event peak times descriptive, no inferred delay correction. Fixed ±100ms sensitivity (do not shift data for improvement). Actual native 5ms renderer support, quiet -70..-35dBFS, strict threshold max(1,.05*max side RMS). Mic source may have vibration contamination; separate sensors, no target selected by observed fit.')
p=D/'plan.private.json';p.write_bytes(obj(plan));p.chmod(0o600);print('plan sha',H(p.read_bytes()),'participants',len(participants),'trials',len(by[1]),'selected',len(chosen),flush=True)
