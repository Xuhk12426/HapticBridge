"""NC-only native renderer reachability on fixed SENS3 training taps; no supervision alignment or fit."""
import sys,json,hashlib,wave,zlib
from pathlib import Path
from types import SimpleNamespace
import numpy as np
W=Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from train_n3_measured_texture import bridge,cli_identity
from on_demand_curriculum import canonical,digest
P=W/'n3-nc-recovery-archives/clock-check-train.json';assert digest(P.read_bytes())=='b9b9256163d2b16cf55d1b679b1a18d025dc748d1832165b830d1e584f05fcf3'
plan=json.loads(P.read_bytes());assert len(plan['rows'])==18 and not plan['missing']
root=W/'n3-sens3-nc';a=SimpleNamespace(n3_dll=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll',renderer_dll=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll',profile=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json',dotnet=str(W/'hb-dotnet-10.0.405/dotnet'))
pin=cli_identity(a);assert pin['core']=='693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb'
out=W/'paired-recovery/n3-sens3-tap-support';out.mkdir(mode=0o700,exist_ok=True)
results=[]
for q in plan['rows']:
 m,p=q['material'],q['participant'];r=json.loads((root/'receipts/train'/f'Material{m}-{p}.json').read_bytes());x=next(x for x in r['rows'] if x['member']['name'].endswith('/audio.wav'));path=root/'source'/x['member']['name'];b=path.read_bytes();assert digest(b)==x['sha256'] and len(b)==x['member']['size'] and zlib.crc32(b)==x['member']['crc']
 with wave.open(str(path),'rb') as f:
  assert f.getframerate()==48000 and f.getnchannels()==1 and f.getsampwidth()==2 and f.getnframes()==q['wav_frames'];pcm=np.frombuffer(f.readframes(f.getnframes()),'<i2')
 rem=len(pcm)%240;pcm=np.repeat(pcm[:len(pcm)-rem if rem else len(pcm),None],2,axis=1)
 ev=bridge(a,'--continuous-observe',pcm,out);ref=bridge(a,'reference',pcm,out);identity=bridge(a,'--continuous-render',ev,out);assert np.array_equal(ref,identity)
 rms=np.sqrt(np.mean((pcm.astype('f8')/32768).reshape(-1,240,2)**2,axis=(1,2)));dig=np.sqrt(np.mean(ref.astype('f8').reshape(-1,240,2)**2,axis=1));act=dig.max(1)>=max(1.,float(dig.max())*.05);quiet=(rms>=10**(-70/20))&(rms<=10**(-35/20));absolute=dig.max(1)>=1.
 row={'material':m,'participant':p,'category':q['category'],'raw_sha':x['sha256'],'trimmed_tail_samples':rem,'frames':len(ev),'observer_identity':True,'source_rms':float(np.sqrt(np.mean(rms*rms))),'peak':float(np.max(np.abs(pcm.astype('f8')))/32768),'digital_peak_rms':float(dig.max()),'active':int(act.sum()),'absolute_nonzero_rms_blocks':int(absolute.sum()),'quiet_source_blocks':int(quiet.sum()),'quiet_renderer_active':int((quiet&act).sum()),'directional_blocks':int((act & (np.abs(dig[:,0]-dig[:,1])>.1*np.maximum(dig.sum(1),1e-9))).sum()),'reference_sha':digest(ref.tobytes())};results.append(row);print(m,p,row['active'],row['quiet_renderer_active'],flush=True)
(out/'summary.json').write_bytes(canonical({'scope':'native mono source duplicated L/R, NC train reachability only, no gain, no alignment/calibration claim','clock_receipt_sha':digest(P.read_bytes()),'renderer':pin,'rows':results,'total_active':sum(r['active'] for r in results),'total_quiet':sum(r['quiet_source_blocks'] for r in results),'quiet_active':sum(r['quiet_renderer_active'] for r in results)}));print('COMPLETE',len(results),sum(r['active'] for r in results),flush=True)
