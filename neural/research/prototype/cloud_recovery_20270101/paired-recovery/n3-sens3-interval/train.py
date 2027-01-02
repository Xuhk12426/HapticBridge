"""Prospectively frozen interval-censored physical event/absolute response diagnostic. NC only; no gain output."""
import pathlib,sys,json,hashlib,math,collections,random,copy
import numpy as np,torch
from torch import nn
from scipy.optimize import minimize
from scipy.stats import spearmanr,rankdata
W=pathlib.Path.cwd();D=pathlib.Path(__file__).resolve().parent;S=D.parent/'n3-sens3-paired';sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from n3_causal_tcn import N3CausalTCN
from n3_unpaired_descriptor import fused
H=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:(json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode();P=D/'plan.private.json';assert H(P.read_bytes())=='c520f6260c3b3f47e34d8c0bfb4a21897e2bec4f59f028683def25d96670c0be';plan=json.loads(P.read_bytes())
torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);seed=plan['seed'];torch.manual_seed(seed);rng=random.Random(seed);srng=np.random.default_rng(seed+1)
def amplitude(acc,lo,hi):
 lo=max(0,round(lo*10000));hi=min(len(acc),round(hi*10000));assert hi-lo>=500
 z=np.lib.stride_tricks.sliding_window_view(acc[lo:hi],500,axis=0)[::100].transpose(0,2,1).copy();z-=z.mean(axis=1,keepdims=True);win=np.hanning(500);spec=np.abs(np.fft.rfft(z*win[None,:,None],axis=1))**2;fr=np.fft.rfftfreq(500,1/10000);p=spec[:,(fr>=20)&(fr<240)].sum((1,2))*2/(500*np.sum(win*win)*3);return float(.5*np.log(max(float(p.max()),1e-16)))
rec=[];target_receipts=[]
for i,q in enumerate(plan['rows']):
 m,s=q['material'],q['participant'];key=f'Material{m}-{s}';r=json.loads((S/'evidence'/f'{key}.json').read_bytes());npz=S/'evidence'/f'{key}.npz';assert H(npz.read_bytes())==r['npz_sha'];v=np.load(npz,allow_pickle=False);e=v['evidence'];native=v['native'];digital=v['digital'];path=W/'n3-sens3-nc/source'/f'Material{m}'/'Tapping_Hardness'/s/'accelerations.csv';assert H(path.read_bytes())==r['raw_sha']['accelerations.csv'];acc=np.loadtxt(path,delimiter=',');assert acc.shape==(50000,3) and np.isfinite(acc).all()
 bags=[]
 for t in q['sensor_force_times']:
  midpoint=round((plan['ratio']*t+plan['offset'])*200);lo=midpoint-20;hi=midpoint+20;assert lo>=0 and hi<=len(e)
  bags.append(dict(lo=lo,hi=hi,positive=True,source_target_log_rms=amplitude(acc,t-.1,t+.1),sensor_time=t))
 pos=bags.copy();f=plan['floor'][s];log5=.5*np.log(np.maximum(v['bands'].sum(-1),1e-16));low=(v['force'].max(1)<f['force_low'])&(log5.max(1)<f['acc_low'])
 for end in v['ends'][low]:
  mid=int(end)-25;lo=mid-20;hi=mid+20;assert hi-lo==40
  if any(lo<x['hi'] and hi>x['lo'] for x in pos):continue
  a=((lo/200)-.1-plan['offset'])/plan['ratio'];b=((hi/200)+.1-plan['offset'])/plan['ratio'];bags.append(dict(lo=lo,hi=hi,positive=False,source_target_log_rms=amplitude(acc,a,b),sensor_time=(mid/200-plan['offset'])/plan['ratio']))
 bags.sort(key=lambda x:x['lo']);assert all(x['hi']-x['lo']==40 for x in bags) and all(x['hi']<=y['lo'] for x,y in zip(bags,bags[1:]));assert sum(x['positive'] for x in bags)==3
 for b in bags:
  a=native[b['lo']:b['hi']];d=digital[b['lo']:b['hi']];b.update(native_peak_rms=float(a.max()),native_quiet=bool(10**(-70/20)<=a.max()<=10**(-35/20)),native_observable=bool(a.max()>1/32768),baseline_silent=bool(np.max(d)==0),baseline_peak=float(np.max(d)))
 t={**q,'evidence_sha':r['evidence_sha'],'target_bags':bags};target_receipts.append(t)
 rec.append(dict(material=m,participant=s,split=q['split'],e=e,indices=np.array([np.arange(b['lo'],b['hi']) for b in bags],dtype=np.int64),y=np.array([b['positive'] for b in bags]),amp=np.array([b['source_target_log_rms'] for b in bags]),raw=np.array([b['native_peak_rms'] for b in bags]),quiet=np.array([b['native_quiet'] for b in bags]),observable=np.array([b['native_observable'] for b in bags]),silent=np.array([b['baseline_silent'] for b in bags]),bags=bags))
 if (i+1)%20==0:print('extracted',i+1,flush=True)
(D/'target-receipts.private.json').write_bytes(canon(target_receipts));(D/'target-receipts.private.json').chmod(0o600)
fit=[q for q in rec if q['split']=='fit'];dev=[q for q in rec if q['split']=='dev'];assert len(fit)==60 and len(dev)==20 and set(q['material'] for q in fit).isdisjoint(q['material'] for q in dev)
def flat(rs,k):return np.concatenate([q[k] for q in rs])
def counts(rs):
 y=flat(rs,'y');s=flat(rs,'silent');q=flat(rs,'quiet');o=flat(rs,'observable');return dict(materials=len({r['material'] for r in rs}),sessions=len(rs),positive=int(y.sum()),low_proxy=int((~y).sum()),quiet_positive=int((q&y).sum()),silent_positive=int((y&s).sum()),silent_positive_observable=int((y&s&o).sum()),low_proxy_baseline_nonzero=int((~y&~s).sum()))
print('counts',counts(fit),counts(dev),flush=True)
center=float(np.mean(flat(fit,'amp')));scale=max(float(np.std(flat(fit,'amp'))),.5);prior=float(np.mean(flat(fit,'y')));assert 0<prior<1
feat=np.sqrt(np.mean([np.mean(q['e'].astype('f8')**2,axis=0) for q in fit],axis=0));feat=np.maximum(feat,1e-4);feat[-2]=max(feat[-2],1);feat[-1]=max(feat[-1],.05);F=torch.tensor(feat,dtype=torch.float32)
# Analytic raw energy matched train-only logistic and log-amplitude calibration. No privileged measured event timing as runtime input.
xx=np.log(np.maximum(flat(fit,'raw'),1e-7));A=np.stack((np.ones(len(xx)),xx),1);yy=flat(fit,'y').astype(float);ys=flat(fit,'amp');w=np.where(yy>0,.5/prior,.5/(1-prior));beta=np.linalg.solve(A.T@(w[:,None]*A)+np.diag([1e-8,.1]),A.T@(w*ys))
def logistic(b):
 z=A@b;return float(np.mean(w*(np.logaddexp(0,z)-yy*z))+.01*b[1]**2),A.T@(w*(1/(1+np.exp(-np.clip(z,-50,50)))-yy))/len(yy)+np.array([0,.02*b[1]])
bl=minimize(logistic,np.zeros(2),jac=True,method='L-BFGS-B').x
class TCN(nn.Module):
 def __init__(self):super().__init__();self.backbone=N3CausalTCN(width=20,max_log_gain=[0.]*18);self.backbone.output.requires_grad_(False);self.head=nn.Linear(20,2)
 def forward(self,e):
  h=torch.nn.functional.silu(self.backbone.input(e[None]/F)).transpose(1,2);sc=[]
  for j,b in enumerate(self.backbone.blocks):
   h,_=b(h)
   if j in (1,3,5):sc.append(h)
  v,g=self.backbone.fuse(torch.cat(sc,1)).chunk(2,1);return self.head((h+torch.tanh(v)*torch.sigmoid(g)).transpose(1,2)[0])
 def folded(self):
  b=copy.deepcopy(self.backbone)
  with torch.no_grad():b.input.weight.div_(F)
  return b
class Linear(nn.Module):
 def __init__(self):super().__init__();self.head=nn.Linear(256,2)
 def forward(self,e):
  h=e/F;c=torch.cat((torch.zeros((1,h.shape[-1])),h.cumsum(0)),0);i=torch.arange(1,len(h)+1);j=(i-20).clamp_min(0);prior=(c[i]-c[j])/(i-j)[:,None];return self.head(torch.cat((h,prior),1))
def pooled(frames,indices):
 x=frames[indices];logit=.25*(torch.logsumexp(x[:,:,0]/.25,dim=1)-math.log(40));amp=x[:,:,1].amax(1);return logit,amp
def loss(m,q):
 x,y=pooled(m(torch.tensor(q['e'])),torch.tensor(q['indices']));t=torch.tensor(q['y']);z=torch.tensor((q['amp']-center)/scale,dtype=torch.float32);l=torch.nn.functional.binary_cross_entropy_with_logits(x,t.float(),reduction='none');r=torch.nn.functional.smooth_l1_loss(y,z,reduction='none');parts=[]
 for a in (t,~t):
  if bool(a.any()):parts.append(l[a].mean()+r[a].mean())
 return torch.stack(parts).mean()
def predict(m,q):
 with torch.no_grad():x,y=pooled(m(torch.tensor(q['e'])),torch.tensor(q['indices']));return torch.sigmoid(x).numpy(),y.numpy()*scale+center
# Keep all fit and diagnostic dev bag selection fixed. Wrong-time control permutes target fields within each fit session, with equal-width bags and no index/audio changes.
wrong={};perm=[]
for q in fit:
 n=len(q['y']);k=int(srng.integers(1,n)) if n>1 else 0;ids=np.roll(np.arange(n),k);r=dict(q);r['y']=q['y'][ids].copy();r['amp']=q['amp'][ids].copy();wrong[(q['material'],q['participant'])]=r;perm.append(dict(material=q['material'],participant=q['participant'],rotation=k,labels_changed=int(np.sum(r['y']!=q['y'])),bags=n))
(D/'wrong-time.private.json').write_bytes(canon(perm));(D/'wrong-time.private.json').chmod(0o600)
def base(k,q):
 n=len(q['y']);o=np.ones(n);A=np.stack((o,np.log(np.maximum(q['raw'],1e-7))),1)
 if k=='zero':return o*0,o*math.log(1e-8)
 if k=='identity':return (~q['silent']).astype(float),o*center # identity has no calibrated sensor amplitude; constant reference only
 if k=='analytic':return 1/(1+np.exp(-np.clip(A@bl,-50,50))),A@beta
 raise ValueError(k)
def score(rs,pp):
 g=collections.defaultdict(list)
 for q,(p,z) in zip(rs,pp):g[q['material']].append((q,p,z))
 rows=[]
 for m,rr in g.items():
  y=np.concatenate([q['y'] for q,p,z in rr]);pred=np.concatenate([p for q,p,z in rr]);z=np.concatenate([z for q,p,z in rr]);amp=np.concatenate([q['amp'] for q,p,z in rr]);quiet=np.concatenate([q['quiet'] for q,p,z in rr]);silent=np.concatenate([q['silent'] for q,p,z in rr]);a=y;neg=~y;row={'material':m,'positive':int(a.sum()),'negative':int(neg.sum()),'recall':float(np.mean(pred[a]>=.5)),'false_positive':float(np.mean(pred[neg]>=.5)) if neg.any() else None,'brier':float(np.mean((pred-y)**2)),'mae_db':float(np.mean(abs(z-amp))*20/math.log(10)),'auc':None}
  if neg.any():row['balanced_accuracy']=(row['recall']+1-row['false_positive'])/2;row['auc']=float((rankdata(pred)[a].sum()-a.sum()*(a.sum()+1)/2)/(a.sum()*neg.sum()))
  else:row['balanced_accuracy']=None
  for name,mm in [('quiet_positive',a&quiet),('silent_positive',a&silent),('positive',a),('low_proxy',neg)]:
   row[name+'_count']=int(mm.sum());row[name+'_pred_active']=float(np.mean(pred[mm]>=.5)) if mm.any() else None;row[name+'_mae_db']=float(np.mean(abs(z[mm]-amp[mm]))*20/math.log(10)) if mm.any() else None
  rows.append(row)
 out={}
 for k in rows[0]:
  if k in ('material','positive','negative') or k.endswith('_count'):continue
  v=[r[k] for r in rows if r[k] is not None];out[k]={'macro':float(np.mean(v)) if v else None,'materials':len(v)}
 return {'metrics':out,'rows':rows}
lin=Linear();tcn=TCN();models={'linear':lin,'tcn':tcn,'wrong_time_tcn':copy.deepcopy(tcn)};opts={k:torch.optim.Adam(m.parameters(),lr=.003) for k,m in models.items()};groups=collections.defaultdict(list)
for q in fit:groups[q['material']].append(q)
schedule=[]
for ep in range(6):ks=sorted(groups);rng.shuffle(ks);schedule.extend(ks)
assert len(schedule)==plan['updates'];(D/'schedule.private.json').write_bytes(canon(schedule));history=[]
def ev(step):
 out=dict(step=step,dev={})
 for k in ('zero','identity','analytic'):out['dev'][k]=score(dev,[base(k,q) for q in dev])
 for k,m in models.items():out['dev'][k]=score(dev,[predict(m,q) for q in dev])
 history.append(out);print('eval',step,{k:{n:v['metrics'][n]['macro'] for n in ('balanced_accuracy','recall','false_positive','auc','mae_db','quiet_positive_pred_active','silent_positive_pred_active')} for k,v in out['dev'].items()},flush=True)
ev(0)
for i,g in enumerate(schedule,1):
 for k,m in models.items():
  rr=groups[g] if k!='wrong_time_tcn' else [wrong[(q['material'],q['participant'])] for q in groups[g]];o=opts[k];o.zero_grad();l=torch.stack([loss(m,q) for q in rr]).mean();l.backward();assert all(torch.isfinite(p.grad).all() for p in m.parameters() if p.grad is not None);o.step()
 if i%30==0:print('step',i,float(l.detach()),flush=True)
 if i in (60,120,180):
  ev(i);cp=D/f'checkpoint-{i:03}.pt';torch.save(dict(step=i,models={k:m.state_dict() for k,m in models.items()},optimizers={k:o.state_dict() for k,o in opts.items()},feature_scale=F,target_center=center,target_scale=scale,plan_sha=H(P.read_bytes()),schedule_sha=H((D/'schedule.private.json').read_bytes())),cp);cp.chmod(0o600)
# Exact native raw-input folded trunk and causal parity; gain head is still zero/identity.
m=models['tcn'];bb=m.folded();e=torch.tensor(dev[0]['e']);ee=e[None]
with torch.no_grad():
 h,_=fused(bb,ee);fold=m.head(h[0]);direct=m(e);o,_,d=bb(ee,return_details=True);assert torch.allclose(fold,direct,rtol=1e-5,atol=1e-5) and torch.equal(o,ee);st=None;parts=[]
 for i in range(0,len(e),37):v,st=fused(bb,ee[:,i:i+37],st);parts.append(v)
 stream=float((torch.cat(parts,1)-h).abs().max());prefix=float((fused(bb,ee[:,:len(e)//2])[0]-h[:,:len(e)//2]).abs().max());assert stream<1e-5 and prefix<1e-5
res=dict(scope=plan['scope'],plan_sha=H(P.read_bytes()),receipts_sha=H((D/'target-receipts.private.json').read_bytes()),counts={'fit':counts(fit),'dev':counts(dev)},updates=plan['updates'],history=history,causal={'fold_max_abs':float((fold-direct).abs().max()),'stream_max_abs':stream,'prefix_max_abs':prefix,'identity':True},wrong_time=dict(changed=sum(r['labels_changed'] for r in perm),fit_bags=sum(r['bags'] for r in perm)),limitations='Event bag classification over fixed sensor-clock uncertainty; low-measurement proxy only; no per-hop truth, no calibrated tactile amplitude or learned renderer gain.')
(D/'result.private.json').write_bytes(canon(res));(D/'result.private.json').chmod(0o600);sm={k:v for k,v in res.items() if k!='history'};sm['history']=[dict(step=r['step'],dev={k:v['metrics'] for k,v in r['dev'].items()}) for r in history];(D/'summary.sanitized.json').write_bytes(canon(sm));print('COMPLETE',H((D/'summary.sanitized.json').read_bytes()),flush=True)
