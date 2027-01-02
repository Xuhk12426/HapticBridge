"""Exact native evidence and measured response, independently of renderer activation."""
import pathlib,sys,json,hashlib,tempfile,subprocess,os,collections
import numpy as np
D=pathlib.Path(__file__).resolve().parent; W=pathlib.Path.cwd()
sys.path.insert(0,str(D.parent/'n3-adl-place-plate/deps')); import h5py
H=lambda b:hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
pp=D/'plan.private.json';plan=json.loads(pp.read_bytes());assert H(pp.read_bytes())=='ebfdaa13f81408da615dedf48b6d24de5a723d186e710bf31e7a76eedf15a5a4'
R=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll'; N=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll';P=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json';DOT=W/'hb-dotnet-10.0.405/dotnet'
pin={k:H(p.read_bytes()) for k,p in [('renderer',R),('n3',N),('profile',P),('core',R.with_name('HapticBridge.Core.dll'))]};assert pin['profile']=='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672' and pin['core']==H(N.with_name('HapticBridge.Core.dll').read_bytes())=='693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb'
reference=json.loads((W/'paired-recovery/n3-unpaired-plan.private.json').read_bytes());assert pin['renderer']==reference['renderer_sha256'] and pin['n3']==reference['bridge_sha256']
def bridge(command,x):
 with tempfile.TemporaryDirectory(dir=D) as tmp:
  a=pathlib.Path(tmp)/'in';b=a.with_name('out');a.write_bytes(x.tobytes())
  subprocess.run([str(DOT),str(R if command=='reference' else N),command,str(a),str(b),str(P)],check=True,stdout=subprocess.DEVNULL,timeout=120)
  raw=b.read_bytes()
 if command=='--continuous-observe':
  e=np.frombuffer(raw,'<f8').reshape(-1,128);assert e.shape==(len(x)//240,128) and np.isfinite(e).all();return e
 out=np.frombuffer(raw,'<i2').reshape(-1,2);assert len(out)==(len(x) if command=='reference' else len(x)*240);return out
def physical(v,sr,t,width=.25):
 lo,hi=round(t*sr),round((t+width)*sr);assert lo>=0 and hi<=len(v);x=v[lo:hi].astype(np.float64);x-=x.mean(axis=0)
 w=np.hanning(len(x));z=np.abs(np.fft.rfft(x*w[:,None],axis=0))**2
 # Parseval one-sided weighted mean square, across three axes.
 p=z.sum(1)*2/(len(x)*np.sum(w*w)*3);f=np.fft.rfftfreq(len(x),1/sr)
 band=np.array([p[(f>=l)&(f<h)].sum() for l,h in [(20,80),(80,150),(150,240)]])
 return band
A={'place-plate':'13_place-plate','close-door':'04_close-door'};files={}
for a,prefix in A.items():
 for i in range(1,6):
  p=D.parent/f'n3-adl-{a}'/f'{prefix}_multisensor-{i}.hdf5';assert H(p.read_bytes())==plan['member_sha256'][a][str(i)];files[(a,i)]=h5py.File(p,'r')
E=D/'evidence';E.mkdir(mode=0o700,exist_ok=True);receipts=[]
for g in plan['chosen']:
 a=g['activity'];split=g['split']
 for r in g['rows']:
  i=r['sensor'];j=r['row_index'];k=H(canon([g['activity'],g['participant'],g['trial'],i]));dest=E/(k+'.npz');recp=E/(k+'.json')
  if recp.exists():
   rec=json.loads(recp.read_bytes());assert rec['key']==k and (rec['status']!='verified' or H(dest.read_bytes())==rec['npz_sha256']);receipts.append(rec);continue
  f=files[a,i];assert int(f['trial'][j])==g['trial'] and int(f['participant'][j])==g['participant']
  audio=np.asarray(f['audio'][j]);sensor=np.stack([np.asarray(f['vibration-'+q][j]) for q in 'xyz'],axis=1);sr=r['sample_rate'];assert audio.dtype==np.int16 and sensor.dtype==np.int16
  rec=dict(key=k,activity=a,split=split,participant=g['participant'],trial=g['trial'],sensor=i,sample_rate=sr,audio_sha256=H(audio.tobytes()),sensor_sha256=H(sensor.tobytes()),audio_frames=len(audio),sensor_frames=len(sensor),duration_difference=len(audio)/16000-len(sensor)/sr,renderer=pin)
  full=lambda x:bool(np.any((x==-32768)|(x==32767)))
  if full(audio) or full(sensor):
   rec.update(status='native_fullscale')
  elif abs(rec['duration_difference'])>.1:
   rec.update(status='duration_mismatch_over_100ms')
  else:
   b=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-f','s16le','-ar','16000','-ac','1','-i','pipe:0','-ar','48000','-c:a','pcm_f32le','-f','f32le','pipe:1'],input=audio.tobytes());x=np.frombuffer(b,'<f4')
   if x.min()<-1 or x.max()>32767/32768:rec.update(status='native_resample_overrange')
   else:
    x=x[:len(x)//240*240];pcm=np.repeat(np.rint(x*32768).astype('<i2')[:,None],2,axis=1); ev=bridge('--continuous-observe',pcm);ref=bridge('reference',pcm);identity=bridge('--continuous-render',ev);assert np.array_equal(ref,identity)
    native=np.sqrt(np.mean((pcm[:,0].astype(np.float64).reshape(-1,240)/32768)**2,axis=1))
    digital=np.sqrt(np.mean((ref.astype(np.float64).reshape(-1,240,2)/32768)**2,axis=(1,2)))
    # End-aligned 50-hop/250ms windows. A 100 ms guard on both sides keeps all sensor offsets in range.
    ends=np.arange(70,min(len(ev),int(np.floor((len(sensor)/sr-.1)*200)))+1,50,dtype=np.int64)
    v=sensor.astype(np.float64)*(2.5/32768)
    bands=np.asarray([[physical(v,sr,(e-50)/200+off) for off in (-.1,-.05,0,.05,.1)] for e in ends])
    if len(ends)<2:rec.update(status='insufficient_windows')
    else:
     with dest.open('wb') as o:np.savez(o,evidence=ev.astype('<f4'),ends=ends,bands=bands,native=native,digital=digital)
     dest.chmod(0o600)
     rec.update(status='verified',npz_sha256=H(dest.read_bytes()),identity=True,evidence_sha256=H(ev.tobytes()),ref_sha256=H(ref.tobytes()),pcm_sha256=H(pcm.tobytes()),windows=len(ends),frames=len(ev))
  recp.write_bytes(canon(rec));recp.chmod(0o600);receipts.append(rec);print(len(receipts),a,split,i,rec['status'],rec.get('windows',0),flush=True)
for f in files.values():f.close()
summary=dict(plan_sha256=H(pp.read_bytes()),renderer=pin,counts={str(k):int(v) for k,v in collections.Counter((r['split'],r['status']) for r in receipts).items()},verified_windows=sum(r.get('windows',0) for r in receipts),receipt_sha256=H(canon(receipts)))
(D/'extraction-summary.json').write_bytes(canon(summary));print(summary,flush=True)
