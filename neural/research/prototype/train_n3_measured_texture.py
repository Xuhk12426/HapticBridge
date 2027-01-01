"""Bounded relative texture learning for the existing causal N3 TCN.

NOT calibrated acceleration, controller targets, 5ms labels, or spatial
enhancement. No new source selection based on model results. No gain boost.
Training uses only the four original development material groups. Previously
exposed holdouts remain diagnostic, not blind representative qualification.
"""
import argparse,gzip,hashlib,json,math,subprocess,tempfile,sys
from pathlib import Path
import numpy as np
import torch

from n3_causal_tcn import N3CausalTCN

ROOT=Path(__file__).resolve().parents[1]/'cluster_texture_pilot'
RATE=48000; HOP=240; WINDOW=50; SENSOR_RATE=8000
SHIFTS=(-100,0,100); GROUPS=((4,5),(6,),(7,8)) # fine centers 32,70 /145 /220,340
BANDS=((20,80),(80,200),(200,400))
TRAIN_IDS={0,38,49,65}; DEV_IDS={74,102}
SEED=41; UPDATES=64; SAVES=(16,32,64)
SCHEMA='HB-N3-MEASURED-RELATIVE-TEXTURE-1'
PROFILE='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'
# Window support thresholds: one PCM16 quantization count in evidenced
# amplitude, finite positive acceleration spectral energy, >=3 fine groups.
# Alignment robustness is reported continuously, not an invented acceptance.
EPS=1e-20

def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(o):return (json.dumps(o,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def json_file(p):return json.loads(p.read_bytes())
def source_hash():
    folder=Path(__file__).resolve().parent
    return sha(canonical({n:sha((folder/n).read_bytes()) for n in ('train_n3_measured_texture.py','n3_causal_tcn.py')} | {'bridge_source':sha((folder.parents[2]/'tests/NeuralN3Lab/Program.cs').read_bytes())}))

def manifest():
    p=ROOT/'manifest.json.gz';raw=p.read_bytes();doc=json.loads(gzip.decompress(raw))
    if (doc['repo']!='tamago117/cluster-haptic-texture-dataset' or doc['revision']!='b7c2fb70ed2d68219389478660f35c2cd49c69fb'
        or doc['license']!='Apache-2.0' or len(doc['scenes'])!=18
        or {s['texture_id'] for s in doc['scenes'] if s['split']=='development'}!=TRAIN_IDS
        or {s['texture_id'] for s in doc['scenes'] if s['split']=='holdout'}!=DEV_IDS):
        raise ValueError('Source or frozen split drift')
    return doc,sha(raw)

def verified(root,doc,row,modality):
    name=row['files'][modality]; item=next(x for x in doc['files'] if x['path']==name)
    p=root/name;raw=p.read_bytes()
    if len(raw)!=item['size'] or sha(raw)!=item['lfs']['oid']:raise ValueError('Publisher identity mismatch')
    return p,item['lfs']['oid']

def native_pcm(path):
    stream=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=channels,sample_rate','-of','json',str(path)]))['streams']
    if len(stream)!=1 or stream[0]['channels']!=1 or int(stream[0]['sample_rate'])!=44100:raise ValueError('Expected native mono microphone')
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(path),'-map','0:a:0','-ar',str(RATE),'-c:a','pcm_f32le','-f','f32le','pipe:1'])
    x=np.frombuffer(raw,'<f4')
    x=x[:len(x)//HOP*HOP]
    if not np.isfinite(x).all() or np.min(x)<-1 or np.max(x)>32767/32768:raise ValueError('Unrepresentable native waveform; no clipping')
    mono=np.rint(x*32768).astype('<i2')
    return np.repeat(mono[:,None],2,axis=1),float(np.sqrt(np.mean(x.astype(np.float64)**2)))

def cli_identity(a):
    dll=a.n3_dll;reference=a.renderer_dll
    if sha(a.profile.read_bytes())!=PROFILE:raise ValueError('Expected exact existing profile')
    core1=sha(dll.with_name('HapticBridge.Core.dll').read_bytes());core2=sha(reference.with_name('HapticBridge.Core.dll').read_bytes())
    if core1!=core2:raise ValueError('Core renderer assemblies differ')
    return {'n3_dll':sha(dll.read_bytes()),'reference_dll':sha(reference.read_bytes()),'core':core1,'profile':PROFILE,
            'dotnet':sha(Path(a.dotnet).read_bytes())}

def bridge(a,command,value,folder):
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        q=Path(tmp);inp=q/'in';out=q/'out';inp.write_bytes(value.tobytes())
        dll=a.renderer_dll if command=='reference' else a.n3_dll
        subprocess.run([a.dotnet,str(dll),command,str(inp),str(out),str(a.profile)],check=True,timeout=120,stdout=subprocess.DEVNULL)
        raw=out.read_bytes()
    if command=='--continuous-observe':
        result=np.frombuffer(raw,'<f8').reshape(-1,128)
        if result.shape!=(len(value)//HOP,128) or not np.isfinite(result).all():raise ValueError('Bad evidence')
    else:
        result=np.frombuffer(raw,'<i2').reshape(-1,2)
        n=len(value) if command=='reference' else len(value)*HOP
        if result.shape!=(n,2):raise ValueError('Bad digital result')
    return result

def spectrum(t,xyz,start_ns,end_ns):
    # 8kHz uniform interpolation only for spectral estimation, not a claim
    # about sensor rate or corrected cross-clock synchronization.
    grid=start_ns+np.arange((end_ns-start_ns)*SENSOR_RATE//1_000_000_000,dtype=np.int64)*125000
    if not len(grid) or grid[0]<t[0] or grid[-1]>t[-1]:return None
    lo=max(0,int(np.searchsorted(t,grid[0],side='right')-1));hi=min(len(t)-1,int(np.searchsorted(t,grid[-1],side='left')))
    if np.diff(t[lo:hi+1]).max(initial=0)>2_000_000:return None
    z=np.stack([np.interp(grid,t,c) for c in xyz.T],1)
    z-=z.mean(0);freq=np.fft.rfftfreq(len(z),1/SENSOR_RATE)
    power=np.abs(np.fft.rfft(z*np.hanning(len(z))[:,None],axis=0))**2
    energy=np.asarray([power[(freq>=low)&(freq<high)].sum() for low,high in BANDS],np.float64)
    if not np.isfinite(energy).all() or energy.sum()<=0:return None
    return energy/energy.sum()

def fine_energy(evidence):
    # Fine bank only; overlapping filter groups are a proxy for relative
    # texture, not physical power. Both side energies retained separately
    # elsewhere; mono contact measurements label shape only.
    b=evidence[...,:126].reshape(*evidence.shape[:-1],18,7)
    return np.stack([(b[...,list(i),:2]**2).sum(axis=(-1,-2)) for i in GROUPS],-1)

def distribution(x):return x/x.sum(-1,keepdims=True).clamp_min(EPS)

def support(e):
    q=fine_energy(e).sum(0)
    # At least one observed fine-group RMS above 1 PCM quantization count;
    # all groups positive; no fabricated absent component.
    if np.max(q)<=WINDOW*(1/32768)**2 or min(q)<=EPS:return None
    return q/q.sum()

def target_windows(e,t,xyz):
    rows=[]
    for i in range(3,len(e)//WINDOW-1): # >=750ms genuine warmup >630ms TCN memory
        start=i*250_000_000;end=start+250_000_000
        q=support(e[i*WINDOW:(i+1)*WINDOW])
        if q is None:continue
        y=[spectrum(t,xyz,start+shift*1_000_000,end+shift*1_000_000) for shift in SHIFTS]
        if any(p is None for p in y):continue
        rows.append({'start_frame':i*WINDOW,'input_shape':q.tolist(),'targets':[a.tolist() for a in y]})
    return rows

def collect(a,split,doc,folder):
    import pyarrow.parquet as pq
    records=[]
    for row in doc['scenes']:
        if row['split']!=split:continue
        wav,wh=verified(a.data,doc,row,'audio');acc,ah=verified(a.data,doc,row,'accel')
        pcm,rms=native_pcm(wav);ev=bridge(a,'--continuous-observe',pcm,folder)
        tab=pq.read_table(acc,use_threads=False)
        if tab.schema.names!=['time_ns','X','Y','Z']:raise ValueError('Wrong sensor schema')
        t=tab['time_ns'].to_numpy();xyz=np.stack([tab[c].to_numpy() for c in 'XYZ'],1)
        if t.dtype!=np.int64 or not (np.diff(t)>0).all() or not np.isfinite(xyz).all():raise ValueError('Bad timestamps')
        wins=target_windows(ev,t,xyz);ref=bridge(a,'reference',pcm,folder)
        identity=bridge(a,'--continuous-render',ev,folder)
        rec={'trial':row['key'],'material':row['texture_id'],'audio_sha256':wh,'accel_sha256':ah,
             'evidence_sha256':sha(ev.tobytes()),'native_rms':rms,'frames':len(ev),'target_windows':wins,
             'reference_active_blocks':int(np.sum(np.any(ref.reshape(-1,HOP,2)!=0,axis=(1,2)))),
             'identity_active_blocks':int(np.sum(np.any(identity.reshape(-1,HOP,2)!=0,axis=(1,2)))),
             'identity_equal':bool(np.array_equal(ref,identity)),'identity_max_abs':int(np.max(np.abs(ref.astype(np.int32)-identity.astype(np.int32))))}
        records.append((rec,ev,ref))
    return records

def design_geometry(records):
    q=[];y=[];labels=[];families={}
    for rec,_,_ in records:
        fam=rec['material'];w=rec['target_windows'];families[fam]=families.get(fam,0)+len(w)
        for v in w:q.append(v['input_shape']);y.append(v['targets']);labels.append(fam)
    if not q:return {'eligible':False,'reason':'No supported relative texture windows','family_windows':families}
    q=np.asarray(q);y=np.asarray(y);nom=y[:,1]
    # A common unknown amplitude factor is removed. To attain the target
    # without amplification, choose the largest common output level: the
    # most needing group stays at unity. Measure the required attenuation
    # bound from actual training distributions, independently of any model.
    ratio=nom/np.maximum(q,EPS);best=np.sqrt(ratio/np.maximum(ratio.max(1,keepdims=True),EPS))
    needed=(-np.log(np.maximum(best,1e-12))).max(1)
    bound=float(np.quantile(needed,.9)) # cover 90% of TRAIN-only requested max log attenuation; not production bound
    gains=np.maximum(best,np.exp(-bound))
    pred=q*gains**2;pred/=pred.sum(1,keepdims=True)
    # Paired independent time offset alternatives report sensitivity;
    # exclude a target when coarse alignment ambiguity exceeds possible gain
    # benefit, rather than force precise event alignment.
    base=np.abs(q-nom).sum(1)
    oracle=np.abs(pred-nom).sum(1)
    shift=np.maximum(np.abs(y[:,0]-nom).sum(1),np.abs(y[:,2]-nom).sum(1))
    shifted_base=np.abs(q[:,None,:]-y).sum(-1)
    shifted_oracle=np.abs(pred[:,None,:]-y).sum(-1)
    stable=(base-oracle>shift)&((shifted_base-shifted_oracle)>0).all(1)
    resolved_families={str(k):int(np.sum(stable&(np.asarray(labels)==k))) for k in sorted(families)}
    return {'eligible':bool(len(families)==4 and all(n>0 for n in resolved_families.values()) and bound>0),
            'resolvable_family_windows':resolved_families,
            'family_windows':{str(k):v for k,v in families.items()},'all_windows':len(q),
            'max_log_attenuation_train_p90':bound,'minimum_gain':float(np.exp(-bound)),
            'ideal_required_log_gain_quantiles':np.quantile(needed,(0,.1,.5,.9,1)).tolist(),
            'baseline_nominal_l1_mean':float(base.mean()),'bounded_oracle_nominal_l1_mean':float(oracle.mean()),
            'shift_ambiguity_l1_mean':float(shift.mean()),'resolvable_windows':int(stable.sum()),
            'rule':'Per-window train nominal target attainable improvement must exceed max +/-100ms target shape variation and all 3 offset alternatives must improve; no exact 5ms supervision.',
            'resolvable_mask':stable.tolist()}

def model_for(bound):
    bounds=[0.]*18
    for group in GROUPS:
        for i in group:bounds[i]=bound
    return N3CausalTCN(width=20,max_log_gain=bounds)

def attenuation(head,x,state=None):
    # Preserve exact selected architecture; project gains to attenuation-only
    # for this experiment because no absolute calibrated amplitude target.
    _,state,detail=head(x,state,return_details=True)
    gain=torch.minimum(detail['gain'],torch.ones_like(detail['gain']))
    return gain,state

def features_gain(e,g):
    b=e[...,:126].reshape(*e.shape[:-1],18,7)
    weighted=b[...,:2].square()*g[...,None].square()
    return torch.stack([weighted[...,list(i),:].sum((-1,-2)) for i in GROUPS],-1)

def predicted_windows(e,g,rows):
    energy=features_gain(e,g)
    return torch.stack([distribution(energy[r['start_frame']:r['start_frame']+WINDOW].sum(0)) for r in rows])

def projected_evidence(e,g):
    result=e.copy();b=result[:,:126].reshape(-1,18,7)
    b[...,:4]*=g[...,None];b[...,6]*=g
    return result

def score(q,y):
    return {'mean_l1_by_shift':np.abs(q[:,None,:]-y).sum(2).mean(0).tolist(),
            'mean_squared_by_shift':((q[:,None,:]-y)**2).mean((0,2)).tolist()}

def preflight_receipt(a,doc,manifest_sha,records):
    geometry=design_geometry(records)
    return {'schema':SCHEMA,'source_sha256':source_hash(),'manifest_sha256':manifest_sha,
            'renderer_identity':cli_identity(a),'train_trials':[r[0] for r in records],
            'training_geometry':geometry,'optimizer_updates':0,'holdout_audio_accessed':0,
            'scope':'Relative shape proxy only; prior renderer silence not enhancement success.'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('preflight','train'),required=True)
    for k in ('data','n3-dll','renderer-dll','profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--preflight',type=Path);p.add_argument('--preflight-sha256')
    p.add_argument('--resume-checkpoint',type=Path);p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.manual_seed(SEED)
    if a.output.exists() and not a.resume_checkpoint:raise ValueError('Fresh output only')
    if a.resume_checkpoint and a.mode!='train':raise ValueError('Resume training only')
    doc,ms=manifest()
    with tempfile.TemporaryDirectory(prefix='hb-n3-texture-private-') as tmp:
        records=collect(a,'development',doc,Path(tmp));r=preflight_receipt(a,doc,ms,records)
        if a.mode=='preflight':
            with a.output.open('xb') as f:f.write(canonical(r))
            return
        # Trainer intentionally requires reviewed and exact preflight;
        # no training on holdouts or after target geometry fails.
        if a.preflight is None or sha(a.preflight.read_bytes())!=a.preflight_sha256 or json_file(a.preflight)!=r:
            raise ValueError('Exact reviewed train-only preflight required')
        geo=r['training_geometry']
        if not geo['eligible']:raise ValueError('Relative shape proxy failed preflight; no optimizer updates')
        stable=iter(geo['resolvable_mask']);train=[]
        for rec,ev,_ in records:
            wins=[w for w in rec['target_windows'] if next(stable)]
            if wins:train.append((rec['material'],torch.from_numpy(ev.astype(np.float32)),wins))
        if {z[0] for z in train}!=TRAIN_IDS:raise ValueError('Resolvable windows omit a full train family')
        bound=geo['max_log_attenuation_train_p90'];head=model_for(bound);opt=torch.optim.Adam(head.parameters(),lr=.001)
        # Fixed gain control: deterministic training-family balanced log-ratio
        # initialization followed by identical loss and optimization budget.
        # This avoids a weak control caused by tiny identity-init steps.
        # It has three gains, repeated across members of each grouping.
        med=[]
        for family in sorted(TRAIN_IDS):
            logratios=[.5*np.log(np.maximum(w['targets'][1],EPS)/np.maximum(w['input_shape'],EPS)) for fam,_,windows in train if fam==family for w in windows]
            med.append(np.median(logratios,axis=0))
        loggain=np.mean(med,axis=0);loggain-=loggain.max()
        loggain=np.clip(loggain,-.999*bound,0)
        fixed=torch.nn.Parameter(torch.tensor(np.arctanh(loggain/bound),dtype=torch.float32));fopt=torch.optim.Adam([fixed],lr=.001)
        def fixed_gain():
            z=torch.minimum(bound*torch.tanh(fixed),torch.zeros_like(fixed)).exp()
            base=torch.ones(18)
            for i,group in enumerate(GROUPS):base[list(group)]=z[i]
            return base
        config={'preflight_sha256':a.preflight_sha256,'source_sha256':source_hash(),'seed':SEED,'updates':UPDATES,
                                  'lr':.001,'gain_bound':bound,'checkpoint_steps':list(SAVES),'renderer_identity':cli_identity(a)}
        losses=[];first=1
        if a.resume_checkpoint:
            if (not a.resume_checkpoint_sha256 or sha(a.resume_checkpoint.read_bytes())!=a.resume_checkpoint_sha256 or
                not a.resume_checkpoint.resolve().is_relative_to(a.output.resolve()) or (a.output/'result.json').exists() or
                (a.output/'config.json').read_bytes()!=canonical(config)):raise ValueError('Resume provenance mismatch')
            ck=torch.load(a.resume_checkpoint,weights_only=True,map_location='cpu')
            if ck['config']!=config or ck['step'] not in SAVES or [z['step'] for z in ck['losses']]!=list(range(1,ck['step']+1)):
                raise ValueError('Resume history drift')
            head.load_state_dict(ck['model'],strict=True);opt.load_state_dict(ck['optimizer'])
            fixed.data.copy_(ck['fixed']);fopt.load_state_dict(ck['fixed_optimizer']);torch.set_rng_state(ck['torch_rng'])
            losses=ck['losses'];first=ck['step']+1
            if any(not (a.output/f'checkpoint-{i}.pt').is_file() for i in SAVES if i<=ck['step']):raise ValueError('Prior checkpoint missing')
        else:
            a.output.mkdir();(a.output/'config.json').write_bytes(canonical(config))
        changed={k:v.detach().clone() for k,v in head.named_parameters()}
        for step in range(first,UPDATES+1):
            # Every update receives one trial/window group per material.
            batch=[]
            for family in sorted(TRAIN_IDS):
                same=[z for z in train if z[0]==family];batch.append(same[(step-1)%len(same)])
            opt.zero_grad();fopt.zero_grad();loss=[];fl=[]
            for _,e,w in batch:
                target=torch.tensor([z['targets'][1] for z in w],dtype=torch.float32)
                g,_=attenuation(head,e[None]);pred=predicted_windows(e,g[0],w)
                loss.append((pred-target).square().mean())
                fg=fixed_gain().expand(len(e),18);fp=predicted_windows(e,fg,w)
                fl.append((fp-target).square().mean())
            l=torch.stack(loss).mean();lf=torch.stack(fl).mean();l.backward();lf.backward()
            if any(v.grad is None or not torch.isfinite(v.grad).all() for v in head.parameters()):raise ValueError('Nonfinite or missing TCN tensor gradient')
            grad=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5,error_if_nonfinite=True));torch.nn.utils.clip_grad_norm_([fixed],5,error_if_nonfinite=True)
            opt.step();fopt.step();losses.append({'step':step,'tcn':float(l.detach()),'fixed':float(lf.detach()),'tcn_grad_norm':grad})
            if step in SAVES:
                ck={'config':config,'step':step,'model':head.state_dict(),'optimizer':opt.state_dict(),'fixed':fixed.detach(),'fixed_optimizer':fopt.state_dict(),
                    'torch_rng':torch.get_rng_state(),'losses':losses}
                dest=a.output/f'checkpoint-{step}.pt'
                if dest.exists():raise ValueError('Existing checkpoint cannot be overwritten')
                partial=dest.with_suffix('.partial');torch.save(ck,partial);partial.replace(dest)
                print(step,losses[-1],flush=True)
        # Never re-enter training or choose a best checkpoint after prior
        # exposed holdouts. These are exploratory diagnostic rows only.
        dev=collect(a,'holdout',doc,Path(tmp));out=[]
        for rec,e,ref in records+dev:
            w=rec['target_windows']
            if not w:continue
            et=torch.from_numpy(e.astype(np.float32))
            with torch.inference_mode():
                g,_=attenuation(head,et[None]);fg=fixed_gain().expand(len(et),18)
                preds={'identity':np.array([z['input_shape'] for z in w]),
                       'fixed':predicted_windows(et,fg,w).numpy(),'tcn':predicted_windows(et,g[0],w).numpy()}
                # Stateful parity on exact real evidence (no future dependence).
                state=None;parts=[]
                for i in range(0,len(et),37):v,state=attenuation(head,et[None,i:i+37],state);parts.append(v)
                parity=float((torch.cat(parts,dim=1)-g).abs().max())
            y=np.array([z['targets'] for z in w]);outputs={}
            for name,gs in [('fixed',fg.numpy()),('tcn',g[0].numpy())]:
                actual=bridge(a,'--continuous-render',projected_evidence(e,gs),Path(tmp))
                outputs[name]={'active_blocks':int(np.sum(np.any(actual.reshape(-1,HOP,2)!=0,axis=(1,2)))),
                               'digital_energy':float(np.square(actual.astype(np.float64)).sum()),'minimum_gain':float(gs.min()),'maximum_gain':float(gs.max())}
            out.append({'trial':rec['trial'],'material':rec['material'],'split':'development' if rec['material'] in TRAIN_IDS else 'previously-exposed-holdout',
                        'windows':len(w),'relative_shape':{name:score(q,y) for name,q in preds.items()},
                        'stateful_gain_max_abs':parity,'reference_active_blocks':rec['reference_active_blocks'],'identity_equal':rec['identity_equal'],
                        'renderer':outputs,'reference_energy':float(np.square(ref.astype(np.float64)).sum())})
        result={'scope':'Causal relative 3-group texture proxy; not amplitude/timing/physical or spatial N3 POC. Previously exposed holdout families not blind.',
                'config':config,'losses':losses,'trial_results':out,'checkpoints':{str(s):sha((a.output/f'checkpoint-{s}.pt').read_bytes()) for s in SAVES},
                'optimizer_updates':UPDATES,'test_audio_accessed':0,'model_activated':False,
                'parameter_tensors_changed_since_start_or_resume':{k:bool(not torch.equal(changed[k],v.detach())) for k,v in head.named_parameters()}}
        (a.output/'result.json').write_bytes(canonical(result))
if __name__=='__main__':main()
