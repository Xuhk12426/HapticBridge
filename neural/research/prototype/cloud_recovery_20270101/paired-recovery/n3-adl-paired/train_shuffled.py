"""Actual train-only ADL measured-response heads; no digital anchor/activation/calibration claim."""
import sys,pathlib,json,hashlib,collections,os,math,random,time
import numpy as np,torch
from torch import nn
from scipy.stats import spearmanr
from scipy.optimize import minimize
D=pathlib.Path(__file__).resolve().parent;OUT=D/'shuffled-control';OUT.mkdir(mode=0o700,exist_ok=True);W=pathlib.Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from n3_causal_tcn import N3CausalTCN
from n3_unpaired_descriptor import fused
H=lambda b:hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
seed=2027010154;torch.manual_seed(seed);np.random.seed(seed);rng=random.Random(seed)
plan=json.loads((D/'plan.private.json').read_bytes());assert H((D/'plan.private.json').read_bytes())=='ebfdaa13f81408da615dedf48b6d24de5a723d186e710bf31e7a76eedf15a5a4'
rec=[];bad=[]
for g in plan['chosen']:
 for r in g['rows']:
  key=H(canon([g['activity'],g['participant'],g['trial'],r['sensor']]))
  p=D/'evidence'/f'{key}.json';q=json.loads(p.read_bytes());assert q['key']==key and q['split']==g['split'] and q['participant']==g['participant'] and q['trial']==g['trial']
  if q['status']!='verified':bad.append(q);continue
  f=p.with_suffix('.npz');assert H(f.read_bytes())==q['npz_sha256'];v=np.load(f,allow_pickle=False);e=v['evidence'];ends=v['ends'];bands=v['bands'];native=v['native'];digital=v['digital']
  assert e.shape[1]==128 and bands.shape==(len(ends),5,3)
  sensor_log=.5*np.log(np.maximum(bands.sum(-1),1e-16));target=np.median(sensor_log,axis=1);shape=np.median(bands/np.maximum(bands.sum(-1,keepdims=True),1e-16),axis=1);shape/=np.maximum(shape.sum(-1,keepdims=True),1e-16)
  x=np.array([np.sqrt(np.mean(native[i-50:i]**2)) for i in ends]);z=np.array([np.sqrt(np.mean(digital[i-50:i]**2)) for i in ends])
  q.update(e=e,ends=ends,log5=sensor_log,target=target,shape=shape,raw=x,dig=z)
  rec.append(q)
fit=[x for x in rec if x['split']=='fit'];dev=[x for x in rec if x['split']=='development'];assert set(x['participant'] for x in fit).isdisjoint(x['participant'] for x in dev)
# Train-only low envelope per sensor/physical trial. No explicit contact-off label, so low is proxy, not ground truth inactivity.
floor={}
for i in range(1,6):
 z=np.array([np.quantile(x['target'],.20) for x in fit if x['sensor']==i]);m=float(np.median(z));s=float(1.4826*np.median(abs(z-m)))
 floor[i]={'median_log_g_q20':m,'robust_log_dispersion':s,'low':m+max(math.log(1.25),3*s),'high':m+max(math.log(2),6*s),'train_trials':len(z)}
for q in rec:
 f=floor[q['sensor']];a=q['log5'].min(1)>f['high'];n=q['log5'].max(1)<f['low'];assert not np.any(a&n);q['active']=a;q['low']=n;q['quiet']=(q['raw']>=10**(-70/20))&(q['raw']<=10**(-35/20));q['silent']=q['dig']<1/32768
# Balance physical trial/sensor views not windows.
def weighted_mean(vals,rs):
 groups=collections.defaultdict(list)
 for q,v in zip(rs,vals):groups[(q['activity'],q['trial'])].append(v)
 return float(np.mean([np.mean(x) for x in groups.values()]))
def flat(rs,k):return np.concatenate([q[k] for q in rs],axis=0)
center=weighted_mean([float(np.mean(q['target'])) for q in fit],fit)
scale=float(np.sqrt(weighted_mean([float(np.mean((q['target']-center)**2)) for q in fit],fit)));scale=max(scale,.5)
# Shared TRAIN feature scale. This is an optimization reparameterization of first linear map; folded exactly into raw-input weights after training.
feat_scale=np.sqrt(np.mean([np.mean(q['e'].astype(np.float64)**2,axis=0) for q in fit],axis=0))
feat_scale=np.maximum(feat_scale,1e-4); feat_scale[-2]=max(feat_scale[-2],1);feat_scale[-1]=max(feat_scale[-1],.05)
shape_prior=np.mean([q['shape'].mean(0) for q in fit],axis=0);shape_prior/=shape_prior.sum()
pprior=float(sum(q['active'].sum() for q in fit)/max(1,sum((q['active']|q['low']).sum() for q in fit)))
assert 0<pprior<1,'physical floor proxy labels degenerate; no training'
# Fit simple scalar causal analytic response and actual-rendered identity calibration on training only; no per-sensor or activity inputs.
def scalar_baseline(key):
 xx=np.concatenate([np.log(np.maximum(q[key],1e-7)) for q in fit]);yy=flat(fit,'target'); weights=np.concatenate([np.full(len(q['target']),1/len(q['target'])) for q in fit]);A=np.stack([np.ones_like(xx),xx],1)
 beta=np.linalg.solve(A.T@(weights[:,None]*A)+np.diag([1e-9,.1]),A.T@(weights*yy))
 lab=np.concatenate([q['active'].astype(float) for q in fit]);mask=np.concatenate([q['active']|q['low'] for q in fit]);Aw=A[mask];yw=lab[mask];ww=weights[mask];ww=ww*np.where(yw>0,.5/pprior,.5/(1-pprior))
 def fun(b):
  z=Aw@b;l=np.sum(ww*(np.logaddexp(0,z)-yw*z))+.01*np.sum(b[1:]**2);d=Aw.T@(ww*(1/(1+np.exp(-np.clip(z,-50,50)))-yw));d[1:]+=.02*b[1:];return l,d
 b=minimize(fun,np.zeros(2),jac=True,method='L-BFGS-B').x
 return beta,b
analytic=scalar_baseline('raw');identity=scalar_baseline('dig')
# Concrete digital-convention anchor audit, TRAIN only. No controller calibration claim.
# Fit log digital level to measured physical log-g in physically positive, already
# nonzero reference windows. Held fit participants and both mechanisms must have
# monotone positive relationship and lower macro MAE than constant reference.
def anchor_audit():
 folds=[]
 for subject in sorted({q['participant'] for q in fit}):
  aa=[q for q in fit if q['participant']!=subject]; bb=[q for q in fit if q['participant']==subject]
  def gather(rs):
   parts=[]
   for q in rs:
    m=q['active'] & (~q['silent'])
    if m.any():parts.append((q,q['target'][m],np.log(q['dig'][m])))
   return parts
  tr=gather(aa);te=gather(bb)
  if not tr or not te: folds.append(dict(subject=subject,status='insufficient_supported_positive'));continue
  x=np.concatenate([a[1] for a in tr]);y=np.concatenate([a[2] for a in tr]);wt=np.concatenate([np.full(len(a[1]),1/len(a[1])) for a in tr]);A=np.stack((np.ones_like(x),x),1)
  beta=np.linalg.solve(A.T@(wt[:,None]*A)+np.diag([1e-9,.1]),A.T@(wt*y));prior=float(np.sum(y*wt)/sum(wt));row=dict(subject=subject,slope=float(beta[1]),fit_windows=len(x),test_windows=sum(len(a[1]) for a in te),activities={})
  for act in sorted({a[0]['activity'] for a in te}):
   ss=[a for a in te if a[0]['activity']==act];errs=collections.defaultdict(list);pri=collections.defaultdict(list);cc=collections.defaultdict(list)
   for q,u,z in ss:
    pred=beta[0]+beta[1]*u;k=q['trial'];errs[k].append(float(np.mean(abs(pred-z))*20/math.log(10)));pri[k].append(float(np.mean(abs(prior-z))*20/math.log(10)))
    if len(u)>=3 and np.ptp(u)>0 and np.ptp(z)>0:
     val=float(spearmanr(u,z).statistic)
     if np.isfinite(val):cc[k].append(val)
   mac=lambda w:float(np.mean([np.mean(v) for v in w.values()])) if w else None
   row['activities'][act]=dict(trials=len(errs),mae_db=mac(errs),constant_mae_db=mac(pri),positive_rank=mac(cc),rank_trials=len(cc))
  folds.append(row)
 # Positive slopes all folds, at least two independent held fit groups per
 # mechanism and each mechanism improvement vs constant; no activation extrapolation yet.
 per={a:[v for f in folds for k,v in f.get('activities',{}).items() if k==a] for a in ('place-plate','close-door')}
 ok=all(f.get('slope',0)>0 for f in folds) and all(len(v)>=2 and all(x['mae_db']<x['constant_mae_db'] and x['positive_rank'] is not None and x['positive_rank']>0 for x in v) for v in per.values())
 return dict(scope='Existing renderer digital amplitude convention only on measured physical-positive nonzero windows; no actuator calibration and no baseline-silent extrapolation yet.',folds=folds,gate=bool(ok))
anchor=anchor_audit()
(OUT/'anchor-audit.json').write_bytes(canon(anchor))
print('digital anchor audit',anchor,flush=True)
# Report actual active/low/ambiguous and quiet prior to training. No label circularity with PCM output.
def counts(rs):
 return {k:int(sum(v for v in vs)) for k,vs in {'captures':[1 for q in rs],'windows':[len(q['ends']) for q in rs],'active':[q['active'].sum() for q in rs],'low_proxy':[q['low'].sum() for q in rs],'ambiguous':[(~(q['active']|q['low'])).sum() for q in rs],'quiet_active':[(q['quiet']&q['active']).sum() for q in rs],'renderer_silent_physical_positive':[(q['silent']&q['active']).sum() for q in rs]}.items()}
print('scopes',counts(fit),counts(dev),'pprior',pprior,'center',center,'scale',scale,flush=True)
# One matched group schedule, balanced by mechanism then participant, all five views jointly.
groups=collections.defaultdict(list)
for q in fit:groups[(q['activity'],q['participant'],q['trial'])].append(q)
acts=sorted(set(k[0] for k in groups));ps={a:sorted(set(k[1] for k in groups if k[0]==a)) for a in acts};gs={(a,p):sorted(k for k in groups if k[:2]==(a,p)) for a in acts for p in ps[a]}
schedule=[]
for step in range(400):
 a=acts[step%len(acts)];p=rng.choice(ps[a]);schedule.append(rng.choice(gs[a,p]))
(OUT/'schedule.private.json').write_bytes(canon(schedule));(OUT/'schedule.private.json').chmod(0o600)
# Match every fit capture to exactly one DIFFERENT physical trial/participant within
# the same activity/sensor, length nearest, preserving source-device/room shortcuts,
# label marginal and common event-relative phase. This is a negative control only.
from scipy.optimize import linear_sum_assignment
shuffle_plan=[];mapped={}
for act in acts:
 for sensor in range(1,6):
  rr=sorted([q for q in fit if q['activity']==act and q['sensor']==sensor],key=lambda q:q['key'])
  N=len(rr);assert N>2
  cost=np.array([[1e6 if x['participant']==y['participant'] else abs(len(x['target'])-len(y['target'])) for y in rr] for x in rr],dtype=float)
  # deterministic tie-breaking per donor-recipient digest; never influences integer length cost
  for i,x in enumerate(rr):
   for j,y in enumerate(rr):cost[i,j]+=int(H((x['key']+y['key']).encode())[:8],16)/2**32*1e-3
  ii,jj=linear_sum_assignment(cost)
  assert len(ii)==N and all(cost[i,j]<1e6 for i,j in zip(ii,jj))
  for i,j in zip(ii,jj):
   x,y=rr[i],rr[j];n,m=len(x['target']),len(y['target']);ix=np.rint(np.linspace(0,m-1,n)).astype(int)
   t=dict(x)
   for k in ('target','shape','log5','active','low'):t[k]=y[k][ix].copy()
   mapped[x['key']]=t
   shuffle_plan.append(dict(receiving_capture=x['key'],donor_capture=y['key'],activity=act,sensor=sensor,recipient_trial=x['trial'],donor_trial=y['trial'],recipient_participant=x['participant'],donor_participant=y['participant'],donor_relative_phase_indices=ix.tolist()))
assert set(mapped)=={q['key'] for q in fit}
(OUT/'shuffle-plan.private.json').write_bytes(canon(shuffle_plan));(OUT/'shuffle-plan.private.json').chmod(0o600)
groups={k:[mapped[q['key']] for q in v] for k,v in groups.items()}
S=torch.tensor(feat_scale,dtype=torch.float32)
class TCN(nn.Module):
 def __init__(self):
  super().__init__();self.backbone=N3CausalTCN(width=20,max_log_gain=[0.]*18);self.backbone.output.requires_grad_(False);self.decoder=nn.Linear(20,5)
 def forward(self,e,ends):
  # Exact shared TCN topology, train-only diagonal reparameterization of first linear layer.
  e=e[None];h=torch.nn.functional.silu(self.backbone.input(e/S)).transpose(1,2);sc=[]
  for j,b in enumerate(self.backbone.blocks):
   h,_=b(h)
   if j in (1,3,5):sc.append(h)
  v,g=self.backbone.fuse(torch.cat(sc,1)).chunk(2,1);h=(h+torch.tanh(v)*torch.sigmoid(g)).transpose(1,2)[0]
  # 250ms causal pooling training-only head, no added runtime activation delay.
  c=torch.cat((torch.zeros((1,h.shape[1]),dtype=h.dtype),h.cumsum(0)),0);w=(c[ends]-c[ends-50])/50
  return self.decoder(w)
 def folded(self):
  from copy import deepcopy
  b=deepcopy(self.backbone)
  with torch.no_grad():b.input.weight.div_(S)
  return b
class Linear(nn.Module):
 def __init__(self):super().__init__();self.head=nn.Linear(256,5)
 def forward(self,e,ends):
  e=e/S;c=torch.cat((torch.zeros((1,e.shape[1]),dtype=e.dtype),e.cumsum(0)),0)
  w=(c[ends]-c[ends-50])/50;prior=(c[ends-50]-c[(ends-100).clamp_min(0)])/torch.minimum(torch.tensor(50),ends-50)[:,None]
  return self.head(torch.cat((w,prior),-1))
def tensor(q):return torch.tensor(q['e']),torch.tensor(q['ends'])
def loss(model,q):
 x,ends=tensor(q);y=model(x,ends);t=torch.tensor((q['target']-center)/scale,dtype=torch.float32);a=torch.tensor(q['active']);n=torch.tensor(q['low']);mask=a|n
 # All measured log energies (incl inactive/ambiguous) retain absolute g scale. Interval spread dampens alignment uncertainty, not amplitude.
 spread=torch.tensor(np.ptp(q['log5'],axis=1)/scale,dtype=torch.float32);lw=1/(1+spread)
 l=(torch.nn.functional.smooth_l1_loss(y[:,0],t,reduction='none')*lw).sum()/lw.sum()
 if mask.any():
  weights=torch.where(a[mask],torch.tensor(.5/pprior),torch.tensor(.5/(1-pprior)))
  c=(torch.nn.functional.binary_cross_entropy_with_logits(y[mask,1],a[mask].float(),reduction='none')*weights).mean()
 else:c=y[:,1].sum()*0
 if a.any():
  s=torch.tensor(q['shape'][q['active']],dtype=torch.float32)
  shp=-(s*torch.log_softmax(y[a,2:],-1)).sum(1).mean()
 else:shp=y[:,2:].sum()*0
 return l+c+shp
def pred(model,q):
 e,en=tensor(q)
 with torch.no_grad():y=model(e,en);return y[:,0].numpy()*scale+center,torch.sigmoid(y[:,1]).numpy(),torch.softmax(y[:,2:],-1).numpy()
def base_pred(kind,q):
 z=np.ones(len(q['target']))
 if kind=='zero':return z*math.log(1e-8),z*0,np.zeros((len(z),3))
 if kind=='constant_train_prior':return z*center,z*pprior,np.tile(shape_prior,(len(z),1))
 key='raw' if kind=='analytic_raw' else 'dig';bb=analytic if key=='raw' else identity;a=np.stack((z,np.log(np.maximum(q[key],1e-7))),1);return a@bb[0],1/(1+np.exp(-np.clip(a@bb[1],-50,50))),np.tile(shape_prior,(len(z),1))
def corr(x,y):
 if len(x)<3 or np.ptp(x)==0 or np.ptp(y)==0:return None
 v=float(spearmanr(x,y).statistic);return v if np.isfinite(v) else None
def eval_preds(preds,rs):
 rows=[]
 for q,(y,p,s) in zip(rs,preds):
  a,n,quiet,silent=q['active'],q['low'],q['quiet'],q['silent'];z=q['target'];r={'activity':q['activity'],'participant':q['participant'],'trial':q['trial'],'sensor':q['sensor'],'count':len(z),'db_mae':float(np.mean(abs(y-z))*20/math.log(10)),'db_bias':float(np.mean(y-z)*20/math.log(10)),'correlation':corr(y,z),'raw_correlation':corr(q['raw'],z),'renderer_correlation':corr(q['dig'],z),'interval_db_mae':float(np.mean(np.maximum(0,np.maximum(q['log5'].min(1)-y,y-q['log5'].max(1))))*20/math.log(10))}
  for name,m in [('active',a),('quiet_active',a&quiet),('renderer_silent_positive',a&silent),('low_proxy',n),('ambiguous',~(a|n))]:
   r[name+'_count']=int(m.sum())
   r[name+'_db_mae']=float(np.mean(abs(y[m]-z[m]))*20/math.log(10)) if m.any() else None
   r[name+'_pred_active']=float(np.mean(p[m]>=.5)) if m.any() else None
   if name in ('active','quiet_active','renderer_silent_positive'):r[name+'_shape_l1']=float(np.mean(abs(s[m]-q['shape'][m]).sum(1))) if m.any() else None
  rows.append(r)
 metrics={};keys=[k for k in rows[0] if k not in ('activity','participant','trial','sensor','count') and not k.endswith('_count')]
 for act in ('all',*acts):
  rr=[r for r in rows if act=='all' or r['activity']==act];m={}
  for k in keys:
   by=collections.defaultdict(list)
   for r in rr:
    if r[k] is not None:by[(r['activity'],r['trial'])].append(r[k])
   group={key:float(np.mean(v)) for key,v in by.items()}
   m[k]={'trial_macro':float(np.mean(list(group.values()))) if group else None,'groups':len(group),'sensor_views':sum(len(v) for v in by.values())}
  metrics[act]=m
 return {'metrics':metrics,'rows':rows}
models={'linear':Linear(),'scratch_tcn':TCN()}
opts={k:torch.optim.Adam(m.parameters(),lr=.003) for k,m in models.items()}
history=[]
def evaluate(step):
 out={'step':step,'fit_counts':counts(fit),'development_counts':counts(dev),'comparisons':{}}
 for split,rs in [('fit',fit),('development',dev)]:
  out['comparisons'][split]={k:eval_preds([base_pred(k,q) for q in rs],rs) for k in ('zero','constant_train_prior','analytic_raw','identity_renderer')}
  for k,m in models.items():out['comparisons'][split][k]=eval_preds([pred(m,q) for q in rs],rs)
 history.append(out)
 print('eval',step,{k:{z:v['metrics']['all'][z]['trial_macro'] for z in ('db_mae','correlation','active_pred_active','quiet_active_pred_active','low_proxy_pred_active','renderer_silent_positive_pred_active','active_shape_l1')} for k,v in out['comparisons']['development'].items()},flush=True)
evaluate(0)
for step,key in enumerate(schedule,1):
 for k,m in models.items():
  opt=opts[k];opt.zero_grad(set_to_none=True);ls=torch.stack([loss(m,q) for q in groups[key]]).mean();ls.backward()
  assert all(torch.isfinite(p.grad).all() for p in m.parameters() if p.grad is not None)
  opt.step()
 if step%25==0:print('step',step,'last',float(ls.detach()),flush=True)
 if step in (100,200,400):evaluate(step)
 if step%100==0:
  cp={'step':step,'models':{k:m.state_dict() for k,m in models.items()},'optimizers':{k:o.state_dict() for k,o in opts.items()},'feature_scale':S,'target_center':center,'target_scale':scale,'floor':floor,'plan_sha':H((D/'plan.private.json').read_bytes()),'schedule_sha':H((OUT/'schedule.private.json').read_bytes())}
  p=OUT/f'checkpoint-{step:04}.pt';torch.save(cp,p);p.chmod(0o600)
# Verify exact trunk topology and raw input folding with actual development evidence, identity unchanged/no gain training.
m=models['scratch_tcn'];bb=m.folded().eval();q=dev[0];e,en=tensor(q);ee=e[None]
with torch.no_grad():
 h,_=fused(bb,ee);h=h[0];c=torch.cat((torch.zeros((1,h.shape[1])),h.cumsum(0)),0);fold=m.decoder((c[en]-c[en-50])/50);orig=m(e,en);o,state,det=bb(ee,return_details=True)
 assert torch.allclose(fold,orig,rtol=1e-5,atol=1e-5) and torch.equal(o,ee) and torch.equal(det['gain'],torch.ones_like(det['gain']))
 parts=[];st=None
 for i in range(0,len(e),37):hh,st=fused(bb,ee[:,i:i+37],st);parts.append(hh)
 parity=float((torch.cat(parts,1)-h[None]).abs().max());assert parity<1e-5
receipt=dict(scope='Matched negative control: physical sensor sequence permuted among different fit participants within activity/sensor, nearest-length donor and relative event-time grid; unchanged dev targets/schedule. Actual measured-response/haptic-related scratch auxiliary head only. No digital anchor to calibrated controller response; gain head zero identity; no tactile GO. ADL low floor proxy not verified off-contact. No official sealed data decoded. Exact global source amplitude retained. Folded raw TCN topology verified.',plan_sha=H((D/'plan.private.json').read_bytes()),schedule_sha=H((OUT/'schedule.private.json').read_bytes()),extract_sha=H((D/'extraction-summary.json').read_bytes()),seed=seed,shuffle_sha=H((OUT/'shuffle-plan.private.json').read_bytes()),updates=400,invalid=len(bad),fit_counts=counts(fit),development_counts=counts(dev),floor=floor,center=center,scale=scale,feature_scale=feat_scale.tolist(),analytic_coeffs=[x.tolist() for x in analytic],identity_coeffs=[x.tolist() for x in identity],pprior=pprior,anchor=anchor,fold_max_abs=float((fold-orig).abs().max()),stream_max_abs=parity,history=history,checkpoint_sha=H((OUT/'checkpoint-0400.pt').read_bytes()))
(OUT/'results.private.json').write_bytes(canon(receipt));(OUT/'results.private.json').chmod(0o600)
summary={**{k:v for k,v in receipt.items() if k!='history'},'history':[{'step':z['step'],'fit':{k:v['metrics'] for k,v in z['comparisons']['fit'].items()},'development':{k:v['metrics'] for k,v in z['comparisons']['development'].items()}} for z in history]}
(OUT/'summary.sanitized.json').write_bytes(canon(summary));print('done',H((OUT/'summary.sanitized.json').read_bytes()),flush=True)
