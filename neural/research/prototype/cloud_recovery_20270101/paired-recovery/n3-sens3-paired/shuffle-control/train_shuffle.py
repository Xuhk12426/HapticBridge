"""Actual NC-only measured-response learning; independent material internal dev, no calibrated digital gain."""
import sys,pathlib,json,hashlib,collections,math,random,copy
import numpy as np,torch
from torch import nn
from scipy.stats import spearmanr
from scipy.optimize import minimize
W=pathlib.Path.cwd();OUT=pathlib.Path(__file__).resolve().parent;D=OUT.parent;sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from n3_causal_tcn import N3CausalTCN
from n3_unpaired_descriptor import fused
H=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+'\n').encode()
P=D/'plan.private.json';assert H(P.read_bytes())=='ab7bb05bbfad20cc2b31f629bc69c96498f8e626a0868d6cfb80f7ce27ebc21b';plan=json.loads(P.read_bytes())
torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);seed=2027010157;torch.manual_seed(seed);rng=random.Random(seed)
rec=[]
for r in plan['rows']:
 p=D/'evidence'/f'Material{r["material"]}-{r["participant"]}.json';q=json.loads(p.read_bytes());assert all(q[k]==r[k] for k in r) and q['identity'];f=p.with_suffix('.npz');assert H(f.read_bytes())==q['npz_sha'];z=np.load(f,allow_pickle=False)
 q.update(e=z['evidence'],ends=z['ends'],bands=z['bands'],force=z['force'],cal_f=z['cal_f'],cal_b=z['cal_b'],raw=np.array([np.sqrt(np.mean(z['native'][i-50:i]**2)) for i in z['ends']]),dig=np.array([np.max(z['digital'][i-50:i]) for i in z['ends']]))
 q['log5']=.5*np.log(np.maximum(q['bands'].sum(-1),1e-16));q['target']=np.median(q['log5'],axis=1);shape=np.median(q['bands']/np.maximum(q['bands'].sum(-1,keepdims=True),1e-16),axis=1);q['shape']=shape/np.maximum(shape.sum(1,keepdims=True),1e-16);rec.append(q)
fit=[q for q in rec if q['split']=='fit'];dev=[q for q in rec if q['split']=='dev'];assert len(fit)==60 and len(dev)==20 and set(q['material'] for q in fit).isdisjoint(q['material'] for q in dev)
def robust(x):
 m=float(np.median(x));return m,float(1.4826*np.median(abs(x-m)))
# Low-force 25% windows from fit only; not a proven absence ground truth. Noise floor measured separately per participant; never uses renderer/audio.
floors={}
for p in sorted({q['participant'] for q in fit}):
 force=[];acc=[]
 for q in fit:
  if q['participant']!=p:continue
  ii=np.argsort(q['cal_f'])[:5];force.extend(q['cal_f'][ii]);acc.extend(.5*np.log(np.maximum(q['cal_b'][ii].sum(-1),1e-16)))
 fm,fd=robust(np.array(force));am,ad=robust(np.array(acc));floors[p]=dict(force_median=fm,force_mad=fd,force_low=fm+max(3*fd,.01),force_high=fm+max(6*fd,.10),acc_log_median=am,acc_log_mad=ad,acc_low=am+max(3*ad,math.log(1.25)),acc_high=am+max(6*ad,math.log(2)),fit_low_windows=len(force))
for q in rec:
 f=floors[q['participant']];q['active']=(q['force'].min(1)>f['force_high'])&(q['log5'].min(1)>f['acc_high']);q['low']=(q['force'].max(1)<f['force_low'])&(q['log5'].max(1)<f['acc_low']);q['quiet']=(q['raw']>=10**(-70/20))&(q['raw']<=10**(-35/20));q['silent']=q['dig']==0;assert not np.any(q['active']&q['low'])
def flat(rs,k):return np.concatenate([q[k] for q in rs])
def counts(rs):
 return dict(materials=len({r['material'] for r in rs}),sessions=len(rs),windows=sum(len(q['ends']) for q in rs),active=sum(int(q['active'].sum()) for q in rs),quiet_active=sum(int((q['active']&q['quiet']).sum()) for q in rs),silent_positive=sum(int((q['active']&q['silent']).sum()) for q in rs),low_proxy=sum(int(q['low'].sum()) for q in rs),ambiguous=sum(int((~(q['active']|q['low'])).sum()) for q in rs),actual_nonzero_windows=sum(int((~q['silent']).sum()) for q in rs))
print('floors',floors,'counts',counts(fit),counts(dev),flush=True)
# Target observability and current digital convention support, separate from labels.
def support_audit(rs):
 rows=[]
 for q in rs:
  vals=[]
  for end in q['ends']:
   b=q['e'][end-50:end,:126].reshape(50,18,7);vals.append(float(np.max(b[...,:2])))
  seen=np.array(vals)>0;a=q['active'];s=q['silent'];
  def rho(x,y):
   if len(x)<3 or np.ptp(x)==0 or np.ptp(y)==0:return None
   r=float(spearmanr(x,y).statistic);return r if np.isfinite(r) else None
  rows.append(dict(material=q['material'],participant=q['participant'],physical_positive=int(a.sum()),positive_with_observed_acoustic_evidence=int((a&seen).sum()),silent_positive_with_observed_evidence=int((a&s&seen).sum()),nonzero_positive=int((a&~s).sum()),raw_acc_rho=rho(q['raw'],q['target']),digital_acc_rho=rho(q['dig'],q['target']),positive_native_rho=rho(q['raw'][a],q['target'][a])))
 out={k:sum(r[k] for r in rows) for k in ('physical_positive','positive_with_observed_acoustic_evidence','silent_positive_with_observed_evidence','nonzero_positive')};out['digital_anchor_materials']=len({r['material'] for r in rows if r['nonzero_positive']>0});out['rows']=rows
 for k in ('raw_acc_rho','digital_acc_rho','positive_native_rho'):
  g=collections.defaultdict(list)
  for r in rows:
   if r[k] is not None:g[r['material']].append(r[k])
  out[k]={'macro':float(np.mean([np.mean(v) for v in g.values()])) if g else None,'materials':len(g)}
 return out
support={'fit':support_audit(fit),'dev':support_audit(dev)}
(OUT/'support-audit.private.json').write_bytes(canon(support));print('support', {k:{a:b for a,b in v.items() if a!='rows'} for k,v in support.items()},flush=True)

# Prespecified negative control: independently permute temporal target positions within each fit recording, keeping all target fields correlated and source/material marginals. Dev remains original. No model or budget change.
shuffle_rng=np.random.default_rng(2027010157001);permutation=[]
for q in fit:
 ii=shuffle_rng.permutation(len(q['target']));permutation.append(dict(material=q['material'],participant=q['participant'],permutation=ii.tolist()))
 for k in ('target','shape','active','low','log5','bands','force'):q[k]=q[k][ii]
(OUT/'permutations.private.json').write_bytes(canon(permutation));(OUT/'permutations.private.json').chmod(0o600)
center=float(np.mean(flat(fit,'target')));scale=max(float(np.std(flat(fit,'target'))),.5);pprior=float(sum(q['active'].sum() for q in fit)/sum((q['active']|q['low']).sum() for q in fit));assert 0<pprior<1
shapeprior=flat(fit,'shape').mean(0);shapeprior/=shapeprior.sum()
# Measured-response targets in source units; scale used only as shared train optimization reparameterization, not per-source normalization.
feat=np.sqrt(np.mean([np.mean(q['e'].astype('f8')**2,axis=0) for q in fit],axis=0));feat=np.maximum(feat,1e-4);feat[-2]=max(feat[-2],1);feat[-1]=max(feat[-1],.05);S=torch.tensor(feat,dtype=torch.float32)
def scalar(k):
 x=np.log(np.maximum(flat(fit,k),1e-7));y=flat(fit,'target');A=np.stack([np.ones(len(x)),x],1);beta=np.linalg.solve(A.T@A+np.diag([1e-8,.1]),A.T@y)
 m=flat(fit,'active')|flat(fit,'low');X=A[m];l=flat(fit,'active')[m].astype(float);w=np.where(l>0,.5/pprior,.5/(1-pprior))
 def fn(b):
  z=X@b;return float(np.mean(w*(np.logaddexp(0,z)-l*z))+.01*b[1]**2),X.T@(w*(1/(1+np.exp(-np.clip(z,-50,50)))-l))/len(l)+np.array([0,.02*b[1]])
 b=minimize(fn,np.zeros(2),method='L-BFGS-B',jac=True).x;return beta,b
analytic=scalar('raw');identity=scalar('dig')
class TCN(nn.Module):
 def __init__(self):
  super().__init__();self.backbone=N3CausalTCN(width=20,max_log_gain=[0.]*18);self.backbone.output.requires_grad_(False);self.head=nn.Linear(20,5)
 def forward(self,e,ends):
  h=torch.nn.functional.silu(self.backbone.input(e[None]/S)).transpose(1,2);sc=[]
  for j,b in enumerate(self.backbone.blocks):
   h,_=b(h)
   if j in (1,3,5):sc.append(h)
  v,g=self.backbone.fuse(torch.cat(sc,1)).chunk(2,1);h=(h+torch.tanh(v)*torch.sigmoid(g)).transpose(1,2)[0];c=torch.cat((torch.zeros((1,h.shape[-1])),h.cumsum(0)),0);return self.head((c[ends]-c[ends-50])/50)
 def folded(self):
  b=copy.deepcopy(self.backbone)
  with torch.no_grad():b.input.weight.div_(S)
  return b
class Linear(nn.Module):
 def __init__(self):super().__init__();self.head=nn.Linear(256,5)
 def forward(self,e,ends):
  h=e/S;c=torch.cat((torch.zeros((1,h.shape[-1])),h.cumsum(0)),0);w=(c[ends]-c[ends-50])/50;prior=(c[ends-50]-c[(ends-100).clamp_min(0)])/torch.minimum(torch.tensor(50),ends-50)[:,None];return self.head(torch.cat((w,prior),-1))
def tensor(q):return torch.tensor(q['e']),torch.tensor(q['ends'])
def loss(m,q):
 e,n=tensor(q);p=m(e,n);y=torch.tensor((q['target']-center)/scale,dtype=torch.float32);a=torch.tensor(q['active']);l=torch.tensor(q['low']);amb=~(a|l);u=torch.tensor(np.ptp(q['log5'],axis=1)/scale,dtype=torch.float32);err=torch.nn.functional.smooth_l1_loss(p[:,0],y,reduction='none');parts=[(err[z]/(1+u[z])).sum()/(1/(1+u[z])).sum() for z in (a,l,amb) if z.any()];reg=torch.stack(parts).mean()
 al=a|l;cla=torch.nn.functional.binary_cross_entropy_with_logits(p[al,1],a[al].float(),reduction='none') if al.any() else p[:,1].sum()*0
 cla=(cla*torch.where(a[al],torch.tensor(.5/pprior),torch.tensor(.5/(1-pprior)))).mean() if al.any() else cla
 shp=-(torch.tensor(q['shape'][q['active']],dtype=torch.float32)*torch.log_softmax(p[a,2:],-1)).sum(1).mean() if a.any() else p[:,2:].sum()*0
 return reg+cla+shp
def pred(m,q):
 with torch.no_grad():p=m(*tensor(q));return p[:,0].numpy()*scale+center,torch.sigmoid(p[:,1]).numpy(),torch.softmax(p[:,2:],-1).numpy()
def baseline(k,q):
 z=np.ones(len(q['ends']));s=np.tile(shapeprior,(len(z),1))
 if k=='zero':return z*math.log(1e-8),z*0,s*0
 if k=='constant':return z*center,z*pprior,s
 key='raw' if k=='analytic' else 'dig';b=analytic if k=='analytic' else identity;A=np.stack((z,np.log(np.maximum(q[key],1e-7))),1);return A@b[0],1/(1+np.exp(-np.clip(A@b[1],-50,50))),s
def evaluate(rs,pp):
 rows=[]
 for q,(y,p,s) in zip(rs,pp):
  z=q['target'];a=q['active'];l=q['low'];row=dict(material=q['material'],participant=q['participant'],mae_db=float(np.mean(abs(y-z))*20/math.log(10)),bias_db=float(np.mean(y-z)*20/math.log(10)),interval_mae_db=float(np.mean(np.maximum(0,np.maximum(q['log5'].min(1)-y,y-q['log5'].max(1))))*20/math.log(10)))
  val=float(spearmanr(y,z).statistic) if np.ptp(y)>0 and np.ptp(z)>0 else float('nan');row['rho']=val if np.isfinite(val) else None
  for k,m in [('active',a),('quiet_active',a&q['quiet']),('silent_positive',a&q['silent']),('low_proxy',l),('ambiguous',~(a|l))]:
   row[k+'_count']=int(m.sum());row[k+'_mae_db']=float(np.mean(abs(y[m]-z[m]))*20/math.log(10)) if m.any() else None;row[k+'_pred_active']=float(np.mean(p[m]>=.5)) if m.any() else None
   if k in ('active','quiet_active','silent_positive'):row[k+'_shape_l1']=float(np.mean(abs(s[m]-q['shape'][m]).sum(1))) if m.any() else None
  rows.append(row)
 result={}
 for k in rows[0]:
  if k in ('material','participant') or k.endswith('_count'):continue
  by=collections.defaultdict(list)
  for r in rows:
   if r[k] is not None:by[r['material']].append(r[k])
  result[k]={'macro':float(np.mean([np.mean(v) for v in by.values()])) if by else None,'materials':len(by)}
 return {'metrics':result,'rows':rows}
_=Linear();models={'scratch_tcn':TCN()};opts={k:torch.optim.Adam(m.parameters(),lr=.003) for k,m in models.items()};groups=collections.defaultdict(list)
for q in fit:groups[q['material']].append(q)
schedule=[]
for ep in range(6):
 ks=sorted(groups);rng.shuffle(ks);schedule.extend(ks)
assert len(schedule)==180;(OUT/'schedule.json').write_bytes(canon(schedule));history=[]
def ev(step):
 out={'step':step,'dev':{},'fit':{}}
 for split,rs in [('fit',fit),('dev',dev)]:
  for k in ('zero','constant','analytic','identity'):out[split][k]=evaluate(rs,[baseline(k,q) for q in rs])
  for k,m in models.items():out[split][k]=evaluate(rs,[pred(m,q) for q in rs])
 history.append(out);print('eval',step,{k:{z:v['metrics'][z]['macro'] for z in ('mae_db','rho','active_pred_active','quiet_active_pred_active','low_proxy_pred_active','silent_positive_pred_active','active_shape_l1')} for k,v in out['dev'].items()},flush=True)
ev(0)
for i,g in enumerate(schedule,1):
 for k,m in models.items():
  opt=opts[k];opt.zero_grad();ls=torch.stack([loss(m,q) for q in groups[g]]).mean();ls.backward();assert all(torch.isfinite(p.grad).all() for p in m.parameters() if p.grad is not None);opt.step()
 if i%30==0:print('step',i,float(ls.detach()),flush=True)
 if i in (60,120,180):
  ev(i);cp=OUT/f'checkpoint-{i:03}.pt';torch.save(dict(step=i,model={k:v.state_dict() for k,v in models.items()},optimizer={k:v.state_dict() for k,v in opts.items()},feature_scale=S,center=center,scale=scale,floors=floors,plan_sha=H(P.read_bytes()),schedule_sha=H((OUT/'schedule.json').read_bytes())),cp);cp.chmod(0o600)
# Verify folded raw-input backbone is causal and streaming-equivalent; output head frozen identity, not deployable learned gains.
m=models['scratch_tcn'];bb=m.folded();q=dev[0];e,en=tensor(q);ee=e[None]
with torch.no_grad():
 h,_=fused(bb,ee);hh=h[0];c=torch.cat((torch.zeros((1,hh.shape[1])),hh.cumsum(0)),0);fold=m.head((c[en]-c[en-50])/50);direct=m(e,en);o,state,details=bb(ee,return_details=True);assert torch.equal(o,ee) and torch.allclose(fold,direct,atol=1e-5,rtol=1e-5)
 st=None;chunks=[]
 for j in range(0,len(e),37):x,st=fused(bb,ee[:,j:j+37],st);chunks.append(x)
 streaming=float((torch.cat(chunks,1)-h).abs().max());prefix=float((fused(bb,ee[:,:len(e)//2])[0]-h[:,:len(e)//2]).abs().max())
 assert streaming<1e-5 and prefix<1e-5
res=dict(scope='NC SENS3 matched within-record fit temporal-target shuffle negative control; dev unmodified; no tactile output claim',plan_sha=H(P.read_bytes()),floors=floors,fit=counts(fit),dev=counts(dev),clock=dict(ratio=plan['clock_ratio'],offset=plan['clock_offset'],sensitivity=plan['clock_sensitivity']),updates=180,prior=pprior,center=center,scale=scale,history=history,causal=dict(fold_max_abs=float((fold-direct).abs().max()),stream_max_abs=streaming,prefix_max_abs=prefix,identity=True),gain_anchor=dict(qualified=False,reason='No documented conversion from sensor raw acceleration to controller amplitude; no qualified independent mapping. Native baseline inactivity is not a veto. No gain fit or activation.',support={k:{a:b for a,b in v.items() if a!='rows'} for k,v in support.items()}))
(OUT/'result.private.json').write_bytes(canon(res));(OUT/'result.private.json').chmod(0o600);summary={k:v for k,v in res.items() if k!='history'};summary['history']=[{'step':r['step'],'dev':{k:v['metrics'] for k,v in r['dev'].items()},'fit':{k:v['metrics'] for k,v in r['fit'].items()}} for r in history];(OUT/'summary.sanitized.json').write_bytes(canon(summary));print('FINISHED',H((OUT/'summary.sanitized.json').read_bytes()),flush=True)
