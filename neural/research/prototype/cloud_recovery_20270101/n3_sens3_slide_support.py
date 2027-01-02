"""NC train-only sliding native renderer support; six fixed duration quantiles, no target or fit."""
import sys,json,hashlib,wave,zlib
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from scipy.signal import resample_poly
W=Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from train_n3_measured_texture import bridge,cli_identity
from on_demand_curriculum import canonical,digest
P=W/'n3-sens3-nc/prospective-sliding-plan.json';assert digest(P.read_bytes())=='42a17d6bc28a9a348f46f8e705155e8e13f5a6c640bfb32ac60aa815f81b7c65'
plan=json.loads(P.read_bytes());root=W/'n3-sens3-nc/sliding-train-compressed';a=SimpleNamespace(n3_dll=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll',renderer_dll=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll',profile=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json',dotnet=str(W/'hb-dotnet-10.0.405/dotnet'))
pin=cli_identity(a);assert pin['core']=='693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb';out=W/'paired-recovery/n3-sens3-slide-support';out.mkdir(mode=0o700,exist_ok=True)
for q in plan['rows']:
 m,p=q['material'],q['participant'];d=root/f'Material{m}'/p;rp=d/'receipt.json'
 if not rp.exists():continue
 r=json.loads(rp.read_bytes());assert r['material']==m and r['participant']==p and r['plan_sha']==digest(P.read_bytes());rec=next(x for x in r['rows'] if x['entry']['name'].endswith('.wav'));path=d/Path(rec['entry']['name']).name;b=path.read_bytes();assert digest(b)==rec['verification']['sha256'] and len(b)==rec['entry']['size'] and zlib.crc32(b)==int(rec['verification']['crc32'],16)
 target=out/f'Material{m}-{p}.json'
 if target.exists():continue
 rows=[]
 with wave.open(str(path),'rb') as f:
  assert f.getframerate()==44100 and f.getnchannels()==1 and f.getsampwidth()==2
  n=f.getnframes();rate=f.getframerate();length=6*rate;assert n>=length*2
  for i in range(6):
   start=((n-length)*(2*i+1))//12;f.setpos(start);x=np.frombuffer(f.readframes(length),'<i2').astype('f8')/32768;mono=resample_poly(x,160,147);assert len(mono)==6*48000
   if not np.isfinite(mono).all() or np.min(mono)<-1 or np.max(mono)>32767/32768:rows.append({'window':i,'status':'unrepresentable without clamp'});continue
   pcm=np.repeat(np.rint(mono*32768).astype('<i2')[:,None],2,axis=1);ev=bridge(a,'--continuous-observe',pcm,out);ref=bridge(a,'reference',pcm,out);same=bridge(a,'--continuous-render',ev,out);assert np.array_equal(ref,same)
   src=np.sqrt(np.mean((pcm.astype('f8')/32768).reshape(-1,240,2)**2,axis=(1,2)))[200:];dig=np.sqrt(np.mean(ref.astype('f8').reshape(-1,240,2)**2,axis=1))[200:];active=dig.max(1)>=max(1.,float(dig.max())*.05);quiet=(src>=10**(-70/20))&(src<=10**(-35/20));rows.append({'window':i,'status':'verified','source_start_44100':start,'context_seconds':1,'score_seconds':5,'rms':float(np.sqrt(np.mean(src**2))),'digital_peak_rms':float(dig.max()),'active':int(active.sum()),'quiet_source':int(quiet.sum()),'quiet_active':int((quiet&active).sum()),'reference_sha256':digest(ref.tobytes())})
  target.write_bytes(canonical({'scope':'fixed six evenly spaced six-second windows; first second causal context; unchanged renderer; no contact or timing label, no normalization; mono duplicated L/R; NC train-only','material':m,'participant':p,'category':q['category'],'source_sha':rec['verification']['sha256'],'renderer':pin,'rows':rows}));print(m,p,sum(x.get('active',0) for x in rows),sum(x.get('quiet_active',0) for x in rows),flush=True)
