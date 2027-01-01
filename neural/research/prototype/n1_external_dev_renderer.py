"""External metadata-frozen paired development diagnostic, only after BOTH completed models.
No sealed waveform access until strictly verified final candidate states. No training,
retuning, claim of representative DnR, true stereo, or physical qualification.
"""
import argparse,hashlib,json,tempfile,re
from pathlib import Path
import numpy as np
import torch
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,model_hash,ROLES
from train_preliminary import decode,families,renderer_identity
from train_n1_mixture_fork import (parent_artifacts,verify_mixture_lineage,realized_case,
    real_crop,aligned_pair,source_hash)
from n1_mixture_renderer import oracle_case,candidate_case,summarize_mixed
from poc4_renderer_diagnostic import hash_json

PANEL_SHA='b27a94ae5576a2d47d3f0473448db25272b9ebe045984b7171f50e4a9814401e'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','selection','parent-folder','census','preflight','external-root','external-panel',
                'isolated-folder','mixed-folder','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+key,type=Path,required=True)
    for key in ('parent-checkpoint-sha256','census-sha256','preflight-sha256','isolated-checkpoint-sha256','mixed-checkpoint-sha256','dotnet'):
        p.add_argument('--'+key,required=True)
    a=p.parse_args();a.threads=4
    if a.output.exists() or any(a.output.resolve().is_relative_to(f.resolve()) for f in (a.parent_folder,a.isolated_folder,a.mixed_folder)):
        raise ValueError('Fresh external output required')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    _,selected,_,prior,_,plan,head,_,binding=parent_artifacts(a)
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if pf.get('binding')!=binding or hashlib.sha256(canonical(pf['realized'])).hexdigest()!=pf['realized_sha256']:
        raise ValueError('Exact preflight mismatch')
    models={'parent':head.eval()};hashes={'parent':a.parent_checkpoint_sha256}
    for arm,folder,sha in [('isolated',a.isolated_folder,a.isolated_checkpoint_sha256),('mixed',a.mixed_folder,a.mixed_checkpoint_sha256)]:
        run,verified_plan,realized,h=verify_mixture_lineage(folder,sha)
        if (run.get('arm')!=arm or any(run.get(k)!=v for k,v in binding.items())
                or run.get('preflight_sha256')!=a.preflight_sha256 or verified_plan!=plan or realized!=pf['realized']):
            raise ValueError('Candidate did not complete same frozen corrective trial')
        models[arm]=h;hashes[arm]=sha
    pin_models={name:model_hash(h) for name,h in models.items()}
    panel=unique_json(exact_bytes(a.external_panel,expected_sha=PANEL_SHA))
    if panel.get('schema')!='HB-EXTERNAL-DEV-METADATA-ONLY-1' or len(panel['pairs'])!=8:
        raise ValueError('Unexpected external metadata-only panel')
    seen=set();rows=panel['sources']
    prior_rows=unique_json(exact_bytes(a.manifest,expected_sha=binding['manifest_sha256']))['sources']
    known={r['sha256'] for r in prior_rows};norm=lambda f:re.sub(r'[^a-z0-9]','',f.rsplit(':',1)[-1].casefold())
    prior_family={f for r in prior_rows for f in families(r)};prior_tails={norm(f) for f in prior_family}
    pairs=panel['pairs'];used={c[k]['id'] for c in pairs for k in ('primary','donor')};by={r['id']:r for r in rows}
    if (len(used)!=16 or len(rows)!=17 or len(by)!=17 or len(pairs)!=8 or {x['pair'] for x in pairs}!=set(range(8))
            or panel['reserve_fx'] in used or set(by)!=used|{panel['reserve_fx']} or by[panel['reserve_fx']]['role']!='fx'):
        raise ValueError('External panel family/split mismatch')
    for spec in pairs:
        if (spec.get('ratios_db')!=[0,-10,-20,-30] or by[spec['primary']['id']]['role']!='dx' or by[spec['donor']['id']]['role']!='fx'
                or spec['primary'].get('role')!='dx' or spec['donor'].get('role')!='fx'):
            raise ValueError('Incorrect external frozen pair role or ratio mapping')
    for r in rows:
        if (r['split']!='val' or r['family'] in seen or r['sha256'] in known or r['family'] in prior_family
                or norm(r['family']) in prior_tails or not norm(r['family'])):raise ValueError('Panel leakage or duplicate')
        seen.add(r['family'])
    bank={};decoded={};seen_pcm={v['decoded_sha256'] for v in prior.values()}
    # Only selected 16, not backup candidate; no waveform access before both completed fork checks.
    for r in rows:
        if r['id'] not in used:continue
        wave,meta=decode(a.external_root,r)
        if meta['decoded_sha256'] in seen_pcm:raise ValueError('External decoded duplicate with prior corpus')
        seen_pcm.add(meta['decoded_sha256']);bank[r['id']]=(r,wave);decoded[r['id']]=meta
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1])).get('Strength')!=.35:raise ValueError('Expected same renderer reference strength')
    pin_renderer=renderer_identity(renderer);frozen=[];failures=[]
    # Input-only geometry realization before any model scoring. If no feasible
    # pair is found, retain explicit missing stratum; never swap after scoring.
    for spec in pairs:
        a0,b0=spec['primary'],spec['donor'];used_donors={r:set() for r in ROLES}
        try:
            case,_=realized_case(bank,{**a0,'slot':spec['pair'],'donors':[b0],'ratio_db':0,
                         'requested_shift_samples':spec['requested_shift_samples']},used_donors,cache={},step='external')
            d,dm=real_crop(bank,a0,forced_start=case['primary_pcm']['start'])
            f,fm=real_crop(bank,b0,forced_start=case['donor_pcm']['start'])
            complete_pair=[]
            for ratio in spec['ratios_db']:
                target,info=aligned_pair(d,f,ratio,dm,fm)
                m={'pair':spec['pair'],'ratio_db':ratio,'actual_ratio_db':info['actual_ratio_db'],
                    'index':len(frozen)+len(complete_pair),'target_sha256':hashlib.sha256(target.tobytes()).hexdigest(),
                    'sources':[{'families':families(bank[id][0])} for id in (a0['id'],b0['id'])]}
                complete_pair.append({'meta':m,'target':target,'input_geometry':{'primary_pcm':dm,'donor_pcm':fm,'ratio':info}})
            frozen.extend(complete_pair)
        except ValueError as e:
            failures.append({'pair':spec['pair'],'reason':str(e),'reference_trials_missing':4})
    if len(frozen)+4*len(failures)!=32:raise ValueError('Incomplete frozen panel or partial ratio failure')
    if not frozen:raise ValueError('No external input-feasible pair; no model conclusion')
    oracle=[];results={name:[] for name in models}
    with tempfile.TemporaryDirectory(prefix='hb-external-paired-render-') as folder:
        # Full clean-informed oracle before any model scoring; failure stops scoring.
        for c in frozen:
            d,f=c['target'];x=c['target'].sum(0);out=oracle_case(head,x,d,f,renderer,Path(folder),verify_legacy=(not oracle))
            oracle.append({'case_sha256':hash_json(c['meta']),**out})
        for name,h in models.items():
            for c in frozen:
                d,f=c['target'];results[name].append(candidate_case(h,c['target'].sum(0),d,f,c['meta'],renderer,Path(folder)))
                print(name,len(results[name]),len(frozen),flush=True)
    if any(model_hash(h)!=pin_models[n] for n,h in models.items()) or renderer_identity(renderer)!=pin_renderer:
        raise ValueError('Frozen model/renderer changed')
    out={'scope':panel['scope'],'preflight_sha256':a.preflight_sha256,'external_panel_sha256':PANEL_SHA,
         'evaluator_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'mixture_source_sha256':source_hash(),
         'checkpoint_hashes':hashes,'renderer_identity':pin_renderer,'planned_pairs':8,'planned_cases':32,
         'input_feasible_cases':len(frozen),'missing_input_pairs':failures,'source_decoded_receipts':decoded,
         'frozen_input_geometry':[{'case_sha256':hash_json(c['meta']),'meta':c['meta'],'input_geometry':c['input_geometry']} for c in frozen],
         'oracle':oracle,'summaries':{n:{'all':summarize_mixed(rows),'by_ratio':{str(db):summarize_mixed([r for r in rows if r['ratio_db']==db]) for db in (-30,-20,-10,0)}} for n,rows in results.items()},'results':results}
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False);f.write('\n')


if __name__=='__main__':main()
