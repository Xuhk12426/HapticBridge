"""Frozen POC4 validation-only actual deterministic renderer comparison.

Run with the independently verified original POC4 Python source snapshot on
sys.path before this research harness. No model updates or final test media.
The existing actual_renderer() is used unchanged at the same Universal 0.35
strength, with real left context and 5 ms scored blocks. Private PCM lives
only in actual_renderer's temporary directory. No product or physical I/O.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import torch

from poc4_residual_diagnostic import (actual_and_clean, connected_groups,
                                      decode_validation, measure,
                                      model_hash, prepare_panel)
from stream_model import load_stream_model
from train_preliminary import actual_renderer, mixture, renderer_identity
from train_dnr_prototype import exact_bytes, unique_json


def hash_json(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False,
                                      separators=(',',':')).encode()).hexdigest()


def case_metrics(model, x, target, meta, prior, renderer, private_folder):
    x, target, actual, clean, gain = actual_and_clean(model,x,target)
    if meta != prior['case_transform'] or gain != prior['common_gain']:
        raise ValueError('Frozen case/source transform mismatch')
    # Verify the actual effect branch remains aligned with the earlier
    # independent acoustic receipt, not a newly selected easier case.
    current = measure(actual[2], target[2], x)
    expected = prior['metrics']['n2_actual_fx']
    for key,value in current['all'].items():
        other=expected['all'][key]
        if value is None or other is None:
            if value is not other:
                raise ValueError('Frozen acoustic metric denominator mismatch')
        elif not math.isclose(value,other,rel_tol=1e-5,abs_tol=1e-9):
            raise ValueError('Frozen acoustic metric mismatch: '+key)

    # Do not normalize, clip or boost candidate waveform to force renderer
    # acceptance. If invalid, score baseline and clean via the oracle, but
    # explicitly discard all candidate fields and mark the row invalid.
    candidate = actual[2]
    finite = bool(np.isfinite(candidate).all())
    overrange = not finite or bool((candidate < -1).any() or (candidate > 32767/32768).any())
    if overrange:
        clean_only = np.zeros_like(actual)
        clean_only[2] = target[2]
        metrics = actual_renderer(clean_only,target,x,private_folder,prior['index'],renderer)
        metrics = {k:v for k,v in metrics.items() if not k.startswith('candidate_')}
    else:
        metrics = actual_renderer(actual,target,x,private_folder,prior['index'],renderer)
    return {'stage':prior['stage'],'index':prior['index'],'active':meta['active'],
            'sources':meta['sources'],'case_sha256':hash_json(meta),'common_gain':gain,
            'candidate_valid':not overrange,
            'candidate_rejected_reason':('nonfinite or PCM16 overrange; no candidate digital render'
                                        if overrange else None),
            'renderer':metrics}


def mean_present(values):
    values=[v for v in values if v is not None]
    return float(np.mean(values)) if values else None


def ratio(n,d):
    return n/d if d>0 else None


def summarize(rows):
    groups=connected_groups(rows)
    valid=[r for r in rows if r['candidate_valid']]
    output={'cases':len(rows),'declared_family_components':len(groups),
            'candidate_valid_cases':len(valid),'invalid_candidate_cases':len(rows)-len(valid),
            'clean_energy':sum(r['renderer']['clean_energy'] for r in rows),
            'clean_active_blocks':sum(r['renderer']['clean_threshold_active_blocks'] for r in rows),
            'quiet_clean_active_blocks':sum(r['renderer']['quiet_clean_active_blocks'] for r in rows),
            'clean_silent_cases':sum(r['renderer']['clean_energy']==0 for r in rows)}
    for arm in ('candidate','baseline'):
        subset=valid if arm=='candidate' else rows
        summed=lambda field: sum(r['renderer'][field] for r in subset)
        components=[]
        for group in groups:
            selected=[rows[i]['renderer'] for i in group
                      if arm=='baseline' or rows[i]['candidate_valid']]
            if not selected:
                continue
            components.append({
                'strict':mean_present([ratio(m[arm+'_strict_retained_active_blocks'],
                                     m['clean_threshold_active_blocks']) for m in selected]),
                'quiet':mean_present([ratio(m[arm+'_strict_retained_quiet_blocks'],
                                     m['quiet_clean_active_blocks']) for m in selected]),
                'visible_onset':mean_present([ratio(m[arm+'_onset_within_5ms'],
                                     m['visible_onsets']) for m in selected]),
                'energy':mean_present([ratio(m[arm+'_energy'],m['clean_energy']) for m in selected]),
            })
        silent=[r['renderer'] for r in subset if r['renderer']['clean_energy']==0]
        m={'valid_scored_cases':len(subset),
            'clean_active_blocks_scored':summed('clean_threshold_active_blocks'),
            'strict_retained_active_blocks':summed(arm+'_strict_retained_active_blocks'),
            'quiet_clean_active_blocks_scored':summed('quiet_clean_active_blocks'),
            'strict_retained_quiet_blocks':summed(arm+'_strict_retained_quiet_blocks'),
            'total_output_energy':summed(arm+'_energy'),
            'total_clean_energy_scored':summed('clean_energy'),
            'quiet_output_energy':summed(arm+'_quiet_energy'),
            'quiet_clean_energy':summed('quiet_clean_energy'),
            'visible_onsets':summed('visible_onsets'),
            'onsets_within_5ms':summed(arm+'_onset_within_5ms'),
            'clean_silent_cases_scored':len(silent),
            'clean_silent_cases_with_output':sum(v[arm+'_energy']>0 for v in silent),
            'clean_silent_total_unwanted_energy':sum(v[arm+'_energy'] for v in silent),
            'clean_silent_baseline_zero_candidate_positive_cases':
                sum(v['baseline_energy']==0 and v.get('candidate_energy',0)>0 for v in silent)
                if arm=='candidate' else None}
        for key,field in [('family_macro_strict_retention','strict'),
                          ('family_macro_quiet_retention','quiet'),
                          ('family_macro_onset_within_5ms','visible_onset'),
                          ('family_macro_output_clean_energy_ratio','energy')]:
            m[key]=mean_present([v[field] for v in components])
            m[key+'_components']=sum(v[field] is not None for v in components)
        # Include every clean-active reference in the all-case lower bound.
        # An invalid candidate was NOT rendered; credit no retained block,
        # without inventing a digital waveform or counting it as silence.
        for name,den_field,num_suffix in (
                ('strict','clean_threshold_active_blocks','strict_retained_active_blocks'),
                ('quiet','quiet_clean_active_blocks','strict_retained_quiet_blocks')):
            num_field=arm+'_'+num_suffix
            den=sum(r['renderer'][den_field] for r in rows)
            num=sum(r['renderer'][num_field] for r in subset)
            family_values=[]
            for group in groups:
                values=[]
                for i in group:
                    row=rows[i]
                    r=row['renderer']
                    retained=r[num_field] if arm=='baseline' or row['candidate_valid'] else 0
                    if r[den_field]>0:
                        values.append(retained/r[den_field])
                if values:
                    family_values.append(float(np.mean(values)))
            m['all_case_'+name+'_reference_blocks']=den
            m['all_case_'+name+'_retained_blocks']=num
            m['all_case_'+name+'_retention_lower_bound']=ratio(num,den)
            m['all_case_family_macro_'+name+'_retention_lower_bound']=mean_present(family_values)
            m['all_case_family_macro_'+name+'_components']=len(family_values)
        output[arm]=m
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','run-folder','prior-residual','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--checkpoint-sha256',required=True)
    p.add_argument('--variant',choices=('poc4-baseline','poc4-multiscale'),required=True)
    p.add_argument('--dotnet',required=True)
    p.add_argument('--threads',type=int,default=2)
    args=p.parse_args()
    if args.output.exists() or not 1<=args.threads<=2:
        raise ValueError('Fresh output and at most two CPU threads required')
    torch.set_num_threads(args.threads);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    run=unique_json(exact_bytes(args.run_folder/'run.json'))
    prior_raw=exact_bytes(args.prior_residual)
    prior=unique_json(prior_raw)
    manifest_raw=exact_bytes(args.manifest)
    panel_raw=exact_bytes(args.run_folder/'training_panel.json')
    buckets=prepare_panel(manifest_raw,panel_raw,run)
    if (prior['checkpoint_sha256']!=args.checkpoint_sha256
            or prior['manifest_sha256']!=run['manifest_sha256']
            or prior['training_panel_sha256']!=run['training_panel_sha256']
            or prior['seed']!=run['seed']+1):
        raise ValueError('Earlier frozen development receipt mismatch')
    model,digest=load_stream_model(args.run_folder,args.variant,args.checkpoint_sha256,expected_run=run)
    before=model_hash(model)
    if before!=prior['model_sha256']:
        raise ValueError('Earlier model hash mismatch')
    bank,decode_receipts=decode_validation(args.root,buckets)
    if decode_receipts!=prior['decoded_validation_sources']:
        raise ValueError('Earlier validation source decode mismatch')
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    if unique_json(exact_bytes(renderer[1])).get('Strength')!=.35:
        raise ValueError('Expected the predeclared reference strength 0.35')
    pin=renderer_identity(renderer)
    specs=[('isolated',i,False) for i in range(18)]+[('pairs',i,True) for i in range(12)]
    if [(r['stage'],r['index']) for r in prior['rows']]!=[(s,i) for s,i,_ in specs]:
        raise ValueError('Earlier frozen case order mismatch')
    rows=[]
    with tempfile.TemporaryDirectory(prefix='hb-poc4-digital-private-') as private:
        for (stage,index,comparable),ref in zip(specs,prior['rows']):
            x,target,meta=mixture(bank,'val',stage,index,prior['seed'],replay=False,
                                 channel_mode='matched_mono',quiet_design=False,comparable=comparable)
            row=case_metrics(model,x,target,meta,ref,renderer,Path(private))
            rows.append(row)
            print(f'{args.variant} {stage}:{index} candidate_valid={row["candidate_valid"]}',flush=True)
    if renderer_identity(renderer)!=pin or model_hash(model)!=before:
        raise ValueError('Renderer or model changed')
    role_patterns=sorted({'+'.join(r['active']) for r in rows})
    summary={key:summarize([r for r in rows if '+'.join(r['active'])==key]) for key in role_patterns}
    # Source alias names and source metadata stay in the private input
    # artifact. Publish only numeric results and frozen case hashes.
    sanitized=[{k:v for k,v in r.items() if k!='sources'} for r in rows]
    result={'scope':'actual deterministic Universal renderer, validation-only; no POC GO',
            'checkpoint_sha256':digest,'manifest_sha256':run['manifest_sha256'],
            'training_panel_sha256':run['training_panel_sha256'],'model_sha256':before,
            'prior_residual_sha256':hashlib.sha256(prior_raw).hexdigest(),
            'renderer_identity':pin,'strength':.35,'scored_blocks_per_case':40,
            'decoded_val_sources':len(decode_receipts),'test_files_accessed':0,
            'family_limit':'Declared aliases connected components; repeated cases not independent',
            'direction_limit':'Matched mono cases, no stereo direction qualification',
            'unwanted_limit':'Clean-silent entire-case output energy; mixed inactive-frame energy not measured',
            'rows':sanitized,'summary':summary}
    with args.output.open('x') as f:
        json.dump(result,f,indent=2,allow_nan=False);f.write('\n')


if __name__=='__main__':
    main()
