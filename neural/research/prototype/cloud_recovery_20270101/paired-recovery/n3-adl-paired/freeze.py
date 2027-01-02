"""Pre-waveform internal train/development subpartition of existing publisher TRAIN group only."""
import pathlib,sys,json,hashlib,collections
D=pathlib.Path(__file__).resolve().parent; W=D.parent
sys.path.insert(0,str(W/'n3-adl-place-plate/deps'))
import h5py,numpy as np
H=lambda b:hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
out=D/'plan.private.json'
assert not out.exists()
dirs={'place-plate':'13_place-plate','close-door':'04_close-door'}
sources={k:json.loads((W/f'n3-adl-{k}'/'plan.private.json').read_bytes()) for k in dirs}
roles={int(k):v for k,v in sources['close-door']['global_participant_roles'].items()}
assert all(roles[p]==r for s in sources.values() for r,ps in s['participant_splits'].items() for p in ps)
# Fresh internal development within global TRAIN, never subjects included in prior probe.
prior={r['subject'] for s in sources.values() for r in s['chosen']}
eligible={p for p,r in roles.items() if r=='train'}
dev=eligible-prior;train=eligible-dev
assert len(dev)==3 and len(train)==5
chosen=[]
for act,name in dirs.items():
 s=sources[act]; pdir=W/f'n3-adl-{act}'; by={}
 for i in range(1,6):
  p=pdir/f'{name}_multisensor-{i}.hdf5'
  assert H(p.read_bytes())==s['member_sha256'][str(i)]
  with h5py.File(p,'r') as f:
   meta={k:np.asarray(f[k]).reshape(-1) for k in ('trial','participant','timestamp','vibration_sample_rate')}
   by[i]={int(t):dict(row_index=j,trial=int(t),participant=int(meta['participant'][j]),timestamp=float(meta['timestamp'][j]),sample_rate=float(meta['vibration_sample_rate'][j])) for j,t in enumerate(meta['trial'])}
 assert all(set(v)==set(by[1]) for v in by.values())
 for subj in s['participant_splits']['train']:
  split='development' if subj in dev else 'fit'
  ts=[t for t,row in by[1].items() if row['participant']==subj]
  n=4 if split=='fit' else 3
  for t in sorted(ts,key=lambda x:H(f'HB-N3-ADL-paired-20270101|{act}|{x}'.encode()))[:n]:
   chosen.append(dict(activity=act,participant=subj,trial=t,split=split,rows=[dict(sensor=i,**by[i][t]) for i in range(1,6)]))
p=dict(scope='Commercial-compatible CC BY ADL scratch training-only internal dev; no official val/test waveform reads; 2 mechanisms; 1 room; 5 sensor captures correlated within trial; no device-amplitude calibration. Fit subjects chosen from prior train-only native support probe; internal dev is entire globally train subjects not present in those probes. All trial rows chosen by prospective metadata hash before waveform reads.',fit_subjects=sorted(train),development_subjects=sorted(dev),official_roles=roles,source_plan_hashes={k:H((W/f'n3-adl-{k}'/'plan.private.json').read_bytes()) for k in dirs},member_sha256={k:s['member_sha256'] for k,s in sources.items()},chosen=chosen,target='250ms coarse nonoverlap audio/sensor windows; ±100ms uncertainty envelope. Sensor AC bandpower 20–240Hz in nominal g; shape components [20,80),[80,150),[150,240); floor train sensor-specific per-trial q20 log-RMS medians + dispersion. Low-confidence floor-only inactive proxy, no isolated contact-off truth in ADL; positive min across offsets above high threshold, low-response max below low; ambiguity not target. No physical-positive decision from renderer activity. Actual renderer identity/reference hashed. No arbitrary audio gain.',seeds=[2027010154],updates=400,checkpoints=[0,100,200,400])
out.write_bytes(canon(p));out.chmod(0o600)
print('plan hash',H(out.read_bytes()),'fit',sorted(train),'dev',sorted(dev),collections.Counter((x['split'],x['activity']) for x in chosen), 'rows',len(chosen)*5)
