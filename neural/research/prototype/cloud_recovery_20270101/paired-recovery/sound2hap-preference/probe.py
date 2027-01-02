"""Actual renderer reachable preference shape diagnostic. NC TRAIN only; no learning or playback."""
import pathlib,json,hashlib,collections,itertools,csv,sys,subprocess,tempfile,wave,os,tarfile
import numpy as np
W=pathlib.Path.cwd();O=W/'paired-recovery/sound2hap-preference';D=W/'n3-sound2hap-nc';M=D/'metadata'
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def read(p):return json.loads(p.read_bytes())
planpath=O/'plan.private.json';assert sha(planpath.read_bytes())=='2dc5c0c61db13d9b44b6dc71f89958fe287c087f0386d02ea73a3008ee729de3';plan=read(planpath)
for n,h in plan['metadata_sha256'].items():assert sha((M/n).read_bytes())==h
RENDER=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll';N3=W/'n3-bridge-recovery/runtime-exact-core/NeuralN3Lab.dll';PROFILE=W/'renderer-recovery-exact/HapticBridge/tests/NeuralLab/static.json';DOTNET=W/'hb-dotnet-10.0.405/dotnet'
PIN={'renderer':sha(RENDER.read_bytes()),'bridge':sha(N3.read_bytes()),'profile':sha(PROFILE.read_bytes()),'core':sha(RENDER.with_name('HapticBridge.Core.dll').read_bytes()),'dotnet':sha(DOTNET.read_bytes())}
assert PIN['profile']=='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672' and PIN['core']==sha(N3.with_name('HapticBridge.Core.dll').read_bytes())=='693085299679c42a4d13da2ee3f4f38b30f2354cc08c0100128e5078c93e22fb'
assert PIN['renderer']==read(W/'paired-recovery/n3-unpaired-plan.private.json')['renderer_sha256'] and PIN['bridge']==read(W/'paired-recovery/n3-unpaired-plan.private.json')['bridge_sha256']
def bridge(command,x):
 with tempfile.TemporaryDirectory(dir=O) as p:
  a=pathlib.Path(p)/'in';b=pathlib.Path(p)/'out';a.write_bytes(x.tobytes());dll=RENDER if command=='reference' else N3
  subprocess.run([str(DOTNET),str(dll),command,str(a),str(b),str(PROFILE)],check=True,timeout=120,stdout=subprocess.DEVNULL);out=b.read_bytes()
 if command=='--continuous-observe':
  ev=np.frombuffer(out,'<f8').reshape(-1,128);assert ev.shape==(len(x)//240,128) and np.isfinite(ev).all();return ev
 pcm=np.frombuffer(out,'<i2').reshape(-1,2);assert pcm.shape==((len(x) if command=='reference' else 240*len(x)),2);return pcm

def describe(x,sr):
 # Channel powers are pooled, not waveform averaged; no L/R cancellation.
 x=np.asarray(x,dtype=np.float64).reshape(len(x),-1);n=sr//10;blocks=x[:len(x)//n*n].reshape(-1,n,x.shape[1]);assert len(blocks)==50
 z=(np.abs(np.fft.rfft((blocks-blocks.mean(1,keepdims=True))*np.hanning(n)[None,:,None],axis=1))**2).sum(axis=(0,2));f=np.fft.rfftfreq(n,1/sr)
 sums=np.array([z[(f>=lo)&(f<hi)].sum() for lo,hi in plan['shared_band_edges']]);broad=z[(f>=20)&(f<=4000)].sum();rms=np.sqrt(np.mean(blocks*blocks,axis=(1,2)));glob=float(np.sqrt(np.mean(rms*rms)))
 if broad<=0 or sums.sum()<=0 or glob<=0:return None
 return dict(shape=(sums/sums.sum()).tolist(),coverage=float(sums.sum()/broad),envelope_quantiles=(np.quantile(rms,[.5,.9])/glob).tolist())
def guard(reference,out,quiet):
 a=np.sqrt(np.mean(reference.reshape(-1,240,2).astype(np.float64)**2,axis=1));b=np.sqrt(np.mean(out.reshape(-1,240,2).astype(np.float64)**2,axis=1));active=a.max(1)>=max(1.,float(a.max())*.05);q=active&quiet
 r=np.linalg.norm(b-a,axis=1)/np.maximum(np.linalg.norm(a,axis=1),1e-9);ret=active&(r<=.1);energy=float(np.sum(b*b)/np.sum(a*a)) if np.any(a) else None
 act0=a.max(1)>0;act1=b.max(1)>0;miss=int((act0&~act1).sum());new=int((~act0&act1).sum());n=int(active.sum());qn=int(q.sum());rn=int(ret.sum());qr=int((ret&q).sum())
 th=max(1.,float(a.max())*.05);on=np.flatnonzero(active[1:]&~active[:-1])+1;ob=b.max(1)>=th;on2=np.flatnonzero(ob[1:]&~ob[:-1])+1;hits=sum(int(np.any(np.abs(on2-i)<=1)) for i in on)
 return dict(active=n,strict_retained=rn,quiet=qn,quiet_strict_retained=qr,reference_nonzero=int(act0.sum()),missed_nonzero=miss,new_nonzero=new,energy_ratio=energy,onsets=len(on),onset_within_5ms=hits,strict_diagnostic_pass=bool(n and rn/n>=.9 and (not qn or qr/qn>=.9) and miss==new==0 and .9<=energy<=1.1 and hits==len(on)))
def projection(ev,weights):
 z=ev.copy();v=z[:,:126].reshape(-1,18,7);base=ev[:,:126].reshape(-1,18,7);g=np.ones((len(ev),18))
 for group,factor in zip(plan['gain_groups'],weights):g[:,group]=factor
 # same caps as _safe_gain; preserve exact pan and signed lag fields
 idx=[0,1,2,3,6];upper=np.array([2.,2.,2.,2.,3.]);g=np.minimum(g,(upper/np.maximum(base[...,idx],1e-12)).min(-1));v[...,:4]*=g[...,None];v[...,6]*=g
 assert np.array_equal(v[...,4:6],base[...,4:6]) and np.array_equal(z[:,-2:],ev[:,-2:])
 return z

def load_row(row):
 rel='train' if row['split']=='train' else 'expansion-train/batch-%02d'%row['acquisition_batch'];pd=D/'private-payload'/rel;ld=D/'private-labels'/rel/'ratings.csv'
 acq=M/('train-acquisition-all.json' if row['split']=='train' else f'expansion-train-batch-{row["acquisition_batch"]:02d}-acquisition.json');ins=M/('train-format-ratings-inspection.json' if row['split']=='train' else f'expansion-train-batch-{row["acquisition_batch"]:02d}-inspection.json')
 rr={x['role']:x for x in read(acq)['results'] if x['row']==row['id']};assert set(rr)==set(row['paths'])
 data={}
 for role,p in row['paths'].items():
  f=pd/p;b=f.read_bytes();assert sha(b)==row['hf_publisher_sha256'][role]==rr[role]['actual_sha256']==rr[role]['publisher_sha256'];assert len(b)==rr[role]['size']
  if role=='file_name':assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==row['esc_git_blob_sha1']
  with wave.open(str(f),'rb') as w:
   sr=w.getframerate();assert sr==(44100 if role=='file_name' else 8000) and w.getsampwidth()==2 and w.getnchannels()==1 and w.getnframes()==5*sr;v=np.frombuffer(w.readframes(5*sr),'<i2');assert len(v)==5*sr
  data[role]=(f,sr,v)
 # Ratings read after fixed policies and source panel. No original workbooks opened.
 ins_doc=read(ins)
 if row['split']=='train':
  archive=W/'n3-nc-recovery-archives/HapticBridge-N3-Sound2Hap-NC-train12-20270101.tar.gz';assert sha(archive.read_bytes())=='d37615cc114aa2b0a3cb2bcff478da8c0412d3c6bed3491e07ffb4f36f0dca50'
  with tarfile.open(archive,'r:gz') as t:assert ld.read_bytes()==t.extractfile(str(ld.relative_to(W))).read()
 else:assert sha(ld.read_bytes())==ins_doc['ratings_sha256']
 with ld.open() as f:rat={x['algorithm']:x for x in csv.DictReader(f) if x['audio_id']==row['id']}
 assert set(rat)==set(row['paths'])-{'file_name'}
 for k,r in rat.items():
  assert r['category']==row['category'] and int(r['source_id'])==row['freesound_id'] and r['uploader']==row['source_author'] and (r.get('candidate_path') or r.get('hf_candidate_path'))==row['paths'][k]
  assert all(0<=float(r[x])<=100 for x in ('rating_1','rating_2','rating_mean')) and float(r['rating_mean'])==(float(r['rating_1'])+float(r['rating_2']))/2
 return data,rat

def run(row):
 data,ratings=load_row(row);path,sr,source=data['file_name'];cand={k:describe(v[2],v[1]) for k,v in data.items() if k!='file_name'};assert all(v is not None for v in cand.values())
 pairs=[]
 for a,b in itertools.combinations(sorted(cand),2):
  dif=[float(ratings[a][k])-float(ratings[b][k]) for k in ('rating_1','rating_2')];sep=float(np.abs(np.array(cand[a]['shape'])-cand[b]['shape']).sum())
  consistent=dif[0]*dif[1]>0;pref,other=(a,b) if dif[0]>0 else (b,a)
  pairs.append(dict(preferred=pref,other=other,consistent=consistent,margin_ge_10=consistent and min(abs(x) for x in dif)>=10,unordered_shape_distance=sep))
 f32=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(path),'-map','0:a:0','-ar','48000','-c:a','pcm_f32le','-f','f32le','pipe:1']);a=np.frombuffer(f32,'<f4');assert len(a)==240000 and np.isfinite(a).all()
 s={'category':row['category'],'family_hash':sha(row['family'].encode()),'license':row['original_attribution_license'],'source_sha256':row['hf_publisher_sha256']['file_name'],'candidate_sha256':{k:v for k,v in row['hf_publisher_sha256'].items() if k!='file_name'},'candidate_descriptors':cand,'pairs':pairs,'source_native_rms':float(np.sqrt(np.mean((source.astype(np.float64)/32768)**2))),'resampled_peak':float(np.max(np.abs(a))),'source_native_fullscale_count':int(np.sum((source==-32768)|(source==32767)))}
 if a.min()<-1 or a.max()>32767/32768:s['status']='invalid_native_pcm_no_clipping';return s
 pcm=np.repeat(np.rint(a*32768).astype('<i2')[:,None],2,axis=1);ev=bridge('--continuous-observe',pcm);ref=bridge('reference',pcm);same=bridge('--continuous-render',ev);assert np.array_equal(same,ref);native=np.sqrt(np.mean((pcm[:,0].astype(np.float64).reshape(-1,240)/32768)**2,axis=1));quiet=(native>=10**(-70/20))&(native<=10**(-35/20));s.update(status='verified',identity_equal=True,pcm_sha256=sha(pcm.tobytes()),evidence_sha256=sha(ev.tobytes()),reference_sha256=sha(ref.tobytes()),quiet_native_hops=int(quiet.sum()),policies={})
 for pol,weights in plan['policies'].items():
  out=ref if pol=='identity' else bridge('--continuous-render',projection(ev,weights));desc=describe(out,48000);g=guard(ref,out,quiet);s['policies'][pol]=dict(descriptor=desc,guard=g,pcm_equal=bool(np.array_equal(out,ref)),pcm_sha256=sha(out.tobytes()))
 # Only distance to arbitrary algorithm candidates, not actual human ratings of HB render.
 # Pairwise contrast delta must increase preference margin and decrease preferred absolute distance.
 for pair in pairs:
  c=np.array(cand[pair['preferred']]['shape']);d=np.array(cand[pair['other']]['shape']);base=s['policies']['identity']['descriptor']
  if not pair['consistent'] or base is None:continue
  def dd(x):return float(np.abs(np.array(x['shape'])-c).sum()),float(np.abs(np.array(x['shape'])-d).sum())
  p0,o0=dd(base);m0=o0-p0;pair.update(identity_preferred_distance=p0,identity_margin=m0,identity_correct=m0>1e-9)
  opts=[]
  for pol,x in s['policies'].items():
   if pol=='identity' or not x['guard']['strict_diagnostic_pass'] or x['descriptor'] is None or x['pcm_equal']:continue
   p1,o1=dd(x['descriptor']);m1=o1-p1
   if m1-m0>1e-9 and p0-p1>1e-9:opts.append((m1-m0,p0-p1,pol,m1))
  pair['n_safe_improving_policies']=len(opts);pair['best_safe_delta_margin']=max((z[0] for z in opts),default=0.);pair['best_safe_preferred_distance_gain']=max((z[1] for z in opts),default=0.);pair['safe_correctable']=bool(m0<=1e-9 and any(z[3]>1e-9 for z in opts))
 return s

def main():
 rows=[];R=O/'receipts';R.mkdir(exist_ok=True,mode=0o700)
 for row in plan['selected']:
  path=R/(sha(row['family'].encode())+'.json');r=run(row);doc=dict(plan_sha256=sha(planpath.read_bytes()),runner_sha256=sha(pathlib.Path(__file__).read_bytes()),renderer=PIN,row=r);path.write_bytes(canon(doc));path.chmod(0o600);rows.append(r);print(row['category'],r['status'],'active',r.get('policies',{}).get('identity',{}).get('guard',{}).get('active'),flush=True)
 allpairs=[p for r in rows for p in r['pairs']];scored=[r for r in rows if r.get('identity_equal')];pairs=[p for p in allpairs if p['consistent']];eligible=[p for p in pairs if 'identity_margin' in p];robust=[p for p in eligible if p['margin_ge_10']];safe=[p for p in eligible if p['n_safe_improving_policies']];safe_robust=[p for p in robust if p['n_safe_improving_policies']]
 info=dict(scope='NC-only training sources, no sealed val/test, no learned weights or activation; fixed clip-aggregate relative spectral descriptor only, no human preference claim for renderer, timing/stereo/absolute intensity not inferred.',plan_sha256=sha(planpath.read_bytes()),runner_sha256=sha(pathlib.Path(__file__).read_bytes()),author_study='https://arxiv.org/html/2601.12245v1 section 5.1.3: same two participants rate each clip’s four alternatives, ratings share a clip; participant IDs unavailable. Normalization section 4.2.5; user study uses single handheld voice-coil, not controller.',renderer=PIN,counts={'training_bank_originals':plan['row_count'],'chosen_family_count':len(rows),'valid_pcm':len(scored),'invalid_pcm':len(rows)-len(scored),'identity_verified':len(scored),'reference_active_sources':sum(x['policies']['identity']['guard']['active']>0 for x in scored),'quiet_supported_sources':sum(x['policies']['identity']['guard']['quiet']>0 for x in scored),'active_blocks':sum(x['policies']['identity']['guard']['active'] for x in scored),'quiet_blocks':sum(x['policies']['identity']['guard']['quiet'] for x in scored),'all_pairs':len(allpairs),'same_sign_pairs':len(pairs),'consistent_margin_ge10':sum(p['margin_ge_10'] for p in pairs),'eligible_pairs_with_renderer_shape':len(eligible),'identity_nearer_preferred':sum(p['identity_correct'] for p in eligible),'safe_improved_pairs':len(safe),'safe_corrected_wrong_pairs':sum(p['safe_correctable'] for p in eligible),'robust_eligible':len(robust),'robust_safe_improved':len(safe_robust),'robust_safe_corrected_wrong':sum(p['safe_correctable'] for p in robust),'families_with_any_safe_preference_improvement':sum(any(p.get('n_safe_improving_policies',0)>0 for p in x['pairs']) for x in rows),'families_with_any_safe_robust_improvement':sum(any(p.get('n_safe_improving_policies',0)>0 and p['margin_ge_10'] for p in x['pairs']) for x in rows)},candidate_inband_coverage_by_algorithm={k:np.quantile([r['candidate_descriptors'][k]['coverage'] for r in rows],[0,.5,1]).tolist() for k in ('freqshift','percept','hapticgen','pitchmatch')},policy_counts={k:{'rendered':len(scored),'safe_nonidentity_pcm':sum(r['policies'][k]['guard']['strict_diagnostic_pass'] and not r['policies'][k]['pcm_equal'] for r in scored),'safe_diagnostic':sum(r['policies'][k]['guard']['strict_diagnostic_pass'] for r in scored),'unchanged':sum(r['policies'][k]['pcm_equal'] for r in scored),'missed_nonzero':sum(r['policies'][k]['guard']['missed_nonzero'] for r in scored),'new_nonzero':sum(r['policies'][k]['guard']['new_nonzero'] for r in scored)} for k in plan['policies']},median_safe_best_delta_margin=float(np.median([p['best_safe_delta_margin'] for p in safe])) if safe else None,median_safe_best_preferred_distance_gain=float(np.median([p['best_safe_preferred_distance_gain'] for p in safe])) if safe else None)
 (O/'summary.sanitized.json').write_bytes(canon(info));print(json.dumps(info,indent=2),flush=True)
if __name__=='__main__':main()
