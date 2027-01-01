import os, subprocess, pathlib, json, hashlib, numpy as np,tempfile
BASE=pathlib.Path(os.environ.get('HB_N3_DATA_ROOT','.')).resolve();repo=pathlib.Path(__file__).resolve().parents[4];dotnet=os.environ.get('HB_N3_DOTNET','dotnet');dll=repo/'tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll';profile=repo/'tests/NeuralLab/static.json';HOP=240
def sha(b):return hashlib.sha256(b).hexdigest()
(BASE/'n3-renderer').mkdir(mode=0o700,exist_ok=True)
assert sha(profile.read_bytes())=='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'
def decode(p, start=0, secs=None):
 info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(p)]))['streams'][0];ch=int(info['channels'])
 cmd=['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(p),'-map','0:a:0','-ss',str(start)]
 if secs:cmd+=['-t',str(secs)]
 cmd+=['-ar','48000','-f','f32le','pipe:1'];v=np.frombuffer(subprocess.check_output(cmd),'<f4').reshape(-1,ch)
 return v[:len(v)//HOP*HOP],ch
def calc_shape(signal,sr,bands):
 v=np.asarray(signal,dtype=np.float64)
 if v.ndim==1:v=v[:,None]
 v=v-v.mean(0);p=(np.abs(np.fft.rfft(v*np.hanning(len(v))[:,None],axis=0))**2).sum(1);f=np.fft.rfftfreq(len(v),1/sr)
 e=np.array([p[(f>=lo)&(f<hi)].sum() for lo,hi in bands]);return e/ max(e.sum(),1e-30),float(np.sqrt(np.mean(v*v)))
def corr(a,b):
 if len(a)<3 or np.std(a)==0 or np.std(b)==0:return None
 return float(np.corrcoef(a,b)[0,1])
def render(x):
 if not np.isfinite(x).all() or x.min()<-1 or x.max()>32767/32768:return None
 if x.shape[1]==1:x=np.repeat(x,2,1)
 pcm=np.rint(x*32768).astype('<i2')
 with tempfile.TemporaryDirectory(dir=BASE/'n3-renderer') as tmp:
  q=pathlib.Path(tmp);ip=q/'input';op=q/'output';ip.write_bytes(pcm.tobytes());subprocess.run([str(dotnet),str(dll),'reference',str(ip),str(op),str(profile)],check=True,stdout=subprocess.DEVNULL,timeout=120)
  raw=op.read_bytes();out=np.frombuffer(raw,'<i2').reshape(-1,2);assert out.shape==pcm.shape
 return out,sha(pcm.tobytes()),sha(raw)
def score(out,source, target_fn,bands, shifts=(0,)):
 windows=len(out)//12000;stats={}
 for shift in shifts:
  errors=[];yt=[];yr=[];xa=[];missing=0;unavail=0
  for i in range(windows):
   target=target_fn(i*.25+shift,(i+1)*.25+shift)
   if target is None:unavail+=1;continue
   ts,tr=target;rr=out[i*12000:(i+1)*12000];rs,rrms=calc_shape(rr[:,0].astype(np.float64)/32768,48000,bands);_,xr=calc_shape(source[i*12000:(i+1)*12000,0],48000,bands)
   yt.append(tr);yr.append(rrms);xa.append(xr)
   if not np.any(rr):missing+=1
   elif rs.sum()>0 and ts.sum()>0:errors.append(float(np.abs(rs-ts).sum()))
  stats[str(shift)]={'total_windows':windows,'usable_target_windows':len(yt),'missing_output_windows':missing,'unavailable_target_windows':unavail,'active_shape_l1_mean':float(np.mean(errors)) if errors else None,'active_shape_windows':len(errors),'digital_target_envelope_corr':corr(yr,yt),'audio_target_envelope_corr':corr(xa,yt)}
 return stats
rows=[]
for p in sorted((BASE/'n3-printer/train').rglob('*.mp3')):
 a=np.loadtxt(next(p.parent.glob('*.csv')),delimiter=',',skiprows=1);t=a[:,0]*.001
 for start in (30,120,240):
  x,ch=decode(p,start,6);r=render(x);row={'kind':'printer','file':p.name,'start_s':start,'seconds':len(x)/48000,'channels':ch,'native_peak':float(np.abs(x).max()),'native_rms':float(np.sqrt(np.mean(x*x)))}
  if r is None:row['rejected']='native float outside PCM16 representability; no clipping or gain';rows.append(row);print(row,flush=True);continue
  out,ih,oh=r;bands=((20,80),(80,160),(160,220))
  def target(s,e):
   grid=start+s+np.arange(125)/500;lo=np.searchsorted(t,grid[0],side='right')-1;hi=np.searchsorted(t,grid[-1],side='left')
   if lo<0 or hi>=len(t) or np.diff(t[lo:hi+1]).max(initial=0)>.00401:return None
   y=np.stack([np.interp(grid,t,a[:,i]) for i in (1,2,3)],1);return calc_shape(y,500,bands)
  row.update(input_sha256=ih,output_sha256=oh,active_hops=int(np.any(out.reshape(-1,HOP,2)!=0,axis=(1,2)).sum()),total_hops=len(out)//HOP,metrics=score(out,x,target,bands,(-.1,0,.1)))
  rows.append(row);print(row,flush=True)
for p in sorted((BASE/'n3-offis/train').glob('*.wav')):
 npy=p.with_name(p.stem+'_LP300Hz.npy')
 if not npy.exists():continue
 y=np.load(npy,allow_pickle=False);x,ch=decode(p);r=render(x);row={'kind':'offis','file':p.name,'seconds':len(x)/48000,'target_seconds':len(y)/10000,'channels':ch,'native_peak':float(np.abs(x).max()),'native_rms':float(np.sqrt(np.mean(x*x)))}
 if r is None:row['rejected']='native float outside PCM16 representability; no clipping/gain';rows.append(row);print(row,flush=True);continue
 out,ih,oh=r;bands=((20,80),(80,200),(200,300))
 def target(s,e):
  lo=round(s*10000);hi=round(e*10000)
  if lo<0 or hi>len(y):return None
  return calc_shape(y[lo:hi],10000,bands)
 row.update(input_sha256=ih,output_sha256=oh,active_hops=int(np.any(out.reshape(-1,HOP,2)!=0,axis=(1,2)).sum()),total_hops=len(out)//HOP,metrics=score(out,x,target,bands))
 rows.append(row);print(row,flush=True)
result={'scope':'clean train sources only; native mono duplicated, native stereo retained. No artificial gain, no clipping, no model updates, no sealed material. 250ms correlation and relative band distribution; no physical-controller or strict timing claim. Printer nominal common start with 100ms sensitivity and gaps >4ms excluded; OFFIS first-channel normalized generated target duration matched, no absolute intensity ground truth. Left output compared with source-specific target. No learned state. No heldout data.', 'renderer':sha(dll.read_bytes()),'core':sha(dll.with_name('HapticBridge.Core.dll').read_bytes()),'profile':sha(profile.read_bytes()),'rows':rows}
p=BASE/'n3-renderer/receipt.json'
with open(p,'x') as f:os.chmod(p,0o600);json.dump(result,f,indent=2,allow_nan=False)
