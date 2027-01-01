"""Train-only frozen N1 mask-component attribution; no audio output or training."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import numpy as np
import torch
from torch import nn
from causal_separator import HOP, Stream, full_sequence
from n1_n2_poc import SoloStage
from n1_gain_renderer_diagnostic import verify_completed_lineage
from subband import Head
from train_dnr_prototype import exact_bytes, unique_json
from train_n1_gain_diversity import (MIN_RMS, SCORE_START, SCORE_STOP, analysis,
    bank_from_selection, canonical, exact_source_hash, family_groups, reviewed_selection,
    select_crop)
from train_preliminary import CONTEXT, SCORE, SPAN, rms

# Fixed input-only diagnostic strata, not acceptance thresholds or model gains.
PEAK = .8
CREST_DB = 12.
ROUTED = CONTEXT + SCORE
MODES = ('unsigned', 'signed_real', 'complex')
PARENT_SHA='c85166c09ebd55ce7956e97f96a64cab9aaf7c0386151de6a2fc3945ae209ff9'
# Immutable census was started before the review-added strict consumer binding.
# Accept exactly that producer version under an independently supplied receipt SHA.
CENSUS_V1_SHA='1226610d5de9e8c51905ce1c69b942c76d3bebf6e12699360e49e05e7bcf5fb8'
SCOPE='train-only input census/frozen attribution, no audio outputs, no training or qualification'


def rolling_max_at(v, starts, width):
    """Exact max at arbitrary starts; O(length) rather than O(windows*width)."""
    pad = (-len(v)) % width
    blocks = np.pad(v, (0,pad)).reshape(-1,width)
    prefix = np.maximum.accumulate(blocks,axis=1).reshape(-1)
    suffix = np.maximum.accumulate(blocks[:,::-1],axis=1)[:,::-1].reshape(-1)
    return np.maximum(suffix[starts], prefix[starts+width-1])


def crop_metrics(mono, starts):
    amp=np.abs(mono)
    whole=rolling_max_at(amp,starts,SPAN)
    cap=np.minimum(1.,.95/np.maximum(whole,1e-30))
    scored=rolling_max_at(amp,starts+CONTEXT,SCORE)*cap
    routed=rolling_max_at(amp,starts,ROUTED)*cap
    acc=np.concatenate(([0.],np.cumsum(mono.astype(np.float64)**2)))
    e=np.maximum(0.,(acc[starts+ROUTED]-acc[starts+CONTEXT])/SCORE)
    level=np.sqrt(e)*cap
    crest=20*np.log10(np.maximum(scored,1e-30)/np.maximum(level,1e-30))
    return cap,scored,routed,level,crest


def candidate_starts(row, samples):
    last=samples.shape[-1]-SPAN
    declared=row.get('scored_valid_starts')
    if declared is not None:
        if not declared or len(declared)>4096 or any(type(i) is not int or not 0<=i<=last for i in declared):
            raise ValueError('Invalid original train crop list')
        return np.array(sorted(set(declared)),dtype=np.int64),'declared'
    # Fixed hop lattice plus last boundary; report this is not every offset.
    return np.array(sorted(set(range(0,last+1,HOP))|{last}),dtype=np.int64),'hop-grid'


def source_census(row, samples):
    starts,method=candidate_starts(row,samples)
    mono=samples.mean(axis=0)
    cap,peak,routed,level,crest=crop_metrics(mono,starts)
    active=level>=MIN_RMS
    near=active&(peak>=PEAK)
    high=near&(crest>=CREST_DB)
    # Highest natural central peak, then highest crest, deterministic start.
    ordered=np.lexsort((starts,-crest,-peak))
    chosen=next((int(i) for i in ordered if high[i]), None)
    if chosen is None: chosen=next((int(i) for i in ordered if near[i]), None)
    if chosen is None: chosen=next((int(i) for i in ordered if active[i]),None)
    if chosen is None: raise ValueError('No active eligible train crop')
    i=chosen
    wave=np.asarray(np.repeat(mono[None,starts[i]:starts[i]+SPAN],2,axis=0)*float(cap[i]),dtype=np.float32)
    info={'id':row['id'],'role':row['role'],'method':method,'candidate_windows':len(starts),
        'active_windows':int(active.sum()),'near_rail_windows':int(near.sum()),
        'near_rail_high_crest_windows':int(high.sum()),'start':int(starts[i]),
        'cap':float(cap[i]),'score_peak':float(peak[i]),'routed_peak':float(routed[i]),
        'score_rms':float(level[i]),'crest_db':float(crest[i]),
        'selected_is_high':bool(high[i]),'selected_is_near':bool(near[i])}
    return info,wave


def feature_record(wave):
    # Exact trainer central frame lattice and actual Head feature transform.
    z=analysis(wave)[:,SCORE_START:SCORE_STOP,...,:-1]
    scaled=z*(128/(z.shape[-1]))
    planes=(scaled.real.asinh().abs(),scaled.imag.asinh().abs(),scaled.abs().log1p())
    return {name:[float(v) for v in np.quantile(p.numpy(),[.1,.5,.9,.99])]
            for name,p in zip(('abs_asinh_real','abs_asinh_imag','log1p_mag'),planes)}


def reconstruct(raw,z,actual):
    b,t,_,bins=z.shape
    raw=raw.transpose(1,2).reshape(b,t,3,1,2,bins-1)
    u=raw[:,:,0].sigmoid()
    s=u+raw[:,:,1].tanh()*(.5/(2**.5))
    imag=raw[:,:,2].tanh()*(.5/(2**.5))
    edge=torch.ones(bins-1,device=z.device,dtype=z.real.dtype);edge[0]=0
    c=torch.complex(s,imag*edge)
    add=lambda m:torch.cat([m,m[...,-1:].real],-1)
    u,s,c=map(add,(u,s,c))
    torch.testing.assert_close(c,actual,rtol=0,atol=0)
    return torch.cat((u,s,c),2)


class Attribution(nn.Module):
    """One exact unchanged backbone invocation; variants only remove final terms."""
    def __init__(self,head):
        super().__init__();self.head=head
        if (head.roles!=1 or not head.signed or not head.phase or head.summary is not None):
            raise ValueError('Expected exact nonrecurrent signed complex N1 head')
    def forward(self,z,state=None):
        capture=[]
        handle=self.head.out.register_forward_hook(lambda module,args,out:capture.append(out))
        try: actual,state,mask=self.head(z,state,return_mask=True)
        finally: handle.remove()
        if len(capture)!=1: raise RuntimeError('Expected exactly one frozen raw head output')
        masks=reconstruct(capture[0],z,mask)
        torch.testing.assert_close((z.unsqueeze(2)*masks)[:,:,2:3],actual,rtol=0,atol=0)
        return z.unsqueeze(2)-z.unsqueeze(2)*masks,state


class Identity(nn.Module):
    def __init__(self,head):super().__init__();self.head=head
    def forward(self,z,state=None):
        return z.unsqueeze(2).expand(-1,-1,3,-1,-1),state


def frozen_case(head,wave,role):
    x=torch.from_numpy(wave[None])
    model=Attribution(head).eval()
    exact=full_sequence(SoloStage(head,'n1'),x)
    variants=full_sequence(model,x)
    identity=full_sequence(Identity(head),x)[:,0]
    torch.testing.assert_close(identity,x,atol=3e-6,rtol=1e-6)
    torch.testing.assert_close(variants[:,2],exact[:,1],atol=3e-6,rtol=1e-6)
    torch.testing.assert_close(exact[:,0]+exact[:,1],identity,atol=3e-6,rtol=1e-6)
    st=Stream(model)
    parts=[st.push(x[...,i:i+777]).samples for i in range(0,x.shape[-1],777)]
    parts.append(st.flush().samples)
    streamed=torch.cat(parts,dim=-1)
    torch.testing.assert_close(streamed,variants,atol=5e-6,rtol=1e-5)
    v=variants[0].numpy().astype(np.float64);ref=wave.astype(np.float64)
    score=ref[:,CONTEXT:ROUTED];den=float(np.square(score).sum())
    rows={}
    for name,y in zip(MODES,v):
        routed=y[:,:ROUTED];s=y[:,CONTEXT:ROUTED];target=np.zeros_like(score) if role=='dx' else score
        rows[name]={'score_residual_energy_ratio':float(np.square(s).sum()/den),
            'score_error_power_ratio':float(np.square(s-target).sum()/den),
            'routed_min':float(routed.min()),'routed_max':float(routed.max()),
            'full_pcm16_invalid_samples':int(((y< -1)|(y>32767/32768)).sum()),
            'routed_pcm16_invalid_samples':int(((routed< -1)|(routed>32767/32768)).sum()),
            'score_pcm16_invalid_samples':int(((s< -1)|(s>32767/32768)).sum())}
    # Same sample references for every actual C excursion, numeric private
    # aggregates only (not a per-sample waveform or playable output).
    actual=v[2]
    excursion=((actual< -1)|(actual>32767/32768))
    oriented=np.where(actual< -1,-1.,1.)
    detail={}
    for label,a,b in [('context',0,CONTEXT),('score',CONTEXT,ROUTED),('suffix',ROUTED,v.shape[-1])]:
        hits=excursion[:,a:b]; uu,ss,cc=v[:,:,a:b]
        sign=oriented[:,a:b][hits]
        before=uu[hits]; dsign=(ss-uu)[hits]*sign; dphase=(cc-ss)[hits]*sign
        detail[label]={'count':int(hits.sum()),
           'unsigned_same_sample_exceeds':int(((before< -1)|(before>32767/32768)).sum()),
           'signed_same_sample_exceeds':int(((ss[hits]< -1)|(ss[hits]>32767/32768)).sum()),
           'signed_delta_toward_rail_mean':float(dsign.mean()) if len(sign) else None,
           'imag_delta_toward_rail_mean':float(dphase.mean()) if len(sign) else None,
           'signed_delta_toward_rail_count':int((dsign>0).sum()),
           'imag_delta_toward_rail_count':int((dphase>0).sum())}
    rows['actual_excursion_attribution']=detail
    u,s,c=v[...,CONTEXT:ROUTED]
    d,e=s-u,c-s
    rows['component_delta']={'signed_delta_power_ratio':float(np.square(d).sum()/den),
        'imag_delta_power_ratio':float(np.square(e).sum()/den),
        'signed_cross_with_unsigned':float(2*np.sum(u*d)/den),
        'imag_cross_with_signed':float(2*np.sum(s*e)/den)}
    return rows|{'identity_max_abs_error':float((identity-x).abs().max()),
        'actual_max_abs_error':float((variants[:,2]-exact[:,1]).abs().max()),
        'mixture_max_abs_error':float((exact[:,0]+exact[:,1]-identity).abs().max()),
        'stream_max_abs_error':float((streamed-variants).abs().max())}


def fingerprint(head):
    return hashlib.sha256(canonical({k:hashlib.sha256(v.detach().numpy().tobytes()).hexdigest()
        for k,v in head.state_dict().items()})).hexdigest()


def choose_cases(census,groups,per_role):
    result=[]
    for role in ('dx','fx'):
        rows=[r for r in census if r['role']==role]
        # Choose one per independent family in three predeclared strata.
        selected=set();used=set()
        for label,predicate in [('near_high',lambda r:r['selected_is_high']),
                                ('near_other',lambda r:r['selected_is_near'] and not r['selected_is_high']),
                                ('subrail',lambda r:not r['selected_is_near'])]:
            local=sorted([r for r in rows if predicate(r)],key=lambda r:(-r['score_peak'],r['id']))
            count=0
            for r in local:
                if count>=per_role:break
                group=groups[r['id']]
                if group in used:continue
                used.add(group);selected.add(r['id']);count+=1
                result.append({'id':r['id'],'role':role,'stratum':label,'start':r['start'],'cap':r['cap'],
                    'component':group})
    return result


def audit_census(frozen,run,train):
    groups={r['id']:g[0]['id'] for role in ('dx','mx','fx')
        for g in family_groups(train['train',role]) for r in g}
    roles={r['id']:r['role'] for rows in train.values() for r in rows}
    if (frozen.get('scope')!=SCOPE or frozen.get('mode')!='census'
        or frozen.get('script_sha256') not in (CENSUS_V1_SHA,hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        or frozen.get('checkpoint_sha256')!=PARENT_SHA
        or run.get('parent_checkpoint_sha256',PARENT_SHA)!=PARENT_SHA
        or frozen.get('manifest_sha256')!=run['manifest_sha256']
        or frozen.get('selection_sha256')!=run['selection_sha256']
        or frozen.get('decoded_train_sources')!=len(roles)
        or frozen.get('peak_threshold')!=PEAK or frozen.get('crest_db_threshold')!=CREST_DB
        or frozen.get('validation_files_accessed')!=0 or frozen.get('test_files_accessed')!=0):
        raise ValueError('Unmatched frozen train-only census provenance')
    rows=frozen['census']; ids=[r['id'] for r in rows]
    if len(ids)!=len(set(ids)) or set(ids)!=set(roles):
        raise ValueError('Missing or duplicate frozen train identity')
    for r in rows:
        if r['role']!=roles[r['id']] or r['component']!=groups[r['id']]:
            raise ValueError('Frozen train role/family mismatch')
        if (r['selected_is_near']!=(r['score_peak']>=PEAK)
                or r['selected_is_high']!=(r['selected_is_near'] and r['crest_db']>=CREST_DB)
                or not 0<r['cap']<=1 or r['score_rms']<MIN_RMS):
            raise ValueError('Frozen risk stratum inconsistency')
    if frozen['attribution_cases']!=choose_cases(rows,groups,2):
        raise ValueError('Frozen input-only case selection mismatch')
    return {r['id'] for r in frozen['attribution_cases']}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','selection','run-folder','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--checkpoint-sha256',required=True)
    p.add_argument('--mode',choices=('census','attribute'),required=True)
    p.add_argument('--census',type=Path);p.add_argument('--census-sha256')
    p.add_argument('--threads',type=int,default=1)
    a=p.parse_args()
    if a.output.exists() or not 1<=a.threads<=2:raise ValueError('Fresh output and bounded CPU required')
    torch.set_num_threads(a.threads);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    run=unique_json(exact_bytes(a.run_folder/'run.json'))
    manifest=exact_bytes(a.manifest,expected_sha=run['manifest_sha256'])
    selection=exact_bytes(a.selection,expected_sha=run['selection_sha256'])
    selected,selection_receipt=reviewed_selection(manifest,selection)
    if (unique_json(exact_bytes(a.run_folder/'selection_receipt.json'))!=selection_receipt
            or run['source_sha256']!=exact_source_hash()):
        raise ValueError('Exact selection/source mismatch')
    plan=unique_json(exact_bytes(a.run_folder/'plan.json',expected_sha=run['plan_sha256']))
    result=unique_json(exact_bytes(a.run_folder/'result.json'))
    # Census validates checkpoint bytes and lineage but never runs a network.
    data=exact_bytes(a.run_folder/'current.pt',expected_sha=a.checkpoint_sha256,cap=128*1024**2)
    state=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
    if verify_completed_lineage(run,result,state,a.checkpoint_sha256):
        exact_bytes(a.run_folder/'evaluated-local160-global560.pt',expected_sha=a.checkpoint_sha256,cap=128*1024**2)
    prior=unique_json(exact_bytes(a.run_folder/'decoded_receipts.json',expected_sha=run['selected_decode_sha256']))
    train={k:v for k,v in selected.items() if k[0]=='train'}
    if a.mode=='attribute':
        frozen=unique_json(exact_bytes(a.census,expected_sha=a.census_sha256))
        wanted=audit_census(frozen,run,train)
        train={k:[r for r in v if r['id'] in wanted] for k,v in train.items()}
    bank,receipts=bank_from_selection(a.root,train)
    if receipts!={id_:prior[id_] for id_ in bank}:raise ValueError('Exact prior decoded source receipts mismatch')
    out={'scope':SCOPE,
        'mode':a.mode,'checkpoint_sha256':a.checkpoint_sha256,
        'manifest_sha256':run['manifest_sha256'],'selection_sha256':run['selection_sha256'],
        'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'peak_threshold':PEAK,'crest_db_threshold':CREST_DB,
        'decoded_train_sources':len(bank),'validation_files_accessed':0,'test_files_accessed':0}
    if a.mode=='census':
        groups={r['id']:g[0]['id'] for role in ('dx','mx','fx') for g in family_groups(train['train',role]) for r in g}
        census=[]
        for id_,(row,samples) in bank.items():
            info,wave=source_census(row,samples)
            info['component']=groups[id_]
            info['selected_feature_quantiles']=feature_record(wave)
            census.append(info)
        reference=[]
        for case in plan['training_reference']:
            row,samples=bank[case['id']]
            wave,meta=select_crop(row,samples,case['crop_seed'])
            for db in (0,-12):
                w=wave*10**(db/20); score=w[:,CONTEXT:ROUTED]
                reference.append({'id':case['id'],'role':case['role'],'component':case['component'],
                    'gain_db':db,'score_rms':rms(score),'score_peak':float(np.abs(score).max()),
                    'feature_quantiles':feature_record(w)})
        out['reference_features']=reference
        out['census']=census
        out['attribution_cases']=choose_cases(census,groups,2)
        out['counts']={}
        for role in ('dx','mx','fx'):
            role_rows=[r for r in census if r['role']==role]
            out['counts'][role]={name:{'sources':len(sub),'families':len({r['component'] for r in sub})}
                for name,sub in [('all',role_rows),('near',[r for r in role_rows if r['selected_is_near']]),
                                  ('near_high',[r for r in role_rows if r['selected_is_high']])]}
        # Measure existing actual training schedule exposure, no new model-dependent crops.
        exposure=[]
        for update in plan['updates']:
            for case in update['batch']:
                row,samples=bank[case['id']]
                wave,meta=select_crop(row,samples,case['crop_seed'])
                wave*=10**(case['gain_db']/20)
                score=wave[:,CONTEXT:ROUTED];peak=float(np.abs(score).max());level=rms(score)
                crest=20*math.log10(peak/max(level,1e-30))
                exposure.append({'role':case['role'],'gain_db':case['gain_db'],'id':case['id'],
                    'component':case['component'],'peak':peak,'rms':level,'crest_db':crest,
                    'near_high':peak>=PEAK and crest>=CREST_DB,'near':peak>=PEAK})
        out['existing_plan_exposure']=exposure
    else:
        head=Head(48,1,phase=True,signed=True,frequency_layout='ordered').eval()
        head.load_state_dict(state['model'],strict=True)
        before=fingerprint(head)
        rows=[]
        if len(bank)!=len(frozen['attribution_cases']):raise ValueError('Frozen train selection mismatch')
        with torch.inference_mode():
            for case in frozen['attribution_cases']:
                row,samples=bank[case['id']]
                expected,wave=source_census(row,samples)
                original=next(r for r in frozen['census'] if r['id']==case['id'])
                if any(original[k]!=v for k,v in expected.items()):
                    raise ValueError('Frozen input-only selection drift')
                rows.append(case|frozen_case(head,wave,case['role']))
        if fingerprint(head)!=before:raise RuntimeError('Frozen model changed')
        out['census_sha256']=a.census_sha256;out['model_sha256']=before;out['rows']=rows
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False);f.write('\n')


if __name__=='__main__':main()
