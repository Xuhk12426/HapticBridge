"""Actual digital renderer metrics for frozen two-stem N1 mixture diagnostics.
No production or audio output. Same reference scoring as actual_renderer(),
with additional per-block nuisance/overlap metrics. Verify legacy metric
parity in the clean oracle before any learning experiment.
"""
from pathlib import Path
import math
import subprocess
import tempfile
import numpy as np
import torch
from causal_separator import full_sequence, pcm16_checked
from n1_n2_poc import SoloStage
from n1_mask_attribution import Identity
from train_preliminary import CONTEXT,SCORE,SPAN,actual_renderer
from poc4_renderer_diagnostic import summarize,hash_json

PCM_MIN=-1.;PCM_MAX=32767/32768


def valid_pcm(v):
    return bool(v.shape==(2,SPAN) and np.isfinite(v).all() and (v>=PCM_MIN).all() and (v<=PCM_MAX).all())


def render_rms(v,renderer,folder):
    if not valid_pcm(v):raise ValueError('Unrepresentable full waveform; no clipping or renderer substitution')
    dll,profile,dotnet=renderer
    pcm=pcm16_checked(torch.from_numpy(v[None,:,:CONTEXT+SCORE])).numpy().transpose(0,2,1).astype('<i2').tobytes()
    with tempfile.TemporaryDirectory(dir=folder) as d:
        a=Path(d)/'in.pcm';b=Path(d)/'out.pcm';a.write_bytes(pcm)
        subprocess.run([dotnet,str(dll),'reference',str(a),str(b),str(profile)],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=120)
        raw=b.read_bytes()
    if len(raw)!=len(pcm):raise ValueError('Renderer changed sample length')
    return np.sqrt(np.mean(np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)[CONTEXT:].reshape(-1,240,2)**2,axis=1))


def score_outputs(outputs,dialogue,fx):
    """Identical existing digital gates and supplemental nuisance metrics."""
    ref=outputs['clean'];vals={'scored_blocks':len(ref),'clean_active_blocks':int(np.sum(ref.max(1)>0))}
    vals['clean_energy']=float(np.sum(ref**2));vals['clean_amplitude_sum']=float(np.sum(ref))
    def direction(a):return (a[:,1]-a[:,0])/np.maximum(a.sum(1),1e-9)
    def acoustic(v):return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
    clean_fx=acoustic(fx);nuisance=acoustic(dialogue)
    active=ref.max(1)>=max(1.,float(ref.max())*.05)
    vals['clean_threshold_active_blocks']=int(active.sum())
    direction_ref=direction(ref);directional=active&(np.abs(direction_ref)>.1)
    vals['directional_blocks']=int(directional.sum())
    quiet=active&(clean_fx>=10**(-70/20))&(nuisance>=.001)&(clean_fx<=nuisance*10**(-6/20))
    vals['quiet_clean_active_blocks']=int(quiet.sum());vals['quiet_clean_energy']=float(np.sum(ref[quiet]**2))
    reference_onset=np.flatnonzero(active[1:]&~active[:-1])+1
    vals['visible_onsets']=len(reference_onset)
    # Meaningful nuisance-only blocks: no acoustic effect above -70dBFS,
    # dialogue present >= .001 and clean digital completely silent.
    nuisance_only=(clean_fx<10**(-70/20))&(nuisance>=.001)&(ref.max(1)==0)
    vals['nuisance_only_blocks']=int(nuisance_only.sum())
    vals['clean_inactive_blocks']=int((~active).sum())
    for name,y in outputs.items():
        if name=='clean':continue
        vals[name+'_abs_error_sum']=float(np.sum(np.abs(y-ref)))
        vals[name+'_energy']=float(np.sum(y**2))
        dr=direction(y);vals[name+'_direction_error_sum']=float(np.sum(np.abs(dr[directional]-direction_ref[directional])))
        vals[name+'_reversed_direction_blocks']=int(np.sum(dr[directional]*direction_ref[directional]<0))
        relative=np.linalg.norm(y-ref,axis=1)/np.maximum(np.linalg.norm(ref,axis=1),1e-9)
        retained=active&(relative<=.1)
        vals[name+'_strict_retained_active_blocks']=int(retained.sum())
        vals[name+'_strict_retained_quiet_blocks']=int(np.sum(retained&quiet))
        vals[name+'_quiet_energy']=float(np.sum(y[quiet]**2))
        vals[name+'_strict_retained_directional_blocks']=int(np.sum(retained&directional&(np.abs(dr-direction_ref)<=.1)))
        on=y.max(1)>=max(1.,float(ref.max())*.05)
        observed=np.flatnonzero(on[1:]&~on[:-1])+1
        vals[name+'_onset_within_5ms']=sum(int(np.any(np.abs(observed-i)<=1)) for i in reference_onset)
        vals[name+'_nuisance_only_energy']=float(np.sum(y[nuisance_only]**2))
        vals[name+'_nuisance_only_positive_blocks']=int(np.sum(y[nuisance_only].max(1)>0))
        vals[name+'_inactive_excess_energy']=float(np.sum(np.maximum(y[~active]**2-ref[~active]**2,0)))
    return vals


def mixed_renderer_metrics(candidate,x,d,f,renderer,folder):
    """Invalid candidates are not rendered/scored as silence."""
    if not all(valid_pcm(v) for v in (x,d,f)):raise ValueError('Bad source/mix; no oracle or learning claim')
    if not np.allclose(x,d+f,rtol=0,atol=1e-7):raise ValueError('Mixture/source alignment mismatch')
    good=valid_pcm(candidate)
    outputs={'baseline':render_rms(x,renderer,folder),'clean':render_rms(f,renderer,folder)}
    if good:outputs['candidate']=render_rms(candidate,renderer,folder)
    payload=score_outputs(outputs,d,f)
    reject=None
    if not good:
        reject={'reason':'nonfinite or PCM16 overrange; no candidate digital render',
                'nonfinite':int(np.sum(~np.isfinite(candidate))),
                'samples_over_pcm16':int(np.sum((candidate<PCM_MIN)|(candidate>PCM_MAX))),
                'routed_samples_over_pcm16':int(np.sum((candidate[:,:CONTEXT+SCORE]<PCM_MIN)|(candidate[:,:CONTEXT+SCORE]>PCM_MAX)))}
    return good,payload,reject


def acoustic_metrics(residual,dhat,d,f):
    score=slice(CONTEXT,CONTEXT+SCORE)
    def energy(v):return float(np.sum(v[...,score].astype(np.float64)**2))
    def div(num,den):return num/den if den>0 else None
    fe=energy(f);de=energy(d);xe=energy(d+f)
    return {'fx_error_power_ratio':div(energy(residual-f),fe),
            'residual_fx_power_ratio':div(energy(residual),fe),
            'dx_error_power_ratio':div(energy(dhat-d),de),
            'absent_fx_output_ratio':div(energy(residual),xe) if fe==0 else None,
            'absent_dx_output_ratio':div(energy(dhat),xe) if de==0 else None}


def oracle_case(head,x,d,f,renderer,folder,index=0,verify_legacy=True):
    """Exact subtraction, identical real WOLA, then actual renderer."""
    if not all(valid_pcm(v) for v in (x,d,f)):raise ValueError('Invalid oracle source or mixture')
    subtraction=x-d
    with torch.inference_mode():
        clean=full_sequence(Identity(head),torch.from_numpy(subtraction[None]))[0,0].numpy()
    max_abs=float(np.max(np.abs(clean-f)))
    if max_abs>3e-6:raise ValueError('Exact subtraction/WOLA identity failure')
    good,metrics,_=mixed_renderer_metrics(clean,x,d,f,renderer,folder)
    if not good or (metrics['candidate_strict_retained_active_blocks']!=metrics['clean_threshold_active_blocks']
                   or metrics['candidate_strict_retained_quiet_blocks']!=metrics['quiet_clean_active_blocks']
                   or metrics['candidate_onset_within_5ms']!=metrics['visible_onsets']):
        raise ValueError('Clean subtraction actual renderer failed preserved reference gates')
    if verify_legacy:
        target=np.stack((d,np.zeros_like(d),f));candidate=np.stack((d,np.zeros_like(d),clean))
        old=actual_renderer(candidate,target,x,folder,index,renderer)
        for k,v in old.items():
            if k not in metrics or (v!=metrics[k] if isinstance(v,int) else not math.isclose(v,metrics[k],rel_tol=1e-12,abs_tol=1e-9)):
                raise ValueError('Existing unchanged actual renderer metric mismatch: '+k)
    return {'max_abs_reconstruction_error':max_abs,'renderer':metrics,'legacy_scoring_verified':verify_legacy}


def candidate_case(head,x,d,f,metadata,renderer,folder):
    with torch.inference_mode():
        separated=full_sequence(SoloStage(head,'n1'),torch.from_numpy(x[None]))[0].numpy()
    dhat,residual=separated[0],separated[1]
    valid,metrics,reject=mixed_renderer_metrics(residual,x,d,f,renderer,folder)
    # Nonfinite case cannot report invented acoustic metrics.
    acoustic=acoustic_metrics(residual,dhat,d,f) if np.isfinite(separated).all() else None
    return {'stage':'mixed','index':metadata['index'],'active':['dx','fx'],
            'sources':metadata['sources'],'case_sha256':hash_json(metadata),'ratio_db':metadata['ratio_db'],
            'candidate_valid':valid,'candidate_rejection':reject,'renderer':metrics,'acoustic':acoustic}


def summarize_mixed(rows):
    out=summarize(rows)
    valid=[r for r in rows if r['candidate_valid']]
    out['nuisance_only_reference_blocks']=sum(r['renderer']['nuisance_only_blocks'] for r in rows)
    out['nuisance_only_candidate_unscored_blocks']=sum(r['renderer']['nuisance_only_blocks'] for r in rows if not r['candidate_valid'])
    for mode,subset in (('candidate',valid),('baseline',rows)):
        out[mode].update({k:sum(r['renderer'][mode+'_'+k] for r in subset) for k in ('nuisance_only_energy','nuisance_only_positive_blocks','inactive_excess_energy')})
        out[mode]['all_case_visible_onsets']=sum(r['renderer']['visible_onsets'] for r in rows)
        out[mode]['all_case_onsets_within_5ms']=sum(r['renderer'][mode+'_onset_within_5ms'] for r in subset)
    baseline_scored=sum(r['renderer']['baseline_nuisance_only_energy'] for r in valid)
    candidate=out['candidate']['nuisance_only_energy']
    out['candidate']['valid_case_nuisance_attenuation_db']=10*math.log10(baseline_scored/candidate) if baseline_scored>0 and candidate>0 else None
    out['candidate']['valid_case_nuisance_zero_output_with_positive_baseline']=bool(baseline_scored>0 and candidate==0)
    return out


def main():
    import argparse,hashlib,json
    from train_dnr_prototype import exact_bytes,unique_json
    from train_n1_gain_diversity import bank_from_selection,canonical,model_hash
    from train_preliminary import families,renderer_identity
    from train_n1_mixture_fork import (parent_artifacts,recover_target,verify_mixture_lineage,
        source_hash,SCHEMA,MILESTONES,PARENT_STEPS,UPDATES)
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','selection','parent-folder','census','preflight','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','preflight-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    p.add_argument('--mode',choices=('oracle','parent','candidate'),required=True)
    p.add_argument('--run-folder',type=Path);p.add_argument('--checkpoint-sha256')
    p.add_argument('--eval-threads',type=int,default=2)
    a=p.parse_args();a.threads=4 # exact historical parent training provenance; actual eval uses 1–2
    if not 1<=a.eval_threads<=2 or a.output.exists() or a.output.resolve().is_relative_to(a.parent_folder.resolve()):
        raise ValueError('Fresh output outside parent; bounded evaluation threads')
    torch.set_num_threads(a.eval_threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    parent,selected,receipt,prior,_,plan,head,opt,binding=parent_artifacts(a)
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if (pf.get('schema')!=SCHEMA or pf.get('binding')!=binding or pf.get('optimizer_updates')!=0
            or hashlib.sha256(canonical(pf['realized'])).hexdigest()!=pf['realized_sha256']):
        raise ValueError('Exact immutable preflight mismatch')
    panel=pf['realized']['diagnostic_pairs'];ids={r[k]['id'] for r in panel for k in ('primary','donor')}
    if (len(panel)!=24 or len(ids)!=12 or ids!={r['id'] for r in plan['corrective_excluded']}
            or {c['pair'] for c in panel}!=set(range(6))):raise ValueError('Unexpected frozen six-family-pair diagnostic')
    for pair in range(6):
        cs=[c for c in panel if c['pair']==pair]
        if sorted(c['pair_info']['requested_ratio_db'] for c in cs)!=[-30,-20,-10,0] or len({(c['primary']['id'],c['donor']['id']) for c in cs})!=1:
            raise ValueError('Frozen pair/ratio identity changed')
    chosen={k:[r for r in g if r['id'] in ids] for k,g in selected.items() if k[0]=='train'}
    bank,decoded=bank_from_selection(a.root,chosen)
    if set(bank)!=ids or decoded!={i:prior[i] for i in ids}:raise ValueError('Exact corrective-excluded source receipt mismatch')
    if a.mode=='candidate':
        if not a.run_folder or not a.checkpoint_sha256 or a.output.resolve().is_relative_to(a.run_folder.resolve()):
            raise ValueError('Exact candidate folder/hash and fresh external output required')
        run=unique_json(exact_bytes(a.run_folder/'run.json'));result=unique_json(exact_bytes(a.run_folder/'result.json'))
        if (any(run.get(k)!=v for k,v in binding.items()) or run.get('preflight_sha256')!=a.preflight_sha256
                or run.get('realized_sha256')!=pf['realized_sha256']
                or exact_bytes(a.run_folder/'plan.json')!=canonical(plan)
                or exact_bytes(a.run_folder/'realized.json')!=canonical(pf['realized'])
                or unique_json(exact_bytes(a.run_folder/'selection_receipt.json'))!=receipt):
            raise ValueError('Candidate did not use exact frozen source and mixture plan')
        verified_run,verified_plan,verified_realized,head=verify_mixture_lineage(a.run_folder,a.checkpoint_sha256)
        if verified_run!=run or verified_plan!=plan or verified_realized!=pf['realized']:
            raise ValueError('Completed mixture lineage did not match frozen plan')
        snapshots=result['evaluated_checkpoint_sha256']
        for idx in MILESTONES:
            exact_bytes(a.run_folder/f'evaluated-local{idx:03d}-global{PARENT_STEPS+idx:04d}.pt',expected_sha=snapshots[str(idx)],cap=128*1024**2)
        arm=run['arm'];cp_hash=a.checkpoint_sha256
    else:
        if a.run_folder or a.checkpoint_sha256:raise ValueError('No descendant for oracle or parent')
        arm='ordinary720';cp_hash=a.parent_checkpoint_sha256
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1])).get('Strength')!=.35:raise ValueError('Expected exact 0.35 renderer reference')
    pin=renderer_identity(renderer);before=model_hash(head);head.eval();rows=[]
    with tempfile.TemporaryDirectory(prefix='hb-n1-mixed-digital-private-') as folder:
        for idx,c in enumerate(panel):
            target=recover_target(bank,c,diagnostic=True);d,f=target;wave=target.sum(0)
            meta={'index':idx,'pair':c['pair'],'ratio_db':c['pair_info']['requested_ratio_db'],
                  'actual_ratio_db':c['pair_info']['actual_ratio_db'],'target_sha256':c['target_sha256'],
                  'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')]}
            if a.mode=='oracle':
                row=oracle_case(head,wave,d,f,renderer,Path(folder),idx,verify_legacy=(idx==0))
                rows.append({'index':idx,'pair':c['pair'],'ratio_db':meta['ratio_db'],'case_sha256':hash_json(meta),**row})
            else:rows.append(candidate_case(head,wave,d,f,meta,renderer,Path(folder)))
            print(f'{a.mode} {arm} {idx+1}/{len(panel)} ratio {meta["ratio_db"]}',flush=True)
    if model_hash(head)!=before or renderer_identity(renderer)!=pin:raise RuntimeError('Frozen model or renderer changed')
    out={'scope':'historically trained corrective-excluded 6 DX/6 FX independent-family diagnostic, not genuinely unseen or official DnR POC; matched mono',
         'mode':a.mode,'arm':arm,'checkpoint_sha256':cp_hash,'preflight_sha256':a.preflight_sha256,
         'source_plan_sha256':binding['source_plan_sha256'],'realized_sha256':pf['realized_sha256'],
         'mixture_source_sha256':source_hash(),'evaluator_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
         'renderer_identity':pin,'strength':.35,'eval_threads':a.eval_threads,'decoded_corrective_excluded_sources':len(bank),
         'validation_audio_accessed':0,'test_audio_accessed':0,'cases':len(rows),
         'summary':None if a.mode=='oracle' else {'all':summarize_mixed(rows),
                 'by_ratio':{str(db):summarize_mixed([r for r in rows if r['ratio_db']==db]) for db in (-30,-20,-10,0)}},
         'rows':rows}
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False);f.write('\n')


if __name__=='__main__':main()
