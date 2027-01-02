"""Bounded privileged phase-sensitive real mask diagnostic, exact GPU1800 DEV.

Three analytical per-bin complex-L2 optima; NOT waveform/renderer optima,
not training, no target at runtime, no model change or production claim.
"""
from __future__ import annotations
import argparse,copy,json,math,tempfile,time
from pathlib import Path
import numpy as np
import torch
from gpu_migration import *
import train
import train_cuda_learner as learner
import train_cuda_remote as remote
import litecass_dev_renderer as original
import litecass_panel_learning_diagnostic as panel
from litecass_cpu_renderer_comparator import check_reference_row,RENDERER_PIN
from train import atomic_json

CHECKPOINT_SHA='f30926d8e515c323951a4e9762d58ce8e3b430a8fa6d5a09b690a460d8ec1a70'
PANEL_SHA='79643508d5988a652a7ed9834d5a8fe5162e81889bd49a0227d995308e201b63'
PANEL_CODE_SHA='0dc96bdfd20cfeaa58d13402dac4ed0ad34440d54873b3feb266ed7b8042e38d'
POWER_FLOOR=1e-20
ARMS=('A_mixed_phase','B_actual_estimated_non_speech_phase','C_clean_non_speech_phase')


def phase_sensitive_mask(x,y):
    """Independent channel/bin/time constrained spectral L2 optimum.

    Unnormalized STFT power <=1e-20 set to zero (exact-zero subset tracked).
    Faithful model folds only first 1024 bins; Nyquist remains zero.
    """
    if x.shape!=y.shape or x.ndim!=4 or x.shape[1]!=2 or x.shape[2]!=1025 or x.dtype!=torch.complex64 or y.dtype!=torch.complex64:
        raise ValueError('expected exact faithful complex64 stereo STFT geometry')
    if not torch.isfinite(x).all() or not torch.isfinite(y).all():raise ValueError('nonfinite spectral source/target')
    # Real/imag double expansion only for analytical ratio; actual masked
    # spectra and unchanged original ISTFT remain complex64.
    xr=x[:,:,:-1].real.double();xi=x[:,:,:-1].imag.double()
    yr=y[:,:,:-1].real.double();yi=y[:,:,:-1].imag.double()
    power=xr*xr+xi*xi;target_power=yr*yr+yi*yi;valid=power>POWER_FLOOR
    numerator=yr*xr+yi*xi
    raw=torch.where(valid,numerator/torch.where(valid,power,torch.ones_like(power)),torch.zeros_like(power))
    mask_small=raw.clamp(0,1).float()
    mask=torch.nn.functional.pad(mask_small,(0,0,0,1),value=0.)
    estimate=x*mask
    stats=[]
    for i in range(len(x)):
        v=valid[i];r=raw[i];q=power[i];t=target_power[i]
        spec_err=(estimate[i]-y[i]).abs().double().square().sum()
        stats.append({'modeled_bins':int(v.numel()),'eligible_power_bins':int(v.sum()),'exact_zero_power_bins':int((q==0).sum()),'near_zero_nonzero_bins':int(((q>0)&~v).sum()),'clamped_zero_eligible_bins':int((v&(r<=0)).sum()),'clamped_one_eligible_bins':int((v&(r>=1)).sum()),'interior_eligible_bins':int((v&(r>0)&(r<1)).sum()),'floor_target_spectral_energy':float(t[~v].sum()),'target_spectral_energy_total':float(y[i].abs().double().square().sum()),'nyquist_target_spectral_energy':float(y[i,:,-1].abs().double().square().sum()),'actual_masked_spectral_squared_error':float(spec_err),'unmasked_input_spectral_squared_error':float((x[i]-y[i]).abs().double().square().sum()),'actual_masked_spectral_energy':float(estimate[i].abs().double().square().sum()),'unmasked_input_spectral_energy':float(x[i].abs().double().square().sum())})
    return estimate,mask,stats


def exact_candidate_metrics(clean,candidate,t):
    """Verbatim original candidate metric conventions on actual digital RMS.

    Proven against actual GPU1800 envelope/metric receipt before oracle scoring.
    Baseline/clean scalar metrics are reused only from exact matched controls.
    """
    ref=np.asarray(clean,dtype=np.float64);y=np.asarray(candidate,dtype=np.float64)
    if ref.shape!=(40,2) or y.shape!=ref.shape or not np.isfinite(ref).all() or not np.isfinite(y).all():raise ValueError('invalid actual digital RMS')
    direction=lambda a:(a[:,1]-a[:,0])/np.maximum(a.sum(1),1e-9)
    threshold=max(1.,float(ref.max())*.05);active=ref.max(1)>=threshold
    direction_ref=direction(ref);directional=active&(np.abs(direction_ref)>.1)
    quiet=active&original.acoustic_masks(t)['quiet']
    ref_onset=np.flatnonzero(active[1:]&~active[:-1])+1
    dr=direction(y);relative=np.linalg.norm(y-ref,axis=1)/np.maximum(np.linalg.norm(ref,axis=1),1e-9)
    retained=active&(relative<=.1)
    on=y.max(1)>=threshold;observed=np.flatnonzero(on[1:]&~on[:-1])+1
    return {'candidate_abs_error_sum':float(np.sum(np.abs(y-ref))),'candidate_energy':float(np.sum(y**2)),'candidate_direction_error_sum':float(np.sum(np.abs(dr[directional]-direction_ref[directional]))),'candidate_reversed_direction_blocks':int(np.sum(dr[directional]*direction_ref[directional]<0)),'candidate_strict_retained_active_blocks':int(retained.sum()),'candidate_strict_retained_quiet_blocks':int(np.sum(retained&quiet)),'candidate_quiet_energy':float(np.sum(y[quiet]**2)),'candidate_strict_retained_directional_blocks':int(np.sum(retained&directional&(np.abs(dr-direction_ref)<=.1))),'candidate_onset_within_5ms':sum(int(np.any(np.abs(observed-i)<=1)) for i in ref_onset)}


def verify_actual_control(row,t):
    if not row['reference_valid']:return
    clean=np.asarray(row['actual_clean_rms_blocks'],dtype=np.float64)
    got=panel.clean_support(t,clean,row['renderer'])
    if got!=row['actual_clean_control']:raise ValueError('prior actual clean control evidence differs')
    mask=original.acoustic_masks(t)['nuisance_potential']&(clean.max(1)==0)
    if row['nuisance']['clean_silent_nuisance_blocks']!=int(mask.sum()):raise ValueError('prior clean-silent nuisance support differs')
    if row['candidate_valid']:
        y=np.asarray(row['actual_candidate_rms_blocks'],dtype=np.float64)
        observed=exact_candidate_metrics(clean,y,t)
        expected={k:v for k,v in row['renderer'].items() if k.startswith('candidate_')}
        if set(observed)!=set(expected) or any(not math.isclose(v,expected[k],rel_tol=1e-12,abs_tol=1e-9) for k,v in observed.items()):raise ValueError('candidate-only metric adapter does not reproduce original actual GPU1800 values')
        if int(np.sum(y[mask].max(1)>0))!=row['nuisance']['candidate_nuisance_positive_blocks'] or not math.isclose(float(np.sum(y[mask]**2)),row['nuisance']['candidate_nuisance_energy'],rel_tol=1e-12,abs_tol=1e-9):raise ValueError('candidate-only nuisance adapter differs')


def render_oracle(mix,targets,oracle,base,stats,renderer,folder,arm):
    x,t,f=original.fixed_window(mix,targets,oracle)
    row=copy.deepcopy(base)
    row['stage']='privileged spectral mask: '+arm
    row['segment_hashes']['actual_sfx']=original.tensor_hash(oracle)
    row['window_hashes']['actual_candidate_sfx']=original.tensor_hash(f)
    row['pcm_issues']['candidate_sfx']=original.pcm_issue(f)
    row['candidate_valid']=not bool(row['pcm_issues']['candidate_sfx']['invalid_samples'])
    row['window_acoustic']=panel.score_acoustic(x,t,f);row['spectral_mask_support']=stats
    row['renderer_reused_exact_candidate_bytes']=False
    row['actual_candidate_rms_blocks']=None;row['actual_candidate_control']=None
    if row['reference_valid']:
        # Existing clean/mixed metric fields remain byte-identical; actual
        # new candidate only is rendered using unchanged signed PCM16 route.
        row['renderer']={k:v for k,v in row['renderer'].items() if not k.startswith('candidate_')}
        clean=np.asarray(row['actual_clean_rms_blocks'],dtype=np.float64);y=None
        mask=original.acoustic_masks(t)['nuisance_potential']&(clean.max(1)==0)
        row['nuisance']['candidate_nuisance_energy']=None;row['nuisance']['candidate_nuisance_positive_blocks']=None
        if row['candidate_valid']:
            y=original.render_rms(f,renderer,folder)
            row['renderer'].update(exact_candidate_metrics(clean,y,t))
            row['nuisance']['candidate_nuisance_energy']=float(np.sum(y[mask]**2))
            row['nuisance']['candidate_nuisance_positive_blocks']=int(np.sum(y[mask].max(1)>0))
            row['actual_candidate_rms_blocks']=y.tolist()
        row['actual_candidate_control']=panel.candidate_support(t,clean,y,row)
    check_reference_row(row,base)
    return row


def spectral_summary(rows):
    fields=rows[0]['spectral_mask_support'].keys()
    sums={k:sum(r['spectral_mask_support'][k] for r in rows) for k in fields}
    n=sums['eligible_power_bins'];y=sums['target_spectral_energy_total']
    sums.update(clamped_zero_eligible_fraction=sums['clamped_zero_eligible_bins']/n if n else None,clamped_one_eligible_fraction=sums['clamped_one_eligible_bins']/n if n else None,interior_eligible_fraction=sums['interior_eligible_bins']/n if n else None,masked_spectral_error_target_ratio=sums['actual_masked_spectral_squared_error']/y if y else None)
    return sums


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','renderer-dll','renderer-profile','gpu1800-panel-receipt','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('authorization-sha256','source-sha256','dotnet'):p.add_argument('--'+k,required=True)
    args=p.parse_args()
    if args.output.exists() or args.source_sha256!=CHECKPOINT_SHA or sha(Path(panel.__file__))!=PANEL_CODE_SHA or sha(Path(original.__file__))!=panel.ORIGINAL_SHA:raise ValueError('exact reviewed GPU1800/panel code and new receipt required')
    verify_base_code();original.pin_renderer_code();a=learner.authorization(args)
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);learner.check_learner(old,a,args.authorization_sha256);learner.previous.require_finite_state(old);cfg=old['config']
    if old['cursor']!=1800 or old['pending_validation'] or old['validation'][-1]['update']!=1800 or torch.version.cuda is not None or str(torch.__version__).split('+',1)[0]!=cfg['versions']['torch'].split('+',1)[0]:raise ValueError('exact validated GPU1800 with original CPU eval runtime required')
    prior=learner.previous.exact_json(args.gpu1800_panel_receipt,PANEL_SHA)
    if prior.get('checkpoint_sha256')!=CHECKPOINT_SHA or prior.get('cursor')!=1800 or prior.get('historical_acoustic_comparison_verified') is not True or prior.get('diagnostic_code_sha256')!=PANEL_CODE_SHA or prior.get('renderer_identity')!=RENDERER_PIN or prior.get('source_input_pins')!=cfg['input_pins'] or prior.get('source_code_pins')!=cfg['code_pins'] or prior.get('authorization_sha256')!=args.authorization_sha256 or len(prior['rows'])!=132:raise ValueError('prior actual same-panel GPU1800 receipt differs')
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    if original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('same exact original renderer/profile required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train_ds,dev,_=restore_inputs(cfg,args,require_speech_metrics=False);del train_ds
    if dev.split!='val' or len(dev)!=132 or len(dev.scenes)!=12:raise ValueError('exact original frozen DEV only')
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);model.eval();exact_tree_equal(old['model'],model.state_dict())
    rows={arm:[] for arm in ARMS};count=0;begin=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='hb-privileged-mask-private-') as folder,torch.inference_mode():
        for mix,stems in torch.utils.data.DataLoader(dev,batch_size=cfg['actual_batch'],shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(20270101)):
            train.verify_batch(mix,stems);spectra=model.spectra(mix);sfx=model.istft(spectra[2],mix.shape[-1])
            Y=model.stft(stems[:,2])
            inputs=(model.stft(mix),spectra[3],model.stft(stems[:,1]+stems[:,2])) # B directly original predicted complex NS
            for j in range(len(mix)):
                ix=count+j;base=prior['rows'][ix];si,seg=divmod(ix,11);scene=dev.scenes[si]
                x=mix[j].numpy();t=stems[j].numpy();f=sfx[j].numpy();wx,wt,wf=original.fixed_window(x,t,f)
                if base['index']!=ix or base['scene']!=scene['scene'] or base['segment']!=seg or base['source_role_files']!={r:scene['files'][r] for r in ('speech','music','sfx')} or base['segment_hashes']!={'mix':original.tensor_hash(x),'targets':original.tensor_hash(t),'actual_sfx':original.tensor_hash(f)} or base['window_hashes']!={'mix':original.tensor_hash(wx),'targets':original.tensor_hash(wt),'actual_candidate_sfx':original.tensor_hash(wf)}:
                    raise ValueError('actual GPU1800 waveform or matched clean/mixed input bytes differ')
                verify_actual_control(base,wt)
            # One B2 model inference; each oracle derived analytically, no optimizer.
            for arm,X in zip(ARMS,inputs):
                masked,mask,stats=phase_sensitive_mask(X,Y);out=model.istft(masked,mix.shape[-1]);del masked,mask
                for j in range(len(mix)):
                    ix=count+j;rows[arm].append(render_oracle(mix[j].numpy(),stems[j].numpy(),out[j].numpy(),prior['rows'][ix],stats[j],renderer,Path(folder),arm))
                del out
            count+=len(mix)
            if count%22==0:print(f'privileged mask actual renderer {count}/132 cases x3',flush=True)
    if count!=132 or any(len(x)!=132 for x in rows.values()) or sha(args.source_checkpoint)!=CHECKPOINT_SHA or sha(args.gpu1800_panel_receipt)!=PANEL_SHA or original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN:raise ValueError('incomplete or changed exact evidence')
    exact_tree_equal(old['model'],model.state_dict())
    report={'scope':'privileged analytical nonnegative phase-sensitive per-bin complex spectral L2 diagnostic; not waveform L1/renderer optimum, architecture impossibility or production','source_checkpoint_sha256':CHECKPOINT_SHA,'actual_gpu1800_panel_receipt_sha256':PANEL_SHA,'authorization_sha256':args.authorization_sha256,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'renderer_identity':RENDERER_PIN,'evaluator_sha256':panel.ORIGINAL_SHA,'panel_code_sha256':PANEL_CODE_SHA,'diagnostic_sha256':sha(Path(__file__)),'power_floor':POWER_FLOOR,'nyquist':'zero: faithful original 1024 modeled bins','mask':'clip(Re(Y*conj(X))/abs(X)^2,0,1), floor inclusive sets zero; double ratio FP32 mask multiplication, original ISTFT','arm_inputs':{'A_mixed_phase':'actual mixture STFT, ideal single real product mask (no N1 multitask enforcement)','B_actual_estimated_non_speech_phase':'actual complex first-stage non-speech output from model.spectra, no restft','C_clean_non_speech_phase':'privileged original clean music+SFX STFT'},'actual_prior_summary':prior['summary'],'arm_summaries':{k:panel.summarize(v) for k,v in rows.items()},'spectral_mask_summaries':{k:spectral_summary(v) for k,v in rows.items()},'scene_summaries':{k:{s['scene']:panel.summarize([r for r in v if r['scene']==s['scene']]) for s in dev.scenes} for k,v in rows.items()},'rows':rows,'actual_candidate_only_render_reuse':'prior exact GPU1800 clean and baseline control rows and actual clean block RMS; candidate-only metric arithmetic independently reproduced on every prior valid case','test_sealed':True,'optimizer_instantiated':False,'canonical_adoption_authorized':False,'limitations':'offline fixed center windows only; privileged clean SFX per-bin mask target, no N1 multitask constraint or learned masking, not global waveform or tactile optimum; invalid candidate PCM rejected without clipping; no model changes or production claims','seconds':time.monotonic()-begin}
    atomic_json(args.output,report);print(json.dumps({'receipt_sha256':sha(args.output),'arm_summaries':report['arm_summaries'],'canonical_adoption_authorized':False},indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
