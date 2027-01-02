"""Diagnostic-only same-cloud DEV evaluation of an actual FAILED 25-step trajectory.
The qualifying evaluator is unchanged; no failure is reclassified as a pass.
"""
from __future__ import annotations
import json,math,time,re
from pathlib import Path
from dataclasses import asdict
from gpu_migration import *
from device_trajectory import UPDATES,SOURCE_CURSOR,DEV_LIMITS,trajectory_code_pins,trajectory_step_checks,cumulative_comparison
from device_trajectory_dev import parse,verify_disposable,validate_with_scene_capture,compare_dev
from train_cuda import verify_batch_schedule
from data import SEGMENTS_PER_SCENE,SEGMENT_SAMPLES,segment_starts,spatial_params

SOURCE_SHA='97b70d83d8935ec48712b602274402b13f49547df0237a03db0fc75afd753d7b'
FIRST_BATCH_SHA='a8e7f8a3634328d21db0798c241a834e9f6871bc00c478f02298c91d40147e0a'
FIRST_NPZ_SHA='7433e000c5b1a218977acdd395d8db2959169360aa96e1c39c769e94440f66f4'

def verify_failed_sequence(r,old,train):
    cfg=old['config'];rows=r['all_rows']
    if len(rows)!=UPDATES or r.get('test_sealed') is not True or r.get('canonical_migration_authorized') is not False or r.get('dev_equivalence_limits')!=DEV_LIMITS or r.get('cpu_default_vs_scalar_exact') is not True or r.get('cuda_first_repeat_exact') is not True or r.get('trajectory_prospective_pass') is not False:
        raise ValueError('requires actual complete failed trajectory; qualifying evaluator is separate')
    for i,row in enumerate(rows):
        original=row['original_strict_result'];identity=row['batch'];cursor=old['cursor']+i
        if not verify_batch_schedule({**original,'batch':identity},cfg,cursor) or original.get('step')!=cursor+1 or original.get('pass')!=all(original['checks'].values()) or any(not re.fullmatch('[a-f0-9]{64}',identity[k]) for k in ('mix_sha256','stems_sha256')):
            raise ValueError('trajectory step identity/schedule mismatch')
        segments=[]
        for index in identity['indices']:
            j,k=divmod(index,SEGMENTS_PER_SCENE);scene=train.scenes[j];start=segment_starts('train',scene['scene'],identity['epoch'],cfg['seed'])[k]
            segments.append({'index':index,'scene':scene['scene'],'segment_index':k,'start_sample':start,'end_sample':start+SEGMENT_SAMPLES,'source_role_files':{q:scene['files'][q] for q in ('speech','music','sfx')},'spatial_params':[asdict(q) for q in spatial_params('train',scene['scene'],identity['epoch'],cfg['seed'])]})
        if segments!=identity['source_segments']:raise ValueError('trajectory actual metadata/role source identity differed')
        checks=trajectory_step_checks(original)
        if checks!=row['prospective_checks'] or all(checks.values())!=row['prospective_step_pass'] or original['pass']!=row['original_strict_pass']:
            raise ValueError('prospective step evidence inconsistent')
        lim=PARITY_LIMITS
        gradient=all(v['rel_l2']<=lim['gradient_rel_l2'] and v['cosine']>=lim['gradient_cosine_min'] for v in original['gradients'].values())
        delta=all(v['rel_l2']<=lim['update_rel_l2'] and v['absmax']<=max(lim['update_abs_floor'],lim['update_lr_fraction']*original['lr']) for v in original['parameter_updates'].values())
        if original['checks'].get('gradients')!=gradient or original['checks'].get('updates')!=delta:
            raise ValueError('original strict evidence reclassified')
    if config_digest([x['batch'] for x in rows])!=r['shared']['batch_sequence_sha256']:raise ValueError('sequence digest differs')
    all_steps=all(x['prospective_step_pass'] for x in rows);all_original=all(x['original_strict_pass'] for x in rows)
    if r.get('all_step_prospective_pass') is not all_steps or r.get('all_original_strict_pass') is not all_original or r.get('trajectory_prospective_pass') is not (all_steps and r['cumulative_parameters']['pass']):
        raise ValueError('trajectory aggregate failure ledger differs')
    return {'steps':len(rows),'original_strict_failed_steps':[x['original_strict_result']['step'] for x in rows if not x['original_strict_pass']],'prospective_failed_steps':[x['original_strict_result']['step'] for x in rows if not x['prospective_step_pass']],'cumulative_pass':r['cumulative_parameters']['pass'],'trajectory_prospective_pass':False,'all_original_strict_pass':all_original}

def verify_cumulative(saved,actual):
    if actual['pass'] is not saved['pass'] or actual['relative_limit']!=saved['relative_limit'] or set(saved['stages'])!=set(actual['stages']) or any(set(saved['stages'][s])!=set(row) or any(not math.isclose(v,saved['stages'][s][k],rel_tol=1e-9,abs_tol=1e-12) for k,v in row.items()) for s,row in actual['stages'].items()):
        raise ValueError('cumulative parameter comparison differs')

def diagnostic_receipt(args,cfg,results,equiv,ledger,seconds):
    return {'scope':'diagnostic-only actual complete paired DEV evaluation of failed trajectory; original gates remain FAILED; no optimizer, held test, production or migration authorized','diagnostic_only':True,'source_checkpoint_sha256':args.source_sha256,'source_cursor':SOURCE_CURSOR,'disposable_final_cursor':SOURCE_CURSOR+UPDATES,'trajectory_receipt_sha256':args.trajectory_receipt_sha256,'cpu_final_sha256':args.cpu_final_sha256,'cuda_final_sha256':args.cuda_final_sha256,'trajectory_code_pins':trajectory_code_pins(),'diagnostic_evaluator_sha256':sha(Path(__file__)),'source_code_pins':BASE_CODE_PINS,'source_config_sha256':config_digest(cfg),'original_metric_configuration':cfg['speech_perceptual_metrics'],'limits':DEV_LIMITS,'metrics':results,'equivalence':equiv,'diagnostic_dev_margins_met':equiv['pass'],'failure_ledger':ledger,'prospective_trajectory_and_dev_pass':False,'original_strict_gate_reclassified':False,'canonical_migration_authorized':False,'test_sealed':True,'total_wall_seconds':seconds}

def main():
    args=parse();started=time.monotonic();verify_base_code()
    if args.source_sha256!=SOURCE_SHA or args.output_receipt.exists():raise ValueError('exact authorized original source1100 and new output only')
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=validate_cpu_source(old,args.source_sha256)
    if old['cursor']!=SOURCE_CURSOR or sha(args.trajectory_receipt)!=args.trajectory_receipt_sha256:raise ValueError('exact canonical source/trajectory receipt required')
    r=json.loads(args.trajectory_receipt.read_text())
    if r.get('trajectory_prospective_pass') is not False or r.get('canonical_migration_authorized') is not False:raise ValueError('only failed disposable trajectory allowed')
    prep=r['input_preprocessing']
    if prep.get('pass') is not True or prep.get('limits')!=PREPROCESS_LIMITS or prep.get('cloud_reference_sha256')!=FIRST_BATCH_SHA or prep.get('cloud_npz_sha256')!=FIRST_NPZ_SHA:raise ValueError('native first input lineage differs')
    c=read_checkpoint(args.cpu_final,args.cpu_final_sha256);g=read_checkpoint(args.cuda_final,args.cuda_final_sha256)
    if r['final_checkpoints']['cpu']['sha256']!=args.cpu_final_sha256 or r['final_checkpoints']['cuda']['sha256']!=args.cuda_final_sha256:raise ValueError('disposable checkpoint SHA not bound to trajectory receipt')
    verify_disposable(c,'cpu',r,old,args.source_sha256);verify_disposable(g,'cuda',r,old,args.source_sha256)
    if r['shared'].get('model_optimizer_source_immutable') is not True or str(torch.__version__)!=cfg['versions']['torch']:raise ValueError('source immutability or original CPU Torch validation version differs')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train,dev,backend=restore_inputs(cfg,args,require_speech_metrics=True);ledger=verify_failed_sequence(r,old,train);del train
    model=LiteCASSK8();names=[k for k,_ in model.named_parameters()]
    verify_cumulative(r['cumulative_parameters'],cumulative_comparison(old['model'],c['model'],g['model'],names))
    results={}
    for which,state in [('cpu',c),('cuda',g)]:
        model.load_state_dict(state['model'],strict=True);exact_tree_equal(state['model'],model.state_dict())
        full,per=validate_with_scene_capture(model,dev,cfg['actual_batch'],backend)
        exact_tree_equal(state['model'],model.state_dict());results[which]={'metrics':full,'scenes':per}
    equiv=compare_dev(results['cpu']['metrics'],results['cuda']['metrics'],results['cpu']['scenes'],results['cuda']['scenes'])
    for p,digest in ((args.source_checkpoint,args.source_sha256),(args.trajectory_receipt,args.trajectory_receipt_sha256),(args.cpu_final,args.cpu_final_sha256),(args.cuda_final,args.cuda_final_sha256)):
        if sha(p)!=digest:raise ValueError('source or disposable evidence changed on disk')
    output=diagnostic_receipt(args,cfg,results,equiv,ledger,time.monotonic()-started)
    with args.output_receipt.open('x',encoding='utf-8') as f:json.dump(output,f,indent=2,allow_nan=False);f.write('\n')
    args.output_receipt.chmod(0o600)
    print(json.dumps({'receipt_sha256':sha(args.output_receipt),'diagnostic_only':True,'diagnostic_dev_margins_met':equiv['pass'],'checks':equiv['checks'],'prospective_trajectory_and_dev_pass':False,'canonical_migration_authorized':False},indent=2))
    return 0 # Diagnostic completed, not qualification.

if __name__=='__main__':raise SystemExit(main())
