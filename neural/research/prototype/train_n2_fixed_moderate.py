"""N2-only measured learnability on exact four authorized music families.

Run beside the original hash-pinned POC4 runtime. True M+FX clean residual,
never live cascade qualification. No new audio acquisition or test read.
"""
import argparse
from pathlib import Path
import io,json,random,subprocess,tempfile,shutil,time,math
import numpy as np
import torch
from torch.nn import functional as F
from train_dnr_prototype import exact_bytes,unique_json,load_scene
from train_preliminary import decode,CONTEXT,SCORE,SPAN,renderer_identity
from stream_model import load_stream_model,poc4_source_sha256
from train_n1_moderate_diversity import source_manifest,eligible_pair,order,digital_support
from train_n1_mixture_fork import real_crop,recover_target,geometry,stft,SCORE_START,SCORE_STOP,PCM_MIN,PCM_MAX,PCM_TOP_K
from train_n1_gain_diversity import canonical,digest,model_hash
from train_n1_waveform_fork import check_optimizer,fork_payload,restore_fork,snapshot_receipts
from n1_mixture_objective_audit import clean_mean_role_errors
from poc4_residual_diagnostic import measure
from n1_mixture_renderer import score_outputs,valid_pcm,render_rms,summarize_mixed
from n1_n2_poc import SoloStage
from causal_separator import full_sequence
from digital_replay import Renderer
from poc4_official_n2_diagnostic import pipe_rms,Identity
from poc4_renderer_diagnostic import hash_json

SRC='dbfc306af0b0399f3a70790f6ae85016361d73149fbf15c9649ab292628a3805'
CP='5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e'
RECEIPT='e94ad3b93b5fd888b353b3a1fcde0b8688b49c308f2ff07187f962364f722dcb'
EXPANSION='3092f354a72ec2a61ad2b614f7e820fe7953ef33f604c8640b6853b340bac9e3'
SOUND='bbefbb08ae5d4dfb838ba85d80713ab2813407b53d27358e21c1c4b503596928'
SOUND_PCM='e1626d880481ba827af08c7f978379d220dc4b4f4d8b2d08bf709fca751293e5'
EVENTS=(('002919','115127',16117,527591),('004453','141898',241185,1380430),('004453','41399',1467823,2876203))
PARENT_GLOBAL=200;UPDATES=96;MILESTONES=(48,96)


def n2_parent(folder):
    if poc4_source_sha256()!=SRC:raise ValueError('Historical runtime drift')
    model,_=load_stream_model(folder,'poc4-baseline',CP);run=unique_json(exact_bytes(folder/'run.json'))
    raw=torch.load(io.BytesIO(exact_bytes(folder/'current.pt',expected_sha=CP,cap=128*1024**2)),map_location='cpu',weights_only=True)
    if raw['config']!=run or raw['cursor']!=200 or [(q['update'],q['head']) for q in raw['history']]!=[(i,k) for i in range(1,201) for k in ('n1','n2')]:raise ValueError('Original optimizer lineage drift')
    head=model.n2;opt=torch.optim.Adam(head.parameters(),lr=run['lr']);opt.load_state_dict(raw['optimizers']['n2']);check_optimizer(head,opt,200)
    random.setstate(raw['rng_state']);torch.set_rng_state(raw['torch_rng_state'])
    return head,opt,model_hash(model.n1)


def n2_bank(dnr_root,official_receipt,old_bank_root,new_root,new_manifest):
    ref=unique_json(exact_bytes(official_receipt,expected_sha=RECEIPT))
    if ref['revision']!='24b089134ed926a364e4d165c47938cc76afbbd1':raise ValueError('Official revision drift')
    bank={};receipts={};scenes={}
    for scene in sorted({r[0] for r in EVENTS}):
        r=next(x for x in ref['checked'] if x['split']=='train' and x['scene']==scene);files=r['files']
        scenes[scene]=load_scene(dnr_root,{'split':'train','scene':scene,'files':{k:v|{'path':f'flac/train/{scene}/{k}.flac'} for k,v in files.items()}},{k:v['pcm_sha256'] for k,v in files.items()})
    for scene,fma,start,end in EVENTS:
        m=np.repeat(scenes[scene][2,start:end][None,:],2,axis=0);id='dnr-mx-'+fma;fam='fma-recording:'+fma
        row={'id':id,'role':'mx','split':'train','family':fam,'families':[fam]};bank[id]=row,m
        receipts[id]={'scene':scene,'source_fma':fma,'exclusive_interval':[start,end],'decoded_sha256':digest(m.tobytes()),'frames':m.shape[-1]}
    row={'id':'original-sound-train','role':'mx','split':'train','family':'original-sound-train','families':['original-sound-train'],
        'path':'sources/music-train.wav','sha256':SOUND}
    w,rc=decode(old_bank_root,row)
    if rc['decoded_sha256']!=SOUND_PCM:raise ValueError('Original music bank drift')
    bank[row['id']]=row,w;receipts[row['id']]=rc
    for r in source_manifest(exact_bytes(new_manifest,expected_sha=EXPANSION)):
        if r['split']!='train' or r['reserve'] or r['role']!='fx':continue
        w,rc=decode(new_root,r)
        if rc['decoded_sha256']!=r['expected_decoded_sha256']:raise ValueError('Reviewed FX drift')
        bank[r['id']]=r,w;receipts[r['id']]=rc
    if len(bank)!=18 or len({r['decoded_sha256'] for r in receipts.values()})!=18:raise ValueError('Expected four MX /14 FX exact unique candidates')
    return bank,receipts


def freeze_mixed(bank,pipe):
    mx=order('n2-mx',[i for i,(r,_) in bank.items() if r['role']=='mx'])
    fx=order('n2-fx',[i for i,(r,_) in bank.items() if r['role']=='fx'])
    cases=[];used=set();missing=[];cache={}
    for m in mx:
        found=False
        for f in order('n2-fx-for/'+m,fx):
            if set(bank[f][0]['families'])&used:continue
            cc=eligible_pair(bank,bank[m][0],bank[f][0],cache,pipe)
            if not cc:continue
            # Alias only the existing pair arithmetic internally, persist true role.
            cc=[{**c,'primary':{**c['primary'],'role':'mx'},'primary_pcm':{**c['primary_pcm'],'role':'mx'},
                'positive_axis':'music','pair_index':len(cases)//4} for c in cc]
            cases.extend(cc);used|=set(bank[f][0]['families']);found=True;break
        if not found:missing.append(m)
    if missing:raise ValueError('Actual family support gap; do not invent sources:'+str(missing))
    if len(cases)!=16 or len(set(c['target_sha256'] for c in cases))!=16:raise ValueError('Expected 16 exact mixed targets')
    return cases


def recover_mix(bank,c):
    if c['primary']['role']!='mx' or c['donor']['role']!='fx' or c['positive_axis']!='music':raise ValueError('N2 role mismatch')
    alias={**c,'primary':{**c['primary'],'role':'dx'},'primary_pcm':{**c['primary_pcm'],'role':'dx'}}
    return recover_target(bank,alias)


def native_isolated(bank,c,role):
    k='primary' if role=='mx' else 'donor';m=c[k+'_pcm'];row=c[k]
    w,got=real_crop(bank,row,forced_start=m['start'])
    if got!=m:raise ValueError('Native source geometry changed')
    t=np.stack((w,np.zeros_like(w))) if role=='mx' else np.stack((np.zeros_like(w),w))
    return {'mode':'isolated','role':role,'source':row,'pcm':m,'target_sha256':digest(t.tobytes())}


def recover_case(bank,c):
    if c['mode']=='mixed':return recover_mix(bank,c['case'])
    w,g=real_crop(bank,c['source'],forced_start=c['pcm']['start'])
    if g!=c['pcm']:raise ValueError('Isolated source drift')
    t=np.stack((w,np.zeros_like(w))) if c['role']=='mx' else np.stack((np.zeros_like(w),w))
    if digest(t.tobytes())!=c['target_sha256']:raise ValueError('Isolated target drift')
    return t


def quiet_native(bank,pipe):
    candidates=[];cache={}
    for id,(r,w) in sorted(bank.items()):
        if r['role']!='fx':continue
        starts,masks,_=geometry(bank,id,cache);starts=starts[masks.any(1)]
        ac=np.concatenate(([0.],np.cumsum(w.mean(0).astype(np.float64)**2)))
        for s in starts:
            rms=math.sqrt(max(0.,float(ac[s+CONTEXT+SCORE]-ac[s+CONTEXT])/SCORE))
            if rms>=10**(-70/20):candidates.append((rms,id,int(s)))
    if not candidates:return None
    q=float(np.quantile([x[0] for x in candidates],.10))
    for rms,id,start in sorted((x for x in candidates if x[0]<=q),key=lambda x:(-x[0],x[1],x[2]))[:32]:
        r=bank[id][0];source={'id':id,'role':'fx','component':r['families'][0],'crop_seed':0,'gain_db':0}
        w,pcm=real_crop(bank,source,forced_start=start);t=np.stack((np.zeros_like(w),w))
        support,_=digital_support(t,pipe)
        if support['active']>=5:
            return {'mode':'isolated','role':'fx','source':source,'pcm':pcm,'target_sha256':digest(t.tobytes()),
                'quiet_design':{'native_rms':rms,'source_candidate_q10':q,'digital':support}}
    return None


def freeze_schedule(bank,cases,quiet):
    native=[c for c in cases if c['pair']['requested_ratio_db']==0]
    replay={role:[native_isolated(bank,c,role) for c in native] for role in ('mx','fx')}
    mixed=[{'mode':'mixed','case':c} for c in cases];steps=[];mi=mi0=fi=fxi=0
    for i in range(1,97):
        if i%2==0:
            batch=[mixed[(mi+j)%16] for j in range(4)];mi+=4
        else:
            batch=[]
            for _ in range(2):
                batch.append(replay['mx'][mi0%8]);mi0+=1
                if quiet is not None and fi%12==11:batch.append(quiet)
                else:batch.append(replay['fx'][fxi%8]);fxi+=1
                fi+=1
        steps.append({'step':i,'global_step':200+i,'batch':batch,'mixed':i%2==0})
    if mi!=192 or mi0!=96 or fi!=96 or fxi!=(88 if quiet else 96):raise ValueError('Replay count drift')
    return {'mixed':mixed,'isolated':replay,'quiet_native_fx':quiet,'updates':steps}


def labels(plan):return plan['mixed']+plan['isolated']['mx']+plan['isolated']['fx']+([plan['quiet_native_fx']] if plan['quiet_native_fx'] else [])


def n2_terms(head,x,t):
    z=stft(x);targets=torch.stack([stft(t[:,i]) for i in (0,1)],2)
    e,_=head(z);music=e[:,:,0];pred=torch.stack((music,z-music),2)
    cut=slice(SCORE_START,SCORE_STOP)
    spec=clean_mean_role_errors(pred[:,cut].transpose(1,2),targets[:,cut].transpose(1,2),z[:,cut].abs().square().sum((1,2,3)),(2,3,4)).mean()
    w=full_sequence(SoloStage(head,'n2'),x)[:,1:3]
    sc=slice(CONTEXT,CONTEXT+SCORE)
    wave=clean_mean_role_errors(w[...,sc],t[...,sc],x[...,sc].square().sum((1,2)),(2,3)).mean()
    residual=w[:,1,:,:CONTEXT+SCORE];over=(F.relu(residual-PCM_MAX)+F.relu(PCM_MIN-residual)).square().flatten(1)
    pcm=(over.amax(1)+over.topk(PCM_TOP_K,dim=1).values.mean(1)+over.mean(1)).mean()
    return spec,wave,pcm


def fixed_metrics(head,bank,plan):
    rows=[];head.eval()
    with torch.inference_mode():
        for c in labels(plan):
            t=recover_case(bank,c);x=t.sum(0);p=full_sequence(SoloStage(head,'n2'),torch.from_numpy(x[None]))[0].numpy()
            rows.append({'case_sha256':hash_json(c),'mode':c['mode'],'role':c.get('role'),'ratio_db':c['case']['pair']['requested_ratio_db'] if c['mode']=='mixed' else None,
                'music':measure(p[1],t[0],x),'fx':measure(p[2],t[1],x),'over_pcm16':int(((p[2]<PCM_MIN)|(p[2]>PCM_MAX)).sum())})
    return rows


def update_n2(head,opt,t):
    head.train();opt.zero_grad(set_to_none=True);v=[]
    for i in (0,2):
        b=t[i:i+2];s,w,p=n2_terms(head,b.sum(1),b);loss=s+w+20*p
        if not bool(torch.isfinite(loss)):raise ValueError('Nonfinite N2 loss')
        (.5*loss).backward();v.append([float(q.detach()) for q in (s,w,p,loss)])
    norm=torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True);opt.step()
    return np.mean(v,axis=0).tolist(),float(norm)


def snap_path(out,step):return out/f'evaluated-local{step:03d}-global{200+step:04d}.pt'
def preserve(out,step,sha):
    current=out/'current.pt';dst=snap_path(out,step);receipts=snapshot_receipts(out)
    if str(step) in receipts and receipts[str(step)]!=sha:raise ValueError('Milestone drift')
    if not dst.exists():
        tmp=dst.with_suffix('.partial');shutil.copyfile(current,tmp);exact_bytes(tmp,expected_sha=sha,cap=128*1024**2);tmp.replace(dst)
    exact_bytes(dst,expected_sha=sha,cap=128*1024**2);receipts[str(step)]=sha
    tmp=out/'evaluated_receipts.json.partial';tmp.write_bytes(canonical(receipts));tmp.replace(out/'evaluated_receipts.json')


def save(out,conf,head,opt,step,history,ev,elapsed):
    p=out/'current.pt';tmp=p.with_suffix('.partial');torch.save(fork_payload(head,opt,conf,step,history,ev,elapsed),tmp);tmp.replace(p)
    sha=digest(p.read_bytes())
    if step in (0,48,96):preserve(out,step,sha)
    return sha


def verify_snapshots(out,cursor,sha):
    if cursor in (0,48,96):preserve(out,cursor,sha)
    rs=snapshot_receipts(out)
    if set(rs)!={str(s) for s in (0,48,96) if s<=cursor}:raise ValueError('Snapshot sequence mismatch')
    for s,h in rs.items():exact_bytes(snap_path(out,int(s)),expected_sha=h,cap=128*1024**2)
    return rs


def score_fixed(bank,plan,models,renderer,folder):
    dll,profile,dotnet=renderer;cases=labels(plan);oracles=[];out={n:[] for n in models}
    with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);parity=False;parent=models['parent'];parent.eval()
        for c in cases:
            m,f=recover_case(bank,c);x=m+f
            if not all(valid_pcm(z) for z in (m,f,x)):raise ValueError('Native reference invalid; no clipping')
            with torch.inference_mode():clean=full_sequence(Identity(parent),torch.from_numpy(f[None]))[0,0].numpy()
            if np.max(np.abs(clean-f))>3e-6 or not valid_pcm(clean):raise ValueError('Clean WOLA oracle failed')
            ref,base=pipe_rms(pipe,f),pipe_rms(pipe,x);cl=pipe_rms(pipe,clean)
            if not parity and np.any(ref):
                if not np.array_equal(ref,render_rms(f,renderer,folder)):raise ValueError('Pipe/file mismatch')
                parity=True
            metrics=score_outputs({'clean':ref,'baseline':base,'candidate':cl},m,f)
            if (metrics['candidate_strict_retained_active_blocks']!=metrics['clean_threshold_active_blocks'] or
                metrics['candidate_strict_retained_quiet_blocks']!=metrics['quiet_clean_active_blocks'] or
                metrics['candidate_onset_within_5ms']!=metrics['visible_onsets']):raise ValueError('Clean renderer oracle mismatch')
            oracles.append({'case_sha256':hash_json(c),'renderer':metrics})
        if not parity:raise ValueError('No positive clean target')
        with (folder/'oracle.json').open('xb') as f:f.write(canonical(oracles))
        for n,head in models.items():
            head.eval()
            for i,(c,o) in enumerate(zip(cases,oracles)):
                m,f=recover_case(bank,c);x=m+f
                with torch.inference_mode():p=full_sequence(SoloStage(head,'n2'),torch.from_numpy(x[None]))[0].numpy()
                outputs={'clean':pipe_rms(pipe,f),'baseline':pipe_rms(pipe,x)};good=bool(np.isfinite(p).all()) and valid_pcm(p[2])
                if good:outputs['candidate']=pipe_rms(pipe,p[2])
                metrics=score_outputs(outputs,m,f)
                if any(metrics[k]!=o['renderer'][k] for k in o['renderer'] if not k.startswith('candidate_')):raise ValueError('Reference changed')
                stage='mixed' if c['mode']=='mixed' else c['role']+'-only'
                src=[c['case']['primary']['id'],c['case']['donor']['id']] if stage=='mixed' else [c['source']['id']]
                out[n].append({'stage':stage,'index':i,'active':['mx','fx'] if stage=='mixed' else [c['role']],
                    'case_sha256':hash_json(c),'sources':[{'families':bank[id][0]['families']} for id in src],
                    'candidate_valid':good,'candidate_rejection':None if good else {'nonfinite':int((~np.isfinite(p[2])).sum()),
                    'over_pcm16':int(((p[2]<PCM_MIN)|(p[2]>PCM_MAX)).sum())},'renderer':metrics,
                    'acoustic':{'music':measure(p[1],m,x),'fx':measure(p[2],f,x)} if np.isfinite(p).all() else None})
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Renderer failed')
    return {'oracles':oracles,'rows':out,'summaries':{n:{s:summarize_mixed(v) for s in ('mixed','mx-only','fx-only') if (v:=[x for x in rr if x['stage']==s])} for n,rr in out.items()}}


def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=('freeze','train','evaluate'),required=True)
    for k in ('archive-folder','dnr-root','receipt','old-bank-root','new-root','new-manifest','renderer-dll','renderer-profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--preflight',type=Path);p.add_argument('--preflight-sha256')
    p.add_argument('--resume-checkpoint-sha256');p.add_argument('--run-folder',type=Path);p.add_argument('--checkpoint-sha256');a=p.parse_args()
    torch.set_num_threads(4 if a.mode=='train' else 1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    roots=(a.archive_folder,a.dnr_root,a.old_bank_root,a.new_root)+((a.run_folder,) if a.run_folder else ())
    if any(a.output.resolve().is_relative_to(x.resolve()) for x in roots):raise ValueError('Output outside inputs')
    head,opt,n1_hash=n2_parent(a.archive_folder);parent_hash=model_hash(head)
    bank,receipts=n2_bank(a.dnr_root,a.receipt,a.old_bank_root,a.new_root,a.new_manifest)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1]))['Strength']!=.35:raise ValueError('Exact renderer profile required')
    pin=renderer_identity(renderer)
    binding={'schema':'HB-N2-FIXED-MODERATE-1','parent_checkpoint_sha256':CP,'parent_global_step':200,'parent_model_sha256':parent_hash,
        'unchanged_n1_sha256':n1_hash,'historical_source_sha256':SRC,'evaluator_source_sha256':digest(Path(__file__).read_bytes()),
        'official_receipt_sha256':RECEIPT,'expansion_manifest_sha256':EXPANSION,'renderer_identity':pin,
        'source_receipts':receipts,'updates':96,'evaluated_local_steps':[48,96],'batch':4,'microbatch':2,
        'weights':{'spectral':1.,'waveform':1.,'pcm':20.},'clip_norm':5.,'lr':.001}
    if a.mode=='freeze':
        if a.output.exists():raise ValueError('Fresh frozen plan only')
        with subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            pipe=Renderer(proc);mixed=freeze_mixed(bank,pipe);quiet=quiet_native(bank,pipe);plan=freeze_schedule(bank,mixed,quiet)
            t=recover_mix(bank,mixed[0])
            with tempfile.TemporaryDirectory(dir=a.output.parent) as folder:
                if not np.array_equal(pipe_rms(pipe,t[1]),render_rms(t[1],renderer,Path(folder))):raise ValueError('Clean reference pipe/file parity failed')
            for c in labels(plan):
                m,f=recover_case(bank,c);x=m+f
                if not all(valid_pcm(z) for z in (m,f,x)):raise ValueError('Native PCM invalid')
            for row in plan['updates']:
                for c in row['batch']:recover_case(bank,c)
            proc.stdin.close()
            if proc.wait(timeout=30):raise ValueError('Renderer pipe failed')
        if model_hash(head)!=parent_hash:raise ValueError('Parent mutated')
        with a.output.open('xb') as f:f.write(canonical({'binding':binding,'plan':plan,'plan_sha256':digest(canonical(plan)),
            'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,'scope':'Four music-family fixed train-only N2 learnability, no representative or actual cascade qualification'}))
        return
    if not a.preflight or not a.preflight_sha256:raise ValueError('Independent frozen preflight required')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256));plan=pf['plan']
    if pf['binding']!=binding or pf['optimizer_updates']!=0 or digest(canonical(plan))!=pf['plan_sha256']:raise ValueError('Frozen N2 binding drift')
    conf={**binding,'plan_sha256':pf['plan_sha256'],'preflight_sha256':a.preflight_sha256}
    if a.mode=='train':
        out=a.output
        if a.resume_checkpoint_sha256:
            if (out/'result.json').exists() or exact_bytes(out/'run.json')!=canonical(conf) or exact_bytes(out/'plan.json')!=canonical(plan):
                raise ValueError('Resume input mismatch')
            cp=restore_fork(out/'current.pt',a.resume_checkpoint_sha256,head,opt,conf)
            cursor,hist,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
            if any(z['case_sha256']!=digest(canonical(r)) or z['mixed_input']!=r['mixed'] for z,r in zip(hist,plan['updates'])):raise ValueError('Resume case drift')
            verify_snapshots(out,cursor,a.resume_checkpoint_sha256);initial=unique_json(exact_bytes(out/'initial.json'))
        else:
            out.mkdir(exist_ok=False);(out/'run.json').write_bytes(canonical(conf));(out/'plan.json').write_bytes(canonical(plan))
            initial=fixed_metrics(head,bank,plan);(out/'initial.json').write_bytes(canonical(initial));cursor,hist,ev,elapsed=0,[],[],0.
            save(out,conf,head,opt,0,hist,ev,0.)
        started=time.perf_counter()
        for row in plan['updates'][cursor:]:
            t=torch.from_numpy(np.stack([recover_case(bank,c) for c in row['batch']]));loss,norm=update_n2(head,opt,t);step=row['step']
            hist.append({'step':step,'global_step':200+step,'case_sha256':digest(canonical(row)),'mixed_input':row['mixed'],'loss':loss,'gradient_norm':norm})
            if step in (48,96):ev.append({'step':step,'global_step':200+step,'evaluations':fixed_metrics(head,bank,plan)})
            if step%24==0:
                sha=save(out,conf,head,opt,step,hist,ev,elapsed+time.perf_counter()-started);print(step,sha,flush=True)
        sha=digest((out/'current.pt').read_bytes());rs=verify_snapshots(out,96,sha)
        with (out/'result.json').open('xb') as f:f.write(canonical({'config':conf,'checkpoint_sha256':sha,'evaluated_checkpoint_sha256':rs,
            'initial':initial,'initial_sha256':digest(canonical(initial)),'interim':ev[:-1],'final':ev[-1]['evaluations'],
            'optimizer_updates':96,'test_audio_accessed':0,'dev_audio_accessed':0}))
        return
    if not a.run_folder or not a.checkpoint_sha256 or a.output.exists():raise ValueError('Fresh completed evaluation destination required')
    run=unique_json(exact_bytes(a.run_folder/'run.json'));result=unique_json(exact_bytes(a.run_folder/'result.json'))
    if run!=conf or result['config']!=conf or result['checkpoint_sha256']!=a.checkpoint_sha256 or result['optimizer_updates']!=96 or result['dev_audio_accessed'] or result['test_audio_accessed'] or exact_bytes(a.run_folder/'plan.json')!=canonical(plan):
        raise ValueError('Completed candidate lineage mismatch')
    final,fo,_=n2_parent(a.archive_folder);cp=restore_fork(a.run_folder/'current.pt',a.checkpoint_sha256,final,fo,conf)
    if (cp['cursor']!=96 or cp['global_step']!=296 or result['final']!=cp['evaluations'][-1]['evaluations'] or
        result['interim']!=cp['evaluations'][:-1] or any(z['case_sha256']!=digest(canonical(r)) or z['mixed_input']!=r['mixed'] for z,r in zip(cp['history'],plan['updates']))):
        raise ValueError('Missing completed candidate history')
    rs=snapshot_receipts(a.run_folder)
    if rs!=result['evaluated_checkpoint_sha256'] or set(rs)!={'0','48','96'} or rs['96']!=a.checkpoint_sha256:raise ValueError('Completed snapshots mismatch')
    for s,h in rs.items():exact_bytes(snap_path(a.run_folder,int(s)),expected_sha=h,cap=128*1024**2)
    a.output.mkdir();models={'parent':head,'candidate':final};frozen={k:model_hash(v) for k,v in models.items()}
    metrics=score_fixed(bank,plan,models,renderer,a.output)
    if frozen!={k:model_hash(v) for k,v in models.items()} or pin!=renderer_identity(renderer):raise ValueError('Frozen model/renderer drift')
    with (a.output/'renderer.json').open('xb') as f:f.write(canonical({'scope':'Fixed-set actual N2 clean-input renderer: no independent or cascade qualification',
        'checkpoint_sha256':a.checkpoint_sha256,'parent_checkpoint_sha256':CP,'preflight_sha256':a.preflight_sha256,'model_hashes':frozen,
        'oracle_sha256':digest((a.output/'oracle.json').read_bytes()),'renderer_identity':pin,'optimizer_updates':0,'test_audio_accessed':0,'dev_audio_accessed':0,**metrics}))

if __name__=='__main__':main()
