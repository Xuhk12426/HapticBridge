import sys,json,hashlib,wave,zlib,pathlib,collections
from types import SimpleNamespace
import numpy as np
W=pathlib.Path.cwd();D=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from train_n3_measured_texture import bridge,cli_identity
H=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:(json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
P=D/'plan.private.json';assert H(P.read_bytes())=='ab7bb05bbfad20cc2b31f629bc69c96498f8e626a0868d6cfb80f7ce27ebc21b';plan=json.loads(P.read_bytes());root=W/'n3-sens3-nc'
a=SimpleNamespace(n3_dll=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll',renderer_dll=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll',profile=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json',dotnet=str(W/'hb-dotnet-10.0.405/dotnet'))
pin=cli_identity(a);assert pin['core']=='693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb'
E=D/'evidence';E.mkdir(mode=0o700,exist_ok=True)
def power(a):
 a=np.array(a,dtype=np.float64,copy=True);a-=a.mean(axis=0);w=np.hanning(len(a));z=abs(np.fft.rfft(a*w[:,None],axis=0))**2;f=np.fft.rfftfreq(len(a),1/10000)
 p=z.sum(1)*2/(len(a)*np.sum(w*w)*3)
 return np.array([p[(f>=l)&(f<h)].sum() for l,h in ((20,80),(80,150),(150,240))])
for i,q in enumerate(plan['rows']):
 m,s=q['material'],q['participant'];k=f'Material{m}-{s}';dst=E/(k+'.npz');jr=E/(k+'.json')
 if jr.exists():assert H(dst.read_bytes())==json.loads(jr.read_bytes())['npz_sha'];continue
 rp=root/'receipts/train'/(k+'.json');assert H(rp.read_bytes())==q['receipt_sha'];r=json.loads(rp.read_bytes());paths={}
 for x in r['rows']:
  f=root/'source'/x['member']['name'];b=f.read_bytes();assert H(b)==x['sha256'] and len(b)==x['member']['size'] and zlib.crc32(b)==x['member']['crc'];paths[f.name]=f
 assert set(paths)=={'audio.wav','forces.csv','accelerations.csv'}
 with wave.open(str(paths['audio.wav']),'rb') as f:
  assert f.getframerate()==48000 and f.getnchannels()==1 and f.getsampwidth()==2;pcm=np.frombuffer(f.readframes(f.getnframes()),'<i2')
 assert not np.any((pcm==-32768)|(pcm==32767));raw=pcm;pcm=np.repeat(pcm[:len(pcm)//240*240,None],2,axis=1)
 force=np.loadtxt(paths['forces.csv'],delimiter=',');acc=np.loadtxt(paths['accelerations.csv'],delimiter=',');assert force.shape==(50000,6) and acc.shape==(50000,3) and np.isfinite(force).all() and np.isfinite(acc).all()
 fon=np.linalg.norm(force[:,:3],axis=1);ev=bridge(a,'--continuous-observe',pcm,E);ref=bridge(a,'reference',pcm,E);same=bridge(a,'--continuous-render',ev,E);assert np.array_equal(ref,same)
 native=np.sqrt(np.mean((pcm[:,0].astype('f8').reshape(-1,240)/32768)**2,axis=1));dig=np.sqrt(np.mean(ref.astype('f8').reshape(-1,240,2)**2,axis=(1,2)))
 # Keep audio time exactly native; only sensor supervision mapping uses fixed common hypothesis and uncertainty.
 ends=np.arange(70,min(len(ev),int((5*plan['clock_ratio']+plan['clock_offset']-.1)*200))+1,50,dtype=np.int64)
 B=[];F=[]
 for e in ends:
  b=[];g=[]
  for off in plan['clock_sensitivity']:
   t0=((e-50)/200+off-plan['clock_offset'])/plan['clock_ratio'];t1=(e/200+off-plan['clock_offset'])/plan['clock_ratio'];lo,hi=round(t0*10000),round(t1*10000);assert lo>=0 and hi<=50000
   b.append(power(acc[lo:hi]));g.append(float(fon[lo:hi].max()))
  B.append(b);F.append(g)
 # Sensor-only quiet calibration windows (native 250ms, no renderer or audio), evaluation data never calibrates.
 cal_b=np.array([power(acc[j:j+2500]) for j in range(0,50000,2500)]);cal_f=np.array([fon[j:j+2500].max() for j in range(0,50000,2500)])
 with dst.open('wb') as f:np.savez(f,evidence=ev.astype('<f4'),ends=ends,bands=np.array(B),force=np.array(F),native=native,digital=dig,cal_b=cal_b,cal_f=cal_f)
 dst.chmod(0o600);row={**q,'renderer':pin,'identity':True,'frames':len(ev),'windows':len(ends),'trimmed':len(raw)-len(pcm),'npz_sha':H(dst.read_bytes()),'evidence_sha':H(ev.tobytes()),'ref_sha':H(ref.tobytes()),'raw_sha':{x['member']['name'].split('/')[-1]:x['sha256'] for x in r['rows']}};jr.write_bytes(canon(row));jr.chmod(0o600);print(i+1,k,q['split'],len(ends),int((dig>0).sum()),flush=True)
print('COMPLETE',len(list(E.glob('*.json'))),flush=True)
