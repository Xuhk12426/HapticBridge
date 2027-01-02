"""Read-only exact canonical CPU1320/1650 controls for GPU1650 DEV renderer.

Reuse unchanged faithful evaluator window, actual renderer and numeric metrics.
No optimizer, model update, held-test decode, enhancement or qualification.
"""
from __future__ import annotations
import argparse,json,tempfile,time
from pathlib import Path
import numpy as np
import torch
from gpu_migration import *
from train import atomic_json
import train_cuda_learner as learner
import train_cuda_remote as remote
import litecass_dev_renderer as original

CPU_SHA={1320:'0c2e136971d1916e4520145be9c1de51985ebc2dac1a462820f2e85a36f878a6',1650:'dd06b692ae8eecc94b2e5b9233f6dde3e611bbc54bda079d92caef544ba039a7'}
GPU_RECEIPT_SHA='8b3842d655430c16b97e1d01931a7096bb3c391e84865b7d397bff28c95ac43f'
ORIGINAL_SHA='e6f0c7035510a08a640db8ae9f0dca84c2819ebf4eaff44cfe821f17f6234d5c'
RENDERER_PIN={'dll':'738d18e8bc5240162ec46ba8b682a540a912e99e5f5bc6a434c41552a03c3b5a','core':'ae941fe19eec9de35d5c5bcdf7f5c4dade5428f93d86dcf282b36a649c4baa59','profile':'dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672'}


def authorize_source(cursor,digest):
    if type(cursor) is not int or CPU_SHA.get(cursor)!=digest:
        raise ValueError('only exact canonical CPU1320 or CPU1650 control authorized')


def check_reference_row(row,gpu):
    for key in ('index','scene','segment','segment_start_sample','source_role_files','sources','window_start','score_start','score_end','real_right_suffix','reference_valid','acoustic_support'):
        if row[key]!=gpu[key]:raise ValueError('fixed DEV reference differs: '+key)
    for key in ('mix','targets'):
        if row['segment_hashes'][key]!=gpu['segment_hashes'][key] or row['window_hashes'][key]!=gpu['window_hashes'][key]:raise ValueError('exact input waveform reference differs: '+key)
    for key in ('mixed_baseline','clean_sfx'):
        if row['pcm_issues'][key]!=gpu['pcm_issues'][key]:raise ValueError('reference PCM eligibility differs: '+key)
    for key in ('renderer','nuisance'):
        r=row[key];g=gpu[key]
        if r is None or g is None:
            if r is not g:raise ValueError('reference render availability differs')
        elif {k:v for k,v in r.items() if not k.startswith('candidate_')}!={k:v for k,v in g.items() if not k.startswith('candidate_')}:
            raise ValueError('unchanged clean/baseline digital metrics differ')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected-cursor',type=int,choices=(1320,1650),required=True)
    for k in ('authorization','source-checkpoint','root-flac','manifest','netflix-metadata','hf-metadata','review-evidence','renderer-dll','renderer-profile','gpu-renderer-receipt','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('authorization-sha256','source-sha256','dotnet'):p.add_argument('--'+k,required=True)
    args=p.parse_args()
    if args.output.exists() or sha(Path(original.__file__))!=ORIGINAL_SHA:raise ValueError('new private output and unchanged original evaluator required')
    authorize_source(args.expected_cursor,args.source_sha256)
    verify_base_code();original.pin_renderer_code();learner.authorization(args)
    old=read_checkpoint(args.source_checkpoint,args.source_sha256);cfg=validate_cpu_source(old,args.source_sha256);learner.previous.require_finite_state(old)
    if old['cursor']!=args.expected_cursor or old['pending_validation'] or old['validation'][-1]['update']!=args.expected_cursor or str(torch.__version__)!=cfg['versions']['torch'] or torch.version.cuda is not None:
        raise ValueError('exact validated canonical original CPU runtime/source required')
    remote.check_metric_receipt(old['validation'][-1]['metrics'],cfg)
    g=learner.previous.exact_json(args.gpu_renderer_receipt,GPU_RECEIPT_SHA)
    if g.get('cursor')!=1650 or g.get('authorization_sha256')!=args.authorization_sha256 or g.get('evaluator_sha256')!=ORIGINAL_SHA or g.get('renderer_identity')!=RENDERER_PIN or g.get('source_input_pins')!=cfg['input_pins'] or g.get('source_code_pins')!=cfg['code_pins'] or g.get('test_sealed') is not True or len(g['rows'])!=132:
        raise ValueError('exact prior GPU1650 renderer reference evidence differs')
    fixed={'score_start':original.SCORE_START,'context':original.CONTEXT,'score':original.SCORE,'right_suffix':original.RIGHT,'hop':original.HOP}
    if g.get('fixed_window')!=fixed or g.get('renderer_code_pins')!=original.RENDERER_CODE_PINS:raise ValueError('original fixed scoring geometry/code differs')
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    if original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN or json.loads(renderer[1].read_text()).get('Strength')!=.35:raise ValueError('exact same real renderer identity required')
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    train,dev,_=restore_inputs(cfg,args,require_speech_metrics=False);del train
    if dev.split!='val' or len(dev.scenes)!=12 or len(dev)!=132 or original.data.SEGMENTS_PER_SCENE!=11:raise ValueError('exact original full DEV geometry required')
    model=LiteCASSK8();model.load_state_dict(old['model'],strict=True);model.eval();exact_tree_equal(old['model'],model.state_dict())
    rows=[];began=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='hb-litecass-cpu-comparator-private-') as folder,torch.inference_mode():
        for mix,stems in torch.utils.data.DataLoader(dev,batch_size=cfg['actual_batch'],shuffle=False,num_workers=0,generator=torch.Generator().manual_seed(20270101)):
            verify_batch(mix,stems);est=model(mix)
            for j in range(len(mix)):
                ix=len(rows);si,k=divmod(ix,11);scene=dev.scenes[si];start=original.data.segment_starts('val',scene['scene'],0,cfg['seed'])[k]
                x=mix[j].numpy();t=stems[j].numpy();f=est.sfx[j].numpy()
                measured=original.measure_case(x,t,f,renderer,Path(folder),ix)
                row={'stage':'original LiteCASS frozen DEV fixed center','index':ix,'scene':scene['scene'],'segment':k,'segment_start_sample':start,'source_role_files':{r:scene['files'][r] for r in ('speech','music','sfx')},'segment_hashes':{'mix':original.tensor_hash(x),'targets':original.tensor_hash(t),'actual_sfx':original.tensor_hash(f)},'sources':[{'families':original.scene_families(scene)}],**measured}
                check_reference_row(row,g['rows'][ix]);rows.append(row)
            if len(rows)%22==0:print(f'CPU{args.expected_cursor} actual DEV renderer {len(rows)}/132 fixed windows',flush=True)
    if len(rows)!=132 or sha(args.source_checkpoint)!=args.source_sha256 or original.original_renderer.renderer_identity(renderer)!=RENDERER_PIN or sha(args.gpu_renderer_receipt)!=GPU_RECEIPT_SHA:
        raise ValueError('original source, renderer or matched input evidence changed')
    exact_tree_equal(old['model'],model.state_dict())
    report={'scope':f'canonical CPU{args.expected_cursor} matched fixed-window real DEV renderer comparator; no full-grid or production qualification','checkpoint_sha256':args.source_sha256,'cursor':args.expected_cursor,'authorization_sha256':args.authorization_sha256,'gpu1650_renderer_receipt_sha256':GPU_RECEIPT_SHA,'matched_input_and_clean_baseline_metrics_exact':True,'source_input_pins':cfg['input_pins'],'source_code_pins':cfg['code_pins'],'renderer_identity':RENDERER_PIN,'renderer_code_pins':original.RENDERER_CODE_PINS,'evaluator_sha256':ORIGINAL_SHA,'comparator_wrapper_sha256':sha(Path(__file__)),'profile_strength':.35,'planned_scenes':12,'planned_segments':132,'fixed_window':fixed,'summary':original.summarize_cases(rows),'scene_summaries':{s['scene']:original.summarize_cases([r for r in rows if r['scene']==s['scene']]) for s in dev.scenes},'rows':rows,'test_sealed':True,'optimizer_instantiated':False,'canonical_adoption_authorized':False,'limitations':g['limitations'],'seconds':time.monotonic()-began}
    atomic_json(args.output,report)
    print(json.dumps({'receipt_sha256':sha(args.output),'cursor':args.expected_cursor,'summary':report['summary'],'matched_input_and_clean_baseline_metrics_exact':True,'canonical_adoption_authorized':False},indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
