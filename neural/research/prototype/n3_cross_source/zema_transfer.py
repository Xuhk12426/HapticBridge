"""Physical-unit diagnostic only; no pressure-to-PCM conversion or training."""
import json,pathlib,numpy as np,os,hashlib
B=pathlib.Path(os.environ.get('HB_N3_DATA_ROOT','.')).resolve();results=[]
for split,axis in [('train',3),('dev',5)]:
 p=B/'n3-zema'/split;r=json.loads((p/f'axis{axis}.json').read_text());a=np.memmap(p/f'axis{axis}.raw',dtype=r['dtype'],shape=tuple(r['shape']),mode='r');ids=r['verified_cycle_indices'];data=np.array(a[:,:,ids])*np.array(r['calibration_scales'])[:,None,None]
 # Entire preregistered whole cycles, 50ms windows; calculate physical quantities
 # in original measurement units and relative shape, no actuator inference.
 data=data.transpose(2,1,0).reshape(-1,100,4);centered=data-data.mean(1,keepdims=True);rms=np.sqrt((centered**2).mean(1));p=np.abs(np.fft.rfft(centered*np.hanning(100)[None,:,None],axis=1))**2;f=np.fft.rfftfreq(100,1/2000);bands=((20,80),(80,200),(200,400));shape=np.stack([p[:,(f>=lo)&(f<hi)].sum(1) for lo,hi in bands],axis=1);shape/=np.maximum(shape.sum(1,keepdims=True),1e-40)
 results.append(dict(axis=axis,split=split,cycle_indices=ids,windows=len(data),source_sha256=r['raw_sha256'],median_pressure_accel_rms=np.median(rms,0).tolist(),mic_to_accel_envelope_corr=np.corrcoef(rms.T)[0,1:].tolist(),relative_band_shape_l1=np.abs(shape[:,:,0,None]-shape[:,:,1:]).sum(1).mean(0).tolist(),mic_shape=np.mean(shape[:,:,0],0).tolist(),accel_shapes=np.mean(shape[:,:,1:],0).T.tolist()))
report={'scope':'Two physical cylinder units, 8 fixed cycles per unit; physical SI relative band shape/envelope diagnostic only. Axis7 sealed. No mapping to game PCM or controller. Correlated cycle/windows not independent mechanisms.', 'rows':results}
(B/'n3-learning').mkdir(mode=0o700,exist_ok=True)
p=B/'n3-learning'/'zema_transfer.json'
with open(p,'x') as f:os.chmod(p,0o600);json.dump(report,f,indent=2,allow_nan=False)
print(json.dumps(report),flush=True)
