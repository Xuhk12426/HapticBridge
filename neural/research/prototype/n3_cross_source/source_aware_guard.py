"""Single preregistered source/time-aware authored-intent intervention diagnostic.
No optimizer, no threshold changes, no global pan constraint. Use exact source
audio and isolated source-specific authored emphasis timeline. Only enforce a
local direction constraint when native stereo, active route groups and
unchanged renderer mutually agree about a strong direction. Ambiguous groups
are not constrained or counted as a source-direction claim.
"""
import pathlib,sys,os,json,math,numpy as np,argparse
root=pathlib.Path(os.environ['HB_N3_DATA_ROOT']).resolve()/'n3-authored-meta';base=root.parent
import cross_source as x
import route_reachability as reach
import authored_reachability as ar
def band_power(v):
 r=v.astype(np.float64).reshape(-1,240,2)/32768;return (r*r).mean(1)
def pan(p):return (p[:,1]-p[:,0])/np.maximum(p.sum(1),1e-30)
def known_direction(pcm,e,ref):
 bands=e[:,:126].reshape(-1,18,7)[:,:,:2]
 powers=np.stack([(bands[:,list(g)]**2).sum(1) for g in ar.GROUPS],axis=1)
 total=powers.sum(2);p=(powers[:,:,1]-powers[:,:,0])/np.maximum(total,1e-30)
 # Only materially active observation groups; 15% support is the existing
 # deterministic fine split's measured coarse-relative eligibility criterion,
 # here used only as a diagnostic route-group consensus rule.
 strong=total>=.15*total.max(1,keepdims=True)
 gpan=(powers[:,:,1].sum(1)-powers[:,:,0].sum(1))/np.maximum(total.sum(1),1e-30)
 native=pan(band_power(pcm));identity=pan(band_power(ref))
 group_consensus=((np.sign(p)==np.sign(gpan[:,None]))|(np.abs(p)<.1)|~strong).all(1)
 reliable=group_consensus&(np.abs(gpan)>.1)&(np.abs(native)>.1)&(np.abs(identity)>.1)&(np.sign(gpan)==np.sign(native))&(np.sign(gpan)==np.sign(identity))
 return reliable,native,gpan,identity
def evaluate(a,row):
 data=root/'selected-lofelt';w=next(z for z in row['rows'] if z['path'].endswith('.wav'));h=next(z for z in row['rows'] if z['path'].endswith('.haptic'));d=json.loads((data/h['path']).read_text());pcm,n=ar.decode(data/w['path'],w['channels'],h['duration_seconds']);assert pcm is not None
 e=x.run(a,'--continuous-observe',pcm);ref=x.run(a,'reference',pcm);assert np.array_equal(ref,x.run(a,'--continuous-render',e));tar,em,mask=ar.envelope(d,len(e));refamp=ar.rms(ref);scale=float(refamp.max());assert scale>0
 known,native,gpan,refpan=known_direction(pcm,e,ref);J=np.zeros((len(e),len(ar.GROUPS)));P=np.zeros_like(J)
 for k,g in enumerate(ar.GROUPS):
  out=[]
  for sign in (-1,1):
   controls=np.zeros_like(J);controls[:,k]=sign*ar.BOUND;out.append(x.run(a,'--continuous-render',ar.project(e,controls)))
  J[:,k]=(ar.rms(out[1])-ar.rms(out[0]))/(2*ar.BOUND*scale)
  P[:,k]=(pan(band_power(out[1]))-pan(band_power(out[0])))/(2*ar.BOUND)
 err=tar/max(tar.max(),1e-12)-refamp/scale;err[mask]=0
 raw=J*err[:,None]/(np.square(J).sum(1,keepdims=True)+.1);raw=np.clip(raw,-ar.BOUND,ar.BOUND)
 # Identifiable source-specific directional cue: project only the
 # direction-affecting component of control out; retain nullspace for
 # spectral redistribution. No unconditional global pan restriction.
 controls=raw.copy();q=P[known];v=controls[known]
 controls[known]=v-q*(np.sum(q*v,axis=1,keepdims=True)/np.maximum((q*q).sum(1,keepdims=True),1e-20))
 controls=np.clip(controls,-ar.BOUND,ar.BOUND)
 # Preserve exact authored emphasis neighborhood and the strongest source
 # envelope transitions (top decile among nonzero changes), time-local only.
 protected=mask.copy()
 for ev in em:
  i=int(ev['time']/.005);protected[max(0,i-2):min(len(e),i+3)]=True
 changes=np.abs(np.diff(tar,prepend=0));nz=changes[changes>0]
 if len(nz):
  steps=np.flatnonzero(changes>=np.quantile(nz,.9))
  for i in steps:protected[max(0,i-1):min(len(e),i+2)]=True
 protected|=(tar==0)&~mask
 controls[protected]=0
 # Time-local causal smoothing; entering protected source intervals sets
 # command to identity instantly. Existing renderer state remains untouched.
 for i in range(1,len(controls)):
  if not protected[i]:controls[i]=.5*controls[i]+.5*controls[i-1]
  else:controls[i]=0
 # Smoothing can reintroduce the projected directional component at known
 # frames; recompute only local nullspace projection, no uniform band gain.
 v=controls[known];controls[known]=v-q*(np.sum(q*v,axis=1,keepdims=True)/np.maximum((q*q).sum(1,keepdims=True),1e-20))
 controls=np.clip(controls,-ar.BOUND,ar.BOUND);controls[protected]=0
 # Original unrestricted oracle reproduced for matched comparison.
 for i in range(1,len(raw)):raw[i]=.5*raw[i]+.5*raw[i-1]
 unrestricted=x.run(a,'--continuous-render',ar.project(e,raw));guarded=x.run(a,'--continuous-render',ar.project(e,controls))
 def metrics(out):
  op=pan(band_power(out))
  rev=(known&(np.sign(op)!=np.sign(refpan))&(np.abs(op)>.1))
  lost=(known&((band_power(out).sum(1)==0)|(np.abs(op)<=.1)))
  result=ar.score(out,pcm,tar,em,mask,scale,ref);result['source_direction_confirmed_reversals']=int(rev.sum());result['source_direction_confirmed_lost_or_weakened']=int(lost.sum())
  return dict(authored=result,digital=reach.score_digital(ref,out,None))
 r=dict(case=row['name'],family=row['family'],source_direction_reliable_hops=int(known.sum()),source_direction_ambiguous_hops=int((~known).sum()),protected_hops=int(protected.sum()),active_modulated_hops=int(np.any(np.abs(controls)>1e-8,axis=1).sum()),per_control_min_gain=np.exp(controls.min(0)).tolist(),per_control_max_gain=np.exp(controls.max(0)).tolist(),identity=metrics(ref),unrestricted=metrics(unrestricted),guarded=metrics(guarded))
 return r
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--dotnet',default=os.environ.get('HB_N3_DOTNET','dotnet'));p.add_argument('--renderer',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll');p.add_argument('--n3',type=pathlib.Path,default=x.REPO/'tests/NeuralN3Lab/bin/Release/net10.0/NeuralN3Lab.dll');p.add_argument('--profile',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/static.json');a=p.parse_args();a.output.mkdir(mode=0o700)
 import torch;torch.set_num_threads(1);torch.set_num_interop_threads(1)
 manifest=json.loads((root/'selected-lofelt/receipt.json').read_text());rows=[]
 for r in manifest['rows']:
  if r['name'] not in ('Nature/RainonUmbrella1','Nature/RaininCar1'):continue
  result=evaluate(a,r);rows.append(result);x.write_json(a.output/f'case-{len(rows)}.json',result)
  print(r['name'],'known direction',result['source_direction_reliable_hops'],'guarded quiet',result['guarded']['authored']['quiet_target_retained'],'raw quiet',result['unrestricted']['authored']['quiet_target_retained'],'base quiet',result['identity']['authored']['quiet_target_retained'],'guarded aggregate reversals',result['guarded']['digital']['direction_reversals'],'source-confirmed reversals',result['guarded']['authored']['source_direction_confirmed_reversals'],flush=True)
 x.write_json(a.output/'result.json',dict(scope='One source/time-aware privileged guard hypothesis on previous rain family diagnostic recordings only; no independent generalization, no model training, no authored physical/controller gain calibration. Local directional projection only when observations, native stereo and identity renderer agree; ambiguous bands unconstrained. Event-local transient protection.',renderer=x.identity(a),rows=rows))
if __name__=='__main__':main()
