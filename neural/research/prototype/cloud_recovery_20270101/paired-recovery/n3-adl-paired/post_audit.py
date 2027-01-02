"""Post-fit independently recomputed strata and wrong-time sensitivity; renderer float32 storage parity."""
import pathlib,sys,json,hashlib,collections,subprocess,tempfile
import numpy as np,torch
from scipy.stats import spearmanr
D=pathlib.Path(__file__).resolve().parent;W=pathlib.Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from n3_causal_tcn import N3CausalTCN
from n3_unpaired_descriptor import fused
H=lambda b:hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
torch.set_num_threads(1);torch.set_num_interop_threads(1)
p=json.loads((D/'plan.private.json').read_bytes());assert H((D/'plan.private.json').read_bytes())=='ebfdaa13f81408da615dedf48b6d24de5a723d186e710bf31e7a76eedf15a5a4'
R=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll';P=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json';DOT=W/'hb-dotnet-10.0.405/dotnet'
rows=[];chosen={}
for g in p['chosen']:
 key=(g['activity'],g['split']);chosen.setdefault(key,g['trial'])
 for r in g['rows']:
  k=H(canon([g['activity'],g['participant'],g['trial'],r['sensor']]));f=D/'evidence'/f'{k}.json';q=json.loads(f.read_bytes())
  if q['status']!='verified':continue
  z=np.load(f.with_suffix('.npz'),allow_pickle=False);assert H(f.with_suffix('.npz').read_bytes())==q['npz_sha256'];rows.append((q,z))
parity=[]
for q,z in rows:
 if q['trial']!=chosen[(q['activity'],q['split'])]:continue
 x=z['evidence'].astype('<f8')
 with tempfile.TemporaryDirectory(dir=D) as tmp:
  a=pathlib.Path(tmp)/'in';b=a.with_name('out');a.write_bytes(x.tobytes())
  subprocess.run([str(DOT),str(R),'--continuous-render',str(a),str(b),str(P)],check=True,stdout=subprocess.DEVNULL,timeout=120)
  sha=H(b.read_bytes());parity.append(dict(key=q['key'],activity=q['activity'],split=q['split'],sensor=q['sensor'],stored_float32_to_double_actual_hash_equal=sha==q['ref_sha256'],actual_sha256=sha,reference_sha256=q['ref_sha256']))
print('float32 parity',sum(q['stored_float32_to_double_actual_hash_equal'] for q in parity),'/',len(parity),flush=True)
def load(f):
 d=torch.load(f,map_location='cpu',weights_only=True);m=N3CausalTCN(width=20,max_log_gain=[0.]*18)
 m.load_state_dict({k.removeprefix('backbone.'):v for k,v in d['models']['scratch_tcn'].items() if k.startswith('backbone.')})
 S=d['feature_scale'];m.input.weight.data.div_(S);dec=torch.nn.Linear(20,5);dec.load_state_dict({k.removeprefix('decoder.'):v for k,v in d['models']['scratch_tcn'].items() if k.startswith('decoder.')})
 return d,m.eval(),dec.eval()
def corr(x,y):
 if len(x)<3 or np.ptp(x)==0 or np.ptp(y)==0:return None
 v=float(spearmanr(x,y).statistic);return v if np.isfinite(v) else None
results={}
for kind,f in [('aligned',D/'checkpoint-0400.pt'),('shuffled',D/'shuffled-control/checkpoint-0400.pt')]:
 cp,m,dec=load(f);assert cp['step']==400;rr=[]
 for q,z in rows:
  if q['split']!='development':continue
  e=torch.tensor(z['evidence']);ends=torch.tensor(z['ends']);b=z['bands'];logs=.5*np.log(np.maximum(b.sum(-1),1e-16));target=np.median(logs,1);floor=cp['floor'][q['sensor']]
  active=(logs.min(1)>floor['high']);low=(logs.max(1)<floor['low']);native=z['native'];digital=z['digital'];raw=np.array([np.sqrt(np.mean(native[i-50:i]**2)) for i in z['ends']]);dig=np.array([np.sqrt(np.mean(digital[i-50:i]**2)) for i in z['ends']]);quiet=(raw>=10**(-70/20))&(raw<=10**(-35/20));silent=dig<1/32768
  with torch.no_grad():
   h,_=fused(m,e[None]);h=h[0];c=torch.cat((torch.zeros((1,h.shape[1])),h.cumsum(0)),0);y=dec((c[ends]-c[ends-50])/50);level=y[:,0].numpy()*cp['target_scale']+cp['target_center'];prob=torch.sigmoid(y[:,1]).numpy()
  a=dict(activity=q['activity'],participant=q['participant'],trial=q['trial'],sensor=q['sensor'],n=len(target),mae_db=float(np.mean(abs(level-target))*20/np.log(10)),rank=corr(level,target))
  if len(target)>=6:
   k=3;matched=.5*(np.mean(abs(level[:-k]-target[:-k]))+np.mean(abs(level[k:]-target[k:])))
   wrong=.5*(np.mean(abs(level[:-k]-target[k:]))+np.mean(abs(level[k:]-target[:-k])))
   a['matched_common_db']=float(matched*20/np.log(10));a['wrong_time_db']=float(wrong*20/np.log(10));a['wrong_minus_matched_db']=a['wrong_time_db']-a['matched_common_db']
   a['matched_rank']=corr(level[:-k],target[:-k]);a['wrong_time_rank']=corr(level[:-k],target[k:])
  for name,mask in [('active',active),('quiet_active',active&quiet),('renderer_silent_positive',active&silent),('low_proxy',low)]:
   a[name+'_n']=int(mask.sum());a[name+'_pred_active']=float(np.mean(prob[mask]>=.5)) if mask.any() else None
  rr.append(a)
 def report(r):
  keys=[k for k in ('mae_db','rank','matched_common_db','wrong_time_db','wrong_minus_matched_db','matched_rank','wrong_time_rank','active_pred_active','quiet_active_pred_active','renderer_silent_positive_pred_active','low_proxy_pred_active')]
  out={}
  for k in keys:
   by=collections.defaultdict(list)
   for q in r:
    if q.get(k) is not None:by[q['participant'],q['activity'],q['trial']].append(q[k])
   subj=collections.defaultdict(list)
   for (p,a,t),v in by.items():subj[p].append(float(np.mean(v)))
   out[k]={'participant_macro':float(np.mean([np.mean(v) for v in subj.values()])) if subj else None,'participants':len(subj),'trial_groups':len(by),'views':sum(map(len,by.values()))}
  return out
 results[kind]={'all':report(rr),'by_activity':{a:report([q for q in rr if q['activity']==a]) for a in ('place-plate','close-door')},'by_sensor':{str(i):report([q for q in rr if q['sensor']==i]) for i in range(1,6)},'rows':rr}
out={'scope':'Participant macro of trial-grouped views; wrong-time held development shift ±750ms without wrap; fit sequence shuffle preserves activity/sensor and approximate event-relative phase, never alters dev; no claim exact 5ms target or controller amplitude. Float32 stored evidence replay fixed first trial per mechanism/split ×5; failed exact identity requires original float64 or native reconstruction before output fit.', 'float32_parity':parity,'comparisons':results}
(D/'post-audit.private.json').write_bytes(canon(out));(D/'post-audit.private.json').chmod(0o600)
san={**out,'float32_parity':{'equal':sum(q['stored_float32_to_double_actual_hash_equal'] for q in parity),'total':len(parity)},'comparisons':{k:{n:v for n,v in z.items() if n!='rows'} for k,z in results.items()}}
(D/'post-audit.sanitized.json').write_bytes(canon(san));print('audit',H((D/'post-audit.sanitized.json').read_bytes()),{k:z['all'] for k,z in results.items()},flush=True)
