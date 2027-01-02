"""Actual native continuous renderer evidence extraction; no fit or NC sources."""
import sys,json,os,hashlib
from pathlib import Path
from types import SimpleNamespace
import numpy as np,torch
W=Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from on_demand_curriculum import SourceBank,canonical,digest
from recording_deck_curriculum import recording_identity
from continue_expanded_curriculum import conservative_components,corpus_identity
from train_n3_measured_texture import bridge,cli_identity
from causal_separator import pcm16_checked
from n3_causal_tcn import N3CausalTCN
P=W/'paired-recovery/n3-unpaired-plan.private.json';plan=json.loads(P.read_bytes())
assert digest(P.read_bytes())=='7588ecbc96cb57682b1b0dff9e8c08328675557b6ccd9b17149f828b5e033ba8'
r=json.loads((W/'paired-recovery/roster400.private.json').read_bytes())
base=[W/'handoff-input/expanded-first'/f'{n}.json' for n in ('legacy','libri','dnr-speech','effects','music')]
by={digest(x.read_bytes()):x for x in base};base=[by[h] for h in r['binding']['base_index_sha256']]
adds=[W/'speech-expansion/dnr_speech_index.train-delta-ordered.json',W/'effects-work/hb-effects-train-addon-500plus-20270101.json',W/'music-expansion-2/ragtime-bank-train-only-restored.json']
bank=SourceBank.from_indexes([*base,*adds],cache_bytes=32*1024*1024)
assert plan['index_sha256']==[x['sha256'] for x in bank.indexes]
recovery=W/'paired-recovery/selected-recovery-receipt.private.json';assert digest(recovery.read_bytes())==plan['recovery_receipt_sha256']
found=json.loads(recovery.read_bytes())['verified_paths'];comp=conservative_components(bank)
a=SimpleNamespace(n3_dll=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll',
 renderer_dll=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll',
 profile=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json',dotnet=str(W/'hb-dotnet-10.0.405/dotnet'))
pin=cli_identity(a);assert pin['n3_dll']==plan['bridge_sha256'] and pin['reference_dll']==plan['renderer_sha256']
torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
check=N3CausalTCN(width=20,max_log_gain=[0.]*18)
D=W/'paired-recovery/n3-unpaired-observer';D.mkdir(mode=0o700,exist_ok=True)
binding={'plan_sha256':digest(P.read_bytes()),'runner_sha256':digest(Path(__file__).read_bytes()),'renderer':pin}
def save(f,rec):
 q=f.with_suffix('.partial');q.write_bytes(canonical(rec));q.chmod(0o600);os.replace(q,f)
for i,row in enumerate(plan['rows']):
 x=bank.by_id[row['id']]
 assert x.split=='train' and x.role=='effects' and x.sha256==row['sha256'] and found[row['path']]==x.sha256
 assert x.provenance['rights']==row['rights'] in ('CC0-1.0','CC-BY-3.0','CC-BY-4.0')
 assert comp[x.id]==row['group'] and recording_identity(x)==row['recording'] and corpus_identity(x)==row['corpus']
 slot=digest(canonical(row));ep=D/(slot+'.npy');rp=D/(slot+'.json')
 if rp.exists():
  rec=json.loads(rp.read_bytes());assert rec['binding']==binding and rec['row']==row
  if rec['status']=='verified':assert digest(ep.read_bytes())==rec['npy_sha256']
  continue
 xpcm=bank.decode(x);u=row['window_start_48k'];v=u+row['window_samples_48k'];arr=xpcm[:,u:v]
 assert arr.shape==(2,row['window_samples_48k'])
 rec={'binding':binding,'slot':slot,'row':row}
 if not np.isfinite(arr).all():raise RuntimeError('decoded source nonfinite')
 if not (-1<=arr.min() and arr.max()<=32767/32768):
  rec.update(status='invalid_native_pcm',reason='out of PCM16 range; no clamp/scale')
 else:
  pcm=pcm16_checked(torch.from_numpy(arr.copy()[None])).numpy().transpose(0,2,1)[0].astype('<i2').copy()
  ev=bridge(a,'--continuous-observe',pcm,D);ref=bridge(a,'reference',pcm,D);same=bridge(a,'--continuous-render',ev,D)
  if not np.array_equal(ref,same):raise RuntimeError('actual observe/render identity failed')
  check._check(torch.from_numpy(ev.copy()[None]))
  lo=row['score_start_frames'];hi=len(ev);assert hi-lo>=100
  native=pcm[lo*240:hi*240].astype(np.float64)/32768
  blocks=np.sqrt(np.mean(native.reshape(-1,240,2)**2,axis=(1,2)))
  d=ref.reshape(-1,240,2)[lo:hi].astype(np.float64)
  rms=np.sqrt(np.mean(d*d,axis=1));active=rms.max(1)>=max(1.,float(rms.max())*.05)
  direction=np.divide(rms[:,1]-rms[:,0],np.maximum(rms.sum(1),1e-9))
  quiet=(blocks>=10**(-70/20))&(blocks<=10**(-35/20))
  tmp=ep.with_suffix('.partial')
  with tmp.open('wb') as f:np.save(f,ev,allow_pickle=False);f.flush();os.fsync(f.fileno())
  tmp.chmod(0o600);os.replace(tmp,ep)
  rec.update(status='verified',npy_sha256=digest(ep.read_bytes()),evidence_sha256=digest(ev.tobytes()),
   pcm_sha256=digest(pcm.tobytes()),reference_sha256=digest(ref.tobytes()),identity_equal=True,
   frames=len(ev),scored_frames=hi-lo,scored_active_renderer_blocks=int(active.sum()),
   scored_directional_renderer_blocks=int((active&(np.abs(direction)>.1)).sum()),
   scored_quiet_native_blocks=int(quiet.sum()),quiet_mask=quiet.tolist(),scored_native_rms_l_r=np.sqrt(np.mean(native**2,axis=0)).tolist())
 save(rp,rec)
 if (i+1)%10==0:print('observer',i+1,flush=True)
print('COMPLETE',len(list(D.glob('*.json'))),flush=True)
