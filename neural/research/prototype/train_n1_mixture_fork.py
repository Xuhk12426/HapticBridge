"""Exact ordinary720 isolated-vs-supervised DX+FX exposure pilot. No production/test.
Source-only plan, train-only realized acoustic preflight, then bounded fixed runs.
Historical train diagnostic families are excluded only from this corrective run.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

import numpy as np
import torch
from torch.nn import functional as F
from causal_separator import FRAME,HOP,_analyse,_window,full_sequence
from n1_n2_poc import SoloStage
from subband import Head
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import (
    CONTEXT,SCORE,SPAN,ROLES,MIN_RMS,SCORE_START,SCORE_STOP,bank_from_selection,
    build_plan,canonical,crop_case,digest,evaluate,exact_source_hash,family_groups,
    model_hash,reviewed_selection,select_crop,seeded)
from train_n1_waveform_fork import (PCM_MIN,PCM_MAX,PCM_TOP_K,check_optimizer,
    restore_fork,fork_payload,snapshot_receipts)
from train_n1_projection_fork import projection_source_sha256
from n1_gain_renderer_diagnostic import verify_completed_lineage
from n1_mask_attribution import (audit_census,source_census,CENSUS_V1_SHA,
    PARENT_SHA as CENSUS_PARENT_SHA,candidate_starts,rolling_max_at)
from train_preliminary import rms

SCHEMA='HB-N1-DIRECT-MIXTURE-FORK-1'
PARENT_SHA='71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8'
CENSUS_SHA='cd84b9bb77ac635ddc456f1dfbae5bbf47b19d7b702936ec95fcb97307d4a143'
PARENT_STEPS=720; UPDATES=320; MILESTONES=(80,160,320)
RATIOS=(0,-10,-20,-30); SHIFT_SAMPLES=(0,-2400,-1200,-480,480,1200,2400)
BLOCK=240; DONOR_LIMIT=12; CROP_FALLBACK_LIMIT=8; PRIMARY_FALLBACK_LIMIT=4
WEIGHTS={'spectral':1.,'waveform':1.,'pcm':20.}


def source_hash():
    root=Path(__file__).resolve().parent
    # Existing projection hash pins its unchanged transitive source chain.
    return digest(canonical({'script':digest((root/'train_n1_mixture_fork.py').read_bytes()),
                             'parent_projection_source':projection_source_sha256()}))


def holdout(census,seed):
    """Six DX and six FX unique families, input-only strata, no model data."""
    ref={r['id']:r['score_rms'] for r in census['reference_features'] if r['gain_db']==0}
    dx=sorted([r for r in census['census'] if r['role']=='dx'],key=lambda r:(ref[r['id']],r['id']))
    strata={f'dx-level-{i}':list(a) for i,a in enumerate(np.array_split(np.array(dx,dtype=object),3))}
    fx=[r for r in census['census'] if r['role']=='fx']
    strata.update({'fx-near-high':[r for r in fx if r['selected_is_high']],
        'fx-near-other':[r for r in fx if r['selected_is_near'] and not r['selected_is_high']],
        'fx-subrail':[r for r in fx if not r['selected_is_near']]})
    chosen=[]
    for label,rows in strata.items():
        if len(rows)<2:raise ValueError('Insufficient input-only holdout stratum')
        # For subrail FX and level thirds, use both low and high reference level
        # within each stratum; seeded ordering only breaks exact level ties.
        rows=sorted(rows,key=lambda r:(ref[r['id']],seeded(seed,'holdout/'+r['id'])))
        for r in (rows[0],rows[-1]):
            chosen.append({'id':r['id'],'role':r['role'],'component':r['component'],'stratum':label,
                'reference_rms':ref[r['id']],'natural_crest_db':r['crest_db']})
    if len(chosen)!=12 or len({x['component'] for x in chosen})!=12:
        raise ValueError('Holdout must be distinct family components')
    return chosen


def partition(selected,excluded):
    excluded_ids={v['id'] for v in excluded}; excluded_components={v['component'] for v in excluded}
    train={};diagnostic={}
    for role in ROLES:
        rr=selected['train',role];train['train',role]=[];diagnostic['train',role]=[]
        for group in family_groups(rr):
            target=diagnostic if group[0]['id'] in excluded_components else train
            target['train',role].extend(group)
    if {r['id'] for rows in diagnostic.values() for r in rows}!=excluded_ids:
        raise ValueError('Historical holdout family exclusion mismatch')
    return train,diagnostic


def source_plan(selected,parent_plan,census,seed):
    panel=holdout(census,seed);base,diag=partition(selected,panel)
    filtered={**base,**{k:v for k,v in selected.items() if k[0]=='val'}}
    ordinary=build_plan(filtered,UPDATES,seed)
    natural={r['component']:r for r in census['census'] if r['role']=='fx' and r['selected_is_near']
             and r['id'] not in {v['id'] for v in panel}}
    # Prefer native isolated replay of every remaining eligible near-rail FX
    # family; never reserve a MX mixture or change fixed 40/180 mixed budget.
    replay={r['step'] for r in ordinary['updates'] if any(c['role']=='mx' for c in r['batch'])}
    phase=lambda n:0 if n<=80 else 1
    caps={0:40,1:60}
    for component in sorted(natural):
        opportunities=[r['step'] for r in ordinary['updates'] if any(c['component']==component for c in r['batch'])]
        if not opportunities:raise ValueError('No near-rail replay family opportunity')
        if any(i in replay for i in opportunities):continue
        eligible=[i for i in opportunities if sum(phase(s)==phase(i) for s in replay)<caps[phase(i)]]
        if not eligible:raise ValueError('Natural replay cannot fit fixed isolated quota')
        replay.add(eligible[0])
    for ph,limit in caps.items():
        options=[r['step'] for r in ordinary['updates'] if phase(r['step'])==ph and r['step'] not in replay]
        options.sort(key=lambda n:seeded(seed,f'isolated-reserve/{n}'))
        replay.update(options[:limit-sum(phase(s)==ph for s in replay)])
    if sum(i<=80 for i in replay)!=40 or sum(i>80 for i in replay)!=60:
        raise ValueError('Exact phase exposure schedule failed')
    touched=set();updates=[];mixed_count=0
    for item in ordinary['updates']:
        step=item['step'];mixed=step not in replay;batch=[]
        used={r:{x['component'] for x in item['batch'] if x['role']==r} for r in ROLES}
        for slot,case in enumerate(item['batch']):
            c=dict(case);c['slot']=slot
            if not mixed and c['role']=='fx' and c['component'] in natural and c['component'] not in touched:
                n=natural[c['component']];touched.add(c['component'])
                c['gain_db']=0;c['natural']={k:n[k] for k in ('start','cap','score_peak','score_rms','crest_db')}
            if mixed:
                if c['role'] not in ('dx','fx'):raise ValueError('Mixed MX would change target class')
                role='fx' if c['role']=='dx' else 'dx'
                # Stable distinct donor family per slot; bounded alternate list
                # is input-only, no model-based choice or repeated donor in batch.
                choices=[g for g in family_groups(base['train',role]) if g[0]['id'] not in used[role]]
                choices.sort(key=lambda g:seeded(seed,f'donor/{step}/{slot}/{g[0]["id"]}'))
                candidates=[]
                for g in choices[:DONOR_LIMIT]:
                    row=g[0];candidates.append({'id':row['id'],'role':role,'component':g[0]['id'],
                        'crop_seed':seeded(seed,f'donor-crop/{step}/{slot}/{row["id"]}'),
                        'gain_db':(-12,-6,0)[(step+slot)%3]})
                if not candidates:raise ValueError('No independent donor available')
                c['donors']=candidates;c['ratio_db']=RATIOS[(mixed_count+slot)%len(RATIOS)]
                c['requested_shift_samples']=SHIFT_SAMPLES[(mixed_count+slot)%len(SHIFT_SAMPLES)]
                # Only first choices reserve here; actual chosen donors later
                # checked within realized update, bounded next candidate if needed.
                used[role].add(candidates[0]['component'])
            batch.append(c)
        updates.append({'step':step,'global_step':PARENT_STEPS+step,'mixed':mixed,'batch':batch})
        if mixed:mixed_count+=1
    if touched!=set(natural) or mixed_count!=220:raise ValueError('Incomplete natural replay or mixed budget')
    # Fixed six diagnostic pair families repeated at four ratios; both frozen
    # arms never train on any of their constituents in this corrective run.
    dx=[r for r in panel if r['role']=='dx'];fx=[r for r in panel if r['role']=='fx']
    diagnostics=[]
    for i,(d,f) in enumerate(zip(dx,fx)):
        diagnostics.append({'pair':i,'primary':{**d,'crop_seed':seeded(seed,'diag/'+d['id']),'gain_db':0},
            'donor':{**f,'crop_seed':seeded(seed,'diag/'+f['id']),'gain_db':0},
            'requested_shift_samples':SHIFT_SAMPLES[i],'ratios_db':list(RATIOS)})
    return {'updates':updates,'corrective_excluded':panel,'mixed_diagnostic_pairs':diagnostics,
        'isolated_regression':{k:v for k,v in parent_plan['diagnostics'].items() if k.startswith('val/')},
        'natural_replay_families':sorted(touched),'seed':seed}


def parent_artifacts(a):
    if a.parent_checkpoint_sha256!=PARENT_SHA or a.census_sha256!=CENSUS_SHA:
        raise ValueError('Exact reviewed ordinary720 and census required')
    parent=a.parent_folder;run=unique_json(exact_bytes(parent/'run.json'))
    if (run.get('schema')!='HB-N1-NATURAL-PROJECTION-FORK-1' or run.get('arm')!='ordinary'
            or run.get('projection_source_sha256')!=projection_source_sha256()
            or run.get('source_sha256')!=exact_source_hash() or run.get('threads')!=a.threads
            or run.get('weight_decision',{}).get('weights')!={'waveform':1.,'pcm':20.}
            or run.get('batch')!=4 or run.get('microbatch')!=2 or run.get('lr')!=.001):
        raise ValueError('Exact parent architecture/optimizer settings mismatch')
    actual={'python':sys.version.split()[0],'torch':str(torch.__version__),'numpy':np.__version__,
            'ffmpeg':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]}
    if actual!=run['runtime']:raise ValueError('Exact runtime mismatch')
    manifest=exact_bytes(a.manifest,expected_sha=run['manifest_sha256'])
    selection=exact_bytes(a.selection,expected_sha=run['selection_sha256'])
    selected,receipt=reviewed_selection(manifest,selection)
    if unique_json(exact_bytes(parent/'selection_receipt.json'))!=receipt:raise ValueError('Selection changed')
    prior=unique_json(exact_bytes(parent/'decoded_receipts.json',expected_sha=run['selected_decode_sha256']))
    old=unique_json(exact_bytes(parent/'plan.json',expected_sha=run['plan_sha256']))
    census=unique_json(exact_bytes(a.census,expected_sha=CENSUS_SHA))
    if run.get('census_sha256')!=CENSUS_SHA:raise ValueError('Exact parent census binding mismatch')
    audit_census(census,{'manifest_sha256':run['manifest_sha256'],'selection_sha256':run['selection_sha256'],
                         'parent_checkpoint_sha256':CENSUS_PARENT_SHA},
                 {k:v for k,v in selected.items() if k[0]=='train'})
    plan=source_plan(selected,old,census,run['seed']+PARENT_STEPS)
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    opt=torch.optim.Adam(head.parameters(),lr=.001)
    cp=restore_fork(parent/'current.pt',PARENT_SHA,head,opt,run)
    result=unique_json(exact_bytes(parent/'result.json'))
    if not verify_completed_lineage(run,result,cp,PARENT_SHA):raise ValueError('Incomplete parent')
    snapshots=unique_json(exact_bytes(parent/'evaluated_receipts.json'))
    if snapshots!=result['evaluated_checkpoint_sha256']:raise ValueError('Parent snapshot receipt changed')
    for local,sha in snapshots.items():
        exact_bytes(parent/f'evaluated-local{int(local):03d}-global{560+int(local):03d}.pt',
                    expected_sha=sha,cap=128*1024**2)
    if unique_json(exact_bytes(parent/'census_binding.json'))!={'sha256':CENSUS_SHA,'producer_sha256':CENSUS_V1_SHA}:
        raise ValueError('Parent census provenance changed')
    binding={'parent_checkpoint_sha256':PARENT_SHA,'parent_config_sha256':digest(canonical(run)),
        'parent_model_sha256':model_hash(head),'parent_global_step':PARENT_STEPS,'updates':UPDATES,
        'parent_plan_sha256':run['plan_sha256'],'source_plan_sha256':digest(canonical(plan)),
        'source_sha256':exact_source_hash(),'mixture_source_sha256':source_hash(),
        'parent_projection_source_sha256':run['projection_source_sha256'],'census_sha256':CENSUS_SHA,
        'manifest_sha256':run['manifest_sha256'],'selection_sha256':run['selection_sha256'],
        'selected_decode_sha256':run['selected_decode_sha256'],'threads':a.threads,'seed':plan['seed']}
    return run,selected,receipt,prior,result,plan,head,opt,binding


def real_crop(bank,c,requested_shift=0,forced_start=None):
    row,samples=bank[c['id']]
    if 'natural' in c:
        info,wave=source_census(row,samples)
        if any(info[k]!=v for k,v in c['natural'].items()):raise ValueError('Natural replay crop changed')
        start=info['start'];cap=info['cap'];offset=0
    else:
        wave,meta=select_crop(row,samples,c['crop_seed']);start=meta['crop_start'];cap=meta['headroom_gain'];offset=0
        if requested_shift or forced_start is not None:
            last=samples.shape[-1]-SPAN;want=min(last,max(0,start+requested_shift))
            valid=row.get('scored_valid_starts')
            if forced_start is not None:
                want=forced_start
                if not 0<=want<=last or (valid is not None and want not in valid):
                    raise ValueError('Forced crop must be a genuine declared/available source window')
            elif valid is not None:
                want=min(valid,key=lambda i:(abs(i-want),i))
            offset=want-start;start=want
            mono=np.repeat(samples[:,start:start+SPAN].mean(axis=0,keepdims=True),2,axis=0)
            cap=min(1.,.95/max(float(np.abs(mono).max()),1e-30));wave=np.asarray(mono*cap,dtype=np.float32)
    # Native eligibility is measured before the scheduled attenuation, not
    # inferred from a later gain-reduced/subaudible waveform.
    levels,active=activity(wave)
    gain=10**(c['gain_db']/20);wave=np.asarray(wave*gain,dtype=np.float32)
    if rms(wave[:,CONTEXT:CONTEXT+SCORE])<=0 or not np.isfinite(wave).all() or np.abs(wave).max()>.950001:
        raise ValueError('Inactive/nonfinite/overrange genuine crop')
    return wave,{'id':c['id'],'role':c['role'],'component':c['component'],'start':start,'headroom_cap':cap,
        'native_gain':gain,'actual_crop_shift_samples':offset,
        'native_active_block_indices':np.flatnonzero(active).tolist(),'native_peak_block_rms':float(levels.max())}


def activity(wave):
    score=wave[:,CONTEXT:CONTEXT+SCORE].astype(np.float64)
    levels=np.sqrt(np.mean(score.reshape(2,-1,BLOCK)**2,axis=(0,2)))
    # Fixed pre-attenuation activity test (not a haptic acceptance rule).
    active=levels>=max(MIN_RMS,.05*float(levels.max()))
    return levels,active


def aligned_pair(primary,donor,ratio,dx_meta=None,fx_meta=None):
    d,f=(primary,donor)
    if dx_meta is None or fx_meta is None:
        _,ad=activity(d);_,af=activity(f)
    else:
        ad=np.zeros(SCORE//BLOCK,dtype=bool);af=ad.copy()
        ad[dx_meta['native_active_block_indices']]=True;af[fx_meta['native_active_block_indices']]=True
    shared=ad&af
    if not shared.any():raise ValueError('No genuine shared active 5ms blocks')
    dscore=d[:,CONTEXT:CONTEXT+SCORE].reshape(2,-1,BLOCK)[:,shared]
    fscore=f[:,CONTEXT:CONTEXT+SCORE].reshape(2,-1,BLOCK)[:,shared]
    dr=rms(dscore);fr=rms(fscore);target=10**(ratio/20)
    dg=min(1.,fr/(target*dr));fg=min(1.,target*dr/fr)
    d=np.asarray(d*dg,dtype=np.float32);f=np.asarray(f*fg,dtype=np.float32)
    peak=max(float(np.abs(d+f).max()),float(np.abs(d).max()),float(np.abs(f).max()))
    common=min(1.,.95/max(peak,1e-30));d=np.asarray(d*common,dtype=np.float32);f=np.asarray(f*common,dtype=np.float32)
    x=d+f;ds=d[:,CONTEXT:CONTEXT+SCORE].reshape(2,-1,BLOCK)[:,shared]
    fs=f[:,CONTEXT:CONTEXT+SCORE].reshape(2,-1,BLOCK)[:,shared]
    actual=20*math.log10(rms(fs)/rms(ds))
    if abs(actual-ratio)>1e-4 or np.abs(x).max()>.950001 or min(dg,fg,common)<=0:
        raise ValueError('Attenuation-only ratio/PCM invariant failed')
    info={'requested_ratio_db':ratio,'actual_ratio_db':actual,'dx_ratio_gain':dg,'fx_ratio_gain':fg,
        'common_cap':common,'dx_active_blocks':int(ad.sum()),'fx_active_blocks':int(af.sum()),
        'shared_active_blocks':int(shared.sum()),'shared_block_indices':np.flatnonzero(shared).tolist(),
        'first_fx_minus_dx_active_samples':int((np.flatnonzero(af)[0]-np.flatnonzero(ad)[0])*BLOCK),
        'dx_shared_rms':rms(ds),'fx_shared_rms':rms(fs),'input_peak':float(np.abs(x).max()),
        # Do not portray arbitrarily tiny eligible native events as useful
        # tactile quiet coverage: record actual post-gain levels separately.
        'fx_shared_blocks_below_minus70dbfs':int((np.sqrt(np.mean(fs.astype(np.float64)**2,axis=(0,2)))<10**(-70/20)).sum()),
        'dx_shared_blocks_below_minus70dbfs':int((np.sqrt(np.mean(ds.astype(np.float64)**2,axis=(0,2)))<10**(-70/20)).sum()),
        'dx_shared_blocks_below_0p001':int((np.sqrt(np.mean(ds.astype(np.float64)**2,axis=(0,2)))<.001).sum())}
    return np.stack((d,f)),info


def geometry(bank,id_,cache):
    """Input-only exact-start activity candidates, computed once per source.

    Cumulative power on genuine PCM gives native 5ms activity at every
    declared start or fixed 128-sample grid + last boundary. The conservative
    numerical tolerance only permits candidate exploration, never acceptance;
    actual float32 crop activity is independently recomputed before use.
    """
    if id_ in cache:return cache[id_]
    row,samples=bank[id_];starts,method=candidate_starts(row,samples)
    mono=samples.mean(0);peak=rolling_max_at(np.abs(mono),starts,SPAN)
    cap=np.minimum(1.,.95/np.maximum(peak,1e-30))
    acc=np.concatenate(([0.],np.cumsum(mono.astype(np.float64)**2)))
    offsets=CONTEXT+np.arange(SCORE//BLOCK)*BLOCK
    masks=[]
    for i in range(0,len(starts),4096):
        pos=starts[i:i+4096,None]+offsets
        energy=np.maximum(0.,(acc[pos+BLOCK]-acc[pos])/BLOCK)
        levels=np.sqrt(energy)*cap[i:i+4096,None]
        threshold=np.maximum(MIN_RMS,.05*levels.max(1,keepdims=True))
        masks.append(levels>=threshold*(1-1e-5))
    out=(starts,np.concatenate(masks),method);cache[id_]=out;return out


def real_alternates(bank,c,original_start,shared_with,cache,limit):
    starts,masks,method=geometry(bank,c['id'],cache)
    if shared_with is None:
        overlap=masks.sum(1)
    else:
        active=np.zeros(SCORE//BLOCK,dtype=bool);active[shared_with]=True
        overlap=(masks&active).sum(1)
    eligible=np.flatnonzero((overlap>0)&(starts!=original_start))
    # Prefer nearest actual requested window and, at equal distance, greater
    # genuine temporal overlap; no model output or labels influence this.
    ordered=eligible[np.lexsort((starts[eligible],-overlap[eligible],np.abs(starts[eligible]-original_start)))]
    choices=[int(starts[i]) for i in ordered[:limit]]
    if shared_with is None and len(ordered)>limit:
        # One strongest-support candidate supplements closest alternatives.
        best=min(eligible,key=lambda i:(-overlap[i],abs(int(starts[i])-original_start),int(starts[i])))
        choices[-1]=int(starts[best])
    return list(dict.fromkeys(choices)),{'method':method,'supported_candidate_starts':int(len(eligible)),
        'searched_candidate_starts':len(starts)}


def match_donor(bank,c,p,pm,used,cache,errors):
    for donor in c['donors']:
        if donor['component'] in used[donor['role']]:continue
        try:q,qm=real_crop(bank,donor,c['requested_shift_samples'])
        except ValueError as exc:
            errors.append({'reason':str(exc),'donor_role':donor['role'],'geometry':'requested crop unavailable'})
            # No artificial padding; use original seeded genuine crop as
            # reference for the bounded alignment search if shift inactive.
            try:q,qm=real_crop(bank,donor)
            except ValueError:continue
        requested=qm['start']
        # Input-only real-start alignment evidence derived from primary support.
        options,geometry_info=real_alternates(bank,donor,requested,pm['native_active_block_indices'],
                                            cache,CROP_FALLBACK_LIMIT)
        for i,forced in enumerate([requested,*options]):
            try:
                if i:q,qm=real_crop(bank,donor,c['requested_shift_samples'],forced_start=forced)
                d,f,dm,fm=(p,q,pm,qm) if c['role']=='dx' else (q,p,qm,pm)
                target,info=aligned_pair(d,f,c['ratio_db'],dm,fm)
            except ValueError as exc:
                errors.append({'reason':str(exc),'donor_role':donor['role'],'requested_or_alternate':i,
                    'native_active_blocks':len(qm['native_active_block_indices']),**geometry_info})
                continue
            used[donor['role']].add(donor['component'])
            return donor,qm,target,info,geometry_info|{'alternate_index':i}
    return None


def realized_case(bank,c,used,cache=None,step=None):
    cache={} if cache is None else cache
    p,pm=real_crop(bank,c)
    if 'donors' not in c:
        target=np.stack((p,np.zeros_like(p))) if c['role']=='dx' else np.stack((np.zeros_like(p),p))
        return {'primary':c,'primary_pcm':pm,'mixed':False,'target_sha256':digest(target.tobytes())},target
    original=pm['start'];errors=[]
    # Only if all independent donor starts fail does primary geometry change;
    # the realized primary waveform/hash is then shared exactly by both arms.
    found=match_donor(bank,c,p,pm,used,cache,errors)
    primary_alternate=0
    if found is None:
        alternatives,_=real_alternates(bank,c,original,None,cache,PRIMARY_FALLBACK_LIMIT)
        for i,forced in enumerate(alternatives,1):
            p,pm=real_crop(bank,c,forced_start=forced)
            found=match_donor(bank,c,p,pm,used,cache,errors)
            if found is not None:primary_alternate=i;break
    if found is None:
        raise ValueError(f'No real aligned donor opportunity at step={step} slot={c["slot"]} '
                         f'primary_role={c["role"]} native_active_blocks={len(pm["native_active_block_indices"])} '
                         f'failures={errors}')
    donor,qm,target,info,geometry_info=found
    return {'primary':{k:v for k,v in c.items() if k!='donors'},'primary_pcm':pm,'donor':donor,
        'donor_pcm':qm,'mixed':True,'pair':info,'attempt_rejections':errors,
        'primary_alternate_index':primary_alternate,'donor_geometry':geometry_info,
        'target_sha256':digest(target.tobytes())},target


def materialize(bank,plan):
    rows=[];cache={}
    for item in plan['updates']:
        used={r:{c['component'] for c in item['batch'] if c['role']==r} for r in ROLES}
        cases=[realized_case(bank,c,used,cache,step=item['step'])[0] for c in item['batch']]
        rows.append({k:v for k,v in item.items() if k!='batch'}|{'batch':cases})
    panel=[]
    for pair in plan['mixed_diagnostic_pairs']:
        c={**pair['primary'],'slot':pair['pair'],'donors':[pair['donor']],
            'ratio_db':0,'requested_shift_samples':pair['requested_shift_samples']}
        case,_=realized_case(bank,c,{r:set() for r in ROLES},cache,step='diagnostic')
        dm,fm=case['primary_pcm'],case['donor_pcm']
        d,_=real_crop(bank,pair['primary'],forced_start=dm['start'])
        f,_=real_crop(bank,pair['donor'],forced_start=fm['start'])
        for ratio in pair['ratios_db']:
            target,info=aligned_pair(d,f,ratio,dm,fm)
            panel.append({'pair':pair['pair'],'primary':pair['primary'],'donor':pair['donor'],
                'primary_pcm':dm,'donor_pcm':fm,'requested_shift_samples':pair['requested_shift_samples'],
                'attempt_rejections':case['attempt_rejections'],'primary_alternate_index':case['primary_alternate_index'],
                'donor_geometry':case['donor_geometry'],'pair_info':info,'target_sha256':digest(target.tobytes())})
    return {'updates':rows,'diagnostic_pairs':panel}


def exposure_summary(realized):
    cases=[c for row in realized['updates'] for c in row['batch']]
    mixed=[c for c in cases if c['mixed']]
    by_role=lambda rows,key:{r:sum(c[key]['role']==r for c in rows) for r in ROLES}
    strata={}
    for ratio in RATIOS:
        v=[c for c in mixed if c['pair']['requested_ratio_db']==ratio]
        strata[str(ratio)]={'cases':len(v),'shared_blocks':sum(c['pair']['shared_active_blocks'] for c in v),
            'nonzero_actual_crop_shift':sum(c['donor_pcm']['actual_crop_shift_samples']!=0 for c in v),
            'different_active_onset_blocks':sum(c['pair']['first_fx_minus_dx_active_samples']!=0 for c in v),
            'role_gain_min':min(min(c['pair']['dx_ratio_gain'],c['pair']['fx_ratio_gain']) for c in v),
            'min_fx_shared_rms':min(c['pair']['fx_shared_rms'] for c in v),
            'fx_shared_blocks_below_minus70dbfs':sum(c['pair']['fx_shared_blocks_below_minus70dbfs'] for c in v),
            'dx_shared_blocks_below_minus70dbfs':sum(c['pair']['dx_shared_blocks_below_minus70dbfs'] for c in v),
            'dx_shared_blocks_below_0p001':sum(c['pair']['dx_shared_blocks_below_0p001'] for c in v),
            'primary_alternate_cases':sum(c['primary_alternate_index']>0 for c in v),
            'donor_alternate_cases':sum(c['donor_geometry']['alternate_index']>0 for c in v)}
    return {'primary_spans':len(cases),'additional_mixed_donor_spans':len(mixed),
        'primary_role_counts':by_role(cases,'primary'),'donor_role_counts':by_role(mixed,'donor'),
        'primary_family_counts':{r:len({c['primary']['component'] for c in cases if c['primary']['role']==r}) for r in ROLES},
        'donor_family_counts':{r:len({c['donor']['component'] for c in mixed if c['donor']['role']==r}) for r in ROLES},
        'mixed_phase1_updates':sum(r['mixed'] for r in realized['updates'][:80]),
        'mixed_phase2_updates':sum(r['mixed'] for r in realized['updates'][80:]),
        'donor_rejected_attempts':sum(len(c['attempt_rejections']) for c in mixed),
        'natural_replay_cases':sum('natural' in c['primary'] for c in cases),
        'strata':strata,
        'diagnostic_pairs':len(realized['diagnostic_pairs']),
        'diagnostic_distinct_family_pair_clusters':len({c['pair'] for c in realized['diagnostic_pairs']})}

def recover_target(bank,case,diagnostic=False):
    p,pm=real_crop(bank,case['primary'],forced_start=None if 'natural' in case['primary'] else case['primary_pcm']['start'])
    if pm!=case['primary_pcm']:raise ValueError('Frozen primary crop changed')
    if diagnostic or case['mixed']:
        shift=case['requested_shift_samples'] if diagnostic else case['primary']['requested_shift_samples']
        q,qm=real_crop(bank,case['donor'],shift,forced_start=case['donor_pcm']['start'])
        if qm!=case['donor_pcm']:raise ValueError('Frozen donor crop changed')
        info=case['pair_info'] if diagnostic else case['pair']
        d,f,dm,fm=(p,q,pm,qm) if case['primary']['role']=='dx' else (q,p,qm,pm)
        target,got=aligned_pair(d,f,info['requested_ratio_db'],dm,fm)
        if got!=info:raise ValueError('Frozen measured mixture evidence changed')
    else:target=np.stack((p,np.zeros_like(p))) if case['primary']['role']=='dx' else np.stack((np.zeros_like(p),p))
    if digest(target.tobytes())!=case['target_sha256']:raise ValueError('Frozen target hash changed')
    return target


def batch_targets(bank,item,arm):
    targets=[]
    for c in item['batch']:
        target=recover_target(bank,c)
        if arm=='isolated' and c['mixed']:
            target[1 if c['primary']['role']=='dx' else 0]=0
        targets.append(target)
    t=torch.from_numpy(np.stack(targets));return t.sum(1),t


def stft(x):
    return _analyse(x.unfold(-1,FRAME,HOP).transpose(1,2),_window(x))


def normalized_role_errors(pred,target,input_energy,axes):
    e=target.abs().square().sum(axes)
    den=torch.where(e>0,e,input_energy[:,None])
    if bool((den<=0).any()):raise ValueError('Inactive input cannot supervise present/absent role')
    return (pred-target).abs().square().sum(axes)/den


def direct_terms(head,x,t):
    z=stft(x);targets=torch.stack([stft(t[:,i]) for i in (0,1)],2)
    est,_=head(z);dx=est[:,:,0];pred=torch.stack((dx,z-dx),2)
    cut=slice(SCORE_START,SCORE_STOP);p=pred[:,cut].transpose(1,2);y=targets[:,cut].transpose(1,2)
    energy=z[:,cut].abs().square().sum((1,2,3))
    spec=normalized_role_errors(p,y,energy,(2,3,4)).mean()
    w=full_sequence(SoloStage(head,'n1'),x)[:,:2]
    score=slice(CONTEXT,CONTEXT+SCORE)
    waveform=normalized_role_errors(w[...,score],t[...,score],
        x[...,score].square().sum((1,2)),(2,3)).mean()
    residual=w[:,1,:,:CONTEXT+SCORE]
    over=(F.relu(residual-PCM_MAX)+F.relu(PCM_MIN-residual)).square().flatten(1)
    safety=(over.amax(1)+over.topk(PCM_TOP_K,dim=1).values.mean(1)+over.mean(1)).mean()
    return spec,waveform,safety


def update(head,opt,x,t):
    head.train();opt.zero_grad(set_to_none=True);tot={k:0. for k in (*WEIGHTS,'total')}
    for i in (0,2):
        v=direct_terms(head,x[i:i+2],t[i:i+2]);loss=v[0]+v[1]+20*v[2]
        if not bool(torch.isfinite(loss)):raise ValueError('Nonfinite direct loss')
        (.5*loss).backward()
        for k,z in zip(WEIGHTS,v):tot[k]+=.5*float(z.detach())
        tot['total']+=.5*float(loss.detach())
    norm=torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True);opt.step()
    return tot,float(norm)


def gradient_probe(head,bank,realized):
    before=model_hash(head);py=random.getstate();rng=torch.get_rng_state().clone();mode=head.training
    params=tuple(head.parameters());records=[];seen=set()
    try:
        head.train()
        for item in realized['updates']:
            for c in item['batch']:
                if not c['mixed'] or c['pair']['requested_ratio_db'] in seen:continue
                ratio=c['pair']['requested_ratio_db'];seen.add(ratio)
                t=torch.from_numpy(recover_target(bank,c)[None]);x=t.sum(1)
                vals=direct_terms(head,x,t);weighted=vals[0]+vals[1]+20*vals[2]
                norms={}
                for i,(name,v) in enumerate(zip((*WEIGHTS,'total'),(*vals,weighted))):
                    gs=torch.autograd.grad(v,params,retain_graph=i<3)
                    norms[name]={'loss':float(v.detach()),'raw_l2':float(torch.sqrt(sum(g.double().square().sum() for g in gs)))}
                    if not all(math.isfinite(q) for q in norms[name].values()):raise ValueError('Nonfinite quiet gradient preflight')
                records.append({'ratio_db':ratio,'step':item['step'],'terms':norms,
                    'would_clip_at_5':norms['total']['raw_l2']>5,
                    'shared_active_blocks':c['pair']['shared_active_blocks']})
            if len(seen)==len(RATIOS):break
    finally:head.train(mode);random.setstate(py);torch.set_rng_state(rng)
    if seen!=set(RATIOS) or model_hash(head)!=before or any(p.grad is not None for p in params):
        raise ValueError('Incomplete or mutating train-only gradient preflight')
    return records


def mixed_metrics(head,bank,panel):
    rows=[]
    with torch.inference_mode():
        head.eval()
        for c in panel:
            target=recover_target(bank,c,diagnostic=True)
            x=torch.from_numpy(target.sum(0)[None]);t=torch.from_numpy(target[None])
            pred=full_sequence(SoloStage(head,'n1'),x)[:,:2]
            score=slice(CONTEXT,CONTEXT+SCORE)
            err=normalized_role_errors(pred[...,score],t[...,score],x[...,score].square().sum((1,2)),(2,3))[0]
            routed=pred[0,1,:,:CONTEXT+SCORE]
            rows.append({'pair':c['pair'],'ratio_db':c['pair_info']['requested_ratio_db'],
                'target_sha256':c['target_sha256'],'dx_error_power_ratio':float(err[0]),
                'fx_error_power_ratio':float(err[1]),'routed_over_pcm16':int(((routed<PCM_MIN)|(routed>PCM_MAX)).sum())})
    return rows


def snapshot(out,step):return out/f'evaluated-local{step:03d}-global{PARENT_STEPS+step:04d}.pt'


def preserve(out,step,sha):
    dest=snapshot(out,step);rc=snapshot_receipts(out)
    if str(step) in rc and rc[str(step)]!=sha:raise ValueError('Evaluated snapshot mismatch')
    if not dest.exists():
        tmp=dest.with_suffix('.partial');shutil.copyfile(out/'current.pt',tmp)
        exact_bytes(tmp,expected_sha=sha,cap=128*1024**2);tmp.replace(dest)
    exact_bytes(dest,expected_sha=sha,cap=128*1024**2);rc[str(step)]=sha
    tmp=out/'evaluated_receipts.json.partial';tmp.write_bytes(canonical(rc));tmp.replace(out/'evaluated_receipts.json')


def verify_snapshots(out,cursor,sha):
    if cursor in MILESTONES:preserve(out,cursor,sha)
    rc=snapshot_receipts(out)
    if set(rc)!={str(s) for s in MILESTONES if s<=cursor}:raise ValueError('Missing evaluated snapshot receipt')
    for step,h in rc.items():exact_bytes(snapshot(out,int(step)),expected_sha=h,cap=128*1024**2)
    return rc


def save(out,payload):
    tmp=out/'current.pt.partial';cur=out/'current.pt'
    torch.save(payload,tmp);tmp.replace(cur);sha=digest(cur.read_bytes())
    if payload['cursor'] in MILESTONES:preserve(out,payload['cursor'],sha)
    return sha


def load_exact_bank(a,selected,prior,train_only=False):
    wanted={k:v for k,v in selected.items() if not train_only or k[0]=='train'}
    bank,decoded=bank_from_selection(a.root,wanted)
    if decoded!={id_:prior[id_] for id_ in bank}:raise ValueError('Exact selected media changed')
    return bank,decoded


def verify_mixture_lineage(folder,checkpoint_sha256):
    """Only completed exact final candidate, no legacy loader weakening."""
    run=unique_json(exact_bytes(folder/'run.json'));result=unique_json(exact_bytes(folder/'result.json'))
    if (run.get('schema')!=SCHEMA or run.get('arm') not in ('isolated','mixed')
        or run.get('mixture_source_sha256')!=source_hash() or run.get('source_sha256')!=exact_source_hash()
        or run.get('parent_projection_source_sha256')!=projection_source_sha256()
        or run.get('parent_checkpoint_sha256')!=PARENT_SHA or run.get('census_sha256')!=CENSUS_SHA
        or run.get('parent_global_step')!=PARENT_STEPS or run.get('updates')!=UPDATES
        or run.get('weights')!=WEIGHTS or run.get('clip_norm')!=5.
        or run.get('evaluated_local_steps')!=list(MILESTONES)
        or result.get('config')!=run or result.get('checkpoint_sha256')!=checkpoint_sha256
        or result.get('mixed_updates')!=(220 if run['arm']=='mixed' else 0)):
        raise ValueError('Invalid completed supervised mixture candidate')
    plan=unique_json(exact_bytes(folder/'plan.json',expected_sha=run['source_plan_sha256']))
    realized=unique_json(exact_bytes(folder/'realized.json',expected_sha=run['realized_sha256']))
    if exposure_summary(realized)!=result.get('exposure_summary'):raise ValueError('Mixture realized exposure receipt mismatch')
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    opt=torch.optim.Adam(head.parameters(),lr=.001)
    cp=restore_fork(folder/'current.pt',checkpoint_sha256,head,opt,run)
    rc=unique_json(exact_bytes(folder/'evaluated_receipts.json'))
    if (cp['cursor']!=UPDATES or cp['global_step']!=PARENT_STEPS+UPDATES
        or [(v['step'],v['global_step']) for v in cp['evaluations']]!=[(s,PARENT_STEPS+s) for s in MILESTONES]
        or rc!=result.get('evaluated_checkpoint_sha256') or set(rc)!={str(s) for s in MILESTONES}
        or rc[str(UPDATES)]!=checkpoint_sha256 or result['final']!=cp['evaluations'][-1]['evaluations']
        or result['interim']!=cp['evaluations'][:-1]
        or any('historically_trained_corrective_excluded_pairs' in v['evaluations'] for v in cp['evaluations'][:-1])
        or len(cp['evaluations'][-1]['evaluations'].get('historically_trained_corrective_excluded_pairs',[]))!=24
        or any(row['case_sha256']!=digest(canonical(item)) or row['mixed_input']!=(run['arm']=='mixed' and item['mixed'])
                for row,item in zip(cp['history'],realized['updates']))):
        raise ValueError('Completed mixture checkpoint/receipt lineage mismatch')
    for step,h in rc.items():exact_bytes(snapshot(folder,int(step)),expected_sha=h,cap=128*1024**2)
    return run,plan,realized,head.eval()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('plan','preflight','train'),required=True)
    for k in ('root','manifest','selection','parent-folder','census','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--parent-checkpoint-sha256',required=True);p.add_argument('--census-sha256',required=True)
    p.add_argument('--threads',type=int,default=4);p.add_argument('--arm',choices=('isolated','mixed'))
    p.add_argument('--preflight',type=Path);p.add_argument('--preflight-sha256')
    p.add_argument('--expected-source-plan-sha256');p.add_argument('--resume',action='store_true');p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args()
    if not 1<=a.threads<=16 or a.resume!=bool(a.resume_checkpoint_sha256) or a.output.resolve().is_relative_to(a.parent_folder.resolve()):
        raise ValueError('Invalid output/thread/resume scope')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    run,selected,receipt,prior,parent_result,plan,head,opt,binding=parent_artifacts(a)
    if a.mode=='plan':
        if a.output.exists() or a.arm or a.resume:raise ValueError('Fresh source-only plan')
        with a.output.open('xb') as f:f.write(canonical({'schema':SCHEMA,'binding':binding,'plan':plan,
            'scope':'source-only, no audio decode or optimization'}))
        return
    if a.expected_source_plan_sha256!=binding['source_plan_sha256']:
        raise ValueError('Explicit frozen reviewed source plan SHA required')
    if a.mode=='preflight':
        if a.output.exists() or a.arm or a.resume:raise ValueError('Fresh train-only preflight')
        bank,_=load_exact_bank(a,selected,prior,train_only=True)
        realized=materialize(bank,plan);probe=gradient_probe(head,bank,realized)
        check_optimizer(head,opt,PARENT_STEPS)
        with a.output.open('xb') as f:f.write(canonical({'schema':SCHEMA,'binding':binding,
            'realized':realized,'realized_sha256':digest(canonical(realized)),'exposure_summary':exposure_summary(realized),
            'train_only_gradient_probe':probe,
            'validation_audio_accessed':0,'test_audio_accessed':0,'optimizer_updates':0}))
        return
    if not a.arm or not a.preflight or not a.preflight_sha256:raise ValueError('Reviewed immutable preflight and arm required')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if pf.get('binding')!=binding or digest(canonical(pf['realized']))!=pf['realized_sha256'] or pf.get('optimizer_updates')!=0:
        raise ValueError('Preflight provenance mismatch')
    bank,decoded=load_exact_bank(a,selected,prior)
    realized=materialize(bank,plan)
    if realized!=pf['realized'] or pf.get('exposure_summary')!=exposure_summary(realized):
        raise ValueError('Frozen preflight mixture/case/exposure drift')
    metrics_cases=[crop_case(bank,r) for role in ROLES for r in plan['isolated_regression']['val/'+role]]
    config={'schema':SCHEMA,**binding,'arm':a.arm,'preflight_sha256':a.preflight_sha256,
        'realized_sha256':pf['realized_sha256'],'evaluated_local_steps':list(MILESTONES),
        'weights':WEIGHTS,'clip_norm':5.,'batch':4,'microbatch':2,'lr':run['lr'],'runtime':run['runtime'],
        'train_level_boundaries':run['train_level_boundaries'],'score_stft_frames':run['score_stft_frames'],
        'processed_input_spans':UPDATES*4,'span_samples':SPAN,'source_exposure_primary':UPDATES*4,
        'source_exposure_donor':220*4 if a.arm=='mixed' else 0}
    artifacts=(('run',config),('plan',plan),('realized',realized),('selection_receipt',receipt),('decoded_receipts',decoded))
    out=a.output
    if a.resume:
        if (out/'result.json').exists() or any(exact_bytes(out/(name+'.json'))!=canonical(obj) for name,obj in artifacts):
            raise ValueError('Resume artifacts drift or run complete')
        cp=restore_fork(out/'current.pt',a.resume_checkpoint_sha256,head,opt,config)
        cursor,history,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
        if any(row['case_sha256']!=digest(canonical(item)) for row,item in zip(history,realized['updates'])):
            raise ValueError('Resume realized draw history mismatch')
        verify_snapshots(out,cursor,a.resume_checkpoint_sha256)
    else:
        if out.exists():raise ValueError('Fresh private output directory required')
        out.mkdir(parents=True)
        for name,obj in artifacts:(out/(name+'.json')).write_bytes(canonical(obj))
        cursor,history,ev,elapsed=0,[],[],0.
        save(out,fork_payload(head,opt,config,0,history,ev,0.))
    start=time.perf_counter()
    for item in realized['updates'][cursor:]:
        x,t=batch_targets(bank,item,a.arm)
        losses,norm=update(head,opt,x,t);step=item['step']
        history.append({'step':step,'global_step':item['global_step'],'case_sha256':digest(canonical(item)),
            'mixed_input':a.arm=='mixed' and item['mixed'],'loss':losses,'gradient_norm':norm})
        if step in MILESTONES:
            t0=time.perf_counter();metrics={'val':evaluate(head,metrics_cases,config['train_level_boundaries'])}
            if step==UPDATES:
                metrics['historically_trained_corrective_excluded_pairs']=mixed_metrics(head,bank,realized['diagnostic_pairs'])
            ev.append({'step':step,'global_step':item['global_step'],'evaluations':metrics,'evaluation_seconds':time.perf_counter()-t0})
        if step%25==0 or step in MILESTONES:
            sha=save(out,fork_payload(head,opt,config,step,history,ev,elapsed+time.perf_counter()-start))
            print(json.dumps({'arm':a.arm,'local_step':step,'global_step':item['global_step'],'loss':losses,
                'checkpoint_sha256':sha}),flush=True)
    sha=digest((out/'current.pt').read_bytes());snaps=verify_snapshots(out,UPDATES,sha)
    result={'scope':'limited matched N1 supervised exposure; historical train diagnostic not independent',
        'config':config,'checkpoint_sha256':sha,'evaluated_checkpoint_sha256':snaps,'initial':parent_result['final'],
        'interim':ev[:-1],'final':ev[-1]['evaluations'],'elapsed_training_seconds':elapsed+time.perf_counter()-start,
        'mixed_updates':sum(r['mixed_input'] for r in history),'exposure_summary':exposure_summary(realized),
        'test_audio_accessed':0}
    with (out/'result.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
