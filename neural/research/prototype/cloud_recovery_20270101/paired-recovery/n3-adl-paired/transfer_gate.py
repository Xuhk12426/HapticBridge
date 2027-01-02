"""Fit-only test of unitless acoustic→physical response residual; no held internal/official dev reads."""
import pathlib,json,hashlib,collections,math
import numpy as np
from scipy.optimize import linear_sum_assignment
D=pathlib.Path(__file__).resolve().parent;H=lambda b:hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
# Frozen before running: positive slope all leave-subject folds in each mechanism and
# pooled; held-fit participant-group macro residual MAE lower than zero and matched
# shuffled for both mechanisms, at least 4/5 participant groups; robust signed
# residual balanced accuracy > .5 and matched shuffled in each mechanism with both
# signs observed. Small sample diagnostic, not calibrated digital acceptance.
spec=dict(scope='Fit-only relative transfer gate, independent from digital renderer activation. Reuses frozen train participant rows, no internal dev reads. Matched shuffle within sensor/activity different participant and nearest length. Fixed log-band/rise summaries of causal 250ms and previous 250ms, fold-only feature scaling, ridge 10. Predict measured log-g residual after held-subject acoustic RMS analytic fit. No controller amplitude or model activation claim.',conditions=['positive pooled and per-mechanism acoustic slope all leave-fit-participant folds','lower residual MAE than zero and matched shuffled in >=4 of 5 held participants and both mechanism macro averages','robust signed residual balanced accuracy greater than .5 and shuffled in both mechanisms; both signs required'],bound='Original cross_source.py 10% residual: abs(log_gain)<=log(1.1), no arbitrary boost')
(D/'transfer-gate-plan.json').write_bytes(canon(spec))
plan=json.loads((D/'plan.private.json').read_bytes());assert H((D/'plan.private.json').read_bytes())=='ebfdaa13f81408da615dedf48b6d24de5a723d186e710bf31e7a76eedf15a5a4'
rr=[]
for g in plan['chosen']:
 if g['split']!='fit':continue
 for q in g['rows']:
  k=H(canon([g['activity'],g['participant'],g['trial'],q['sensor']]));f=D/'evidence'/f'{k}.json';r=json.loads(f.read_bytes())
  if r['status']!='verified':continue
  assert H(f.with_suffix('.npz').read_bytes())==r['npz_sha256'];z=np.load(f.with_suffix('.npz'));e=z['evidence'][:,:126].reshape(-1,18,7);ends=z['ends'];native=z['native']
  x=np.log(np.maximum([np.sqrt(np.mean(native[t-50:t]**2)) for t in ends],1e-7))
  stats=[]
  for t in ends:
   v=e[t-50:t];past=e[max(0,t-100):t-50]
   cur=np.concatenate((v[...,:2].mean((0,2)),v[...,2:4].mean((0,2)),v[...,6].mean(0)))
   prev=np.concatenate((past[...,:2].mean((0,2)),past[...,2:4].mean((0,2)),past[...,6].mean(0)))
   stats.append(np.r_[np.log(np.maximum(cur,1e-7)),np.log(np.maximum(cur,1e-7))-np.log(np.maximum(prev,1e-7))])
  b=z['bands'];log5=.5*np.log(np.maximum(b.sum(-1),1e-16));r.update(x=x,features=np.array(stats),log5=log5,target=np.median(log5,1));rr.append(r)
def fit_analytic(a):
 x=np.concatenate([q['x'] for q in a]);y=np.concatenate([q['target'] for q in a]);w=np.concatenate([np.full(len(q['x']),1/len(q['x'])) for q in a]);A=np.stack((np.ones_like(x),x),1)
 return np.linalg.solve(A.T@(w[:,None]*A)+np.diag([1e-9,.1]),A.T@(w*y))
def shuffle(a):
 out={}
 for act in ('place-plate','close-door'):
  for sensor in range(1,6):
   z=sorted([q for q in a if q['activity']==act and q['sensor']==sensor],key=lambda q:q['key'])
   n=len(z)
   if not n:continue
   C=np.array([[1e6 if x['participant']==y['participant'] else abs(len(x['target'])-len(y['target'])) for y in z] for x in z],float)
   for i,x in enumerate(z):
    for j,y in enumerate(z):C[i,j]+=int(H((x['key']+y['key']).encode())[:8],16)/2**32*.001
   ii,jj=linear_sum_assignment(C);assert all(C[i,j]<1e6 for i,j in zip(ii,jj))
   for i,j in zip(ii,jj):
    x,y=z[i],z[j];ix=np.rint(np.linspace(0,len(y['target'])-1,len(x['target']))).astype(int);out[x['key']]=y['residual'][ix]
 return out
def fit_ridge(a,sh=False):
 rows=np.concatenate([q['features'] for q in a]);weights=np.concatenate([np.full(len(q['target']),1/len(q['target'])) for q in a]);mean=np.average(rows,axis=0,weights=weights);std=np.sqrt(np.average((rows-mean)**2,axis=0,weights=weights)).clip(.1)
 if sh:
  ss=shuffle(a);target=np.concatenate([ss[q['key']] for q in a])
 else:target=np.concatenate([q['residual'] for q in a])
 A=np.column_stack((np.ones(len(rows)),(rows-mean)/std));beta=np.linalg.solve(A.T@(weights[:,None]*A)+np.diag([1e-8]+[10.]*(A.shape[1]-1)),A.T@(weights*target))
 return beta,mean,std
def pred(model,q):
 b,m,s=model;return np.column_stack((np.ones(len(q['features'])),(q['features']-m)/s))@b
foldrows=[];slopes=[]
for subj in sorted({q['participant'] for q in rr}):
 fit=[dict(q) for q in rr if q['participant']!=subj];test=[dict(q) for q in rr if q['participant']==subj]
 a=fit_analytic(fit);by={k:fit_analytic([q for q in fit if q['activity']==k]).tolist() for k in ('place-plate','close-door')};slopes.append(dict(subject=subj,pooled=a.tolist(),mechanism=by))
 for q in fit+test:
  v=a[0]+a[1]*q['x'];q['residual']=q['target']-v;q['positive']=q['log5'].min(1)>v;q['negative']=q['log5'].max(1)<v
 m=fit_ridge(fit);s=fit_ridge(fit,True)
 for q in test:
  aligned=pred(m,q);sh=pred(s,q);target=q['residual'];r={k:q[k] for k in ('activity','participant','trial','sensor')}
  r.update(aligned_mae=float(np.mean(abs(aligned-target))),shuffled_mae=float(np.mean(abs(sh-target))),zero_mae=float(np.mean(abs(target))))
  for name,mask in [('positive',q['positive']),('negative',q['negative'])]:
   r[name+'_n']=int(mask.sum())
   for kind,v in [('aligned',aligned),('shuffled',sh)]:
    r[name+'_'+kind]=float(np.mean((v[mask]>0) if name=='positive' else (v[mask]<0))) if mask.any() else None
  foldrows.append(r)
def summarize(rows):
 out={}
 for k in ('aligned_mae','shuffled_mae','zero_mae','positive_aligned','negative_aligned','positive_shuffled','negative_shuffled'):
  by=collections.defaultdict(list)
  for q in rows:
   if q.get(k) is not None:by[q['participant'],q['activity'],q['trial']].append(q[k])
  part=collections.defaultdict(list)
  for (p,a,t),z in by.items():part[p].append(float(np.mean(z)))
  out[k]=float(np.mean([np.mean(v) for v in part.values()])) if part else None
 if all(out[k] is not None for k in ('positive_aligned','negative_aligned','positive_shuffled','negative_shuffled')):
  out['aligned_balanced']=(out['positive_aligned']+out['negative_aligned'])/2;out['shuffled_balanced']=(out['positive_shuffled']+out['negative_shuffled'])/2
 else:out['aligned_balanced']=out['shuffled_balanced']=None
 out['positive_windows']=sum(q['positive_n'] for q in rows);out['negative_windows']=sum(q['negative_n'] for q in rows);return out
by_sub={str(p):summarize([r for r in foldrows if r['participant']==p]) for p in sorted({r['participant'] for r in foldrows})};by_act={a:summarize([r for r in foldrows if r['activity']==a]) for a in ('place-plate','close-door')}
improve=lambda z:z['aligned_mae']<min(z['zero_mae'],z['shuffled_mae'])
ok_slope=all(z['pooled'][1]>0 and all(v[1]>0 for v in z['mechanism'].values()) for z in slopes)
ok_mae=sum(improve(z) for z in by_sub.values())>=4 and all(improve(z) for z in by_act.values())
ok_sign=all(z['aligned_balanced'] is not None and z['aligned_balanced']>max(.5,z['shuffled_balanced']) for z in by_act.values())
result={'spec':spec,'plan_sha':H((D/'transfer-gate-plan.json').read_bytes()),'slopes':slopes,'by_subject':by_sub,'by_activity':by_act,'all':summarize(foldrows),'checks':{'slope':ok_slope,'mae':ok_mae,'sign':ok_sign},'gate':bool(ok_slope and ok_mae and ok_sign)}
(D/'transfer-gate-result.json').write_bytes(canon(result));print(json.dumps(result,indent=2))
