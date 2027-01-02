"""ADL train-only native renderer and coarse acceleration support. No target shifting, clipping, gain, fitting, or hardware claim."""
import json,hashlib,pathlib,sys,subprocess,tempfile,os,collections
D=pathlib.Path(__file__).resolve().parent;W=pathlib.Path.cwd();sys.path.insert(0,str(D.parent/'n3-adl-place-plate/deps'));import h5py,numpy as np
from scipy.stats import spearmanr
H=lambda b:hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
planpath=D/'plan.private.json';plan=json.loads(planpath.read_bytes());assert len(plan['chosen'])==6 and len({x['subject'] for x in plan['chosen']})==3
assert not ({x['subject'] for x in plan['chosen']} & set(plan['participant_splits']['validation']+plan['participant_splits']['test']))
RENDER=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll';N3=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll';PROFILE=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json';DOTNET=W/'hb-dotnet-10.0.405/dotnet';PIN={'reference':H(RENDER.read_bytes()),'bridge':H(N3.read_bytes()),'profile':H(PROFILE.read_bytes()),'core':H(RENDER.with_name('HapticBridge.Core.dll').read_bytes())};refplan=json.loads((W/'paired-recovery/n3-unpaired-plan.private.json').read_bytes());assert PIN['reference']==refplan['renderer_sha256'] and PIN['bridge']==refplan['bridge_sha256'] and PIN['profile']=='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672' and PIN['core']==H(N3.with_name('HapticBridge.Core.dll').read_bytes())=='693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb'
def bridge(command,x):
 with tempfile.TemporaryDirectory(dir=D) as tmp:
  p=pathlib.Path(tmp);a=p/'in';b=p/'out';a.write_bytes(x.tobytes());subprocess.run([str(DOTNET),str(RENDER if command=='reference' else N3),command,str(a),str(b),str(PROFILE)],check=True,stdout=subprocess.DEVNULL,timeout=120);raw=b.read_bytes()
 if command=='--continuous-observe':
  e=np.frombuffer(raw,'<f8').reshape(-1,128);assert e.shape==(len(x)//240,128) and np.isfinite(e).all();return e
 out=np.frombuffer(raw,'<i2').reshape(-1,2);assert out.shape==((len(x) if command=='reference' else len(x)*240),2);return out

def correlation(a,b):
 if len(a)!=len(b) or len(a)<4 or np.ptp(a)==0 or np.ptp(b)==0:return None
 v=float(spearmanr(a,b).statistic);return v if np.isfinite(v) else None

def rms_windows(a,sr,starts,width,demean=False):
 z=[]
 for t in starts:
  lo=round(t*sr);hi=round((t+width)*sr)
  if lo<0 or hi>len(a) or hi-lo<4:return None
  x=a[lo:hi].astype(np.float64)
  if demean:x=x-x.mean(axis=0,keepdims=True)
  z.append(np.sqrt(np.mean(x*x)))
 return np.array(z)
def spectral_shape(a,sr):
 # Whole-source relative spectrum, no exact temporal alignment required.
 x=a.astype(np.float64).reshape(len(a),-1);x-=x.mean(axis=0,keepdims=True);z=(np.abs(np.fft.rfft(x*np.hanning(len(x))[:,None],axis=0))**2).sum(1);f=np.fft.rfftfreq(len(x),1/sr);p=np.asarray([z[(f>=l)&(f<h)].sum() for l,h in ((20,80),(80,200),(200,240))]);total=z[(f>=20)&(f<min(4000,sr/2))].sum();return {'shape':(p/p.sum()).tolist(),'coverage':float(p.sum()/total)} if total>0 and p.sum()>0 else None

def summary_pair(audio,sensor,sr,output=None):
 common=min(len(audio)/16000,len(sensor)/sr,len(output)/48000 if output is not None else 9e99);rows={}
 for width in (.1,.25):
  # Fixed temporal guard margin for ±100ms uncertainty, no target-derived sample shifting.
  starts=np.arange(.1,common-width-.1+1e-10,width);a=rms_windows(audio,16000,starts,width);z=rms_windows(output,48000,starts,width) if output is not None else None
  report={'windows':len(starts),'audio_peak_window_time':float(starts[np.argmax(a)]) if len(starts) else None,'offsets':{}}
  for off in (-.1,0,.1):
   v=rms_windows(sensor,sr,starts+off,width,demean=True);assert v is not None
   report['offsets'][str(off)]={'audio_acceleration_spearman':correlation(a,v),'renderer_acceleration_spearman':correlation(z,v) if z is not None else None,'sensor_peak_window_time':float(starts[np.argmax(v)]+off) if len(v) else None,'sensor_ac_dynamic_quantiles':np.quantile(v,[0,.5,.95,1]).tolist() if len(v) else []}
  rows[str(width)]=report
 return rows

def run(row):
 i=row['sensor'];p=D/f'04_close-door_multisensor-{i}.hdf5';j=row['row_index'];sr=row['vibration_sample_rate'];assert H(p.read_bytes())==plan['member_sha256'][str(i)]
 with h5py.File(p,'r') as f:
  assert int(f['trial'][j])==row['trial'] and int(f['participant'][j])==row['participant'];audio=np.asarray(f['audio'][j]);s=[np.asarray(f['vibration-'+k][j]) for k in 'xyz'];assert audio.dtype==np.int16 and audio.ndim==1 and len(audio)>0 and all(v.dtype==np.int16 and v.ndim==1 and len(v)==len(s[0])>0 for v in s);sensor=np.stack(s,axis=1)
 audio=audio.astype('<i2');sensor=sensor.astype('<i2');a=audio.astype(np.float64)/32768;v=sensor.astype(np.float64)*(2.5/32768) # publisher nominal acquisition range, NOT grip calibration
 rec=dict(sensor=i,trial_hash=H(str(row['trial']).encode()),subject_hash=H(str(row['participant']).encode()),native_audio_sha256=H(audio.tobytes()),native_accel_sha256=H(sensor.tobytes()),audio_frames=len(audio),acceleration_frames=len(sensor),vibration_sample_rate=sr,audio_duration=len(audio)/16000,acceleration_duration=len(sensor)/sr,duration_difference_s=len(audio)/16000-len(sensor)/sr,native_audio_rms=float(np.sqrt(np.mean(a*a))),native_audio_peak=float(np.max(np.abs(a))),native_audio_fullscale=int(((audio==-32768)|(audio==32767)).sum()),sensor_fullscale=int(((sensor==-32768)|(sensor==32767)).sum()),audio_spectrum=spectral_shape(a,16000),sensor_spectrum=spectral_shape(v,sr))
 f32=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-f','s16le','-ar','16000','-ac','1','-i','pipe:0','-ar','48000','-c:a','pcm_f32le','-f','f32le','pipe:1'],input=audio.tobytes());x=np.frombuffer(f32,'<f4');assert len(x)==len(audio)*3 and np.isfinite(x).all();rec['resampled_peak']=float(np.max(np.abs(x)));rec['trim_tail_samples']=len(x)%240
 if x.min()<-1 or x.max()>32767/32768:rec.update(status='invalid_native_PCM16_no_clipping',coarse=summary_pair(a,v,sr));return rec
 x=x[:len(x)//240*240];pcm=np.repeat(np.rint(x*32768).astype('<i2')[:,None],2,axis=1);ev=bridge('--continuous-observe',pcm);ref=bridge('reference',pcm);out=bridge('--continuous-render',ev);assert np.array_equal(ref,out)
 native=np.sqrt(np.mean((pcm[:,0].astype(np.float64).reshape(-1,240)/32768)**2,axis=1));quiet=(native>=10**(-70/20))&(native<=10**(-35/20));dig=np.sqrt(np.mean(ref.astype(np.float64).reshape(-1,240,2)**2,axis=1));active=dig.max(1)>=max(1.,float(dig.max())*.05);rec.update(status='verified',identity_equal=True,reference_sha256=H(ref.tobytes()),evidence_sha256=H(ev.tobytes()),pcm_sha256=H(pcm.tobytes()),total_hops=len(native),reference_nonzero_hops=int((dig.max(1)>0).sum()),reference_threshold_active_hops=int(active.sum()),quiet_native_hops=int(quiet.sum()),quiet_reference_active_hops=int((quiet&active).sum()),native_mono_output_LR_equal=bool(np.array_equal(ref[:,0],ref[:,1])),renderer_spectrum=spectral_shape(ref.astype(np.float64),48000),coarse=summary_pair(a,v,sr,ref.astype(np.float64)))
 return rec

R=D/'receipts';R.mkdir(mode=0o700,exist_ok=True);rows=[]
for item in plan['chosen']:
 for row in item['sensors']:
  rec=run(row);rows.append(rec);p=R/(H(canon(row))+'.json');p.write_bytes(canon(dict(plan_sha256=H(planpath.read_bytes()),renderer=PIN,record=rec)));p.chmod(0o600);print('sensor',rec['sensor'],'status',rec['status'],'duration',round(rec['audio_duration'],2),'rms',round(rec['native_audio_rms'],6),'active',rec.get('reference_threshold_active_hops'),flush=True)
valid=[r for r in rows if r.get('identity_equal')];summary=dict(scope='CC BY4 physical close-door native support, 6 trial group/3 participant/5 sensor captures; same scene/sensor captures not independent; one room, one contact scenario; no training, no calibrated device/sensor target, no silence forced to activate. Publisher shifted audio to correlation when possible, no exact timestamps; coarse ±100ms sensitivity only.',plan_sha256=H(planpath.read_bytes()),runner_sha256=H(pathlib.Path(__file__).read_bytes()),renderer=PIN,counts=dict(bank_trials=plan['unique_trials'],bank_sensor_rows=plan['total_sensor_rows'],bank_participants=sum(map(len,plan['participant_splits'].values())),selected_trial_groups=len(plan['chosen']),selected_subjects=len({x['subject'] for x in plan['chosen']}),selected_sensor_rows=len(rows),valid_PCM16=len(valid),identity_parity=len(valid),renderer_active_sensor_rows=sum(r['reference_threshold_active_hops']>0 for r in valid),renderer_active_trial_groups=len({r['trial_hash'] for r in valid if r['reference_threshold_active_hops']>0}),renderer_active_subject_groups=len({r['subject_hash'] for r in valid if r['reference_threshold_active_hops']>0}),total_renderer_hops=sum(r['total_hops'] for r in valid),nonzero_renderer_hops=sum(r['reference_nonzero_hops'] for r in valid),threshold_active_hops=sum(r['reference_threshold_active_hops'] for r in valid),quiet_native_hops=sum(r['quiet_native_hops'] for r in valid),quiet_renderer_active_hops=sum(r['quiet_reference_active_hops'] for r in valid),sensor_fullscale_samples=sum(r['sensor_fullscale'] for r in rows),native_audio_fullscale_samples=sum(r['native_audio_fullscale'] for r in rows)),duration_difference_s_quantiles=np.quantile([r['duration_difference_s'] for r in rows],[0,.5,1]).tolist(),native_rms_quantiles=np.quantile([r['native_audio_rms'] for r in rows],[0,.5,1]).tolist(),coarse_correlations={})
for width in ('.1','.25'):
 k=str(float(width));summary['coarse_correlations'][k]={}
 for off in ('-0.1','0','0.1'):
  s={}
  for m in ('audio_acceleration_spearman','renderer_acceleration_spearman'):
   # Macro by trial, not treating five sensor captures independent. Correlation undefined for silent/constant streams; report counts.
   by=collections.defaultdict(list)
   for r in valid:
    v=r['coarse'][k]['offsets'][off][m]
    if v is not None:by[r['trial_hash']].append(v)
   s[m]={'trial_groups':len(by),'median_trial_macro':float(np.median([np.mean(x) for x in by.values()])) if by else None,'sensor_rows':sum(map(len,by.values()))}
  summary['coarse_correlations'][k][off]=s
p=D/'summary.sanitized.json';p.write_bytes(canon(summary));print(json.dumps(summary,indent=2),flush=True)
