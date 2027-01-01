#!/usr/bin/env python3
"""Fixed five-trial Cluster diagnostic; no training, no gain normalization, no challenge access."""
from pathlib import Path
import hashlib,json,math,subprocess,tempfile,os
import numpy as np
import scipy
from scipy.signal import resample_poly
import pyarrow
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parent
SRC=ROOT/'payload'/'sensor_data'
DOTNET=WORK/'hb-dotnet-10.0.405'/'dotnet'
DIRECT=WORK/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll'
N3=WORK/'n3-xcapture-rebuilt/runtime-exact-core/NeuralN3Lab.dll'
PROFILE=WORK/'HapticBridge/tests/NeuralLab/static.json'
PINS={
DIRECT:'200f29dc6532f6ff967a8882abdbe275d1c468dd02c396329626d8700101fd5a',
DIRECT.with_name('NeuralLab.deps.json'):'f3954c73865757ed0387fa8090a059fb267b3bf2f0d33ff13b5667ae4376b6d5',
DIRECT.with_name('NeuralLab.runtimeconfig.json'):'9950d4583cfc9a106857c0d5b8a75b53e8774852b57b80bc3823a74d44a4d87f',
DIRECT.with_name('HapticBridge.Core.dll'):'693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb',
N3:'e47754d188f2e802e30fd60e31aeda5b63d2650515aac72d3b46899e5e1188e4',
N3.with_name('HapticBridge.Core.dll'):'693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb',
N3.with_name('NeuralN3Lab.deps.json'):'b5040aa6dedf655e907c1f559b873150d4f6907194984973cc273de4e5465aac',
N3.with_name('NeuralN3Lab.runtimeconfig.json'):'9950d4583cfc9a106857c0d5b8a75b53e8774852b57b80bc3823a74d44a4d87f',
PROFILE:'dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672',
}
METADATA_PINS={
'first-trial-expected.json':'aa8608f183e182023b2a4d1330fe685a8d9865e625c6f3b78280e546925bd081',
'higher-condition-expected.json':'a91ab99c09e762ff68dcfdf2e5a715f45deea61b99624737c5a5b9f72bc84d17',
'prospective_panel.json':'055aedf4552725989858ee128e7da9bc968fee0e13caa81dec1281725df2c07d',
'prospective_higher_condition.json':'e7a88026f4e4022688bef8541863c2767293ee422235608c1aeb9bf38fed984d',
}
TRACE_VERIFIED=set()
TRIALS=['0_0_20_500_0','0_0_60_1000_0','49_0_60_1000_0','65_0_60_1000_0','113_0_60_1000_0']
H=240
QUIET_LO=10**(-70/20);QUIET_HI=10**(-35/20)
def sha(b):return hashlib.sha256(b).hexdigest()
def source_path(kind,trial):
    assert trial in TRIALS
    return SRC/kind/trial.split('_')[0]/(trial+('.flac' if kind in ('audio','raw_audio') else '.parquet'))
def jsonfile(p): return json.loads(p.read_text())

def read_audio(p,nch):
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=codec_name,sample_rate,channels,bits_per_raw_sample,duration_ts','-of','json',str(p)]))['streams'][0]
    assert meta['codec_name']=='flac' and int(meta['sample_rate'])==44100 and int(meta['channels'])==nch and int(meta['bits_per_raw_sample'])==16
    b=subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-f','s16le','-acodec','pcm_s16le','-'])
    a=np.frombuffer(b,'<i2').reshape(-1,nch)
    assert len(a)==int(meta['duration_ts'])
    return a
def levels(x):
    return {'rms':float(np.sqrt(np.mean(x*x))),'peak':float(np.max(np.abs(x)))}
def sensor(p,nominal):
    d=pq.read_table(p).to_pandas()
    t=d.time_ns.to_numpy('int64'); delta=np.diff(t)
    assert len(t)>1 and not d.isna().any().any()
    assert (delta>0).all(), 'Nonmonotonic source sensor timestamp'
    return d,{'rows':len(t),'first_s':float(t[0]/1e9),'last_s':float(t[-1]/1e9),'elapsed_s':float((t[-1]-t[0])/1e9),
             'effective_hz':float((len(t)-1)*1e9/(t[-1]-t[0])),'median_interval_ms':float(np.median(delta)/1e6),'max_gap_ms':float(delta.max()/1e6),
             'nominal_hz':nominal,'gaps_gt_2x_nominal':int(np.count_nonzero(delta>2e9/nominal)),'gaps_gt_5ms':int(np.count_nonzero(delta>5e6)),
             'gaps_gt_20ms':int(np.count_nonzero(delta>20e6)),'nonmonotonic':int(np.count_nonzero(delta<0)),'duplicates':int(np.count_nonzero(delta==0))}
def describe_sensors(trial,clip_n):
    ad,ar=sensor(source_path('accel',trial),6000)
    fd,fr=sensor(source_path('force',trial),6000)
    pd,pr=sensor(source_path('position',trial),100)
    t=pd.time_ns.to_numpy()/1e9;xy=pd[['X','Y']].to_numpy('float64')
    dist=np.linalg.norm(np.diff(xy,axis=0),axis=1);dt=np.diff(t); moving=dist/dt>5
    ft=fd.time_ns.to_numpy()/1e9; force=fd.force.to_numpy('float64')
    thresh=.5*int(trial.split('_')[3])/1000
    contact=force>thresh
    assert moving.any() and contact.any()
    lo=max(t[:-1][moving][0],ft[contact][0],ar['first_s'],0)
    hi=min(t[1:][moving][-1],ft[contact][-1],ar['last_s'],clip_n/44100)
    x={'accel':ar,'force':fr,'position':pr,'accel_force_time_bit_equal':bool(np.array_equal(ad.time_ns.to_numpy(),fd.time_ns.to_numpy())),
       'distance_mm':float(dist.sum()),'contact_threshold_N':thresh,'force_min_N':float(force.min()),'force_max_N':float(force.max()),
       'contact_first_s':float(ft[contact][0]),'contact_last_s':float(ft[contact][-1]),'moving_first_s':float(t[:-1][moving][0]),'moving_last_s':float(t[1:][moving][-1]),
       'nominal_motion_contact_audio_overlap_s':[float(lo),float(hi)],'nominal_overlap_duration_s':float(max(0,hi-lo)),
       'claim_limit':'Timestamp-relative support boundaries, not exact sample synchronization or physical/controller ground truth.'}
    return x
def call(dll,command,ip,op):
    env=os.environ.copy()
    env.update(HOME=str(WORK/'.hb-dotnet-home'),DOTNET_ROOT=str(DOTNET.parent),DOTNET_CLI_HOME=str(WORK/'.hb-dotnet-home'),XDG_RUNTIME_DIR=str(WORK/'.hb-xdg-runtime'),TMPDIR=str(WORK/'.hb-tmp'))
    key=(str(dll),command)
    trace=op.with_suffix(op.suffix+'.trace')
    if key not in TRACE_VERIFIED:
        env.update(DOTNET_HOST_TRACE='1',DOTNET_HOST_TRACEFILE=str(trace),DOTNET_HOST_TRACE_VERBOSITY='4')
    subprocess.run([str(DOTNET),str(dll),command,str(ip),str(op),str(PROFILE)],check=True,stdout=subprocess.DEVNULL,timeout=120,env=env)
    if key not in TRACE_VERIFIED:
        lines=trace.read_text().splitlines()
        tpa=[line for line in lines if 'TRUSTED_PLATFORM_ASSEMBLIES' in line]
        expected=dll.resolve().with_name('HapticBridge.Core.dll')
        paths={v.strip("' \"") for line in tpa for v in line.split(':') if 'HapticBridge.Core.dll' in v}
        if paths!={str(expected)} or sha(expected.read_bytes())!=PINS[expected]:
            raise ValueError(f'Host TPA Core not uniquely resolved: {paths}')
        TRACE_VERIFIED.add(key)

def render(x16,role,tmp,sensors):
    x=np.asarray(x16,dtype=np.float64)/32768
    rs=resample_poly(x,160,147,window=('kaiser',5.0),padtype='constant')
    q64=np.rint(rs*32768)
    if ((q64<-32768)|(q64>32767)).any():raise ValueError('Native resampled signal not PCM16 representable; do not clip/scale')
    q=q64.astype('<i2'); source=q[:len(q)//H*H]
    pcm=np.repeat(source[:,None],2,axis=1).astype('<i2')
    ip=tmp/'in.pcm'; e=tmp/'ev.bin'; direct=tmp/'direct.pcm'; rebuilt=tmp/'identity.pcm'
    ip.write_bytes(pcm.tobytes())
    call(DIRECT,'reference',ip,direct)
    call(N3,'--continuous-observe',ip,e)
    call(N3,'--continuous-render',e,rebuilt)
    db=direct.read_bytes(); rb=rebuilt.read_bytes(); evb=e.read_bytes()
    if rb!=db: raise RuntimeError('Exact identity bridge failed; stop feasibility interpretation')
    y=np.frombuffer(db,'<i2').reshape(-1,2)
    assert y.shape==pcm.shape
    ev=np.frombuffer(evb,'<f8').reshape(-1,128)
    assert len(ev)==len(source)//H and np.isfinite(ev).all()
    band=ev[:,:126].reshape(-1,18,7)
    lo=np.array([0,0,0,0,-1,-1,0]); hi=np.array([2,2,2,2,1,1,3])
    if np.any(band<lo) or np.any(band>hi) or np.any(np.abs(ev[:,-2])>32) or np.any(ev[:,-2]!=np.trunc(ev[:,-2])) or np.any(ev[:,-1]<0) or np.any(ev[:,-1]>1):
        raise ValueError('Noncanonical evidence')
    observed=np.any(band[:,:,:2]>0,axis=(1,2))
    active=np.any(y.reshape(-1,H,2)!=0,axis=(1,2)); h=np.sqrt(np.mean((source.reshape(-1,H).astype(np.float64)/32768)**2,axis=1))
    quiet=(h>=QUIET_LO)&(h<=QUIET_HI)
    t0,t1=sensors['nominal_motion_contact_audio_overlap_s']; centers=(np.arange(len(h))+.5)*.005
    nominal=(centers>=t0)&(centers<t1)
    return {'role':role,'original_frames':len(x16),'original_level':levels(x),'resampled_frames':len(q),'resample_pre_quantization_level':levels(rs),
       'complete_input_frames':len(source),'truncated_tail_frames':len(q)-len(source),'native_level_pcm16':levels(source.astype(np.float64)/32768),
       'input_pcm_sha256':sha(pcm.tobytes()),'observer_sha256':sha(evb),'observer_shape':list(ev.shape),
       'observer_any_nonzero_level_hops':int(observed.sum()),'observer_max_level_by_band':np.max(band[:,:,:2],axis=(0,2)).tolist(),
       'observer_max_rise_by_band':np.max(band[:,:,2:4],axis=(0,2)).tolist(),'observer_max_timing_confidence':float(ev[:,-1].max()),
       'identity_equal_direct':True,'direct_output_sha256':sha(db),'identity_output_sha256':sha(rb),'total_hops':len(h),
       'digital_active_hops':int(active.sum()),'quiet_input_hops':int(quiet.sum()),'quiet_input_hops_with_output':int((quiet&active).sum()),
       'nominal_motion_contact_hops':int(nominal.sum()),'nominal_motion_contact_with_output':int((nominal&active).sum()),
       'nominal_motion_contact_quiet_hops':int((nominal&quiet).sum()),'nominal_motion_contact_quiet_with_output':int((nominal&quiet&active).sum()),
       'output_peak_lsb':int(np.abs(y.astype(np.int32)).max())}

def main():
    assert np.__version__=='2.3.5' and scipy.__version__=='1.17.0' and pyarrow.__version__=='25.0.1', 'Resampler dependency drift'
    assert all(sha(p.read_bytes())==v for p,v in PINS.items()),'Exact archived renderer pin mismatch'
    assert all(sha((ROOT/'metadata'/name).read_bytes())==v for name,v in METADATA_PINS.items()),'Frozen acquisition plan/expected manifest drift'
    p1=jsonfile(ROOT/'metadata/first-trial-receipt.json')
    p2=jsonfile(ROOT/'metadata/higher-condition-receipt.json')['rows']
    assert len(p1)==5 and len(p2)==20
    verified={r['path']:r for r in p1+p2}
    assert len(verified)==25
    expected={}
    for rr in (jsonfile(ROOT/'metadata/first-trial-expected.json'),jsonfile(ROOT/'metadata/higher-condition-expected.json')):
       expected.update({r['path']:r for r in rr})
    assert verified.keys()==expected.keys()
    for t in TRIALS:
       for k in ['audio','raw_audio','accel','force','position']:
          p=source_path(k,t);name=str(p.relative_to(ROOT/'payload')); b=p.read_bytes(); r=verified[name]; ex=expected[name]
          assert r['status']==200 and len(b)==r['size']==ex['size'] and sha(b)==r['sha256']==ex['lfs']['oid']
    rows=[]
    for trial in TRIALS:
       clean=read_audio(source_path('audio',trial),1);raw=read_audio(source_path('raw_audio',trial),2)
       assert len(clean)==len(raw)
       sensors=describe_sensors(trial,len(clean))
       records=[]
       for x,role in [(clean[:,0],'official_noise_cancelled_mono'),(raw[:,0],'raw_main_mic'),(raw[:,1],'raw_machine_noise_reference')]:
           with tempfile.TemporaryDirectory(dir=ROOT) as folder:
               rec=render(x,role,Path(folder),sensors);records.append(rec)
           print(trial,role,'active',rec['digital_active_hops'],'/',rec['total_hops'],'quiet from input',rec['quiet_input_hops_with_output'],'/',rec['quiet_input_hops'],flush=True)
       rows.append({'trial':trial,'sensors':sensors,'streams':records})
    result={'schema':1,'scope':'Five prespecified development trials across four materials, independent mono-to-L/R duplication, unchanged renderer and observer; no spatial, fine-alignment, physical tactile ground truth or model claim. Nuisance-reference is designated machine microphone, actual friction leakage not excluded. No gain, threshold change, added renderer hop padding, time shift, training, hardware. FIR conversion uses constant boundary padding. Nominal first-to-last movement support envelope may include stationary gaps; force load cell 80Hz physical acquisition is distinct from nominal 6kHz reported rows. Native 44.1k source converted fixed polyphase FIR to required 48k with no level normalization, nearest PCM16, truncated incomplete hop. Relative contact/position time envelopes are nominal not verified cross-device sample alignment.',
      'pins':{str(p.relative_to(WORK)):v for p,v in PINS.items()},'metadata_pins':METADATA_PINS,'trace_core_verified':len(TRACE_VERIFIED)==3,'trace_verified_commands':[list(k) for k in sorted(TRACE_VERIFIED)],'dependencies':{'numpy':np.__version__,'scipy':scipy.__version__,'pyarrow':pyarrow.__version__,'resampler':'scipy.signal.resample_poly(up=160,down=147,window=(kaiser,5.0),padtype=constant)','ffmpeg':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0],'ffprobe':subprocess.check_output(['ffprobe','-version'],text=True).splitlines()[0]},'rows':rows}
    out=ROOT/'native-feasibility-result.json'
    with out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
if __name__=='__main__':main()
