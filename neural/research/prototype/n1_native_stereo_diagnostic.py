"""Frozen native nonmusic stereo diagnostic: three model checkpoints, actual V2.
Input-only window plan precedes all model inference. No training, test audio,
new acquisition, clipping, direction labels from models or raw PCM persistence.
"""
import argparse,ast,csv,hashlib,json,math,subprocess,tempfile
from pathlib import Path
import numpy as np
import torch
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest,model_hash
from train_n1_mixture_fork import parent_artifacts
from train_n1_easy_objective_fork import verify_easy_lineage
from train_preliminary import CONTEXT,SCORE,SPAN,renderer_identity
from n1_n2_poc import SoloStage
from n1_mask_attribution import Identity
from causal_separator import full_sequence
from n1_mixture_renderer import valid_pcm,render_rms,score_outputs,acoustic_metrics
RATE=48000;BLOCK=240;N=SCORE//BLOCK
RECEIPTS={'native-stereo-candidates':'e3e6915b8270dea4e24fb4bcdb4d810a562d4763cdbc07c818c5b7e891d2419c',
          'native-binaural-speech':'19815be2d5aef241d78cb61f2ae1f9c88b5555572a1a4f8d810c96d98be8ebc5'}
PARENT='71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8'
CHECKPOINTS={'parent':PARENT,'per-role':'e23d5781dc6332968c95dfeae9bd2572a5e2c33153350a5799bf59674ad7ca63',
             'clean-mean':'15d1ed75ff1bd0105bd1f1a8935474ab5734bff868e483490a0bd836331e5722'}
READY='86145c3745c5616f79e03765c09ff934a7948e97299187c6a3d1c553b605e2fe'
PROFILE='dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'

def file_receipt(folder,entry):
    p=folder/entry['name'];data=p.read_bytes()
    alg='sha1' if 'publisher_sha1' in entry else 'md5'
    if len(data)!=entry.get('publisher_bytes',entry.get('bytes')) or hashlib.new(alg,data).hexdigest()!=entry['publisher_'+alg] or digest(data)!=entry.get('sha256',digest(data)):
        raise ValueError('Publisher/source hash mismatch: '+entry['name'])
    return p

def decode(path,rate):
    head=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=channels,sample_rate','-of','json',str(path)]))['streams'][0]
    if head['channels']!=2:raise ValueError('Not native stereo file')
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(path),'-map','0:a:0','-ar',str(rate),'-c:a','pcm_f32le','-f','f32le','pipe:1'])
    y=np.frombuffer(raw,dtype='<f4').reshape(-1,2)
    if not np.isfinite(y).all():raise ValueError('Nonfinite decode')
    return y

def cut(y,start):
    z=np.ascontiguousarray(y[start-CONTEXT:start-CONTEXT+SPAN].T)
    if z.shape!=(2,SPAN):raise ValueError('No genuine full context')
    return z

def windows(y):
    n=len(y)//BLOCK
    frames=y[:n*BLOCK].reshape(n,BLOCK,2)
    e=np.einsum('nsc,nsc->nc',frames,frames,dtype=np.float64)
    level=np.sqrt(e.sum(1)/(2*BLOCK));threshold=max(10**(-65/20),.05*float(level.max()))
    active=level>=threshold
    for i in range(CONTEXT//BLOCK,(len(y)-SPAN+CONTEXT)//BLOCK+1):
        end=i+N;mask=active[i:end]
        if mask.sum()<20:continue
        v=e[i:end][mask];l,r=v.sum(0)
        ild=10*math.log10(max(l,1e-30)/max(r,1e-30))
        yield {'score_start':i*BLOCK,'native_active_blocks':int(mask.sum()),'native_active_threshold_rms':threshold,'active_ild_l_over_r_db':ild,
               'active_left_dominant_blocks':int((v[:,0]>v[:,1]).sum()),'active_right_dominant_blocks':int((v[:,1]>v[:,0]).sum())}

def physical_select(y,name):
    candidates=list(windows(y));specs=[]
    if name=='felix-blume-train.wav':
        specs=[('train-right62',lambda v:62*RATE<=v['score_start'] and v['score_start']+SCORE<=63*RATE,-1),
               ('train-left79',lambda v:79*RATE<=v['score_start'] and v['score_start']+SCORE<=80*RATE,1),
               ('train-moderate',lambda v:not (v['score_start']<63*RATE and v['score_start']+SCORE>62*RATE) and not (v['score_start']<80*RATE and v['score_start']+SCORE>79*RATE) and .5<=abs(v['active_ild_l_over_r_db'])<=1,0)]
    else:specs=[('wash-right',lambda v:True,-1)]
    for label,predicate,sign in specs:
        pool=[v for v in candidates if predicate(v) and (sign==0 or (sign*v['active_ild_l_over_r_db']>0 and v['active_left_dominant_blocks' if sign>0 else 'active_right_dominant_blocks']*2>v['native_active_blocks']))]
        if not pool:
            yield label,None,None,'no eligible input-only directional window';continue
        v=min(pool,key=lambda v:((-sign*v['active_ild_l_over_r_db'] if sign else abs(abs(v['active_ild_l_over_r_db'])-.75)),v['score_start']))
        z=cut(y,v['score_start'])
        if not valid_pcm(z):
            yield label,v,None,'selected reference unrepresentable; no clipping or substitution';continue
        yield label,v,z,None

def speech_select(y,native,intervals):
    # Guard original native support beyond exact floor/ceil resampling map by
    # 100 samples on either edge; also reject runtime-rate PCM overrange.
    count=0
    for lo,hi in intervals:
        first=int(math.ceil((lo*RATE+CONTEXT)/BLOCK))*BLOCK
        for s in range(first,int(hi*RATE)-SCORE-(SPAN-CONTEXT-SCORE)+1,BLOCK):
            a=s-CONTEXT;b=a+SPAN
            na=(a*44100)//RATE-100;nb=math.ceil(b*44100/RATE)+100
            if na<round(lo*44100) or nb>round(hi*44100) or nb>len(native):continue
            count+=1
            if np.any(np.abs(native[na:nb])>=.99999):continue
            z=cut(y,s)
            if not valid_pcm(z):continue
            levels=np.sqrt(np.mean(z[:,CONTEXT:CONTEXT+SCORE].astype(np.float64).reshape(2,N,BLOCK)**2,axis=(0,2)))
            # Fixed speech activity floor, same nuisance threshold as renderer.
            if (levels>=.001).sum()<20:continue
            return {'score_start':s,'publisher_speech_interval':[lo,hi],'native_guarded_bounds':[na,nb],
                    'native_guarded_peak':float(abs(native[na:nb]).max()),'speech_active_blocks':int((levels>=.001).sum()),
                    'searched_rail_guarded_windows':count},z,None
    return {'searched_rail_guarded_windows':count},None,'no eligible rail-free active speech context'

def plan_inputs(root):
    cases=[];waves={};skips=[]
    for directory,sha in RECEIPTS.items():
        folder=root/directory;receipt=unique_json(exact_bytes(folder/'RECEIPT.json',expected_sha=sha))
        entries={v['name']:v for v in receipt['files']}
        if directory=='native-stereo-candidates':
            for name in ['felix-blume-train.wav','dsw4-wash-hands.ogg']:
                entry=entries[name];p=file_receipt(folder,entry);y=decode(p,RATE)
                for label,info,z,why in physical_select(y,name):
                    row={'label':label,'role':'fx','family':name,'source_sha256':entry['sha256'],'selection':info}
                    if why:skips.append(row|{'reason':why});continue
                    row['wave_sha256']=digest(z.tobytes());row['peak']=float(abs(z).max());row['gain']=1.;cases.append(row);waves[label]=z
        else:
            meta=file_receipt(folder,entries['binaural_recordings_ground_truth.csv'])
            rows={r[0]:r for r in csv.reader(meta.read_text().splitlines()) if r and r[0].isdigit()}
            for i in ('1','3','21'):
                name=f'trial_{i}.wav';entry=entries[name];p=file_receipt(folder,entry)
                row=rows[i]
                if row[2:4]!=['speech','idle'] or row[-1]!='train':raise ValueError('Unexpected annotation; no test audio')
                info,z,why=speech_select(decode(p,RATE),decode(p,44100),ast.literal_eval(row[5]))
                label='speech-'+i;record={'label':label,'role':'dx','family':'REEM-C-common-family','source_sha256':entry['sha256'],'selection':info}
                if why:skips.append(record|{'reason':why});continue
                record['wave_sha256']=digest(z.tobytes());record['peak']=float(abs(z).max());record['gain']=1.;cases.append(record);waves[label]=z
    return {'scope':'Input-only fixed native 200ms windows, no model-dependent selection, original gain exactly 1, no test',
            'source_receipts':RECEIPTS,'context':CONTEXT,'score':SCORE,'span':SPAN,'candidates':cases,'skipped':skips},waves

def more_metrics(out,ref,d,f):
    active=ref.max(1)>=max(1.,float(ref.max())*.05)
    delta=(ref[:,1]-ref[:,0])/np.maximum(ref.sum(1),1e-9)
    direction=active&(abs(delta)>.1)
    fx_level=np.sqrt(np.mean(f[:,CONTEXT:CONTEXT+SCORE].astype(np.float64).reshape(2,N,BLOCK)**2,axis=(0,2)))
    absolute_quiet=active&(fx_level>=10**(-70/20))&(fx_level<10**(-40/20))
    m={'clean_left_directional_blocks':int((direction&(delta<0)).sum()),'clean_right_directional_blocks':int((direction&(delta>0)).sum()),
       'clean_per_grip_energy':np.sum(ref**2,axis=0).tolist(),'clean_absolute_quiet_blocks':int(absolute_quiet.sum())}
    for key,y in out.items():
        e=np.sum((y-ref)**2,axis=0);de=np.sum(ref**2,axis=0)
        kept=np.linalg.norm(y-ref,axis=1)<=.1*np.maximum(np.linalg.norm(ref,axis=1),1e-9)
        m[key]={'per_grip_energy':np.sum(y**2,axis=0).tolist(),'per_grip_error_energy':e.tolist(),
                'per_grip_relative_error_power':[(float(n/v) if v>0 else None) for n,v in zip(e,de)],
                'absolute_quiet_retained':int((kept&absolute_quiet).sum()),
                'all_score_positive_blocks':int((y.max(1)>0).sum()),'all_score_energy':float(np.sum(y**2))}
    return m

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('dataset-root','root','manifest','selection','parent-folder','census','easy-preflight','per-role-folder','clean-mean-folder','renderer-dll','renderer-profile','plan','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--existing-frozen-plan',type=Path);a=p.parse_args();a.threads=4
    a.parent_checkpoint_sha256=PARENT;a.census_sha256='cd84b9bb77ac635ddc456f1dfbae5bbf47b19d7b702936ec95fcb97307d4a143'
    if a.plan.exists() or a.output.exists():raise ValueError('Fresh plan/output required')
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    plan,waves=plan_inputs(a.dataset_root);plan['checkpoint_hashes']=CHECKPOINTS.copy();plan['source_script_sha256']=digest(Path(__file__).read_bytes())
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    exact_bytes(renderer[1],expected_sha=PROFILE);pin=renderer_identity(renderer);plan['renderer_identity']=pin
    if a.existing_frozen_plan:
        earlier=unique_json(exact_bytes(a.existing_frozen_plan,expected_sha='2e6a8e9c1394521fbe9f4324891668355174217ba601ee9f6bf84206ec0db465'))
        if {k:v for k,v in earlier.items() if k!='source_script_sha256'}!={k:v for k,v in plan.items() if k!='source_script_sha256'}:
            raise ValueError('Original frozen input plan changed')
        plan['previous_plan_sha256']=digest(a.existing_frozen_plan.read_bytes())
    with a.plan.open('xb') as f:f.write(canonical(plan))
    print('Frozen plan',digest(a.plan.read_bytes()),[(c['label'],c['selection']['score_start']) for c in plan['candidates']],plan['skipped'],flush=True)
    _,_,_,_,_,_,parent,_,binding=parent_artifacts(a)
    ready=unique_json(exact_bytes(a.easy_preflight,expected_sha=READY))
    if ready.get('optimizer_updates')!=0 or any(ready['binding'].get(k)!=v for k,v in binding.items() if k!='updates'):
        raise ValueError('Easy preflight/parent binding mismatch')
    heads={'parent':parent.eval()}
    for key,folder in [('per-role',a.per_role_folder),('clean-mean',a.clean_mean_folder)]:
        run,_,h=verify_easy_lineage(folder,CHECKPOINTS[key],ready)
        if run['objective']!=key or run['easy_preflight_sha256']!=READY:raise ValueError('Wrong exact objective/preflight')
        heads[key]=h
    before={k:model_hash(v) for k,v in heads.items()};rows={k:[] for k in heads};oracles=[]
    with tempfile.TemporaryDirectory(prefix='hb-native-stereo-private-') as temp:
        folder=Path(temp)
        references={}
        for case in plan['candidates']:
            x=waves[case['label']];d=x if case['role']=='dx' else np.zeros_like(x);f=x if case['role']=='fx' else np.zeros_like(x)
            with torch.inference_mode():clean=full_sequence(Identity(parent),torch.from_numpy((x-d)[None]))[0,0].numpy()
            err=float(np.max(abs(clean-f)))
            if err>3e-6 or not valid_pcm(clean):raise ValueError('WOLA clean oracle invalid')
            ref=render_rms(f,renderer,folder);base=render_rms(x,renderer,folder);oracle=render_rms(clean,renderer,folder)
            metric=score_outputs({'clean':ref,'baseline':base,'candidate':oracle},d,f)
            if any(metric['candidate_'+k]!=metric[v] for k,v in [('strict_retained_active_blocks','clean_threshold_active_blocks'),('strict_retained_directional_blocks','directional_blocks'),('onset_within_5ms','visible_onsets')]):raise ValueError('Actual oracle fidelity failed')
            if case['role']=='dx' and np.any(oracle):raise ValueError('Clean speech subtraction must be silent')
            references[case['label']]=(x,d,f,ref,base)
            oracles.append({'label':case['label'],'max_abs_wola_error':err,'metrics':metric,'extra':more_metrics({'baseline':base,'oracle':oracle},ref,d,f)})
        for key,h in heads.items():
            for case in plan['candidates']:
                x,d,f,ref,base=references[case['label']]
                with torch.inference_mode():sep=full_sequence(SoloStage(h,'n1'),torch.from_numpy(x[None]))[0].numpy()
                if sep.shape!=(3,2,SPAN) or not np.all(sep[2]==0):raise ValueError('Unexpected N1 stage shape')
                dx,res=sep[0],sep[1];valid=valid_pcm(res);outs={'clean':ref,'baseline':base}
                if valid:outs['candidate']=render_rms(res,renderer,folder)
                m=score_outputs(outs,d,f);extra=more_metrics({k:v for k,v in outs.items() if k!='clean'},ref,d,f)
                reason=None if valid else {'nonfinite':int((~np.isfinite(res)).sum()),'full_over_pcm16':int(((res<-1)|(res>32767/32768)).sum()),'routed_over_pcm16':int(((res[:,:CONTEXT+SCORE]<-1)|(res[:,:CONTEXT+SCORE]>32767/32768)).sum())}
                rows[key].append({'label':case['label'],'role':case['role'],'family':case['family'],'candidate_valid':valid,'rejection':reason,'metrics':m,'extra':extra,
                                  'acoustic':acoustic_metrics(res,dx,d,f) if np.isfinite(sep).all() else None})
                print(key,case['label'],valid,flush=True)
    if ({k:model_hash(v) for k,v in heads.items()}!=before or renderer_identity(renderer)!=pin or a.plan.read_bytes()!=canonical(plan)):raise ValueError('Frozen artifact changed')
    out={'scope':'Native stereo isolated diagnostic only; correlated source windows, no calibrated force, no actual N2/N3, no mixed-source qualification. Speech annotations permit room/self-noise; no independent identity/ground truth isolation.',
         'plan_sha256':digest(a.plan.read_bytes()),'model_sha256':before,'renderer_identity':pin,'oracles':oracles,'rows':rows,'optimizer_updates':0,'test_audio_accessed':0}
    with a.output.open('xb') as f:f.write(canonical(out))
if __name__=='__main__':main()
