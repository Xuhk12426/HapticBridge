"""Bounded actual renderer inspection of all 132 original LiteCASS DEV segments.

One predeclared center window/segment, exact actual SFX, no model update,
gain, clipping, held-test decode, hardware playback or product qualification.
"""
from __future__ import annotations
import argparse,hashlib,json,math,sys,tempfile,time
from pathlib import Path
import numpy as np
import torch
from gpu_migration import *
from train import atomic_json
import train_cuda_learner as learner
import data

# Preserve faithful module precedence; reuse previous diagnostic helpers as-is.
sys.path.append(str(Path(__file__).resolve().parent.parent))
import train_preliminary as original_renderer
from n1_mixture_renderer import render_rms
from poc4_renderer_diagnostic import summarize as original_summary

RENDERER_CODE_PINS={'train_preliminary.py':'4b380090eace27e9039d2fa0311c29d268b31e12de3602f91c910b03645ad91d','n1_mixture_renderer.py':'9d12d2324dc80f8c766ac0848dbab114482d3a11dd37705386037d68e1355df4','poc4_renderer_diagnostic.py':'12c9b4d7117afc11cc1162e1e9baf36d25d586272b3a539479d9ce38e9992a89','causal_separator.py':'c106447688f3442eb81f9b506aa4d8460f8a2495f9909e0f0f1380680a2980a7'}
CONTEXT=original_renderer.CONTEXT;SCORE=original_renderer.SCORE;RIGHT=original_renderer.RIGHT;SPAN=original_renderer.SPAN
HOP=240;PCM_MAX=32767/32768
SCORE_START=((data.SEGMENT_SAMPLES-SCORE)//2//HOP)*HOP
WINDOW_START=SCORE_START-CONTEXT;WINDOW_END=SCORE_START+SCORE+RIGHT


def tensor_hash(v):
    return hashlib.sha256(np.ascontiguousarray(v).tobytes()).hexdigest()


def pin_renderer_code():
    parent=Path(__file__).resolve().parent.parent
    if {k:sha(parent/k) for k in RENDERER_CODE_PINS}!=RENDERER_CODE_PINS or (CONTEXT,SCORE,RIGHT,SPAN)!=(4800,9600,640,15040) or SCORE_START!=126000:
        raise ValueError('existing renderer code or preregistered fixed window changed')


def fixed_window(mix,targets,estimate):
    if (mix.shape!=(2,data.SEGMENT_SAMPLES) or targets.shape!=(3,2,data.SEGMENT_SAMPLES) or estimate.shape!=(2,data.SEGMENT_SAMPLES) or any(v.dtype!=np.float32 for v in (mix,targets,estimate))):
        raise ValueError('exact original B2 segment geometry/precision required')
    if not np.isfinite(mix).all() or not np.isfinite(targets).all() or np.max(np.abs(mix-targets.sum(0,dtype=np.float32)))>2e-6:
        raise ValueError('original mix and aligned targets differ')
    # Candidate is actual stage2 SFX, never true music subtraction or oracle.
    return tuple(v[...,WINDOW_START:WINDOW_END] for v in (mix,targets,estimate))


def pcm_issue(v):
    if v.shape!=(2,SPAN):raise ValueError('invalid renderer window geometry')
    bad=~np.isfinite(v)|(v<-1)|(v>PCM_MAX)
    return {'invalid_samples':int(bad.sum()),'nonfinite_samples':int((~np.isfinite(v)).sum()),'routed_invalid_samples':int(bad[:,:CONTEXT+SCORE].sum())}


def acoustic_masks(t):
    def rms(v):return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,HOP).astype(np.float64)**2,axis=(0,2)))
    f=rms(t[2]);n=np.hypot(rms(t[0]),rms(t[1]));active=f>=10**(-70/20)
    return {'physical':active,'quiet':active&(n>=.001)&(f<=n*10**(-6/20)),'nuisance_potential':(~active)&(n>=.001)}


def measure_case(mix,targets,estimate,renderer,folder,index):
    x,t,f=fixed_window(mix,targets,estimate)
    issues={'mixed_baseline':pcm_issue(x),'clean_sfx':pcm_issue(t[2]),'candidate_sfx':pcm_issue(f)}
    masks=acoustic_masks(t)
    result={'window_start':WINDOW_START,'score_start':SCORE_START,'score_end':SCORE_START+SCORE,'real_right_suffix':RIGHT,'window_hashes':{'mix':tensor_hash(x),'targets':tensor_hash(t),'actual_candidate_sfx':tensor_hash(f)},'pcm_issues':issues,'acoustic_support':{k:int(v.sum()) for k,v in masks.items()},'reference_valid':not (issues['mixed_baseline']['invalid_samples'] or issues['clean_sfx']['invalid_samples']),'candidate_valid':not bool(issues['candidate_sfx']['invalid_samples'])}
    if not result['reference_valid']:
        result.update(renderer=None,nuisance=None,reference_exclusion='original baseline or clean SFX unrepresentable in fixed PCM16 window; no gain/clipping or substituted case')
        return result
    good=result['candidate_valid']
    # On invalid candidate, the historical renderer harness can still render
    # baseline and clean. Its clean duplicate is strictly an oracle placeholder;
    # discard ALL candidate fields and assign no retained blocks.
    p=np.stack((t[0],t[1],f if good else t[2]))
    metrics=original_renderer.actual_renderer(p,t,x,folder,index,renderer)
    if not good:metrics={k:v for k,v in metrics.items() if not k.startswith('candidate_')}
    if metrics['scored_blocks']!=40:raise ValueError('original 5ms scoring geometry changed')
    nuisance={'potential_acoustic_blocks':int(masks['nuisance_potential'].sum()),'clean_silent_nuisance_blocks':0,'baseline_nuisance_energy':0.,'baseline_nuisance_positive_blocks':0,'candidate_nuisance_energy':0. if good else None,'candidate_nuisance_positive_blocks':0 if good else None}
    if masks['nuisance_potential'].any():
        clean=render_rms(t[2],renderer,folder);baseline=render_rms(x,renderer,folder)
        mask=masks['nuisance_potential']&(clean.max(1)==0)
        nuisance.update(clean_silent_nuisance_blocks=int(mask.sum()),baseline_nuisance_energy=float(np.sum(baseline[mask]**2)),baseline_nuisance_positive_blocks=int(np.sum(baseline[mask].max(1)>0)))
        if good:
            candidate=render_rms(f,renderer,folder)
            nuisance.update(candidate_nuisance_energy=float(np.sum(candidate[mask]**2)),candidate_nuisance_positive_blocks=int(np.sum(candidate[mask].max(1)>0)))
    result.update(renderer=metrics,nuisance=nuisance)
    return result


def scene_families(scene):
    # Known declared alias closure only; no false independent n=132 claim.
    out=[f"dnr-val-scene:{scene['scene']}"]
    for k in ('speech_families','music_artists','music_albums','music_ids','fx_ids'):
        out.extend(f'{k}:{str(v)}' for v in scene.get(k,[]))
    return sorted(set(out))


def summarize_cases(rows):
    refs=[r for r in rows if r['reference_valid']]
    valid=[r for r in refs if r['candidate_valid']]
    summary={'planned_windows':len(rows),'valid_reference_windows':len(refs),'invalid_reference_windows':len(rows)-len(refs),'valid_candidate_windows':len(valid),'invalid_candidate_among_valid_references':len(refs)-len(valid),'acoustic_support_all_windows':{k:sum(r['acoustic_support'][k] for r in rows) for k in ('physical','quiet','nuisance_potential')}}
    if not refs:
        summary.update(original_renderer_metrics=None,reason='no representable clean/mixed reference windows; no digital quality conclusion')
        return summary
    summary['original_renderer_metrics']=original_summary(refs)
    totals=summary['direction_and_timing_all_reference']={}
    for key in ('directional_blocks','visible_onsets','clean_threshold_active_blocks','quiet_clean_active_blocks'):
        totals[key]=sum(r['renderer'][key] for r in refs)
    for arm,subset in (('baseline',refs),('candidate',valid)):
        totals[arm]={k:sum(r['renderer'][arm+'_'+k] for r in subset) for k in ('strict_retained_directional_blocks','onset_within_5ms','reversed_direction_blocks','direction_error_sum')}
        totals[arm]['directional_retention_lower_bound']=totals[arm]['strict_retained_directional_blocks']/totals['directional_blocks'] if totals['directional_blocks'] else None
        totals[arm]['onset_retention_lower_bound']=totals[arm]['onset_within_5ms']/totals['visible_onsets'] if totals['visible_onsets'] else None
    summary['nuisance_support']={'clean_silent_nuisance_blocks':sum(r['nuisance']['clean_silent_nuisance_blocks'] for r in refs),'candidate_unscored_nuisance_blocks':sum(r['nuisance']['clean_silent_nuisance_blocks'] for r in refs if not r['candidate_valid'])}
    for arm,subset in (('baseline',refs),('candidate',valid)):
        summary['nuisance_support'][arm]={k:sum(r['nuisance'][arm+'_'+k] for r in subset) for k in ('nuisance_energy','nuisance_positive_blocks')}
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','renderer-dll','renderer-profile','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('authorization-sha256','source-sha256','renderer-dll-sha256','renderer-core-sha256','renderer-profile-sha256','dotnet'):p.add_argument('--'+k,required=True)
    args=p.parse_args()
    if args.output.exists():raise ValueError('new private numeric receipt required')
    verify_base_code();pin_renderer_code();a=learner.authorization(args);old=read_checkpoint(args.source_checkpoint,args.source_sha256);learner.check_learner(old,a,args.authorization_sha256);learner.previous.require_finite_state(old)
    cfg=old['config']
    if old['cursor']!=1650 or old['pending_validation'] or old['validation'][-1]['update']!=1650:raise ValueError('exact validated GPU learner1650 checkpoint required')
    if str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0] or torch.version.cuda is not None:
        raise ValueError('original pinned CPU evaluation runtime required')
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    pin={'dll':args.renderer_dll_sha256,'core':args.renderer_core_sha256,'profile':args.renderer_profile_sha256}
    if original_renderer.renderer_identity(renderer)!=pin or json.loads(renderer[1].read_text()).get('Strength')!=.35:raise ValueError('exact reviewed unchanged Universal renderer/profile required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train,dev,_=restore_inputs(cfg,args,require_speech_metrics=False);del train
    if dev.split!='val' or len(dev.scenes)!=12 or len(dev)!=132 or data.SEGMENTS_PER_SCENE!=11:raise ValueError('exact original full DEV split required')
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);model.eval();exact_tree_equal(old['model'],model.state_dict())
    rows=[];began=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='hb-litecass-1650-private-render-') as folder,torch.inference_mode():
        for mix,stems in torch.utils.data.DataLoader(dev,batch_size=cfg['actual_batch'],shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(20270101)):
            verify_batch(mix,stems);est=model(mix)
            for j in range(len(mix)):
                ix=len(rows);si,k=divmod(ix,11);scene=dev.scenes[si];start=data.segment_starts('val',scene['scene'],0,cfg['seed'])[k]
                x=mix[j].numpy();t=stems[j].numpy();f=est.sfx[j].numpy()
                m=measure_case(x,t,f,renderer,Path(folder),ix)
                rows.append({'stage':'original LiteCASS frozen DEV fixed center','index':ix,'scene':scene['scene'],'segment':k,'segment_start_sample':start,'source_role_files':{r:scene['files'][r] for r in ('speech','music','sfx')},'segment_hashes':{'mix':tensor_hash(x),'targets':tensor_hash(t),'actual_sfx':tensor_hash(f)},'sources':[{'families':scene_families(scene)}],**m})
            if len(rows)%22==0:print(f'actual DEV renderer {len(rows)}/132 fixed windows',flush=True)
    if len(rows)!=132 or sha(args.source_checkpoint)!=args.source_sha256 or original_renderer.renderer_identity(renderer)!=pin:
        raise ValueError('exact renderer/source changed or incomplete frozen panel')
    exact_tree_equal(old['model'],model.state_dict())
    report={'scope':'bounded actual DEV renderer digital inspection, one fixed 200ms center window of each original 5.45s segment; no full-grid or production qualification','checkpoint_sha256':args.source_sha256,'cursor':1650,'authorization_sha256':args.authorization_sha256,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'renderer_identity':pin,'renderer_code_pins':RENDERER_CODE_PINS,'evaluator_sha256':sha(Path(__file__)),'profile_strength':.35,'planned_scenes':12,'planned_segments':132,'fixed_window':{'score_start':SCORE_START,'context':CONTEXT,'score':SCORE,'right_suffix':RIGHT,'hop':HOP},'summary':summarize_cases(rows),'scene_summaries':{s['scene']:summarize_cases([r for r in rows if r['scene']==s['scene']]) for s in dev.scenes},'rows':rows,'test_sealed':True,'optimizer_instantiated':False,'canonical_adoption_authorized':False,'limitations':'combined SFX and paper synthetic stereo; repeated/correlated scenes, known declared family grouping only; not foreground-event/held-test or controller response; PCM16-invalid reference windows unscored, invalid candidates receive zero retention credit against valid references; offline centered STFT, no interactive latency, no full temporal coverage; no clean forcing or gain/clipping','seconds':time.monotonic()-began}
    atomic_json(args.output,report)
    print(json.dumps({'receipt_sha256':sha(args.output),'summary':report['summary'],'canonical_adoption_authorized':False},indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
