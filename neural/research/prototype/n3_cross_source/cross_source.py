"""Scoped N3 research: actual continuous tactile evidence, bounded residual TCN.
Two distinct target domains; neither is calibrated actuator ground truth.
Printer coarse 6-s spectral distribution, OFFIS 250-ms source-specific
generated target; never train on silent native inputs or open sealed data.
ZeMA remains separate physical sensor-transfer diagnostic; no PCM gain conversion.
No claim of absolute intensity, strict timing, preference or spatial qualification.
"""
import argparse,hashlib,io,json,math,os,pathlib,subprocess,sys,tempfile,time
import numpy as np,torch
B=pathlib.Path(os.environ.get('HB_N3_DATA_ROOT','.')).resolve(); REPO=pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0,str(REPO/'neural/research/prototype'))
from n3_causal_tcn import N3CausalTCN
RATE=48000;HOP=240;BLOCK=50
GROUPS=((4,5),(6,),(7,));BANDS=((20,80),(80,200),(200,240))
BOUND=math.log(1.1) # deliberately modest 10% residual development budget, not production limit
SEED=413;STEPS=96;SAVES=(24,48,96)
def sha(b):return hashlib.sha256(b).hexdigest()
def write_json(path,value):
 with open(path,'x') as f:os.chmod(path,0o600);json.dump(value,f,indent=2,allow_nan=False)
def decode(p,start=0,sec=None):
 stream=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(p)]))['streams'][0];ch=int(stream['channels'])
 cmd=['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(p),'-map','0:a:0','-ss',str(start)]
 if sec:cmd+=['-t',str(sec)]
 cmd+=['-ar','48000','-f','f32le','pipe:1'];x=np.frombuffer(subprocess.check_output(cmd),'<f4').reshape(-1,ch);x=x[:len(x)//HOP*HOP]
 if not len(x) or not np.isfinite(x).all() or x.min()<-1 or x.max()>32767/32768:raise ValueError('Native waveform invalid; no boost or clipping')
 if ch==1:x=np.repeat(x,2,1)
 elif ch!=2:raise ValueError('Only native mono/stereo')
 return np.rint(x*32768).astype('<i2')
def bandshape(signal,sr):
 v=np.asarray(signal,dtype=np.float64)
 if v.ndim==1:v=v[:,None]
 v=v-v.mean(0);p=(np.abs(np.fft.rfft(v*np.hanning(len(v))[:,None],axis=0))**2).sum(1);f=np.fft.rfftfreq(len(v),1/sr);e=np.array([p[(f>=lo)&(f<hi)].sum() for lo,hi in BANDS])
 if e.sum()<=1e-20:return None
 return e/e.sum()
def run(a,mode,value):
 with tempfile.TemporaryDirectory(dir=a.output) as folder:
  p=pathlib.Path(folder);i=p/'input';o=p/'output';i.write_bytes(value.tobytes())
  subprocess.run([a.dotnet,str(a.renderer if mode=='reference' else a.n3),mode,str(i),str(o),str(a.profile)],check=True,timeout=120,stdout=subprocess.DEVNULL)
  raw=o.read_bytes()
 if mode=='--continuous-observe':return np.frombuffer(raw,'<f8').reshape(-1,128).copy()
 return np.frombuffer(raw,'<i2').reshape(-1,2).copy()
def identity(a):
 pin={x:sha(getattr(a,x).read_bytes()) for x in ('renderer','n3','profile')}
 for key in ('renderer','n3'):
  pin[key+'_core']=sha(getattr(a,key).with_name('HapticBridge.Core.dll').read_bytes())
 if pin['renderer_core']!=pin['n3_core'] or pin['profile']!='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672':raise ValueError('Actual renderer/profile mismatch')
 return pin
def window_shape(e,start,end):
 chunks=e[start:end,:126].reshape(-1,18,7)[:,:,0]**2
 q=np.array([chunks[:,list(g)].sum() for g in GROUPS])
 return q/q.sum() if q.sum()>1e-20 else None
def printer_window(t,xyz,start,end):
 # Independent contiguous 250ms blocks; no fabricated interpolation across gaps,
 # no temporal-target loss. Aggregate over whole 6s clip; ±100ms sensitivity.
 shapes=[]
 for s in np.arange(start,end-.249,.25):
  grid=s+np.arange(125)/500;lo=np.searchsorted(t,grid[0],side='right')-1;hi=np.searchsorted(t,grid[-1],side='left')
  if lo<0 or hi>=len(t) or np.diff(t[lo:hi+1]).max(initial=0)>.00401:continue
  y=np.stack([np.interp(grid,t,xyz[:,i]) for i in range(3)],1);z=bandshape(y,500)
  if z is not None:shapes.append(z)
 return np.mean(shapes,0) if len(shapes)>=20 else None
def collect(a,split):
 rows=[]
 def add(domain,family,path,pcm,windows):
  e=run(a,'--continuous-observe',pcm);ref=run(a,'reference',pcm);identity_output=run(a,'--continuous-render',e)
  if not np.array_equal(ref,identity_output):raise ValueError('Continuous observe/render identity mismatch')
  active=np.any(ref.reshape(-1,HOP,2)!=0,axis=(1,2));good=[]
  for lo,hi,target in windows:
   q=window_shape(e,lo,hi)
   if lo<126 or hi>len(e) or q is None or not active[lo:hi].any():continue
   if not np.isfinite(target).all():raise ValueError('Nonfinite target')
   good.append((lo,hi,np.array(target),q))
  rows.append(dict(domain=domain,family=family,name=path,pcm=pcm,e=e,ref=ref,windows=good,all_windows=len(windows)))
 if split=='train':
  for p in sorted((B/'n3-printer/train').rglob('*.mp3')):
   a0=np.loadtxt(next(p.parent.glob('*.csv')),delimiter=',',skiprows=1);t=a0[:,0]*.001
   for start in (30,120,240):
    pcm=decode(p,start,6);target=[printer_window(t,a0[:,1:],start+s+.75,start+s+6) for s in (-.1,0.,.1)]
    ws=[] if any(z is None for z in target) else [(150,len(pcm)//HOP,np.array(target))]
    add('printer',p.stem,p.name+f'@{start}',pcm,ws)
 for p in sorted((B/f'n3-offis/{split}').glob('*.wav')):
  y=np.load(p.with_name(p.stem+'_LP300Hz.npy'),allow_pickle=False);pcm=decode(p);ws=[]
  for i in range(3,len(pcm)//12000):
   z=bandshape(y[i*2500:(i+1)*2500],10000)
   if z is not None:ws.append((i*50,(i+1)*50,z[None]))
  add('offis',p.stem,p.name,pcm,ws)
 return rows
def geometry(rows):
 report=[]
 for r in rows:
  for lo,hi,t,q in r['windows']:
   # Independent bounded oracle. Max per-band +/-10%, no chosen gains after test.
   # The goal is to establish representational opportunity, not optimize before training.
   ratio=np.sqrt(t.mean(0)/np.maximum(q,1e-30));ratio/=np.exp(np.mean(np.log(np.maximum(ratio,1e-30))));gain=np.clip(ratio,math.exp(-BOUND),math.exp(BOUND))
   out=q*gain**2;out/=out.sum()
   report.append((r['domain'],r['family'],float(np.abs(t-q).mean()),float(np.abs(t-out).mean()),float(np.mean(gain))))
 return report
def serial_rows(rows):
 return [dict(domain=r['domain'],family=r['family'],name=r['name'],frames=len(r['e']),windows=len(r['windows']),all_windows=r['all_windows'],pcm_sha256=sha(r['pcm'].tobytes()),evidence_sha256=sha(r['e'].tobytes()),reference_sha256=sha(r['ref'].tobytes()),active_hops=int(np.any(r['ref'].reshape(-1,HOP,2)!=0,axis=(1,2)).sum())) for r in rows]
def gains_fixed(raw,e):
 gains=torch.ones((len(e),18),dtype=raw.dtype)
 for j,g in enumerate(GROUPS):gains[:,list(g)]=torch.exp(BOUND*torch.tanh(raw[j]))
 return N3CausalTCN._safe_gain(gains[None],e[None])[0]
def model():
 bounds=[0.0]*18
 for group in GROUPS:
  for i in group:bounds[i]=BOUND
 return N3CausalTCN(width=20,max_log_gain=bounds)
def shape_pred(e,g,lo,hi):
 v=e[lo:hi,:126].reshape(-1,18,7)[:,:,0].square()*g[lo:hi].square()
 p=torch.stack([v[:,list(z)].sum() for z in GROUPS]);return p/p.sum().clamp_min(1e-25)
def loss_case(r,e,g,ws):
 terms=[];ener=[]
 for lo,hi,t,_ in ws:
  y=torch.tensor(t,dtype=e.dtype);q=shape_pred(e,g,lo,hi)
  terms.append((q[None]-y).square().mean())
  # preserve measured per-grip energy through only a mild differentiable penalty;
  # not a hard global pan constraint. Digital fidelity independently assessed.
  amp=e[lo:hi,:126].reshape(-1,18,7)[:,:,:2].square();ratio=(amp*g[lo:hi,:,None].square()).sum((0,1))/amp.sum((0,1)).clamp_min(1e-25);ener.append(torch.log(ratio.clamp_min(1e-8)).square().mean())
 return torch.stack(terms).mean()+0.05*torch.stack(ener).mean()
def projection(e,g):
 z=e.copy();v=z[:,:126].reshape(-1,18,7);v[:,:,:4]*=g[:,:,None];v[:,:,6]*=g
 # exact immutable pan/correlation and signed timing fields
 assert np.array_equal(v[:,:,4:6],e[:,:126].reshape(-1,18,7)[:,:,4:6]) and np.array_equal(z[:,-2:],e[:,-2:])
 return z
def digital_metric(ref,out):
 a=ref.astype(np.float64).reshape(-1,HOP,2);b=out.astype(np.float64).reshape(-1,HOP,2);pa=(a*a).sum(1);pb=(b*b).sum(1);act=pa.sum(1)>0;new=pb.sum(1)>0
 pan_a=(pa[:,1]-pa[:,0])/np.maximum(pa.sum(1),1);pan_b=(pb[:,1]-pb[:,0])/np.maximum(pb.sum(1),1)
 # diagnostic not pass gate; preserve quiet and timing by reporting explicit misses
 return dict(reference_active=int(act.sum()),output_active=int(new.sum()),missed=int((act&~new).sum()),new=int((new&~act).sum()),digital_energy_ratio=float(pb.sum()/max(pa.sum(),1)),pan_abs_mean=float(np.abs(pan_a[act&new]-pan_b[act&new]).mean()) if (act&new).any() else None,direction_reversals=int(((pan_a*pan_b<0)&(np.abs(pan_a)>.1)&(np.abs(pan_b)>.1)&act&new).sum()),pcm_difference_rms=float(np.sqrt(np.mean((a-b)**2))))
def actual_shape_metric(out,r):
 values=[]
 for lo,hi,t,_ in r['windows']:
  if r["domain"]=="printer":
   zz=[bandshape(out[i*HOP:(i+50)*HOP,0],RATE) for i in range(lo,hi-49,50)]
   zz=[x for x in zz if x is not None];z=np.mean(zz,0) if zz else None
  else:z=bandshape(out[lo*HOP:hi*HOP,0],RATE)
  if z is not None:values.append(float(np.abs(z[None]-t).mean()))
 return dict(scored_windows=len(values),mean_abs_shape_error=float(np.mean(values)) if values else None)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('mode',choices=('preflight','train'));ap.add_argument('--output',type=pathlib.Path,required=True);ap.add_argument('--dotnet',default=os.environ.get('HB_N3_DOTNET','dotnet'))
 ap.add_argument('--renderer',type=pathlib.Path,default=REPO/'tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll');ap.add_argument('--n3',type=pathlib.Path,default=REPO/'tests/NeuralN3Lab/bin/Release/net10.0/NeuralN3Lab.dll');ap.add_argument('--profile',type=pathlib.Path,default=REPO/'tests/NeuralLab/static.json');ap.add_argument('--preflight',type=pathlib.Path);ap.add_argument('--preflight-sha')
 a=ap.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.manual_seed(SEED);torch.use_deterministic_algorithms(True);a.output.mkdir(mode=0o700,parents=False,exist_ok=False)
 pin=identity(a);train=collect(a,'train');geo=geometry(train);report=dict(renderer=pin,script_sha=sha(pathlib.Path(__file__).read_bytes()),train_rows=serial_rows(train),geometry=geo,scope='Train-only source-specific proxy geometry; no heldout access',bound=BOUND)
 if a.mode=='preflight':write_json(a.output/'preflight.json',report);return
 assert a.preflight and sha(a.preflight.read_bytes())==a.preflight_sha and json.loads(a.preflight.read_bytes())==json.loads(json.dumps(report))
 for domain in ('printer','offis'):
  g=[x for x in geo if x[0]==domain];assert g and np.mean([x[2]-x[3] for x in g])>0,'No representational opportunity for '+domain
 # select only active rows; sample equally by domain and by material/session
 groups={d:{} for d in ('printer','offis')}
 for r in train:
  if r['windows']:groups[r['domain']].setdefault(r['family'],[]).append(r)
 assert all(len(x)>=3 for x in groups.values())
 head=model();fixed=torch.nn.Parameter(torch.zeros(3));opt=torch.optim.Adam(head.parameters(),lr=.001);fo=torch.optim.Adam([fixed],lr=.001);losses=[]
 rgen=np.random.default_rng(SEED);initial={k:v.detach().clone() for k,v in head.named_parameters()}
 for step in range(1,STEPS+1):
  opt.zero_grad();fo.zero_grad();l=[];f=[]
  for d,fams in groups.items():
   # balance domains, within each rotate uniformly through real recording/material family
   family=sorted(fams)[(step-1)%len(fams)];r=fams[family][(step-1)//len(fams)%len(fams[family])];e=torch.tensor(r['e'],dtype=torch.float32);ws=r['windows']
   # keep full causal prefix, maximum selected OFFIS clip 11.4s
   _,_,details=head(e[None],return_details=True);g=details['gain'][0];fg=gains_fixed(fixed,e)
   l.append(loss_case(r,e,g,ws));f.append(loss_case(r,e,fg,ws))
  ll=torch.stack(l).mean();ff=torch.stack(f).mean();ll.backward();ff.backward()
  if any(v.grad is None or not torch.isfinite(v.grad).all() for v in head.parameters()):raise ValueError('Invalid gradient')
  gn=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();fo.step();losses.append(dict(step=step,tcn=float(ll.detach()),fixed=float(ff.detach()),grad=gn,domain_losses=[float(x.detach()) for x in l]))
  if step in SAVES:
   ck=a.output/f'checkpoint-{step}.pt';torch.save(dict(model=head.state_dict(),optimizer=opt.state_dict(),fixed=fixed.detach(),fixed_optimizer=fo.state_dict(),step=step,losses=losses,rng=torch.get_rng_state(),report=report),ck);os.chmod(ck,0o600);print(step,losses[-1],flush=True)
 # independent development materials only, never sealed test or printer test
 dev=collect(a,'dev');results=[]
 for r in train+dev:
  e=torch.tensor(r['e'],dtype=torch.float32)
  with torch.inference_mode():
   _,_,d=head(e[None],return_details=True);g=d['gain'][0];fg=gains_fixed(fixed,e);parts=[];state=None
   for i in range(0,len(e),37):_,state,z=head(e[None,i:i+37],state,True);parts.append(z['gain'])
   parity=float((torch.cat(parts,dim=1)[0]-g).abs().max())
  outputs={}
  for name,gs in [('identity',torch.ones_like(g)),('fixed',fg),('tcn',g)]:
   if name=='identity':actual=r['ref']
   else:actual=run(a,'--continuous-render',projection(r['e'],gs.detach().numpy()))
   outputs[name]=dict(digital=digital_metric(r['ref'],actual),actual_shape=actual_shape_metric(actual,r),evidence_shape_mae=float(np.mean([np.abs(shape_pred(e,gs,lo,hi).detach().numpy()[None]-t).mean() for lo,hi,t,q in r['windows']])) if r['windows'] else None,minimum_gain=float(gs.min()),maximum_gain=float(gs.max()))
  results.append(dict(domain=r['domain'],family=r['family'],name=r['name'],split='dev' if any(r is x for x in dev) else 'train',windows=len(r['windows']),parity=parity,outputs=outputs))
 write_json(a.output/'result.json',dict(scope='Exploratory source-specific shape learning only; no calibrated haptic, spatial qualification or 5ms timing claim; test sealed. Printer only train; OFFIS dev family independent but prior metadata exposure.',updates=STEPS,losses=losses,results=results,params_changed={k:bool((v.detach()!=initial[k]).any()) for k,v in head.named_parameters()},checkpoints={str(s):sha((a.output/f'checkpoint-{s}.pt').read_bytes()) for s in SAVES},renderer=pin))
if __name__=='__main__':main()
