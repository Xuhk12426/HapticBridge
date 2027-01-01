"""Conditional private Lofelt authored-envelope route preflight.
No optimizer, no exact controller amplitude or frequency calibration. Compare
5ms target intent/time support and within-source envelope with fixed reference
normalization; do not convert normalized abstract frequency into physical Hz.
Unmodified actual renderer and native source PCM. Privileged offline
target-specific bounded gain diagnostic, not a streaming model.
"""
import pathlib,sys,json,subprocess,os,math,numpy as np,hashlib
root=pathlib.Path(os.environ['HB_N3_DATA_ROOT']).resolve()/'n3-authored-meta';base=root.parent
import cross_source as x
import route_reachability as reach
import argparse
GROUPS=((0,),(1,),(10,11,12),(13,14,15,16,17))
NAMES=('Low','Body','PresenceDetail','AirDetail');BOUND=math.log(1.1)
def decode(p,channels,target_end):
 raw=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(p),'-ar','48000','-f','f32le','pipe:1'])
 a=np.frombuffer(raw,'<f4').reshape(-1,channels);n=len(a)
 if not np.isfinite(a).all() or a.min()<-1 or a.max()>32767/32768:return None,n
 # End-pad to authored duration and complete hop. Source samples never scaled,
 # time shifted, altered or clipped.
 frames=max(n,round(48000*target_end));padded=(frames+239)//240*240
 y=np.zeros((padded,2),np.float32)
 y[:n]=a if channels==2 else np.repeat(a,2,1)
 return np.rint(y*32768).astype('<i2'),n
def rms(y):
 y=y.astype(np.float64).reshape(-1,240,2)/32768
 return np.sqrt((y*y).mean((1,2)))
def envelope(d,n):
 env=d['signals']['continuous']['envelopes'];amp=env['amplitude'];times=np.array([v['time'] for v in amp]);values=np.array([v['amplitude'] for v in amp]);assert (np.diff(times)>=0).all() and np.isfinite(values).all() and 0<=values.min()<=values.max()<=1
 t=(np.arange(n)+.5)*.005;a=np.interp(t,times,values,left=0,right=0)
 emps=[dict(time=v['time'],amplitude=v['emphasis']['amplitude']) for v in amp if 'emphasis' in v]
 emphasis=np.zeros(n,dtype=bool)
 for e in emps:
  # mask one hop on either side only in relative continuous shape score;
  # exact authored event timing and nearby digital activity reported separately.
  idx=int(e['time']/.005)
  emphasis[max(0,idx-1):min(n,idx+2)]=True
 return a,emps,emphasis
def score(out,source,tar,emph,mask,scale,ref):
 rr=rms(out);rs=rms(source);target_active=tar>0;quiet=(tar>0)&(tar<=.1)&~mask;strong=tar>.1
 active=rr>0;ref_active=rms(ref)>0
 rel=tar/max(float(tar.max()),1e-12)
 compare=~mask
 result=dict(hops=len(rr),target_active_hops=int(target_active.sum()),digital_active_hops=int(active.sum()),target_positive_missing=int((target_active&~active&~mask).sum()),target_zero_digital=int((~target_active&active&~mask).sum()),quiet_target_hops=int(quiet.sum()),quiet_target_retained=int((quiet&active).sum()),quiet_native_input_rms_median=float(np.median(rs[quiet])) if quiet.any() else None,strong_target_hops=int(strong.sum()),strong_target_retained=int((strong&active).sum()),target_positive_reference_hops_lost=int((target_active&ref_active&~active&~mask).sum()),target_zero_new_hops=int((~target_active&active&~ref_active&~mask).sum()),new_target_positive_hops=int((target_active&active&~ref_active&~mask).sum()),relative_target_mae=float(np.abs(rr[compare]/scale-rel[compare]).mean()) if scale>0 and compare.any() else None,relative_target_active_mae=float(np.abs(rr[target_active&compare]/scale-rel[target_active&compare]).mean()) if scale>0 and (target_active&compare).any() else None)
 active_ids=np.flatnonzero(active)
 result['emphasis_events']=[]
 for e in emph:
  i=e['time']/.005-.5;closest=float((active_ids[np.argmin(np.abs(active_ids-i))]+.5)*.005-e['time']) if len(active_ids) else None
  result['emphasis_events'].append(dict(time=e['time'],amplitude=e['amplitude'],nearest_active_digital_offset_ms=closest*1000 if closest is not None else None,activity_within_one_hop=bool(closest is not None and abs(closest)<=.005)))
 return result
def project(e,control):
 logg=np.zeros((len(e),18))
 for i,g in enumerate(GROUPS):logg[:,list(g)]=control[:,i,None]
 return reach.project(e,logg)
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--dotnet',default=os.environ.get('HB_N3_DOTNET','dotnet'));p.add_argument('--renderer',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll');p.add_argument('--n3',type=pathlib.Path,default=x.REPO/'tests/NeuralN3Lab/bin/Release/net10.0/NeuralN3Lab.dll');p.add_argument('--profile',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/static.json');a=p.parse_args();a.output.mkdir(mode=0o700)
 import torch;torch.set_num_threads(1);torch.set_num_interop_threads(1)
 pin=x.identity(a);data=root/'selected-lofelt';manifest=json.loads((data/'receipt.json').read_text());results=[]
 for row in manifest['rows']:
  wav,haptic=[next(z for z in row['rows'] if z['path'].endswith(ext)) for ext in ('.wav','.haptic')]
  for z in (wav,haptic):assert x.sha((data/z['path']).read_bytes())==z['sha256']
  d=json.loads((data/haptic['path']).read_text());pcm,n=decode(data/wav['path'],wav['channels'],haptic['duration_seconds']);r={'case':row['name'],'family':row['family'],'source_id':row['candidate_original_id'],'input_native_samples_48k':n,'author_target_seconds':haptic['duration_seconds'],'audio_seconds':wav['duration_seconds'],'target_amplitude_max':haptic['amplitude_max'],'scope':'research-only conditional licensing; no heldout or calibration claim'}
  if pcm is None:r['rejected']='Native resampled waveform not PCM16-representable; no clip/boost';results.append(r);print(r,flush=True);continue
  e=x.run(a,'--continuous-observe',pcm);ref=x.run(a,'reference',pcm);assert np.array_equal(ref,x.run(a,'--continuous-render',e))
  y,em,mask=envelope(d,len(e));refamp=rms(ref);scale=float(refamp.max());baseline=score(ref,pcm,y,em,mask,scale,ref);r.update(native_rms=float(np.sqrt(np.mean((pcm.astype(np.float64)/32768)**2))),native_peak=float(np.abs(pcm.astype(np.float64)/32768).max()),reference_peak_rms=scale,baseline=baseline,baseline_sha=x.sha(ref.tobytes()),controls=[])
  derivatives=np.zeros((len(e),len(GROUPS)))
  for k,g in enumerate(GROUPS):
   out=[]
   for sign in (-1,1):
    ctl=np.zeros((len(e),len(GROUPS)));ctl[:,k]=sign*BOUND;out.append(x.run(a,'--continuous-render',project(e,ctl)))
   if scale>0:derivatives[:,k]=(rms(out[1])-rms(out[0]))/(2*BOUND*scale)
   r['controls'].append(dict(control=NAMES[k],minus=score(out[0],pcm,y,em,mask,scale,ref),plus=score(out[1],pcm,y,em,mask,scale,ref),plus_pcm_delta_rms=reach.score_digital(ref,out[1],None)['pcm_difference_rms'],minus_pcm_delta_rms=reach.score_digital(ref,out[0],None)['pcm_difference_rms'],derivative_norm=float(np.sqrt(np.mean(derivatives[:,k]**2)))))
  if scale>0:
   target=y/max(y.max(),1e-12);err=target-refamp/scale;err[mask]=0
   ctl=derivatives*err[:,None]/(np.square(derivatives).sum(1,keepdims=True)+.1);ctl=np.clip(ctl,-BOUND,BOUND)
   # No per-event adjustment of audio gain. Limit residual evidence changes
   # to 10% and causally smooth gain command, though target itself privileged.
   for i in range(1,len(ctl)):ctl[i]=.5*ctl[i]+.5*ctl[i-1]
   out=x.run(a,'--continuous-render',project(e,ctl));r['target_oracle']=score(out,pcm,y,em,mask,scale,ref);r['oracle_preservation']=reach.score_digital(ref,out,None)
  else:r['target_oracle']=None;r['oracle_reason']='No nonzero native reference magnitude; no invented scale or gain chosen'
  results.append(r);x.write_json(a.output/f'case-{len(results)}.json',r)
  print(r['case'],'baseline',r['baseline']['quiet_target_retained'],r['baseline']['quiet_target_hops'],'mae',r['baseline']['relative_target_mae'],'oracle',None if r['target_oracle'] is None else r['target_oracle']['relative_target_mae'],flush=True)
 x.write_json(a.output/'result.json',dict(scope='Conditional private author-intent preflight, no optimizer, no physical/controller calibration, no frequency conversion, no heldout data, no threshold/renderer change. Relative per-source envelopes fixed to reference scale; target zero/support/emphasis times explicit. Source files remain original Lofelt edits.',renderer=pin,rows=results))
if __name__=='__main__':main()
