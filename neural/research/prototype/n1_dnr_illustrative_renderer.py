"""Exact restored official DnR scene illustration, not representative qualification.
Uses original complete mix and aligned official stems, fixed time windows.
N1 residual target is MUSIC+FX. Digital physical output after subtracting
true music is a *clean-music counterfactual*, NOT actual N2 or an upper bound.
No optimizer updates, gain, clipping, protected music acquisition or test use.
"""
import argparse,hashlib,json,tempfile
from pathlib import Path
import numpy as np
import torch
from train_dnr_prototype import exact_bytes,unique_json,load_scene
from train_n1_gain_diversity import canonical,model_hash
from train_n1_mixture_fork import parent_artifacts,verify_mixture_lineage
from n1_n2_poc import SoloStage
from n1_mask_attribution import Identity
from causal_separator import full_sequence
from train_preliminary import actual_renderer,renderer_identity,CONTEXT,SCORE,SPAN
from n1_mixture_renderer import valid_pcm,render_rms
from poc4_renderer_diagnostic import summarize,hash_json

RECEIPT_SHA="e94ad3b93b5fd888b353b3a1fcde0b8688b49c308f2ff07187f962364f722dcb"
ALLOWED={('train','002919'),('train','004453'),('val','000117')}
# Score starts 1.875 +3.75*k seconds, exact 240 sample grid, real lead/suffix.
STARTS=tuple(90000+180000*k for k in range(16))


def power(v):return float(np.sum(v[...,CONTEXT:CONTEXT+SCORE].astype(np.float64)**2))
def ratio(n,d):return n/d if d>0 else None

def n1_metrics(dhat,res,d,m,f,x):
    r=m+f;dx=power(d);rem=power(r);inp=power(x)
    return {'speech_error_power_ratio':ratio(power(dhat-d),dx),
        'speech_output_power_ratio':ratio(power(dhat),dx),
        'n1_residual_error_power_ratio':ratio(power(res-r),rem),
        'n1_residual_output_power_ratio':ratio(power(res),rem),
        'fx_oracle_music_subtracted_error_power_ratio':ratio(power(res-m-f),power(f)),
        'speech_absent_predicted_power_ratio':ratio(power(dhat),inp) if dx==0 else None,
        'residual_absent_predicted_power_ratio':ratio(power(res),inp) if rem==0 else None,
        'speech_target_power':dx,'n1_residual_target_power':rem,'physical_target_power':power(f),
        'max_conservation_error':float(np.max(np.abs(dhat+res-x)))}


def case_coverage(d,m,f,fg,bg):
    def rms(v):return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
    D,M,F,G,B=map(rms,(d,m,f,fg,bg));present=lambda x:x>=10**(-70/20)
    physical=present(F);fg_active=present(G)
    return {'speech_blocks':int(present(D).sum()),'music_blocks':int(present(M).sum()),'physical_blocks':int(physical.sum()),
        'foreground_blocks':int(fg_active.sum()),'background_blocks':int(present(B).sum()),
        'speech_fx_overlap':int((present(D)&physical).sum()),'music_fx_overlap':int((present(M)&physical).sum()),
        'quiet_fx_over_speech':int((physical&(D>=.001)&(F<=D*10**(-6/20))).sum()),
        'quiet_fx_over_music':int((physical&(M>=.001)&(F<=M*10**(-6/20))).sum())}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','selection','parent-folder','census','preflight','dnr-root','official-receipt','isolated-folder','mixed-folder','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','preflight-sha256','isolated-checkpoint-sha256','mixed-checkpoint-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    p.add_argument('--scene',choices=('002919','004453','000117'),required=True)
    a=p.parse_args();a.threads=4
    if a.output.exists() or any(a.output.resolve().is_relative_to(f.resolve()) for f in (a.parent_folder,a.isolated_folder,a.mixed_folder)):raise ValueError('Fresh external output')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    _,_,_,_,_,plan,head,_,binding=parent_artifacts(a)
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if pf.get('binding')!=binding or hashlib.sha256(canonical(pf['realized'])).hexdigest()!=pf['realized_sha256']:raise ValueError('Exact preflight mismatch')
    models={'parent':head.eval()};hashes={'parent':a.parent_checkpoint_sha256}
    for arm,folder,sha in [('isolated',a.isolated_folder,a.isolated_checkpoint_sha256),('mixed',a.mixed_folder,a.mixed_checkpoint_sha256)]:
        run,vplan,realized,h=verify_mixture_lineage(folder,sha)
        if (run.get('arm')!=arm or any(run.get(k)!=v for k,v in binding.items()) or run.get('preflight_sha256')!=a.preflight_sha256
                or vplan!=plan or realized!=pf['realized']):raise ValueError('Candidate did not complete matched study')
        models[arm]=h;hashes[arm]=sha
    split='val' if a.scene=='000117' else 'train';assert (split,a.scene) in ALLOWED
    raw=exact_bytes(a.official_receipt,expected_sha=RECEIPT_SHA);ref=unique_json(raw)
    if ref.get('revision')!='24b089134ed926a364e4d165c47938cc76afbbd1':raise ValueError('Unexpected publisher revision')
    original=[r for r in ref['checked'] if r['split']==split and r['scene']==a.scene]
    if len(original)!=1:raise ValueError('Missing exact prior technical receipt')
    original=original[0];record={'split':split,'scene':a.scene,'files':{k:v|{'path':f'flac/{split}/{a.scene}/{k}.flac'} for k,v in original['files'].items()}}
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1])).get('Strength')!=.35:raise ValueError('Expected unchanged renderer reference')
    pin=renderer_identity(renderer)
    scene=load_scene(a.dnr_root,record,{k:v['pcm_sha256'] for k,v in original['files'].items()})
    models_before={n:model_hash(h) for n,h in models.items()};cases=[];failures=[]
    for score_start in STARTS:
        start=score_start-CONTEXT;v=np.repeat(scene[:,None,start:start+SPAN],2,axis=1);assert v.shape==(6,2,SPAN)
        x,d,m,f,fg,bg=v
        ident={'scene':a.scene,'score_start':score_start,'pcm_hashes':[hashlib.sha256(s.tobytes()).hexdigest() for s in v]}
        if not all(valid_pcm(y) for y in (x,d,m,f)):
            failures.append({'case_sha256':hash_json(ident),'score_start':score_start,'reason':'native exact 24-bit reference exceeds PCM16 route; no clipping'});continue
        cases.append((v,ident))
    if not cases:raise ValueError('No representable fixed reference windows; not a pass')
    oracles=[];nuisance_ref=[];results={n:[] for n in models}
    with tempfile.TemporaryDirectory(prefix='hb-dnr-illustrative-private-') as folder:
        root=Path(folder)
        # Before any model scoring, exact all-nuisance subtraction is an
        # identity oracle; official stem quantization may differ by <=2 LSB24.
        for idx,(v,ident) in enumerate(cases):
            x,d,m,f,fg,bg=v;t=np.stack((d,m,f));sub=x-d-m
            with torch.inference_mode():clean=full_sequence(Identity(head),torch.from_numpy(sub[None]))[0,0].numpy()
            err=float(np.max(np.abs(clean-f)))
            if err>3e-6 or not valid_pcm(clean):raise ValueError('Official clean subtraction/PCM oracle failure')
            metric=actual_renderer(np.stack((d,m,clean)),t,x,root,idx,renderer)
            if (metric['candidate_strict_retained_active_blocks']!=metric['clean_threshold_active_blocks'] or metric['candidate_strict_retained_quiet_blocks']!=metric['quiet_clean_active_blocks'] or metric['candidate_onset_within_5ms']!=metric['visible_onsets']):
                raise ValueError('Clean subtraction actual DnR renderer oracle failure')
            # Same oracle privilege for V2 baseline with music removed.
            basex=x-m
            oracle_music=None
            if valid_pcm(basex):
                bm=actual_renderer(np.stack((d,m,clean)),t,basex,root,idx,renderer)
                oracle_music={k:v for k,v in bm.items() if k.startswith('baseline_')}
            fx_ref=render_rms(f,renderer,root);base_ref=render_rms(x,renderer,root)
            ar=lambda v:np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
            mask=(ar(f)<10**(-70/20))&(np.hypot(ar(d),ar(m))>=.001)&(fx_ref.max(1)==0)
            nuisance_ref.append((mask,float(np.sum(base_ref[mask]**2))))
            oracles.append({'case_sha256':hash_json(ident),'score_start':ident['score_start'],'max_abs_clean_recon':err,
                            'coverage':case_coverage(d,m,f,fg,bg),'renderer':metric,'baseline_clean_music_removed':oracle_music})
        for name,h in models.items():
            for idx,(v,ident) in enumerate(cases):
                x,d,m,f,fg,bg=v;t=np.stack((d,m,f))
                with torch.inference_mode():sep=full_sequence(SoloStage(h,'n1'),torch.from_numpy(x[None]))[0].numpy()
                dhat,res=sep[0],sep[1];candidate=res-m;valid=valid_pcm(candidate)
                metrics=actual_renderer(np.stack((d,m,candidate if valid else f)),t,x,root,idx,renderer)
                if not valid:metrics={k:v for k,v in metrics.items() if not k.startswith('candidate_')}
                mask,base_nuisance=nuisance_ref[idx];extra={'nuisance_only_blocks':int(mask.sum()),'baseline_nuisance_energy':base_nuisance,'candidate_nuisance_energy':None,'candidate_nuisance_positive_blocks':None}
                if valid:
                    y=render_rms(candidate,renderer,root);extra.update(candidate_nuisance_energy=float(np.sum(y[mask]**2)),candidate_nuisance_positive_blocks=int(np.sum(y[mask].max(1)>0)))
                results[name].append({'stage':'official illustrative scene','index':idx,'active':['dx','mx','fx'],
                    'sources':[{'families':[f'dnr-{split}/{a.scene}-correlated-scene']}],
                    'score_start':ident['score_start'],'case_sha256':hash_json(ident),'candidate_valid':valid,
                    'candidate_rejection':None if valid else {'nonfinite':int((~np.isfinite(candidate)).sum()),'samples_over_pcm16':int(((candidate<-1)|(candidate>32767/32768)).sum())},
                    'renderer':metrics,'nuisance':extra,'acoustic':n1_metrics(dhat,res,d,m,f,x) if np.isfinite(sep).all() else None})
                print(a.scene,name,idx+1,len(cases),flush=True)
    if renderer_identity(renderer)!=pin or any(model_hash(h)!=models_before[n] for n,h in models.items()):raise ValueError('Frozen outputs changed')
    summary={n:summarize(rows) for n,rows in results.items()}
    for n,rows in results.items():
        valid_rows=[r for r in rows if r['candidate_valid']];den=sum(r['nuisance']['baseline_nuisance_energy'] for r in valid_rows);num=sum(r['nuisance']['candidate_nuisance_energy'] for r in valid_rows);summary[n]['nuisance_only_blocks']=sum(r['nuisance']['nuisance_only_blocks'] for r in rows);summary[n]['invalid_candidate_nuisance_unscored_blocks']=sum(r['nuisance']['nuisance_only_blocks'] for r in rows if not r['candidate_valid']);summary[n]['candidate_nuisance_positive_blocks']=sum(r['nuisance']['candidate_nuisance_positive_blocks'] for r in valid_rows);summary[n]['candidate_nuisance_attenuation_valid_db']=10*math.log10(den/num) if den>0 and num>0 else None;summary[n]['candidate_nuisance_zero_with_positive_baseline']=bool(den>0 and num==0)
        for arm in ('candidate','baseline'):
            summary[n][arm]['all_case_visible_onsets']=sum(r['renderer']['visible_onsets'] for r in rows)
            summary[n][arm]['all_case_onsets_within_5ms']=sum(r['renderer'][arm+'_onset_within_5ms'] for r in rows if arm=='baseline' or r['candidate_valid'])
    out={'scope':'Official DnR N1 residual target music+FX; illustrative prior validation or correlated train, not generalization, direction, representative POC or actual N2. Clean true music subtraction may inject anti-music if N1 changed the music; not an upper bound.',
         'scene':a.scene,'split':split,'official_receipt_sha256':hashlib.sha256(raw).hexdigest(),'checkpoint_hashes':hashes,'renderer_identity':pin,
         'planned_windows':len(STARTS),'valid_reference_windows':len(cases),'reference_failures':failures,'oracle':oracles,'summary':summary,'rows':results,'test_audio_accessed':0}
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False);f.write('\n')

if __name__=='__main__':main()
