"""One bounded actual N3 gain-learning experiment: unitless relative acoustic→physical transfer residual."""
import pathlib,sys,json,hashlib,collections,math,time,subprocess,tempfile
import numpy as np,torch
from torch import nn
from scipy.stats import spearmanr
D=pathlib.Path(__file__).resolve().parent;W=pathlib.Path.cwd();sys.path.insert(0,str(W/'HapticBridge/neural/research/prototype'))
from n3_causal_tcn import N3CausalTCN
H=lambda b:hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
O=D/'output-transfer';O.mkdir(mode=0o700,exist_ok=True)
g=json.loads((D/'transfer-gate-result.json').read_bytes());assert g['gate']
a=json.loads((D/'summary.sanitized.json').read_bytes());audit=json.loads((D/'post-audit.sanitized.json').read_bytes());assert a['anchor']['gate']==False and audit['float32_parity']=={'equal':20,'total':20}
B=math.log(1.1);assert 'BOUND=math.log(1.1)' in (W/'HapticBridge/neural/research/prototype/n3_cross_source/cross_source.py').read_text()
P=json.loads((D/'plan.private.json').read_bytes());schedule=json.loads((D/'schedule.private.json').read_bytes());assert len(schedule)==400
coef=np.array(a['analytic_coeffs'][0]);classifier=np.array(a['analytic_coeffs'][1]);assert coef[1]>0
S=torch.tensor(a['feature_scale'],dtype=torch.float32)
spec={'scope':'CC BY ADL actual scratch N3 output gain; physically measured unitless ratio, not absolute g-to-controller calibration. Independent physical positive support gates transfer residual in training including native renderer-silent data. Low-response proxy and uncertain windows retain identity target, not true inactive label. Coarse 250ms uncertain sensor interval; no 5ms teacher waveform. No sealed/global eval reads, no production.', 'transfer_gate_sha':H((D/'transfer-gate-result.json').read_bytes()),'aligned_measurement_sha':H((D/'summary.sanitized.json').read_bytes()),'audit_sha':H((D/'post-audit.sanitized.json').read_bytes()),'schedule_sha':H((D/'schedule.private.json').read_bytes()),'bounds':{'log_1p_0.1':B,'bands':[0,1],'all_other_bands':0,'origin':'n3_cross_source/cross_source.py original development bound'},'target':'delta=clip((median log measured response minus training-only analytic acoustic log-g prediction)/positive analytic slope, ±log1.1), only physically positive independent floor and five timing offsets unanimously signed; identity otherwise. Output RMS-energy relative log gain over 250ms windows, supervise both broad bands equally only for this amplitude diagnostic; high detail and all other bands exact identity. No global pan constraint. Causal per-hop model, score only coarse windows.', 'loss':'equal group/capture; target Huber log-gain error / B, active and identity strata equally when present; mild .05 identity regularizer on unlabeled hop margins only. No renderer-silence veto. 400 exact same schedule Adam .003 seed2027010154 from scratch.', 'comparisons':'native actual renderer, fixed train-only analytic ratio ridge policy with causal 250ms plus past window features, and trained TCN gain. No target labels at inference. Exact original renderer identity required for every evaluated capture. Rank on five clock offsets, unsupported activations including low proxy and ambiguous separately; preserve active/quiet physical output >=90% and digital amplitude distortion <=10% in native active hops absent justified transform; no unsupported new activation beyond robust positive transfer label; scope mono not stereo qualification.'}
(O/'plan.json').write_bytes(canon(spec));print('output plan',H((O/'plan.json').read_bytes()),flush=True)
rr=[]
floor={int(k):v for k,v in a['floor'].items()}
for q in P['chosen']:
 for row in q['rows']:
  key=H(canon([q['activity'],q['participant'],q['trial'],row['sensor']]));f=D/'evidence'/f'{key}.json';rec=json.loads(f.read_bytes())
  if rec['status']!='verified':continue
  z=np.load(f.with_suffix('.npz'),allow_pickle=False);assert H(f.with_suffix('.npz').read_bytes())==rec['npz_sha256'];e=z['evidence'];ends=z['ends'];b=z['bands'];native=z['native'];digital=z['digital'];g5=.5*np.log(np.maximum(b.sum(-1),1e-16));meas=np.median(g5,1);raw=np.array([np.sqrt(np.mean(native[t-50:t]**2)) for t in ends]);rawlog=np.log(np.maximum(raw,1e-7));expected=coef[0]+coef[1]*rawlog;fx=g5-expected[:,None]
  physical=g5.min(1)>floor[row['sensor']]['high'];low=g5.max(1)<floor[row['sensor']]['low'];signed=(fx.min(1)>0)|(fx.max(1)<0);positive=(fx.min(1)>0)&physical;responsive=physical&signed;target=np.where(responsive,np.clip(np.median(fx,1)/coef[1],-B,B),0.)
  rec.update(e=e,ends=ends,native=native,digital=digital,log5=g5,meas=meas,raw=raw,physical=physical,low=low,positive=positive,responsive=responsive,target=target,residual=meas-expected)
  rr.append(rec)
fit=[r for r in rr if r['split']=='fit'];dev=[r for r in rr if r['split']=='development']
def counts(rs):
 return {k:int(sum(v for v in vs)) for k,vs in dict(windows=[len(r['ends']) for r in rs],physical=[r['physical'].sum() for r in rs],responsive=[r['responsive'].sum() for r in rs],positive=[r['positive'].sum() for r in rs],negative=[(r['responsive']&~r['positive']).sum() for r in rs],low=[r['low'].sum() for r in rs],saturated=[(abs(r['target'])>=B-1e-8).sum() for r in rs],baseline_silent_positive=[(r['positive']&np.array([np.sqrt(np.mean(r['digital'][t-50:t]**2))<1/32768 for t in r['ends']])).sum() for r in rs]).items()}
print('target counts',counts(fit),counts(dev),flush=True)
# Same fixed fit schedule, new scratch model with exact runtime topology.
torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.manual_seed(2027010154)
group=collections.defaultdict(list)
for r in fit:group[r['activity'],r['participant'],r['trial']].append(r)
model=N3CausalTCN(width=20,max_log_gain=[B,B]+[0.]*16);opt=torch.optim.Adam(model.parameters(),lr=.003)
def forward_reparam(e):
 x=torch.nn.functional.silu(model.input(e[None]/S)).transpose(1,2);sc=[]
 for j,b in enumerate(model.blocks):
  x,_=b(x)
  if j in (1,3,5):sc.append(x)
 v,g=model.fuse(torch.cat(sc,1)).chunk(2,1);h=(x+torch.tanh(v)*torch.sigmoid(g)).transpose(1,2)
 log=torch.tanh(model.output(h))*model.max_log_gain
 gain=model._safe_gain(torch.exp(log),e[None]);return gain[0]
def loss(q):
 e=torch.tensor(q['e']);g=forward_reparam(e);l=torch.log(g[:,:2].clamp_min(1e-30));ends=torch.tensor(q['ends']);v=e[:,:14].reshape(-1,2,7)[...,:2].square().sum(-1)
 # Energy weighted log correction is coarse physical output amplitude ratio; add
 # fallback ordinary window mean when entire band has zero evidence, but cannot
 # physically activate exact zero under bounded multiplicative model.
 c=torch.cat((torch.zeros((1,2)),(l*v).cumsum(0)),0);w=torch.cat((torch.zeros((1,2)),v.cumsum(0)),0);numerator=c[ends]-c[ends-50];denom=w[ends]-w[ends-50]
 lc=torch.cat((torch.zeros((1,2)),l.cumsum(0)),0);mean=(lc[ends]-lc[ends-50])/50
 pred=torch.where(denom>1e-20,numerator/denom.clamp_min(1e-20),mean)
 t=torch.tensor(q['target'],dtype=torch.float32)[:,None].expand_as(pred);err=torch.nn.functional.smooth_l1_loss(pred/B,t/B,reduction='none').mean(1)
 r=torch.tensor(q['responsive']);ls=[]
 if r.any():ls.append(err[r].mean())
 if (~r).any():ls.append(err[~r].mean())
 marg=torch.ones(len(e),dtype=torch.bool)
 for i in ends:marg[i-50:i]=False
 identity=l[marg].abs().mean()/B if marg.any() else l.sum()*0
 return torch.stack(ls).mean()+.05*identity
history=[]
def save(step):
 cp={'step':step,'state':model.state_dict(),'optimizer':opt.state_dict(),'feature_scale':S,'bound':B,'spec_sha':H((O/'plan.json').read_bytes()),'schedule_sha':H((D/'schedule.private.json').read_bytes())}
 f=O/f'checkpoint-{step:04}.pt';torch.save(cp,f);f.chmod(0o600)
for step,key in enumerate(schedule,1):
 opt.zero_grad(set_to_none=True);l=torch.stack([loss(r) for r in group[tuple(key)]]).mean();l.backward();assert all(torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None);opt.step()
 history.append(float(l.detach()))
 if step%25==0:print('step',step,'loss',history[-1],flush=True)
 if step%100==0:save(step)
# Fit simple analytic ratio residual policy on actual fit sequences only, no labels at runtime.
def stats(q,ends):
 e=q['e'][:,:126].reshape(-1,18,7);s=np.concatenate((e[...,:2].mean(2),e[...,2:4].mean(2),e[...,6]),1)
 c=np.concatenate((np.zeros((1,s.shape[1])),np.cumsum(s,axis=0,dtype=np.float64)),0)
 ends=np.asarray(ends);mid=np.maximum(ends-50,0);lo=np.maximum(ends-100,0)
 cur=(c[ends]-c[mid])/np.maximum((ends-mid)[:,None],1);past=(c[mid]-c[lo])/np.maximum((mid-lo)[:,None],1)
 f=np.log(np.maximum(cur,1e-7));return np.concatenate((f,f-np.log(np.maximum(past,1e-7))),1)
X=np.concatenate([stats(q,q['ends']) for q in fit],0);y=np.concatenate([q['residual'] for q in fit]);w=np.concatenate([np.full(len(q['ends']),1/len(q['ends'])) for q in fit]);mean=np.average(X,axis=0,weights=w);std=np.sqrt(np.average((X-mean)**2,axis=0,weights=w)).clip(.1);A=np.column_stack((np.ones(len(X)),(X-mean)/std));beta=np.linalg.solve(A.T@(w[:,None]*A)+np.diag([1e-8]+[10.]*(A.shape[1]-1)),A.T@(w*y))
def analytic_gain(q):
 n=len(q['e']);ends=np.arange(1,n+1);f=stats(q,ends);res=np.column_stack((np.ones(n),(f-mean)/std))@beta
 c=np.r_[0,np.cumsum(q['native']**2)];lo=np.maximum(ends-50,0);level=np.sqrt((c[ends]-c[lo])/np.maximum(ends-lo,1));prob=1/(1+np.exp(-np.clip(classifier[0]+classifier[1]*np.log(np.maximum(level,1e-7)),-50,50)))
 log=np.where((prob>=.5)&(ends>=50),np.clip(res/coef[1],-B,B),0.)
 gain=np.ones((n,18),dtype=np.float64);gain[:,:2]=np.exp(log[:,None]);return gain
# Fold global train-only diagonal conditioning into exact runtime module.
with torch.no_grad():model.input.weight.div_(S)
model.eval();f=O/'folded-gain-head.pt';torch.save(model.state_dict(),f);f.chmod(0o600)
R=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll';PF=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json';DOT=W/'hb-dotnet-10.0.405/dotnet'
def render(e):
 with tempfile.TemporaryDirectory(dir=O) as tmp:
  a=pathlib.Path(tmp)/'in';b=a.with_name('out');a.write_bytes(e.astype('<f8').tobytes());subprocess.run([str(DOT),str(R),'--continuous-render',str(a),str(b),str(PF)],check=True,stdout=subprocess.DEVNULL,timeout=120);raw=b.read_bytes()
 return np.frombuffer(raw,'<i2').reshape(-1,2)
def apply(e,g):
 b=e.astype('<f8').copy();v=b[:,:126].reshape(-1,18,7);gain=g.copy();upper=np.array([2.,2.,2.,2.,3.]);values=v[...,[0,1,2,3,6]]
 gain=np.minimum(gain,np.min(upper/np.maximum(values,1e-12),axis=-1))
 v[...,:4]*=gain[...,None];v[...,6]*=gain;return b
def rms_hop(x):return np.sqrt(np.mean((x.astype(np.float64).reshape(-1,240,2)/32768)**2,axis=(1,2)))
def corr(x,y):
 if len(x)<3 or np.ptp(x)==0 or np.ptp(y)==0:return None
 v=float(spearmanr(x,y).statistic);return v if np.isfinite(v) else None
def eval_row(q,ref,dig,kind,gain):
 r=rms_hop(ref);y=rms_hop(dig);assert len(y)==len(r)==len(q['e'])
 end=q['ends'];rd=np.array([np.sqrt(np.mean(r[t-50:t]**2)) for t in end]);cd=np.array([np.sqrt(np.mean(y[t-50:t]**2)) for t in end]);old=rd>=1/32768;new=cd>=1/32768
 active=r>=max(1/32768,r.max()*.05);quiet=(q['native']>=10**(-70/20))&(q['native']<=10**(-35/20));same=(abs(y-r)<=.1*np.maximum(r,1/32768));ret=(y>=.9*r)&(y<=1.1*r)
 physical=q['physical'];proven=q['positive'];low=q['low'];amb=~(physical|low);newactive=(~old)&new
 # Count all novel nonzero 5ms hops, mapped into supported coarse windows vs unknown.
 hopnew=(r==0)&(y>0);support=np.zeros(len(r),bool)
 for t,m in zip(end,proven):
  if m:support[t-50:t]=True
 return {'activity':q['activity'],'participant':q['participant'],'trial':q['trial'],'sensor':q['sensor'],'kind':kind,'output_sha256':H(dig.tobytes()),'identity_changed':not np.array_equal(ref,dig),'all_frames':len(r),'native_active':int(active.sum()),'native_retained':int((active&ret).sum()),'native_quiet_active':int((active&quiet).sum()),'native_quiet_retained':int((active&quiet&ret).sum()),'new_hops_supported':int((hopnew&support).sum()),'new_hops_without_positive_transfer':int((hopnew&~support).sum()),'physical_windows':int(physical.sum()),'physical_silent_before':int((physical&~old).sum()),'physical_silent_activated':int((physical&newactive).sum()),'positive_silent_before':int((proven&~old).sum()),'positive_silent_activated':int((proven&newactive).sum()),'low_proxy_new_windows':int((low&newactive).sum()),'ambiguous_new_windows':int((amb&newactive).sum()),'unjustified_new_windows':int((~proven&newactive).sum()),'correlations':[corr(cd,q['log5'][:,i]) for i in range(5)],'reference_correlations':[corr(rd,q['log5'][:,i]) for i in range(5)],'physical_positive_output_coverage':int((physical&new).sum()),'reference_physical_positive_coverage':int((physical&old).sum()),'absolute_total_energy_ratio':float(np.sum(y*y)/np.sum(r*r)) if np.sum(r*r)>0 else None,'max_gain':float(gain.max()),'min_gain':float(gain.min()),'mono_output_equal':bool(np.array_equal(dig[:,0],dig[:,1]))}
receipts=[];par=[]
for q in dev:
 raw=q['e'].astype('<f8');ref=render(raw);assert H(ref.tobytes())==q['ref_sha256'],'float32 cache exact parity failed; no output comparison permitted'
 e=torch.tensor(q['e'])[None];with_gain=None
 with torch.no_grad():
  result,_,det=model(e,return_details=True);gain=det['gain'][0].numpy().astype(np.float64);chunks=[];state=None
  for i in range(0,e.shape[1],37):z,state,ds=model(e[:,i:i+37],state,return_details=True);chunks.append(ds['gain'])
  parity=float((torch.cat(chunks,1)-det['gain']).abs().max());assert parity<1e-5 and np.allclose(gain[:,2:],1)
  rawfields=raw[:,:126].reshape(-1,18,7);outfields=result.numpy()[0,:,:126].reshape(-1,18,7);assert np.array_equal(outfields[...,4:6],rawfields[...,4:6]) and np.array_equal(result.numpy()[0,:,-2:],raw[:,-2:])
 par.append(parity)
 for k,gain in [('identity',np.ones((len(raw),18))),('analytic_ratio',analytic_gain(q)),('learned_tcn',gain)]:
  dig=ref if k=='identity' else render(apply(raw,gain));receipts.append(eval_row(q,ref,dig,k,gain))
 print('eval capture',len(receipts)//3,flush=True)
def summarize(rows):
 out={}
 for k in ('identity','analytic_ratio','learned_tcn'):
  z=[r for r in rows if r['kind']==k];n={}
  for c in ('native_active','native_retained','native_quiet_active','native_quiet_retained','new_hops_supported','new_hops_without_positive_transfer','physical_windows','physical_silent_before','physical_silent_activated','positive_silent_before','positive_silent_activated','low_proxy_new_windows','ambiguous_new_windows','unjustified_new_windows','physical_positive_output_coverage','reference_physical_positive_coverage'):n[c]=sum(r[c] for r in z)
  n['changed_captures']=sum(r['identity_changed'] for r in z);n['mono_equal']=sum(r['mono_output_equal'] for r in z)
  n['correlation_offsets']=[]
  for i in range(5):
   by=collections.defaultdict(list)
   for r in z:
    if r['correlations'][i] is not None:by[r['participant'],r['activity'],r['trial']].append(r['correlations'][i])
   pa=collections.defaultdict(list)
   for (p,a,t),v in by.items():pa[p].append(float(np.mean(v)))
   n['correlation_offsets'].append({'participant_macro':float(np.mean([np.mean(v) for v in pa.values()])) if pa else None,'trial_groups':len(by),'participants':len(pa)})
  out[k]=n
 return out
result=dict(spec=spec,target_counts_fit=counts(fit),target_counts_dev=counts(dev),train_history=history,checkpoint_sha=H((O/'checkpoint-0400.pt').read_bytes()),folded_sha=H(f.read_bytes()),all_dev_identity_hash_parity=len(dev),stream_max_abs=max(par),summary=summarize(receipts),by_activity={a:summarize([q for q in receipts if q['activity']==a]) for a in ('place-plate','close-door')},receipts=receipts)
(O/'results.private.json').write_bytes(canon(result));(O/'results.private.json').chmod(0o600);public={k:v for k,v in result.items() if k not in ('receipts','train_history')};(O/'summary.sanitized.json').write_bytes(canon(public));print(json.dumps(public,indent=2),flush=True)
