"""Frozen original N1 isolated DX/FX development pilot, digital renderer only.

No N2, music, test media, model updates or physical/device qualification. Use
exact 0dB cases, real left context and full deterministic WOLA.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tempfile

import numpy as np
import torch

from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from poc4_renderer_diagnostic import hash_json, summarize
from subband import Head
from train_dnr_prototype import exact_bytes, unique_json
from train_n1_gain_diversity import (bank_from_selection, canonical, exact_source_hash,
                                      reviewed_selection, select_crop)
from train_preliminary import actual_renderer, families, renderer_identity



def verify_completed_lineage(run,result,state,checkpoint_sha256):
    """Validate a completed isolated pilot or exact-parent fork receipt.
    Renderer still uses the exact base source/selection and model tensors;
    a fork additionally binds its distinct optimizer lineage and final state.
    """
    if (result.get('config')!=run or result.get('checkpoint_sha256')!=checkpoint_sha256
            or state.get('config')!=run or state.get('cursor')!=run.get('updates')):
        raise ValueError('Incomplete or mismatched isolated checkpoint/receipt')
    if run.get('schema')=='HB-N1-GAIN-DIAGNOSTIC-1':
        if (run.get('arm') not in ('native','matched') or type(run.get('updates')) is not int
                or run['updates']<1 or 'fork_source_sha256' in run or 'global_step' in state):
            raise ValueError('Invalid legacy isolated pilot lineage')
        return False
    if run.get('schema')=='HB-N1-NATURAL-PROJECTION-FORK-1':
        from train_n1_projection_fork import (PARENT_SHA,CENSUS_SHA,
            projection_source_sha256,WEIGHTS,TELEMETRY_CADENCE,telemetry_step)
        from train_n1_waveform_fork import fork_source_sha256
        if (run.get('arm') not in ('ordinary','projected')
                or run.get('projection_source_sha256')!=projection_source_sha256()
                or run.get('parent_fork_source_sha256')!=fork_source_sha256()
                or run.get('parent_checkpoint_sha256')!=PARENT_SHA
                or run.get('census_sha256')!=CENSUS_SHA
                or run.get('weight_decision',{}).get('weights')!=WEIGHTS
                or run.get('telemetry_cadence')!=TELEMETRY_CADENCE
                or run.get('parent_global_step')!=560 or run.get('updates')!=160
                or state.get('global_step')!=720 or run.get('natural_fx_overrides')!=34
                or result.get('natural_override_count')!=34
                or result.get('training_draw_counts')!={'dx':320,'fx':300,'mx':20}):
            raise ValueError('Invalid or incomplete natural projection fork lineage')
        evaluations=state.get('evaluations',[])
        snapshots=result.get('evaluated_checkpoint_sha256',{})
        history=state.get('history',[])
        matched=[row['step'] for row in history if telemetry_step({'step':row['step'],'batch':row['cases']})]
        if (result.get('matched_telemetry_local_steps')!=matched
                or any((row.get('projection') is not None)!=(run['arm']=='projected' or row['step'] in matched)
                    for row in history)
                or [(v.get('step'),v.get('global_step')) for v in evaluations]!=[(80,640),(160,720)]
                or set(snapshots)!={'80','160'} or snapshots['160']!=checkpoint_sha256
                or result.get('final')!=evaluations[-1].get('evaluations')
                or result.get('interim')!=evaluations[:-1]
                or len(state.get('history',[]))!=160
                or sum('natural_override' in c for row in state['history'] for c in row['cases'])!=34):
            raise ValueError('Natural projection final evaluated receipt mismatch')
        return True
    from train_n1_waveform_fork import SCHEMA,PARENT_STEPS,FORK_STEPS,fork_source_sha256
    if (run.get('schema')!=SCHEMA or run.get('arm') not in ('control','waveform-pcm')
            or run.get('fork_source_sha256')!=fork_source_sha256()
            or run.get('parent_global_step')!=PARENT_STEPS or run.get('updates')!=FORK_STEPS
            or state.get('global_step')!=PARENT_STEPS+FORK_STEPS):
        raise ValueError('Invalid or incomplete exact-parent fork lineage')
    evaluations=state.get('evaluations',[])
    snapshots=result.get('evaluated_checkpoint_sha256',{})
    if ([(v.get('step'),v.get('global_step')) for v in evaluations]!=[(80,480),(160,560)]
            or set(snapshots)!={'80','160'} or snapshots['160']!=checkpoint_sha256
            or result.get('final')!=evaluations[-1].get('evaluations')
            or result.get('interim')!=evaluations[:-1]):
        raise ValueError('Fork final evaluated checkpoint receipt mismatch')
    return True


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','selection','run-folder','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--checkpoint-sha256',required=True)
    p.add_argument('--dotnet',required=True)
    p.add_argument('--threads',type=int,default=2)
    a=p.parse_args()
    if a.output.exists() or not 1<=a.threads<=2:
        raise ValueError('Fresh output; at most two CPU threads')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    run=unique_json(exact_bytes(a.run_folder/'run.json'))
    manifest=exact_bytes(a.manifest,expected_sha=run['manifest_sha256'])
    selection=exact_bytes(a.selection,expected_sha=run['selection_sha256'])
    selected,receipt=reviewed_selection(manifest,selection)
    if (unique_json(exact_bytes(a.run_folder/'selection_receipt.json'))!=receipt
            or run['source_sha256']!=exact_source_hash()):
        raise ValueError('Exact pilot source/selection receipt mismatch')
    plan_raw=exact_bytes(a.run_folder/'plan.json',expected_sha=run['plan_sha256'])
    plan=unique_json(plan_raw)
    result_raw=exact_bytes(a.run_folder/'result.json')
    result=unique_json(result_raw)
    if result['config']!=run or result['checkpoint_sha256']!=a.checkpoint_sha256:
        raise ValueError('Earlier completed pilot receipt mismatch')
    data=exact_bytes(a.run_folder/'current.pt',expected_sha=a.checkpoint_sha256,cap=128*1024**2)
    state=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
    if verify_completed_lineage(run,result,state,a.checkpoint_sha256):
        # The immutable final evaluation snapshot must be the exact current
        # completed checkpoint, as attested by the fork result receipt.
        exact_bytes(a.run_folder/f'evaluated-local160-global{state["global_step"]}.pt',
                    expected_sha=a.checkpoint_sha256,cap=128*1024**2)
    if run.get('schema')=='HB-N1-NATURAL-PROJECTION-FORK-1':
        from n1_mask_attribution import CENSUS_V1_SHA
        census=unique_json(exact_bytes(a.run_folder/'census_binding.json'))
        if census!={'sha256':run['census_sha256'],'producer_sha256':CENSUS_V1_SHA}:
            raise ValueError('Natural projection census binding receipt mismatch')
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered').eval()
    expected=head.state_dict()
    observed=state['model']
    if (set(expected)!=set(observed) or any(observed[k].shape!=expected[k].shape
             or observed[k].dtype!=expected[k].dtype or not torch.isfinite(observed[k]).all()
             for k in expected)):
        raise ValueError('Invalid frozen model tensors')
    head.load_state_dict(observed,strict=True)
    snapshot=hashlib.sha256(canonical({k:hashlib.sha256(v.detach().cpu().numpy().tobytes()).hexdigest()
                                      for k,v in head.state_dict().items()})).hexdigest()
    prior_decoded=unique_json(exact_bytes(a.run_folder/'decoded_receipts.json',
                                         expected_sha=run['selected_decode_sha256']))
    # Only original selected validation DX and FX, no other role/split read.
    bank,decode_receipts=bank_from_selection(a.root,{('val',role):selected['val',role] for role in ('dx','fx')})
    if decode_receipts!={id_:prior_decoded[id_] for id_ in bank}:
        raise ValueError('Earlier pilot DX/FX decoded source mismatch')
    old_cases=[r for r in result['final']['val']['rows']
               if r['role'] in ('dx','fx') and r['mode']=='native_0dB']
    prior_cases={r['id']:r for r in old_cases}
    cases=[r for role in ('dx','fx') for r in plan['diagnostics']['val/'+role]]
    if len(prior_cases)!=len(old_cases) or set(prior_cases)!={r['id'] for r in cases}:
        raise ValueError('Frozen validation case identity mismatch')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1])).get('Strength')!=.35:
        raise ValueError('Expected the predeclared reference strength 0.35')
    pin=renderer_identity(renderer)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='hb-n1-digital-private-') as private,torch.inference_mode():
        for index,case in enumerate(cases):
            row,samples=bank[case['id']]
            wave,meta=select_crop(row,samples,case['crop_seed'])
            prior=prior_cases[case['id']]
            if (any(prior[k]!=v for k,v in case.items()) or prior['gain']!=1.
                    or any(prior[k]!=v for k,v in meta.items())):
                raise ValueError('Exact previous 0dB case mismatch')
            # SoloStage(n1) returns dialogue, actual residual, zero. Treat only
            # residual as FX in this isolated DX/FX diagnostic, never in a
            # deployed route or for a mixture containing music.
            separated=full_sequence(SoloStage(head,'n1').eval(),torch.from_numpy(wave[None]))[0].numpy()
            candidate=np.zeros_like(separated);candidate[2]=separated[1]
            target=np.zeros_like(separated);target[0 if case['role']=='dx' else 2]=wave
            x=candidate[2]
            good=bool(np.isfinite(x).all() and (x>=-1).all() and (x<=32767/32768).all())
            if not good:
                oracle=np.zeros_like(candidate);oracle[2]=target[2]
                metrics=actual_renderer(oracle,target,wave,Path(private),index,renderer)
                metrics={k:v for k,v in metrics.items() if not k.startswith('candidate_')}
            else:
                metrics=actual_renderer(candidate,target,wave,Path(private),index,renderer)
            rejection=None
            if not good:
                rejection={'reason':'nonfinite or signed PCM16 overrange; no candidate digital render or clipping',
                    'input_peak':float(np.abs(wave).max()),
                    'output_min':float(x.min()) if np.isfinite(x).all() else None,
                    'output_max':float(x.max()) if np.isfinite(x).all() else None,
                    'nonfinite':int((~np.isfinite(x)).sum()),
                    'samples_over_pcm16':int(((x< -1)|(x>32767/32768)).sum()),
                    'routed_samples_over_pcm16':int(((x[:,:14400]< -1)|(x[:,:14400]>32767/32768)).sum())}
            rows.append({'stage':'isolated','index':index,'active':[case['role']],
                         'sources':[{'families':families(row)}],
                         'case_sha256':hash_json(case|meta),'candidate_valid':good,
                         'candidate_rejection':rejection,
                         'renderer':metrics})
            print(f'{run["arm"]} {case["role"]}:{index} candidate_valid={good}',flush=True)
    if renderer_identity(renderer)!=pin or hashlib.sha256(canonical({k:hashlib.sha256(v.detach().cpu().numpy().tobytes()).hexdigest()
            for k,v in head.state_dict().items()})).hexdigest()!=snapshot:
        raise ValueError('Frozen model or renderer changed')
    summary={role:summarize([r for r in rows if r['active']==[role]]) for role in ('dx','fx')}
    out={'scope':'isolated N1 0dB DX/FX actual deterministic renderer; not N2, mixed or representative POC',
         'arm':run['arm'],'checkpoint_sha256':a.checkpoint_sha256,
         'manifest_sha256':run['manifest_sha256'],'selection_sha256':run['selection_sha256'],
         'plan_sha256':run['plan_sha256'],'earlier_result_sha256':hashlib.sha256(result_raw).hexdigest(),
         'renderer_identity':pin,'strength':.35,'scored_blocks_per_case':40,
         'decoded_validation_dx_fx_sources':len(bank),'test_files_accessed':0,
         'direction_limit':'matched mono; no stereo directional qualification',
         'summary':summary,'rows':[{k:v for k,v in r.items() if k!='sources'} for r in rows]}
    with a.output.open('x') as f:
        json.dump(out,f,indent=2,allow_nan=False);f.write('\n')


if __name__=='__main__':
    main()
