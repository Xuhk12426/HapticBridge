"""Read-only same-cloud CPU DEV equivalence of a single prospective disposable trajectory.
Uses original train.validate and metric backends, no optimizer or held test decode.
"""
from __future__ import annotations
import argparse,collections,copy,json,math,time
from pathlib import Path
from gpu_migration import *
from device_trajectory import UPDATES,SOURCE_CURSOR,PRIOR_FAILED_SHA,DIAGNOSTIC_SHA,DEV_LIMITS,trajectory_code_pins,trajectory_step_checks,cumulative_comparison
from train_cuda import verify_batch_schedule
import train as original
from model import Estimates,LiteCASSK8
from data import SEGMENTS_PER_SCENE,SEGMENT_SAMPLES,segment_starts,spatial_params
from dataclasses import asdict
import torch


def parse():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','source-checkpoint','trajectory-receipt','cpu-final','cuda-final','output-receipt'):p.add_argument('--'+n,type=Path,required=True)
    for n in ('source-sha256','trajectory-receipt-sha256','cpu-final-sha256','cuda-final-sha256'):p.add_argument('--'+n,required=True)
    return p.parse_args()


def verify_sequence(receipt,old,train):
    cfg=old['config'];rows=receipt['all_rows']
    if len(rows)!=UPDATES or receipt.get('test_sealed') is not True or receipt.get('canonical_migration_authorized') is not False or receipt.get('dev_equivalence_limits')!=DEV_LIMITS or receipt.get('cpu_default_vs_scalar_exact') is not True or receipt.get('cuda_first_repeat_exact') is not True:raise ValueError('trajectory receipt missing required evidence')
    for i,row in enumerate(rows):
        orig_row=row['original_strict_result'];identity=row['batch'];cursor=old['cursor']+i
        if not verify_batch_schedule({**orig_row,'batch':identity},cfg,cursor) or orig_row.get('step')!=cursor+1 or orig_row.get('pass')!=all(orig_row['checks'].values()):raise ValueError('trajectory step identity/schedule mismatch')
        segments=[]
        for index in identity['indices']:
            j,k=divmod(index,SEGMENTS_PER_SCENE);scene=train.scenes[j];start=segment_starts('train',scene['scene'],identity['epoch'],cfg['seed'])[k]
            segments.append({'index':index,'scene':scene['scene'],'segment_index':k,'start_sample':start,'end_sample':start+SEGMENT_SAMPLES,'source_role_files':{q:scene['files'][q] for q in ('speech','music','sfx')},'spatial_params':[asdict(q) for q in spatial_params('train',scene['scene'],identity['epoch'],cfg['seed'])]})
        if segments!=identity['source_segments']:raise ValueError('trajectory actual metadata/role source identity differed')
        checks=trajectory_step_checks(orig_row)
        if checks!=row['prospective_checks'] or all(checks.values())!=row['prospective_step_pass'] or orig_row['pass']!=row['original_strict_pass']:raise ValueError('trajectory step evidence inconsistent')
    if config_digest([r['batch'] for r in rows])!=receipt['shared']['batch_sequence_sha256']:raise ValueError('trajectory sequence digest differs')
    if not (receipt['trajectory_prospective_pass'] and receipt['all_step_prospective_pass'] and all(r['prospective_step_pass'] for r in rows) and receipt['cumulative_parameters']['pass']):raise ValueError('prospective trajectory did not pass; no DEV gate progression')


def verify_disposable(state,which,receipt,source,source_sha):
    shared=receipt['shared'];expected={**shared,'arm':which}
    if any(state.get(k)!=v for k,v in expected.items()) or state.get('disposable_only') is not True or state.get('not_canonical') is not True:raise ValueError('disposable checkpoint lineage differs')
    if shared['source_checkpoint_sha256']!=source_sha or shared['source_config_sha256']!=config_digest(source['config']) or shared['source_cursor']!=SOURCE_CURSOR or shared['cursor']!=SOURCE_CURSOR+UPDATES or shared['updates']!=UPDATES or shared['source_input_pins']!=source['config']['input_pins'] or shared['source_code_pins']!=BASE_CODE_PINS or shared['gpu_code_pins']!=migration_code_pins() or shared['trajectory_code_pins']!=trajectory_code_pins() or shared['prior_failed_receipt_sha256']!=PRIOR_FAILED_SHA or shared['diagnostic_receipt_sha256']!=DIAGNOSTIC_SHA:raise ValueError('disposable source/config/code evidence differs')
    if which=='cpu':
        if state['config']!=source['config'] or state.get('cuda_rng') is not None:raise ValueError('CPU disposable configuration differs')
    else:
        validate_migration_config(source['config'],state['config'])
        if config_digest(state['config'])!=receipt['candidate_config_sha256'] or state.get('cuda_rng') is None:raise ValueError('CUDA disposable configuration differs')
    if len(state['optimizer']['state'])!=208 or {int(x['step']) for x in state['optimizer']['state'].values()}!={SOURCE_CURSOR+UPDATES}:raise ValueError('disposable Adam state/cursor differs')
    expected_opt=optimizer_copy_for_device(source['optimizer'])['param_groups'][0];expected_opt['lr']=paper_lr(SOURCE_CURSOR+UPDATES-1,math.ceil(source['config']['train_segments_per_epoch']/source['config']['actual_batch']))
    exact_tree_equal(expected_opt,state['optimizer']['param_groups'][0],'disposable optimizer numerical configuration')
    if state['model'].keys()!=source['model'].keys() or any(v.dtype!=source['model'][k].dtype or v.shape!=source['model'][k].shape or (v.is_floating_point() and not torch.isfinite(v).all()) for k,v in state['model'].items()):raise ValueError('disposable model geometry or finite check failed')


@torch.no_grad()
def validate_with_scene_capture(model,dataset,batch_size,speech_backend):
    """Call original validate unchanged and capture its existing metrics per scene.

    Process-local hooks preserve original batch boundaries and model forward. Role
    metrics are called exactly once, existing speech scoring remains per-channel
    in identical order; per-example loss merely adds inspection detail.
    """
    orig_metrics=original.metrics;orig_loss=original.waveform_loss;orig_speech=original.speech_scores
    scene_rows={i:{'role':{},'waveform_loss_sum':0.,'examples':0,'speech_scores':{'pesq':[],'stoi':[]},'speech_counts':{'silent_reference_channels':0,'pesq_unavailable_channels':0,'stoi_unavailable_channels':0}} for i in range(len(dataset.scenes))};cursors={'metrics':0,'loss':0,'speech':0};per_scene=len(dataset)//len(dataset.scenes);assert per_scene*len(dataset.scenes)==len(dataset)
    def loss_hook(est,stems):
        result=orig_loss(est,stems)
        for j in range(len(stems)):
            ix=(cursors['loss']+j)//per_scene;row=scene_rows[ix];e=Estimates(*(getattr(est,k)[j:j+1] for k in ('speech','music','sfx','non_speech')));v,_=orig_loss(e,stems[j:j+1]);row['waveform_loss_sum']+=float(v);row['examples']+=1
        cursors['loss']+=len(stems);return result
    def metrics_hook(x,y,mix):
        vals,masks=orig_metrics(x,y,mix)
        for j in range(len(x)):
            ix=(cursors['metrics']+j)//per_scene;row=scene_rows[ix]
            for k,v in vals.items():
                t,n=row['role'].setdefault(k,(torch.zeros(3,dtype=torch.float64),torch.zeros(3,dtype=torch.float64)));t+=v[j].masked_fill(~masks[k][j],0);n+=masks[k][j]
        cursors['metrics']+=len(x);return vals,masks
    def speech_hook(estimate,reference,backend):
        # Original speech_scores already treats each channel separately. Calling
        # it per example preserves exact ordering and arithmetic, while exposing
        # per-example supported score lists without a second model inference.
        whole={'pesq':[],'stoi':[],'silent_reference_channels':0,'pesq_unavailable_channels':0,'stoi_unavailable_channels':0}
        for j in range(len(estimate)):
            v=orig_speech(estimate[j:j+1],reference[j:j+1],backend);ix=(cursors['speech']+j)//per_scene;row=scene_rows[ix]
            for k in ('pesq','stoi'):whole[k].extend(v[k]);row['speech_scores'][k].extend(v[k])
            for k in row['speech_counts']:whole[k]+=v[k];row['speech_counts'][k]+=v[k]
        cursors['speech']+=len(estimate);return whole
    original.metrics=metrics_hook;original.waveform_loss=loss_hook;original.speech_scores=speech_hook
    try:full=original.validate(model,dataset,batch_size,speech_backend)
    finally:original.metrics=orig_metrics;original.waveform_loss=orig_loss;original.speech_scores=orig_speech
    if any(v!=len(dataset) for v in cursors.values()):raise ValueError('incomplete actual per-scene inspection capture')
    per=[]
    for i,row in scene_rows.items():
        if row['examples']!=per_scene:raise ValueError('scene segment coverage differs')
        per.append({'scene':dataset.scenes[i]['scene'],'segments':row['examples'],'waveform_loss':row['waveform_loss_sum']/row['examples'],'role_metrics':{k:[float(t[j]/n[j]) if n[j]>0 else None for j in range(3)] for k,(t,n) in row['role'].items()},'role_metric_support':{k:n.tolist() for k,(t,n) in row['role'].items()},'speech_perceptual':{'status':'computed','score':{k:sum(v)/len(v) if v else None for k,v in row['speech_scores'].items()},'scored_channels':{k:len(v) for k,v in row['speech_scores'].items()},**row['speech_counts']}})
    if sum(r['segments'] for r in per)!=full['segments'] or len(per)!=full['scenes']:raise ValueError('per-scene/aggregate coverage differs')
    return full,per


def compare_dev(cpu,gpu,cpu_scenes,gpu_scenes):
    limits=DEV_LIMITS;checks={};details={}
    if cpu['segments']!=gpu['segments'] or cpu['scenes']!=gpu['scenes']:raise ValueError('DEV geometry differs')
    checks['aggregate_support_exact']=cpu['role_metric_support']==gpu['role_metric_support'] and cpu['itd_undefined_including_silent']==gpu['itd_undefined_including_silent']
    def difference(a,b,limit):
        if a is None or b is None:return {'cpu':a,'cuda':b,'absolute_difference':None,'limit':limit,'pass':a is None and b is None}
        if not all(math.isfinite(float(x)) for x in (a,b)):raise ValueError('nonfinite DEV metric')
        d=abs(a-b);return {'cpu':a,'cuda':b,'absolute_difference':d,'limit':limit,'pass':d<=limit}
    details['waveform_loss']=difference(cpu['waveform_loss'],gpu['waveform_loss'],max(limits['waveform_loss_abs_floor'],limits['waveform_loss_relative']*abs(cpu['waveform_loss'])));checks['waveform_loss']=details['waveform_loss']['pass']
    keys=('sdr','si_sdr','si_sdr_i','ild_absolute_error_db','itd_absolute_error_us','icc_absolute_error')
    for group in ('role_metrics','scene_macro_role_metrics'):
        details[group]={k:[difference(a,b,limits[k]) for a,b in zip(cpu[group][k],gpu[group][k])] for k in keys}
        checks[group]=all(v['pass'] for key in details[group].values() for v in key)
    cs=cpu['speech_perceptual'];gs=gpu['speech_perceptual'];checks['speech_support_exact']=cs['status']==gs['status']=='computed' and cs['scored_channels']==gs['scored_channels'] and all(cs[k]==gs[k] for k in ('silent_reference_channels','pesq_unavailable_channels','stoi_unavailable_channels'))
    details['speech_perceptual']={k:difference(cs['score'][k],gs['score'][k],limits[k]) for k in ('pesq','stoi')};checks['speech_perceptual']=all(x['pass'] for x in details['speech_perceptual'].values()) and all(cs['scored_channels'][k]>0 and gs['scored_channels'][k]>0 for k in ('pesq','stoi'))
    paired=[];same_support=True
    if [r['scene'] for r in cpu_scenes]!=[r['scene'] for r in gpu_scenes]:raise ValueError('DEV per-scene order differs')
    for a,b in zip(cpu_scenes,gpu_scenes):
        sp=a['speech_perceptual'];sg=b['speech_perceptual'];support=a['role_metric_support']==b['role_metric_support'] and sp['scored_channels']==sg['scored_channels'] and all(sp[k]==sg[k] for k in ('silent_reference_channels','pesq_unavailable_channels','stoi_unavailable_channels'));same_support&=support
        paired.append({'scene':a['scene'],'supports_identical':support,'waveform_loss':difference(a['waveform_loss'],b['waveform_loss'],max(limits['waveform_loss_abs_floor'],limits['waveform_loss_relative']*abs(a['waveform_loss']))),'role_metrics':{k:[difference(x,y,limits[k]) for x,y in zip(a['role_metrics'][k],b['role_metrics'][k])] for k in keys},'speech_perceptual':{k:difference(sp['score'][k],sg['score'][k],limits[k]) for k in ('pesq','stoi')}})
    checks['per_scene_support_exact']=same_support
    # Per-scene deviations exposed for independent review; preregistered equivalence margins apply to aggregate weighted+macro metrics, not a newly invented each-scene gate.
    return {'pass':all(checks.values()),'checks':checks,'aggregate_differences':details,'per_scene_paired_inspection':paired,'per_scene_policy':'inspect all differences and supports; aggregate weighted/macro margins preregistered; no hidden per-scene metric threshold added'}


def main():
    args=parse();started=time.monotonic();verify_base_code();old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=validate_cpu_source(old,args.source_sha256)
    if old['cursor']!=SOURCE_CURSOR or sha(args.trajectory_receipt)!=args.trajectory_receipt_sha256:raise ValueError('exact canonical source/trajectory receipt required')
    receipt=json.loads(args.trajectory_receipt.read_text());c=read_checkpoint(args.cpu_final,args.cpu_final_sha256);g=read_checkpoint(args.cuda_final,args.cuda_final_sha256)
    if receipt['final_checkpoints']['cpu']['sha256']!=args.cpu_final_sha256 or receipt['final_checkpoints']['cuda']['sha256']!=args.cuda_final_sha256:raise ValueError('disposable checkpoint SHA not bound to trajectory receipt')
    verify_disposable(c,'cpu',receipt,old,args.source_sha256);verify_disposable(g,'cuda',receipt,old,args.source_sha256)
    if str(torch.__version__)!=cfg['versions']['torch']:raise ValueError('original CPU Torch validation version required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train,dev,backend=restore_inputs(cfg,args,require_speech_metrics=True);verify_sequence(receipt,old,train);del train
    model=LiteCASSK8();names=[k for k,_ in model.named_parameters()];cum=cumulative_comparison(old['model'],c['model'],g['model'],names)
    saved=receipt['cumulative_parameters']
    if cum['pass']!=saved['pass'] or cum['relative_limit']!=saved['relative_limit'] or any(not math.isclose(v,saved['stages'][stage][k],rel_tol=1e-9,abs_tol=1e-12) for stage,row in cum['stages'].items() for k,v in row.items()):raise ValueError('cumulative parameter comparison differs from trajectory receipt')
    results={}
    for which,state in [('cpu',c),('cuda',g)]:
        model.load_state_dict(state['model'],strict=True);exact_tree_equal(state['model'],model.state_dict());full,per=validate_with_scene_capture(model,dev,cfg['actual_batch'],backend);exact_tree_equal(state['model'],model.state_dict());results[which]={'metrics':full,'scenes':per}
    equiv=compare_dev(results['cpu']['metrics'],results['cuda']['metrics'],results['cpu']['scenes'],results['cuda']['scenes'])
    r={'scope':'actual complete paired DEV evaluation on same unchanged CPU pipeline; no optimizer instantiated, no test, no production/migration authorized','source_checkpoint_sha256':args.source_sha256,'source_cursor':SOURCE_CURSOR,'disposable_final_cursor':SOURCE_CURSOR+UPDATES,'trajectory_receipt_sha256':args.trajectory_receipt_sha256,'cpu_final_sha256':args.cpu_final_sha256,'cuda_final_sha256':args.cuda_final_sha256,'trajectory_code_pins':trajectory_code_pins(),'source_code_pins':BASE_CODE_PINS,'source_config_sha256':config_digest(cfg),'original_metric_configuration':cfg['speech_perceptual_metrics'],'limits':DEV_LIMITS,'metrics':results,'equivalence':equiv,'prospective_trajectory_and_dev_pass':receipt['trajectory_prospective_pass'] and equiv['pass'],'original_strict_gate_reclassified':False,'canonical_migration_authorized':False,'test_sealed':True,'total_wall_seconds':time.monotonic()-started}
    with args.output_receipt.open('x',encoding='utf-8') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({'receipt_sha256':sha(args.output_receipt),'prospective_trajectory_and_dev_pass':r['prospective_trajectory_and_dev_pass'],'checks':equiv['checks'],'canonical_migration_authorized':False},indent=2));return 0 if r['prospective_trajectory_and_dev_pass'] else 2
if __name__=='__main__':raise SystemExit(main())
