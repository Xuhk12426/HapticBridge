"""NC-only prospective source-conditioned clip preference ranking. No renderer output target."""
import pathlib,json,hashlib,csv,collections,itertools,math,os
import numpy as np
from scipy.io import wavfile
from scipy import signal, optimize, special
W=pathlib.Path.cwd();O=W/'paired-recovery/n3-sound2hap-learning';D=W/'n3-sound2hap-nc';P=O/'plan.private.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(P)=='07352e6c39850b20e7ce570d8c009b34c2baafa78c0aec2a0fc2a76ce327e916'
plan=json.loads(P.read_bytes());A=['freqshift','hapticgen','percept','pitchmatch'];eps=1e-10

def corr(a,b):
 a=np.asarray(a);b=np.asarray(b);a=a-a.mean();b=b-b.mean();return float(np.dot(a,b)/max(eps,np.linalg.norm(a)*np.linalg.norm(b)))
def z(x):return x/(np.sqrt(np.mean(x*x))+eps)
def stats(x):return np.array([np.mean(x),np.std(x),*np.quantile(x,[.1,.5,.9])],float)
def wav(path,hashv):
 assert sha(path)==hashv
 rate,x=wavfile.read(path);assert x.ndim==1 and x.dtype==np.int16 and len(x)==rate*5
 return rate,x.astype('f8')/32768

def desc(rate,x,source):
 # Causal past-only frame: pad 80ms left, 100ms support, 20ms output cadence.
 step=rate//50;win=rate//10;assert step*250==len(x)
 fr=np.lib.stride_tricks.sliding_window_view(np.pad(x,(win-step,0)),win)[::step]
 assert fr.shape==(250,win)
 rms=np.sqrt(np.mean(fr**2,axis=1));env=np.log1p(100*rms);n=z(rms);rise=np.maximum(0,np.diff(n,prepend=0));fall=np.maximum(0,-np.diff(n,prepend=0));
 X=np.abs(np.fft.rfft(fr*np.hanning(win)))**2;f=np.fft.rfftfreq(win,1/rate)
 edges=[20,80,200,500,2000,min(8000,rate/2)] if source else [20,80,200,500,1000,rate/2]
 band=np.stack([X[:,(f>=lo)&(f<hi)].sum(1) for lo,hi in zip(edges[:-1],edges[1:])],axis=1)
 rel=band/(band.sum(1,keepdims=True)+eps);spectrum=band.sum(0)/(band.sum()+eps)
 # Keep absolute level as source conditioning; candidate normalization means no absolute tactile interpretation.
 modfreq=np.fft.rfftfreq(len(n),.02);mp=np.abs(np.fft.rfft((n-n.mean())*np.hanning(len(n))))**2
 mod=np.array([mp[(modfreq>=lo)&(modfreq<hi)].sum() for lo,hi in [(0.2,1),(1,4),(4,10),(10,25)]])/(mp.sum()+eps)
 feat=np.r_[np.log(np.sqrt(np.mean(x*x))+eps),np.log(np.max(np.abs(x))+eps),stats(n),stats(rise),stats(fall),spectrum,rel.std(0),mod,np.mean(n>.1),np.mean(n>1),np.mean(np.abs(x)>.99)]
 low=X[:,(f>=20)&(f<240)].sum(1);common=np.array([X[:,(f>=l)&(f<h)].sum() for l,h in [(20,80),(80,200),(200,240)]]);common/=common.sum()+eps
 return feat,dict(rms=n,rise=rise,fall=fall,common=common,low=np.sqrt(low),mod=mod,coverage=low.sum()/(X[:,f>=20].sum()+eps))

def cross(s,c):
 def cc(a,b):
  # predetermined average, not data-dependent best lag
  vals=[corr(a,b)]
  for lag in (2,5):vals.extend([corr(a[:-lag],b[lag:]),corr(a[lag:],b[:-lag])])
  return np.array([vals[0],np.mean(vals),np.std(vals)])
 q=np.r_[cc(s['rms'],c['rms']),cc(s['rise'],c['rise']),cc(s['fall'],c['fall']),cc(z(s['low']),z(c['low'])),np.abs(s['common']-c['common']),np.abs(s['mod']-c['mod']),np.mean(np.abs(s['rms']-c['rms'])),np.mean(np.abs(s['rise']-c['rise'])),c['coverage'],s['coverage']*c['coverage']]
 analytic=float(q[1]+q[4]+q[7]-.25*np.sum(q[12:15])-.25*np.sum(q[15:19]))
 return q,analytic

sources=[];payload=D/'private-payload';labels=D/'private-labels'
for r in plan['rows']:
 rel=pathlib.Path('train') if r['source_split']=='train' else pathlib.Path(f"expansion-train/batch-{r['batch']:02}");p=payload/rel
 with (labels/rel/'ratings.csv').open() as f: rr=[x for x in csv.DictReader(f) if x['audio_id']==r['id']]
 assert len(rr)==4 and {x['algorithm'] for x in rr}==set(A);rr={x['algorithm']:x for x in rr}
 assert all(int(x['source_id'])==r['source_id'] and x['uploader'].casefold()==r['uploader'].casefold() and x['category']==r['category'] for x in rr.values())
 rate,x=wav(p/r['paths']['file_name'],r['sha']['file_name']);assert rate==44100;sf,s=desc(rate,x,True)
 features=[];analytic=[];ratings=[]
 for a in A:
  rate,v=wav(p/r['paths'][a],r['sha'][a]);assert rate==8000;cf,c=desc(rate,v,False);xf,pref=cross(s,c)
  # Fixed source/candidate interactions: absolute source level, source crest, temporal rise/fall, modulation and candidate temporal/spectral features.
  si=sf[[0,1,2,3,7,8,12,13,28,29]];si=np.tanh(si/4)
  ci=cf[[2,3,7,8,12,13,17,18,20,22]];interaction=(si[:,None]*ci[None,:]).ravel()
  features.append((cf,np.r_[cf,xf,interaction]));analytic.append(pref);ratings.append([int(rr[a]['rating_1']),int(rr[a]['rating_2'])])
 sources.append(dict(role=r['role'],category=r['category'],features=np.array([f[0] for f in features]),joint=np.array([f[1] for f in features]),analytic=np.array(analytic),ratings=np.array(ratings,dtype=float)))
print('verified all',len(sources),'source and',4*len(sources),'candidate hashes',flush=True)

pairs=list(itertools.combinations(range(4),2));N=len(sources);groups=np.repeat(np.arange(N),6);mask=np.array([r['role']=='fit' for r in sources]);train=mask[groups];test=~train
# All cross-rater comparisons (anonymous rater order permutation-invariant soft targets), separately decisive interval disjoint.
y=[];dec=[];aligned=[];ratinggap=[]
for s in sources:
 for i,j in pairs:
  a=s['ratings'][i];b=s['ratings'][j];d=a[:,None]-b[None,:];y.append((np.sum(d>0)+.5*np.sum(d==0))/4);dec.append(bool(np.min(d)>0 or np.max(d)<0));aligned.append(np.sign(a-b));ratinggap.append(float(np.mean(a)-np.mean(b)))
y=np.asarray(y);dec=np.array(dec);aligned=np.asarray(aligned);ratinggap=np.asarray(ratinggap)
assert y.shape==(666,)

# fixed regularized pairwise logistic (soft labels, no intercept for antisymmetry).
def design(mode):
 base=[]
 for s in sources:
  c=np.eye(4)
  if mode in ('candidate','conditioned'): c=np.c_[c,s['features'] if mode=='candidate' else s['joint']]
  base.append(c)
 F=np.array(base);mu=F[mask].reshape(-1,F.shape[2]).mean(0);sd=F[mask].reshape(-1,F.shape[2]).std(0);sd=np.maximum(sd,1e-4);F=(F-mu)/sd;F=np.clip(F,-10,10)
 return np.concatenate([np.stack([z[i]-z[j] for i,j in pairs]) for z in F]),mu,sd

def opt(X,Y):
 x=X[train];t=Y[train];lam=.05
 def fun(w):
  v=x@w;l=np.mean(np.logaddexp(0,v)-t*v)+lam*np.dot(w,w)/2;g=x.T@(special.expit(v)-t)/len(t)+lam*w;return l,g
 out=optimize.minimize(fun,np.zeros(x.shape[1]),method='L-BFGS-B',jac=True,options={'maxiter':200,'ftol':1e-10});assert out.success,out.message
 return out.x,out.nit,float(out.fun),float(np.linalg.norm(out.jac))

preds={'tie':np.full(len(y),.5)};weights={};fitstats={}
for mode in ('algorithm','candidate','conditioned'):
 X,mu,sd=design(mode);w,n,l,g=opt(X,y);preds[mode]=special.expit(X@w);weights[mode]=dict(w=w.tolist(),mu=mu.tolist(),std=sd.tolist());fitstats[mode]=dict(iterations=n,objective=l,final_grad_norm=g,parameters=len(w));print(mode,fitstats[mode],flush=True)
# source-internal candidate rating permutation negative control, fixed seed, preserve disagreement and pair structure.
rng=np.random.default_rng(20270101);ys=[]
for k,s in enumerate(sources):
 rr=s['ratings'][rng.permutation(4)] if mask[k] else s['ratings']
 for i,j in pairs:
  d=rr[i,:,None]-rr[j,None,:];ys.append((np.sum(d>0)+.5*np.sum(d==0))/4)
X,_,_=design('conditioned');w,n,l,g=opt(X,np.array(ys));preds['shuffled']=special.expit(X@w);fitstats['shuffled']=dict(iterations=n,objective=l,final_grad_norm=g,parameters=len(w))
analytic=np.concatenate([np.array([s['analytic'][i]-s['analytic'][j] for i,j in pairs]) for s in sources]);preds['analytic']=special.expit(analytic) # fixed no calibration or label fit

def logloss(p):return -(y*np.log(np.clip(p,1e-8,1-1e-8))+(1-y)*np.log(np.clip(1-p,1e-8,1-1e-8)))
def correct(p):return np.where(p==.5,.5,((p>.5)==(y>.5)).astype(float))
def aggregate(z,m):
 out=[]
 for i in np.unique(groups[m]):out.append(np.mean(z[(groups==i)&m]))
 return np.asarray(out)
def score(p,m):
 d=m&dec;non=m&(y!=.5);ll=logloss(p);brier=(p-y)**2
 z=dict(groups_used=len(np.unique(groups[m])),pairs=int(m.sum()),decisive_pairs=int(d.sum()),decisive_groups=int(len(np.unique(groups[d]))),logloss=float(aggregate(ll,m).mean()),brier=float(aggregate(brier,m).mean()),decisive_accuracy=float(aggregate(correct(p),d).mean()) if d.any() else None,non_tie_accuracy=float(aggregate(correct(p),non).mean()))
 bins=[]
 for a,b in [(0,.2),(.2,.4),(.4,.6),(.6,.8),(.8,1.0001)]:
  s=m&(p>=a)&(p<b)
  if s.any():bins.append(dict(n=int(s.sum()),prediction=float(p[s].mean()),observed=float(y[s].mean())))
 z['calibration_bins']=bins;return z
out={k:{'fit':score(p,train),'internal_dev':score(p,test)} for k,p in preds.items()}
# Cluster-paired bootstrap deltas on all dev and decisive subsets; conditioned vs every ablation, no picking best by test for training.
bs={};rng=np.random.default_rng(7101)
for k,p in preds.items():
 if k=='conditioned':continue
 d=test&dec;delta=aggregate(logloss(p)-logloss(preds['conditioned']),test);acc=aggregate(correct(preds['conditioned'])-correct(p),d)
 def conf(x):return [float(x.mean()),*np.quantile(x[rng.integers(0,len(x),(10000,len(x)))].mean(1),[.025,.975]).tolist()]
 bs[k]={'conditioned_minus_comparator_logloss_improvement':conf(delta),'conditioned_minus_comparator_decisive_accuracy':conf(acc)}
result=dict(scope=plan['scope'],plan_sha256=sha(P),model_scope='NC-only, clip preference diagnostic, not haptic generation; no deployment / physical controller validation',roles=collections.Counter(s['role'] for s in sources),rating_pair={'total':len(y),'permutation_invariant_decisive':int(dec.sum()),'fit_decisive':int((train&dec).sum()),'internal_dev_decisive':int((test&dec).sum()),'same_sign_aligned_strict':int(np.sum((aligned[:,0]==aligned[:,1])&(aligned[:,0]!=0))),'soft_ties':int(np.sum(y==.5))},fitstats=fitstats,scores=out,paired_bootstrap=bs,absolute_scale='Input source features include raw normalized PCM level; candidate authored normalization prevents calibrated intensity target. No candidate waveform sent renderer.',limits='One small train-only internal development panel, all groups independent, no full official val/test or hardware. No rollout unless clear benefit over algorithm+candidate baseline, decisive accuracy and calibration supported. Clip pooling training-only reward, no causal runtime head claim.')
(O/'summary.sanitized.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');(O/'weights.private.json').write_text(json.dumps(dict(scope='CC BY-NC research ranker',plan_sha=sha(P),weights=weights),indent=2)+'\n');(O/'weights.private.json').chmod(0o600)
print(json.dumps({k:v['internal_dev'] for k,v in out.items()},indent=2),flush=True);print(json.dumps(bs,indent=2),flush=True)
