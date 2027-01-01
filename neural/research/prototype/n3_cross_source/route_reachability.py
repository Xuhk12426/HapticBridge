"""Train-only actual renderer-control reachability, not model training.
Central difference actual digital target-and-energy Jacobian, not static policy
sweep. Privileged target window oracle is not causally deployable. Must verify
actual projection output, energy, transient, side and silence; no gate change.
"""
import argparse,json,pathlib,math,numpy as np,sys,os
import cross_source as x
CONTROLS=((0,),(1,),(2,),(3,),(4,5,6),(7,8,9),(10,11,12),(13,14,15,16,17))
NAMES=('Low','Body','Presence','Air','LowFine','BodyFine','PresenceDetail','AirDetail')
BOUND=math.log(1.1)
def project(e,logg):
 g=np.exp(logg);b=e[:,:126].reshape(-1,18,7);v=b[:,:,[0,1,2,3,6]];cap=np.min(np.array([2,2,2,2,3])[None,None,:]/np.maximum(v,1e-12),axis=2);g=np.minimum(g,cap)
 return x.projection(e,g)
def observations(out,lo,hi,domain):
 z=out[lo*x.HOP:hi*x.HOP,0]
 if domain=='printer':
  parts=[x.bandshape(out[i*x.HOP:(i+50)*x.HOP,0],48000) for i in range(lo,hi-49,50)];parts=[p for p in parts if p is not None];q=np.mean(parts,0) if parts else None
 else:q=x.bandshape(z,48000)
 y=out[lo*x.HOP:hi*x.HOP].astype(np.float64);power=float(np.mean(y*y))
 if q is None or power<=0:return None
 return np.r_[q,np.log(power)]
def score_digital(ref,out,r):
 d=x.digital_metric(ref,out);a=ref.astype(np.float64).reshape(-1,x.HOP,2);b=out.astype(np.float64).reshape(-1,x.HOP,2);pa=(a*a).sum((1,2));pb=(b*b).sum((1,2));act=pa>0
 ratio=pb[act]/pa[act] if act.any() else np.array([])
 diff=np.abs(np.sqrt(pb)-np.sqrt(pa));rise_a=np.diff(np.sqrt(pa),prepend=0);rise_b=np.diff(np.sqrt(pb),prepend=0);strong=np.abs(rise_a)>=np.percentile(np.abs(rise_a),90) if len(rise_a) else np.zeros(len(rise_a),bool)
 d.update(per_active_hop_energy_ratio_quantiles=np.quantile(ratio,[0,.05,.5,.95,1]).tolist() if len(ratio) else None,strong_transient_relative_error=float(np.sum(np.abs(rise_b[strong]-rise_a[strong]))/max(np.sum(np.abs(rise_a[strong])),1)),max_block_amplitude_delta=float(diff.max(initial=0)),exact_pcm_equal=bool(np.array_equal(ref,out)))
 return d
def optimise(J,target):
 # bounded ridge least squares via projected gradient, no trained network.
 # J rows relative output band shape + log energy. Avoid inventing overall
 # intensity targets; the fourth target is exactly identity's digital energy.
 lam=.02;L=2*(np.linalg.norm(J,2)**2+lam);v=np.zeros(J.shape[1])
 for _ in range(80):v=np.clip(v-2*(J.T@(J@v-target)+lam*v)/max(L,1e-9),-BOUND,BOUND)
 return v
def trial(a,domain,name,pcm,windows):
 e=x.run(a,'--continuous-observe',pcm);ref=x.run(a,'reference',pcm);assert np.array_equal(ref,x.run(a,'--continuous-render',e))
 ws=[(lo,hi,t,observations(ref,lo,hi,domain)) for lo,hi,t in windows]
 ws=[w for w in ws if w[3] is not None]
 # All cases get both +/- 10% interventions even if silent. No selection
 # after target effect; quiet cases probe unwanted activation independently.
 J=np.zeros((len(ws),4,len(CONTROLS)));ctl=[]
 for i,c in enumerate(CONTROLS):
  outs=[]
  for sign in (-1,1):
   u=np.zeros((len(e),18));u[:,list(c)]=sign*BOUND;outs.append(x.run(a,'--continuous-render',project(e,u)))
  for k,(lo,hi,t,base) in enumerate(ws):
   u0=observations(outs[0],lo,hi,domain);u1=observations(outs[1],lo,hi,domain)
   if u0 is not None and u1 is not None:J[k,:,i]=(u1-u0)/(2*BOUND)
  ctl.append(dict(control=NAMES[i],negative=score_digital(ref,outs[0],None),positive=score_digital(ref,outs[1],None),jacobian_column_rms=float(np.sqrt(np.mean(J[:,:,i]**2))) if len(ws) else 0))
  print(name,NAMES[i],'dPCM',ctl[-1]['positive']['pcm_difference_rms'],flush=True)
 logg=np.zeros((len(e),18));pred=[];ranks=[]
 for k,(lo,hi,t,base) in enumerate(ws):
  err=np.r_[t.mean(0)-base[:3],0.];v=optimise(J[k],err);ranks.append(int(np.linalg.matrix_rank(J[k],tol=1e-4)));d=J[k]@v
  pred.append(dict(lo=lo,hi=hi,identity=float(np.abs(base[:3][None]-t).mean()),linearized=float(np.abs((base[:3]+d[:3])[None]-t).mean()),pred_log_energy_delta=float(d[3]),control=v.tolist()))
  for i,g in enumerate(CONTROLS):logg[lo:hi,list(g)]=v[i]
 # Causal smoothing of oracle schedule changes; targets require full window
 # knowledge, so this is a deliberately privileged upper-bound diagnostic.
 for i in range(1,len(logg)):logg[i]=.5*logg[i]+.5*logg[i-1]
 actual=x.run(a,'--continuous-render',project(e,logg));metric=score_digital(ref,actual,None)
 for k,(lo,hi,t,base) in enumerate(ws):
  y=observations(actual,lo,hi,domain);pred[k]['actual']=float(np.abs(y[:3][None]-t).mean()) if y is not None else None
 valid=[w for w in pred if w['actual'] is not None]
 # Conservative diagnostic: not production gate. Explicitly preserve
 # activity support, avoid meaningful direction reversal, energy ratio
 # within the selected ten-percent development amplitude budget. No hidden gate.
 safe=metric['missed']==0 and metric['new']==0 and metric['direction_reversals']==0 and .9<=metric['digital_energy_ratio']<=1.1
 result=dict(domain=domain,case=name,frames=len(e),reference_active=int(np.any(ref.reshape(-1,x.HOP,2)!=0,axis=(1,2)).sum()),target_windows=len(ws),jacobian_rank_range=[min(ranks),max(ranks)] if ranks else None,controls=ctl,oracle_digital=metric,identity_shape_mae=float(np.mean([w['identity'] for w in valid])) if valid else None,linearized_shape_mae=float(np.mean([w['linearized'] for w in valid])) if valid else None,actual_shape_mae=float(np.mean([w['actual'] for w in valid])) if valid else None,missing_target_output=len(pred)-len(valid),safe_digital_diagnostic=safe,window_predictions=pred)
 print('RESULT',name,'windows',len(ws),'identity',result['identity_shape_mae'],'actual',result['actual_shape_mae'],'safe',safe,flush=True);return result
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--dotnet',default=os.environ.get('HB_N3_DOTNET','dotnet'));p.add_argument('--renderer',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll');p.add_argument('--n3',type=pathlib.Path,default=x.REPO/'tests/NeuralN3Lab/bin/Release/net10.0/NeuralN3Lab.dll');p.add_argument('--profile',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/static.json');a=p.parse_args();a.output.mkdir(mode=0o700,parents=False,exist_ok=False);pin=x.identity(a);rows=[]
 import torch;torch.set_num_threads(1);torch.set_num_interop_threads(1)
 # Frozen source cases, not selected after this outcome: one excerpt per
 # printer session, and ceramic (higher), leather (mid), denim (quiet).
 for p,start in zip(sorted((x.B/'n3-printer/train').rglob('*.mp3')),(30,120,240)):
  pcm=x.decode(p,start,6);v=np.loadtxt(next(p.parent.glob('*.csv')),delimiter=',',skiprows=1);t=v[:,0]*.001;targets=[x.printer_window(t,v[:,1:],start+s+.75,start+s+6) for s in (-.1,0,.1)]
  ws=[] if any(z is None for z in targets) else [(150,len(pcm)//x.HOP,np.array(targets))]
  rows.append(trial(a,'printer',p.name+f'@{start}',pcm,ws));x.write_json(a.output/f'case-{len(rows)}.json',rows[-1])
 for material in ('Ceramic','Leather','Denim'):
  p=x.B/'n3-offis/train'/f'Real_Recording_{material}.wav';y=np.load(p.with_name(p.stem+'_LP300Hz.npy'),allow_pickle=False);pcm=x.decode(p);ws=[]
  for i in range(3,len(pcm)//12000):
   q=x.bandshape(y[i*2500:(i+1)*2500],10000)
   if q is not None:ws.append((i*50,(i+1)*50,q[None]))
  rows.append(trial(a,'offis',p.name,pcm,ws));x.write_json(a.output/f'case-{len(rows)}.json',rows[-1])
 x.write_json(a.output/'result.json',dict(scope='Train-only privileged target-specific Jacobian with actual renderer projection. No learning, no calibrated physical target, no heldout access. Same unchanged renderer and provider route. No boost to manufacture activation; report misses/new activation even on silent source. Bounds and safety diagnostics not production acceptance.',renderer=pin,control_names=NAMES,rows=rows))
if __name__=='__main__':main()
