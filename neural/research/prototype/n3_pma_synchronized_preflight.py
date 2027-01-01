"""Actual synchronized PMA pressure/acceleration nonmusic source preflight.

One RMS reference scale in sensor volts is a diagnostic unit conversion, not
the unknown original ADC full scale or calibrated controller target. 1 V and
10 V are both frozen before any renderer run; neither selected on outcome.
No event normalization, clipping, time-shift alignment, or training.
"""
import argparse,hashlib,io,json,subprocess,tempfile,zipfile
from pathlib import Path
import numpy as np
from train_n3_measured_texture import bridge,cli_identity,canonical
SOURCE='17934316316ab7c0966ff460d9fb945efc64d8116c793425e9c56fa889ebd29b'
SENSITIVITY=.0112
REFERENCES=(1.,10.)
HOP=240
def sha(b):return hashlib.sha256(b).hexdigest()
def series(source):
    raw=source.read_bytes()
    if sha(raw)!=SOURCE or len(raw)!=999512:raise ValueError('Official source identity')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() or sorted(z.namelist())!=['Acoustic_Data from_the_PMA_Bedload_Monitoring_System.csv','Notation.txt']:raise ValueError('Archive structure')
        csv=z.read('Acoustic_Data from_the_PMA_Bedload_Monitoring_System.csv')
        if csv.splitlines()[0]!=b'Time [s],Mic01 [Pa],Acc-Vert [g]':raise ValueError('Units')
        v=np.loadtxt(io.BytesIO(csv),delimiter=',',skiprows=1)
    if v.shape!=(220001,3) or not np.isfinite(v).all() or not np.allclose(v[:,0],np.arange(len(v))/10000,rtol=0,atol=1e-9):raise ValueError('Exact synchronized time grid')
    return v[:-1],sha(csv)
def resample(x):
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-f','f32le','-ar','10000','-ac','1','-i','pipe:0','-ar','48000','-f','f32le','pipe:1'],input=x.astype('<f4').tobytes())
    return np.frombuffer(raw,'<f4')
def time_probe():
    x=np.zeros(10000,'<f4');x[5000]=.5
    y=resample(x);peak=int(np.argmax(np.abs(y)))
    if len(y)!=48000 or peak!=24000:raise ValueError('Unexpected resampler timing')
    return {'input_peak_sample':5000,'output_peak_sample':peak,'expected_output_peak_sample':24000,'output_samples':len(y),'version':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]}
def to_pcm(pressure,reference):
    # Resample sensor voltage (not an estimated mastered recording), and never clamp.
    x=(pressure*SENSITIVITY/reference).astype('<f4')
    w=resample(x)
    if len(w)!=1056000 or not np.isfinite(w).all() or w.max()>32767/32768 or w.min()<-1:raise ValueError('PCM invalid')
    return np.repeat(np.rint(w*32768).astype('<i2')[:,None],2,axis=1),float(np.max(np.abs(w)))
def bandshape(signal,fs,hop):
    # 50ms nonoverlapping label windows, physically measured acceleration
    # and digital render use the same time grid. Absolute units differ.
    v=signal.reshape(-1,hop)
    w=(v-v.mean(axis=1,keepdims=True))*np.hanning(hop)
    p=np.abs(np.fft.rfft(w,axis=1))**2
    f=np.fft.rfftfreq(hop,1/fs)
    e=np.stack([p[:,(f>=lo)&(f<hi)].sum(1) for lo,hi in ((20,80),(80,200),(200,400))],axis=1)
    return e,e/np.maximum(e.sum(1,keepdims=True),1e-30)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','n3-dll','renderer-dll','profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh output only')
    v,csv=series(a.source);pin=cli_identity(a)
    acc=v[:,2];pressure=v[:,1]
    rms=np.sqrt((v[:,1:].reshape(-1,50,2)**2).mean(axis=1))
    ae,ash=bandshape(acc,10000,500)
    # Independently defined active acceleration windows versus initial 0.5s baseline.
    # Descriptive detectability criterion, not tactile acceptance.
    quiet_base=rms[:100,1];noise=float(np.median(quiet_base));mad=float(np.median(np.abs(quiet_base-noise)))
    threshold=noise+10*1.4826*mad
    active=(rms[:,1]>threshold).reshape(-1,10).any(1)
    result={'scope':'whole single-family measured impact stream; no event selection, training, stereo or physical calibration claims',
      'source_sha256':SOURCE,'csv_sha256':csv,'source_rows':220001,'processed_samples':len(v),'source_rate':10000,
      'time_grid_seconds':.0001,'units':['Pa','g'],'microphone_sensitivity_volt_per_pa':SENSITIVITY,'references_volt':REFERENCES,
      'sensor_peak':[float(np.max(np.abs(pressure))),float(np.max(np.abs(acc)))],
      'sensor_rms':[float(np.sqrt(np.mean(pressure**2))),float(np.sqrt(np.mean(acc**2)))],
      'baseline_noise_acc_rms_median_g':noise,'baseline_noise_acc_rms_mad_g':mad,'descriptive_active_threshold_g':threshold,
      'acceleration_active_50ms_windows':int(active.sum()),'renderer_identity':pin,'runs':[],
      'resample_timing_probe':time_probe(),'unknown_original_adc_fullscale':True,'no_per_event_gain_or_alignment':True,'training_updates':0}
    with tempfile.TemporaryDirectory(dir=a.output.parent) as folder:
        for ref in REFERENCES:
            pcm,peak=to_pcm(pressure,ref)
            ev=bridge(a,'--continuous-observe',pcm,Path(folder))
            rend=bridge(a,'reference',pcm,Path(folder))
            identity=bridge(a,'--continuous-render',ev,Path(folder))
            power,shape=bandshape(rend[:,0].astype(np.float64),48000,2400)
            nonzero=power.sum(1)>0
            aligned=active&nonzero&(ae.sum(1)>0)
            if not np.array_equal(rend,identity):raise ValueError('Actual continuous identity mismatch')
            activehop=np.any(rend.reshape(-1,HOP,2)!=0,axis=(1,2))
            result['runs'].append({'reference_volt':ref,'legal_pcm':True,'input_peak_fs':peak,'input_pcm_sha256':sha(pcm.tobytes()),
              'observer_sha256':sha(ev.tobytes()),'digital_sha256':sha(rend.tobytes()),'active_digital_hops':int(activehop.sum()),
              'total_hops':len(activehop),'digital_50ms_windows':int(nonzero.sum()),'aligned_active_windows':int(aligned.sum()),
              'relative_shape_l1_aligned':float(np.abs(shape[aligned]-ash[aligned]).sum(1).mean()) if aligned.any() else None,
              'acc_active_missing_digital_shape':int((active&~nonzero).sum()),'acc_active_without_band_support':int((active&(ae.sum(1)<=0)).sum()),'digital_only_50ms_windows':int((nonzero&~active).sum()),'total_50ms_windows':len(active),
              'identical_observe_render':bool(np.array_equal(rend,identity)),
              'identity_max_abs':int(np.max(np.abs(rend.astype(np.int32)-identity.astype(np.int32)))),
              'no_direction_claim':True})
    if cli_identity(a)!=pin:raise ValueError('Renderer changed')
    with a.output.open('xb') as f:f.write(canonical(result))
if __name__=='__main__':main()
