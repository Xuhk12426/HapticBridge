"""Exact GPU1980 read-only actual renderer+oracle trend, no repeated full DEV.

New learned and B candidates are actually rendered. A/C analytic candidates
are recomputed and reuse prior actual metrics only on exact waveform hashes.
No optimizer, model updates, held-test decode, gain or gate changes.
"""
from __future__ import annotations
import argparse,copy,json,re,tempfile,time
from pathlib import Path
import torch
from gpu_migration import *
import train
import train_cuda_learner as learner
import train_cuda_remote as remote
import litecass_dev_renderer as original
import litecass_panel_learning_diagnostic as panel
import litecass_privileged_mask_diagnostic as oracle
from litecass_cpu_renderer_comparator import check_reference_row,RENDERER_PIN
from train import atomic_json

PANEL_SHA='79643508d5988a652a7ed9834d5a8fe5162e81889bd49a0227d995308e201b63'
ORACLE_SHA='a23add005ca10f0396fd79075e30727da0e1aa00aa6a993aa1b6cdb6eef1b405'
PANEL_CODE_SHA='0dc96bdfd20cfeaa58d13402dac4ed0ad34440d54873b3feb266ed7b8042e38d'
ORACLE_CODE_SHA='ea58cf27c3a306a95251657d280294a154c307b35fa66e0b4a14c6ca80f99825'
ORIGINAL_SHA='e6f0c7035510a08a640db8ae9f0dca84c2819ebf4eaff44cfe821f17f6234d5c'
ARMS=('learned_gpu1980',*oracle.ARMS)
REUSE_ARMS=(oracle.ARMS[0],oracle.ARMS[2])


def require_epoch6(old,digest):
    if not re.fullmatch('[a-f0-9]{64}',digest or '') or old.get('cursor')!=1980 or old.get('pending_validation') is not False or not old.get('validation') or old['validation'][-1]['update']!=1980:
        raise ValueError('exact validated learner1980 only; explicit checkpoint SHA required')


def measure_arm(arm,mix,targets,estimate,base,previous,stats,renderer,folder):
    x,t,f=original.fixed_window(mix,targets,estimate)
    if arm in REUSE_ARMS:
        if previous is None:raise ValueError('missing exact prior independent oracle row')
        check_reference_row(previous,base)
        if (previous['segment_hashes']['actual_sfx']==original.tensor_hash(estimate)
            and previous['window_hashes']['actual_candidate_sfx']==original.tensor_hash(f)
            and previous['pcm_issues']['candidate_sfx']==original.pcm_issue(f)):
            row=copy.deepcopy(previous)
            row['spectral_mask_support']=stats
            row['renderer_reused_exact_candidate_bytes']=True
            row['renderer_reuse_scope']='prior actual GPU1800 checkpoint-independent analytical A/C; exact full and fixed-window candidate hashes'
            return row
    # Exact new learned SFX and B oracle, or any changed A/C waveform, always use
    # the existing candidate-only actual renderer and unchanged metrics.
    row=oracle.render_oracle(mix,targets,estimate,base,stats,renderer,folder,arm)
    if arm=='learned_gpu1980':
        row['stage']='actual learned GPU1980, frozen DEV fixed center'
        row.pop('spectral_mask_support',None)
    row['renderer_reuse_scope']='new actual candidate render; previous exact clean/mixed reference only' if row['reference_valid'] and row['candidate_valid'] else 'not routed: original invalid PCM reference/candidate policy'
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','renderer-dll','renderer-profile','gpu1800-panel-receipt','gpu1800-oracle-receipt','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('authorization-sha256','source-sha256','dotnet'):p.add_argument('--'+k,required=True)
    args=p.parse_args()
    if args.output.exists() or sha(Path(panel.__file__))!=PANEL_CODE_SHA or sha(Path(oracle.__file__))!=ORACLE_CODE_SHA or sha(Path(original.__file__))!=ORIGINAL_SHA:raise ValueError('exact reviewed previous helpers and new receipt required')
    verify_base_code();original.pin_renderer_code();a=learner.authorization(args)
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);learner.check_learner(old,a,args.authorization_sha256);require_epoch6(old,args.source_sha256);learner.previous.require_finite_state(old)
    cfg=old['config'];remote.check_metric_receipt(old['validation'][-1]['metrics'],cfg)
    if torch.version.cuda is not None or str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0]:raise ValueError('original CPU evaluator runtime required')
    prior=learner.previous.exact_json(args.gpu1800_panel_receipt,PANEL_SHA)
    prior_oracle=learner.previous.exact_json(args.gpu1800_oracle_receipt,ORACLE_SHA)
    if (prior.get('checkpoint_sha256')!=oracle.CHECKPOINT_SHA or prior.get('cursor')!=1800 or prior.get('historical_acoustic_comparison_verified') is not True or prior.get('diagnostic_code_sha256')!=PANEL_CODE_SHA or prior.get('renderer_identity')!=RENDERER_PIN or prior.get('source_input_pins')!=cfg['input_pins'] or prior.get('source_code_pins')!=cfg['code_pins'] or prior.get('authorization_sha256')!=args.authorization_sha256 or len(prior['rows'])!=132):
        raise ValueError('prior actual GPU1800 controls differ')
    fixed={'score_start':original.SCORE_START,'context':original.CONTEXT,'score':original.SCORE,'right_suffix':original.RIGHT,'hop':original.HOP}
    if (prior.get('fixed_window')!=fixed or prior_oracle.get('source_checkpoint_sha256')!=oracle.CHECKPOINT_SHA or prior_oracle.get('actual_gpu1800_panel_receipt_sha256')!=PANEL_SHA or prior_oracle.get('diagnostic_sha256')!=ORACLE_CODE_SHA or prior_oracle.get('panel_code_sha256')!=PANEL_CODE_SHA or prior_oracle.get('renderer_identity')!=RENDERER_PIN or prior_oracle.get('source_input_pins')!=cfg['input_pins'] or prior_oracle.get('source_code_pins')!=cfg['code_pins'] or prior_oracle.get('authorization_sha256')!=args.authorization_sha256 or prior_oracle.get('power_floor')!=oracle.POWER_FLOOR or set(prior_oracle['rows'])!=set(oracle.ARMS) or any(len(v)!=132 for v in prior_oracle['rows'].values())):
        raise ValueError('prior actual oracle provenance, geometry or mask convention differs')
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    if original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('same exact original renderer/profile required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train_ds,dev,_=restore_inputs(cfg,args,require_speech_metrics=False);del train_ds
    if dev.split!='val' or len(dev)!=132 or len(dev.scenes)!=12:raise ValueError('exact original frozen DEV only')
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);model.eval();exact_tree_equal(old['model'],model.state_dict())
    rows={arm:[] for arm in ARMS};count=0;begin=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='hb-epoch6-fast-private-') as folder,torch.inference_mode():
        for mix,stems in torch.utils.data.DataLoader(dev,batch_size=cfg['actual_batch'],shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(20270101)):
            train.verify_batch(mix,stems);spectra=model.spectra(mix);sfx=model.istft(spectra[2],mix.shape[-1]);Y=model.stft(stems[:,2])
            inputs=(model.stft(mix),spectra[3],model.stft(stems[:,1]+stems[:,2]))
            for j in range(len(mix)):
                ix=count+j;base=prior['rows'][ix];si,seg=divmod(ix,11);scene=dev.scenes[si]
                x=mix[j].numpy();t=stems[j].numpy();f=sfx[j].numpy();wx,wt,wf=original.fixed_window(x,t,f)
                start=original.data.segment_starts('val',scene['scene'],0,cfg['seed'])[seg]
                if base['index']!=ix or base['scene']!=scene['scene'] or base['segment']!=seg or base['segment_start_sample']!=start or base['source_role_files']!={r:scene['files'][r] for r in ('speech','music','sfx')} or any(base['segment_hashes'][k]!=v for k,v in {'mix':original.tensor_hash(x),'targets':original.tensor_hash(t)}.items()) or any(base['window_hashes'][k]!=v for k,v in {'mix':original.tensor_hash(wx),'targets':original.tensor_hash(wt)}.items()):
                    raise ValueError('exact matched original scene/control waveform differs')
                oracle.verify_actual_control(base,wt)
                rows[ARMS[0]].append(measure_arm(ARMS[0],x,t,f,base,None,None,renderer,Path(folder)))
            for arm,X in zip(oracle.ARMS,inputs):
                masked,mask,stats=oracle.phase_sensitive_mask(X,Y);out=model.istft(masked,mix.shape[-1]);del masked,mask
                for j in range(len(mix)):
                    ix=count+j;rows[arm].append(measure_arm(arm,mix[j].numpy(),stems[j].numpy(),out[j].numpy(),prior['rows'][ix],prior_oracle['rows'][arm][ix],stats[j],renderer,Path(folder)))
                del out
            count+=len(mix)
            if count%22==0:print(f'epoch6 fast actual renderer {count}/132 cases',flush=True)
    if count!=132 or any(len(v)!=132 for v in rows.values()) or sha(args.source_checkpoint)!=args.source_sha256 or sha(args.gpu1800_panel_receipt)!=PANEL_SHA or sha(args.gpu1800_oracle_receipt)!=ORACLE_SHA or original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:
        raise ValueError('source, prior evidence or renderer changed/incomplete')
    exact_tree_equal(old['model'],model.state_dict())
    report={'scope':'exact validated GPU1980 actual learned and privileged spectral-mask DEV fixed windows; read-only, no POC or production qualification','source_checkpoint_sha256':args.source_sha256,'cursor':1980,'authorization_sha256':args.authorization_sha256,'original_full_dev_record':old['validation'][-1],'original_full_dev_recomputed':False,'prior_gpu1800_panel_sha256':PANEL_SHA,'prior_gpu1800_oracle_sha256':ORACLE_SHA,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'renderer_identity':RENDERER_PIN,'evaluator_sha256':ORIGINAL_SHA,'panel_code_sha256':PANEL_CODE_SHA,'oracle_code_sha256':ORACLE_CODE_SHA,'fast_diagnostic_sha256':sha(Path(__file__)),'fixed_window':fixed,'prior_actual_summary':prior['summary'],'prior_oracle_summaries':prior_oracle['arm_summaries'],'arm_summaries':{k:panel.summarize(v) for k,v in rows.items()},'spectral_mask_summaries':{k:oracle.spectral_summary(rows[k]) for k in oracle.ARMS},'renderer_metrics_reused_counts':{k:sum(r['renderer_reused_exact_candidate_bytes'] for r in v) for k,v in rows.items()},'scene_summaries':{k:{s['scene']:panel.summarize([r for r in v if r['scene']==s['scene']]) for s in dev.scenes} for k,v in rows.items()},'rows':rows,'test_sealed':True,'optimizer_instantiated':False,'canonical_adoption_authorized':False,'limitations':'one center window per original DEV segment, actual candidate-only output; clean/mixed exact prior controls, A/C exact byte reuse only; privileged complex spectral L2 mask not waveform/renderer optimum, no production or architecture impossibility claim','seconds':time.monotonic()-begin}
    atomic_json(args.output,report);print(json.dumps({'receipt_sha256':sha(args.output),'arm_summaries':report['arm_summaries'],'renderer_metrics_reused_counts':report['renderer_metrics_reused_counts'],'canonical_adoption_authorized':False},indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
