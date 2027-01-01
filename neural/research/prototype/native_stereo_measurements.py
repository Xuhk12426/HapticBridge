"""Read-only numeric validation of five already-authorized nonmusic stereo assets.
No audio output, source rewrite, model inference or training.
"""
import argparse,ast,csv,hashlib,json,subprocess
from pathlib import Path
import numpy as np

RATE=48000;BLOCK=240;WINDOW=960;FFT=2048;LAG_MAX=72
BANDS=((0,80),(80,250),(250,1000),(1000,4000),(4000,12000),(12000,24000))


def hash_file(p,alg):
    h=hashlib.new(alg)
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def quant(v):
    return [float(x) for x in np.quantile(v,(.1,.5,.9))] if len(v) else []


def ratio_db(l,r):
    return 10*np.log10(np.maximum(l,1e-30)/np.maximum(r,1e-30))


def measured(p,entry,intervals=None):
    expected_bytes=entry.get('publisher_bytes',entry.get('bytes'))
    alg='sha1' if 'publisher_sha1' in entry else 'md5'
    actual=hash_file(p,alg);sha=hash_file(p,'sha256')
    if p.stat().st_size!=expected_bytes or actual!=entry['publisher_'+alg] or sha!=entry['sha256']:
        raise ValueError('Original publisher hash/size mismatch')
    header=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries',
        'stream=codec_name,sample_rate,channels,duration','-of','json',str(p)]))['streams'][0]
    if header['channels']!=2:raise ValueError('Not actual native two-channel media')
    # No -ac, no filters, no amplitude scaling. Runtime-rate resampling only.
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(p),'-map','0:a:0',
        '-ar',str(RATE),'-c:a','pcm_f32le','-f','f32le','pipe:1'])
    y=np.frombuffer(raw,dtype='<f4').reshape(-1,2)
    if not np.isfinite(y).all():raise ValueError('Nonfinite decode')
    intervals=intervals or [(0,len(y)/RATE)]
    sections=[];all_level=[];total_frames=0
    for a,b in intervals:
        a0=round(a*RATE);b0=round(b*RATE)
        if not 0<=a0<b0<=len(y):raise ValueError('Annotation outside actual media')
        n=(b0-a0)//BLOCK
        v=y[a0:a0+n*BLOCK].reshape(n,BLOCK,2)
        en=np.einsum('nsc,nsc->nc',v,v,dtype=np.float64)
        cross=np.einsum('ns,ns->n',v[:,:,0],v[:,:,1],dtype=np.float64)
        level=np.sqrt(en.sum(1)/(2*BLOCK));all_level.append(level);total_frames+=n
        sections.append((a0,b0,en,cross,level))
    levels=np.concatenate(all_level);threshold=max(10**(-65/20),.05*float(levels.max()))
    lall=[];rall=[];call=[];positions=[];secs=[]
    for a0,b0,en,cross,level in sections:
        mask=level>=threshold
        lall.extend(en[mask,0]);rall.extend(en[mask,1]);call.extend(cross[mask])
        for i in np.flatnonzero(mask):
            center=a0+int(i)*BLOCK+BLOCK//2
            if center-WINDOW//2>=a0 and center+WINDOW//2<=b0:positions.append(center)
        for start in range(0,len(en)-199,200):
            sm=mask[start:start+200]
            if int(sm.sum())<20:continue
            ep=en[start:start+200][sm].sum(0)
            secs.append({'start_s':(a0+start*BLOCK)/RATE,'active_blocks':int(sm.sum()),
                         'ild_db':float(ratio_db(ep[0],ep[1]))})
    if not lall or not positions:raise ValueError('No valid active stereo evidence')
    l=np.asarray(lall);r=np.asarray(rall);c=np.asarray(call);ild=ratio_db(l,r)
    total=float((l+r).sum())
    difference=float(np.maximum(l+r-2*c,0).sum()/total)
    correlation=float(c.sum()/np.sqrt(l.sum()*r.sum()))
    # Uniform deterministic sample of active 20ms windows, never crosses
    # an annotated speech interval boundary. GCC-PHAT signed lag (positive
    # means L delayed vs R); absolute source azimuth is not inferred.
    selected=[positions[i] for i in np.unique(np.rint(np.linspace(0,len(positions)-1,min(256,len(positions)))).astype(int))]
    taper=np.hanning(WINDOW)
    spectra=[]
    for center in selected:
        v=y[center-WINDOW//2:center+WINDOW//2].astype(np.float64)
        v-=v.mean(0);spectra.append(np.fft.rfft(v*taper[:,None],n=FFT,axis=0))
    z=np.stack(spectra);cross=z[:,:,0]*z[:,:,1].conj();den=np.abs(cross)
    phat=cross/np.maximum(den,1e-12)
    gcc=np.fft.irfft(phat,n=FFT,axis=1)
    sub=np.concatenate([gcc[:,-LAG_MAX:],gcc[:,:LAG_MAX+1]],1)
    lag=np.argmax(sub,axis=1)-LAG_MAX
    # Temporal-average magnitude-squared coherence per FFT bin. Low coherence
    # can indicate differing room paths/movement/noise, not source count.
    el=(np.abs(z[:,:,0])**2).mean(0);er=(np.abs(z[:,:,1])**2).mean(0)
    msc=np.abs(cross.mean(0))**2/np.maximum(el*er,1e-30)
    hz=np.fft.rfftfreq(FFT,1/RATE);bands={}
    for a,b in BANDS:
        mask=(hz>=a)&(hz<b)&(el+er>1e-12)
        bands[f'{a}-{b}']={'median_msc':float(np.median(msc[mask])) if mask.any() else None,
                           'bins':int(mask.sum())}
    positive=[s for s in secs if s['ild_db']>=1]
    negative=[s for s in secs if s['ild_db']<=-1]
    sig=[s for s in secs if abs(s['ild_db'])>=1]
    # Count only chronologically adjacent 1s periods; no claim of exact
    # physical motion from discontinuous source windows.
    flips=sum(a['ild_db']*b['ild_db']<0 and abs(b['start_s']-a['start_s']-1)<1e-6
              for a,b in zip(sig,sig[1:]))
    return {'original':{'bytes':p.stat().st_size,'publisher_hash':alg+':'+actual,'sha256':sha,'header':header},
        'runtime_decode':{'rate':RATE,'samples_per_channel':len(y),'decoded_interleaved_float32_sha256':hashlib.sha256(raw).hexdigest(),
                         'peak_abs':float(np.abs(y).max()),'no_mono_fold':True},
        'scoped_intervals_seconds':intervals,'analyzed_5ms_blocks':total_frames,'active_5ms_blocks':len(l),
        'active_threshold_rms':threshold,'active_mid_side_difference_energy_ratio':difference,
        'active_zero_lag_energy_correlation':correlation,'active_aggregate_ild_db_positive_left':float(ratio_db(l.sum(),r.sum())),
        'active_5ms_ild_db_q10_q50_q90':quant(ild),'active_5ms_left_gt_1db':int((ild>=1).sum()),
        'active_5ms_right_gt_1db':int((ild<=-1).sum()),'active_5ms_balanced_within_1db':int((np.abs(ild)<1).sum()),
        'active_1s_periods':len(secs),'active_1s_left_gt_1db':len(positive),'active_1s_right_gt_1db':len(negative),
        'consecutive_1s_sign_reversal_count':int(flips),
        'strongest_left_period':max(secs,key=lambda s:s['ild_db']) if secs else None,
        'strongest_right_period':min(secs,key=lambda s:s['ild_db']) if secs else None,
        'spectral_20ms_windows':len(selected),'gcc_phat_lag_samples_q10_q50_q90_positive_left_delayed':quant(lag),
        'gcc_lag_nonzero_count':int((lag!=0).sum()),'gcc_lag_search_boundary_count':int((np.abs(lag)==LAG_MAX).sum()),
        'median_coherence_by_band_hz':bands}


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh numeric receipt only')
    base=a.root;physical=base/'native-stereo-candidates';speech=base/'native-binaural-speech'
    pr=json.loads((physical/'RECEIPT.json').read_text());sr=json.loads((speech/'RECEIPT.json').read_text())
    meta=next(r for r in sr['files'] if r['name'].endswith('.csv'));csvp=speech/meta['name']
    if (hash_file(csvp,'md5')!=meta['publisher_md5'] or hash_file(csvp,'sha256')!=meta['sha256']
            or csvp.stat().st_size!=meta['bytes']):raise ValueError('Ground-truth metadata hash mismatch')
    rows={r[0]:r for r in csv.reader(csvp.open(newline='')) if r and r[0].isdigit()}
    report={'scope':'selected original nonmusic native channel evidence; no audio output, no model/training/force/absolute direction claim',
            'native_recording_families':{'physical':2,'speech':1},'speech_ground_truth_sha256':meta['sha256'],
            'active_rule':'5ms runtime 48k stereo RMS >= max(-65dBFS, 5% maximum block RMS); descriptive only',
            'coherence_rule':'up to 256 uniform active 20ms windows, Hann/2048 FFT; GCC +/-72 samples; 1s ILD periods >=100ms active',
            'files':{}}
    for entry in pr['files']:
        report['files'][entry['name']]=measured(physical/entry['name'],entry)
    for entry in sr['files']:
        if not entry['name'].endswith('.wav'):continue
        trial=entry['name'].split('_')[1].split('.')[0];r=rows[trial]
        if r[2]!='speech' or r[3]!='idle' or r[9]!='train':raise ValueError('Not author speech-only idle source')
        report['files'][entry['name']]=measured(speech/entry['name'],entry,ast.literal_eval(r[5]))|{
            'author_annotation':{'trial':trial,'speaker_motion':r[1],'sounds_present':r[2],'robot':r[3],
                                 'position_ground_truth':r[7],'publisher_split':r[9]},
            'family':'all REEM-C selected trials kept as one conservative source/session family; room/self-noise possible'}
    with a.output.open('x') as f:json.dump(report,f,indent=2,allow_nan=False);f.write('\n')

if __name__=='__main__':main()
