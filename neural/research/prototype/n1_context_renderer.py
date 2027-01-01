"""Exact tap-spacing descendants: real long-context renderer and fresh reserve."""
import argparse
import io
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np
import torch
from causal_separator import full_sequence,Stream,pcm16_checked,MAX_LOOKAHEAD_SAMPLES
from n1_n2_poc import SoloStage
from n1_context_branch import ContextHead
from train_n1_context_branch import (SCHEMA,UPDATES,PARENT,CHECKPOINTS,EXTRA,LONG_CONTEXT,LONG_SPAN,
    RESERVE,source_hash,extended,check_optimizer,CONTEXT,SCORE,PCM_MIN,PCM_MAX)
from train_n1_mixture_fork import parent_artifacts,recover_target
from train_n1_moderate_diversity import source_manifest,new_bank,eligible_pair
from n1_moderate_renderer import verify_descendant
from train_n1_gain_diversity import canonical,digest,model_hash,bank_from_selection
from train_dnr_prototype import exact_bytes,unique_json
from train_preliminary import decode,families,renderer_identity
from n1_mixture_renderer import score_outputs,summarize_mixed
from digital_replay import Renderer
from poc4_renderer_diagnostic import hash_json
from n1_mask_attribution import Identity


def load_final(folder,sha,ready,pfsha,dilation):
    run=unique_json(exact_bytes(folder/'run.json'));result=unique_json(exact_bytes(folder/'result.json'))
    if (run!={**ready['config'],'dilation':dilation,'preflight_sha256':pfsha} or run['schema']!=SCHEMA or
        source_hash()!=run['source_sha256'] or result['config']!=run or result['checkpoint_sha256']!=sha or
        result['test_audio_accessed'] or result['reserve_audio_accessed'] or
        unique_json(exact_bytes(folder/'plan.json',expected_sha=run['plan_sha256']))!=ready['plan']):
        raise ValueError('Exact completed context run binding mismatch')
    head=ContextHead(dilation);opt=torch.optim.Adam(head.parameters(),lr=run['lr'])
    cp=torch.load(io.BytesIO(exact_bytes(folder/'current.pt',expected_sha=sha,cap=128*1024**2)),map_location='cpu',weights_only=True)
    if (cp['config']!=run or cp['cursor']!=UPDATES or cp['global_step']!=PARENT+UPDATES or
        [h['step'] for h in cp['history']]!=list(range(1,UPDATES+1)) or
        [h['global_step'] for h in cp['history']]!=list(range(PARENT+1,PARENT+UPDATES+1)) or
        any(h['case_sha256']!=digest(canonical(r)) for h,r in zip(cp['history'],ready['plan']['updates'])) or
        cp['evaluations']!=result['evaluations'] or [x['step'] for x in cp['evaluations']]!=list(CHECKPOINTS)):
        raise ValueError('Completed context history mismatch')
    head.load_state_dict(cp['model'],strict=True);opt.load_state_dict(cp['optimizer']);check_optimizer(head,opt,UPDATES)
    if not all(torch.isfinite(p).all() for p in head.parameters()):raise ValueError('Nonfinite model weights')
    exact_bytes(folder/'evaluated-096.pt',expected_sha=sha,cap=128*1024**2)
    # Milestone content must represent earlier exact optimizer/history, not simply a file existing.
    p48=folder/'evaluated-048.pt';raw=exact_bytes(p48,cap=128*1024**2)
    c48=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True)
    h48=ContextHead(dilation);o48=torch.optim.Adam(h48.parameters(),lr=run['lr'])
    if (c48['config']!=run or c48['cursor']!=48 or c48['global_step']!=PARENT+48 or c48['history']!=cp['history'][:48] or
        c48['evaluations']!=cp['evaluations'][:1]):raise ValueError('Invalid earlier milestone')
    h48.load_state_dict(c48['model'],strict=True);o48.load_state_dict(c48['optimizer']);check_optimizer(h48,o48,48)
    return head.eval(),{'final_sha256':sha,'milestone48_sha256':digest(raw),'model_sha256':model_hash(head)}


def valid(v):
    return bool(v.shape==(2,LONG_SPAN) and np.isfinite(v).all() and v.min()>=PCM_MIN and v.max()<=PCM_MAX)


def digital_rms(pipe,v):
    if not valid(v):raise ValueError('Invalid long native input')
    pcm=pcm16_checked(torch.from_numpy(v[None,:,:LONG_CONTEXT+SCORE])).numpy().transpose(0,2,1).astype('<i2').tobytes()
    raw=b''.join(pipe.exchange(pcm[i:i+960],i==0) for i in range(0,len(pcm),960))
    y=np.sqrt(np.mean(np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)[LONG_CONTEXT:].reshape(-1,240,2)**2,axis=1))
    return y,pcm,raw


def extended_reserve(bank,trimmed,c):
    t=recover_target(trimmed,c);prefix=np.zeros((2,2,EXTRA),np.float32)
    for k,role in (('primary',0),('donor',1)):
        _,pcm=bank[c[k]['id']];m=c[k+'_pcm'];start=m['start']
        raw=pcm[:,start:start+LONG_SPAN].mean(axis=0,keepdims=True)
        if raw.shape[-1]!=LONG_SPAN:raise ValueError('Reserve real history unavailable')
        w=np.asarray(np.repeat(raw,2,axis=0)*m['headroom_cap'],dtype=np.float32)
        w=np.asarray(w*m['native_gain'],dtype=np.float32)
        w=np.asarray(w*c['pair']['dx_ratio_gain' if role==0 else 'fx_ratio_gain'],dtype=np.float32)
        w=np.asarray(w*c['pair']['common_cap'],dtype=np.float32)
        if not np.array_equal(w[:,EXTRA:],t[role]):raise ValueError('Reserve extended scoring drift')
        prefix[role]=w[:,:EXTRA]
    q=np.concatenate((prefix,t),axis=-1)
    if not all(valid(v) for v in (*q,q.sum(0))):raise ValueError('Reserve extended physical input rail')
    return q


def mechanics(h,x):
    s=SoloStage(h.eval(),'n1')
    with torch.inference_mode():
        ref=full_sequence(s,x)
        for size in (128,240,701):
            stream=Stream(s);chunks=[];offset=0
            for start in range(0,x.shape[-1],size):
                r=stream.push(x[...,start:start+size])
                if r.start!=offset:raise ValueError('Actual stream sample indexing drift')
                offset+=r.samples.shape[-1];chunks.append(r.samples)
            r=stream.flush()
            if r.start!=offset:raise ValueError('Actual stream flush drift')
            chunks.append(r.samples);y=torch.cat(chunks,-1)
            if float((ref-y).abs().max())>3e-6:raise ValueError('Trained streaming equivalence failure')
        # Change only future after prefix; score prior to the guaranteed
        # WOLA lookahead. No false "zero lookahead" claim.
        cut=LONG_CONTEXT+SCORE//2
        altered=x.clone();altered[...,cut:]*=-.5
        w=full_sequence(s,altered)
        future=float((ref[...,:cut-MAX_LOOKAHEAD_SAMPLES]-w[...,:cut-MAX_LOOKAHEAD_SAMPLES]).abs().max())
        if future>3e-6:raise ValueError('Future-prefix causal guarantee failed')
    return {'stream_chunk_sizes':[128,240,701],'max_future_prefix_abs':future,'bounded_lookahead_samples':MAX_LOOKAHEAD_SAMPLES}


def read_source_rows(a,ready,pf):
    _,selected,_,prior,_,_,_,_,_=parent_artifacts(a)
    source=source_manifest(exact_bytes(a.new_manifest,expected_sha=a.new_manifest_sha256))
    novel={c[k]['id'] for c in ready['plan']['new_fixed'] for k in ('primary','donor')}
    opt_sources=[r for r in source if r['id'] in novel]
    tr,rc=new_bank(a.new_root,opt_sources,prior)
    if rc!={i:pf['decoded_train_receipts'][i] for i in novel}:raise ValueError('Train source receipt drift')
    reserve={i for q in RESERVE for i in q}
    fam={f for r in opt_sources for f in r['families']}
    if len(reserve)!=8 or any(set(r['families'])&fam for r in source if r['id'] in reserve):raise ValueError('Reserve optimizer family overlap')
    dev={};receipts={}
    for row in source:
        if row['id'] not in reserve:continue
        w,r=decode(a.new_root,row)
        if r['decoded_sha256']!=row['expected_decoded_sha256']:raise ValueError('Reserve source integrity drift')
        dev[row['id']]=(row,w);receipts[row['id']]=r
    # Old disclosed isolated dev is separate from optimizer-unseen reserves;
    # no more use of previously model-scored external panels.
    return tr,dev,receipts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','selection','parent-folder','census','new-root','new-manifest','moderate-preflight','moderate-parent',
              'preflight','d1-folder','d16-folder','renderer-dll','renderer-profile','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','new-manifest-sha256','moderate-preflight-sha256','moderate-parent-sha256',
              'preflight-sha256','d1-sha256','d16-sha256','dotnet'):p.add_argument('--'+k,required=True)
    a=p.parse_args();a.threads=4
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or any(a.output.resolve().is_relative_to(z.resolve()) for z in (a.root,a.new_root,a.d1_folder,a.d16_folder,a.moderate_parent)):
        raise ValueError('Fresh output outside input roots')
    ready=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    pf=unique_json(exact_bytes(a.moderate_preflight,expected_sha=a.moderate_preflight_sha256))
    parent,_=verify_descendant(a.moderate_parent,a.moderate_parent_sha256,pf,a.moderate_preflight_sha256,'diverse')
    if (ready['config']['moderate_parent_sha256']!=a.moderate_parent_sha256 or ready['config']['moderate_preflight_sha256']!=a.moderate_preflight_sha256
        or ready['config']['new_manifest_sha256']!=a.new_manifest_sha256 or ready['config']['parent_model_sha256']!=model_hash(parent)):
        raise ValueError('Exact comparator/preflight lineage mismatch')
    d1,r1=load_final(a.d1_folder,a.d1_sha256,ready,a.preflight_sha256,1)
    d16,r16=load_final(a.d16_folder,a.d16_sha256,ready,a.preflight_sha256,16)
    models={'parent':(parent,{'final_sha256':a.moderate_parent_sha256,'model_sha256':model_hash(parent)}),
        'd1':(d1,r1),'d16':(d16,r16)}
    tr,dev,receipts=read_source_rows(a,ready,pf)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if renderer_identity(renderer)!=pf['config']['renderer_identity']:raise ValueError('Actual renderer mismatch')
    data={'training':[],'optimizer-unseen-reserve':[],'reserve-native-isolated':[]};realized=[];rejects=[];isolated_seen=set()
    for i,c in enumerate(ready['plan']['new_fixed']):
        q=extended(tr,c)
        if digest(q.tobytes())!=c['long_target_sha256']:raise ValueError('Train long target changed')
        data['training'].append((c,q,tr))
    # Fixed reserve identities selected by independent reviewer before any
    # context training. Geometry from genuine input only, no replacement.
    trimmed={i:(r,w[:,EXTRA:]) for i,(r,w) in dev.items()}
    with subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);cache={}
        for dx,fx in RESERVE:
            try:cs=eligible_pair(trimmed,trimmed[dx][0],trimmed[fx][0],cache,pipe)
            except ValueError as exc:
                rejects.append({'pair':[dx,fx],'reason':'source-only evaluation error: '+str(exc)});continue
            if cs is None:rejects.append({'pair':[dx,fx],'reason':'no exact source-only moderate windows'});continue
            for c in cs:
                try:q=extended_reserve(dev,trimmed,c)
                except ValueError as e:rejects.append({'pair':[dx,fx],'target_sha256':c['target_sha256'],'reason':str(e)});continue
                c={**c,'long_target_sha256':digest(q.tobytes())}
                realized.append(c);data['optimizer-unseen-reserve'].append((c,q,dev))
                # Same frozen real reserve score geometry, native role alone
                # before matching attenuation. No gain boost or new selection.
                for k,role in (('primary','dx'),('donor','fx')):
                    m=c[k+'_pcm'];i=c[k]['id'];key=(i,m['start'])
                    if key in isolated_seen:continue
                    isolated_seen.add(key);_,wave=dev[i];offset=m['start']
                    raw=wave[:,offset:offset+LONG_SPAN].mean(axis=0,keepdims=True)
                    native=np.asarray(np.repeat(raw,2,axis=0)*m['headroom_cap'],dtype=np.float32)
                    native=np.asarray(native*m['native_gain'],dtype=np.float32)
                    if not valid(native):
                        rejects.append({'isolated_source':i,'start':offset,'reason':'native isolated extended rail/length'});continue
                    t=np.stack((native,np.zeros_like(native))) if role=='dx' else np.stack((np.zeros_like(native),native))
                    iso={**c,'isolated_role':role,'isolated_source':i,'long_target_sha256':digest(t.tobytes())}
                    data['reserve-native-isolated'].append((iso,t,dev))
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Reference pipe failed')
    plan={'scope':'geometry-only reserve realization after both frozen models; no model scores or replacement',
        'frozen_reserve_pairs':RESERVE,'cases':realized,'isolated_cases':[c for c,_,_ in data['reserve-native-isolated']],'rejects':rejects,'receipts':receipts}
    plan_path=a.output.with_name(a.output.stem+'-reserve.json')
    with plan_path.open('xb') as f:f.write(canonical(plan))
    result={'scope':'bounded actual context tap-spacing diagnostic; no representative DnR or physical controller',
        'preflight_sha256':a.preflight_sha256,'reserve_sha256':digest(plan_path.read_bytes()),'models':{k:r for k,(_,r) in models.items()},
        'renderer':renderer_identity(renderer),'panels':{},'mechanics':{},'test_audio_accessed':0,'optimizer_updates':0}
    with tempfile.TemporaryDirectory(prefix='hb-n1-context-reference-',dir=a.output.parent) as temp, subprocess.Popen(
        [a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);parity=False
        for panel,cases in data.items():
            if not cases:result['panels'][panel]={'cases':0};continue
            panel_rows={k:[] for k in models}
            for i,(c,q,bank) in enumerate(cases):
                d,f=q;x=d+f
                clean,pcm,raw=digital_rms(pipe,f);baseline,_,_=digital_rms(pipe,x)
                if not parity and np.any(clean):
                    a1=Path(temp)/'in.pcm';a2=Path(temp)/'out.pcm';a1.write_bytes(pcm)
                    subprocess.run([a.dotnet,str(renderer[0]),'reference',str(a1),str(a2),str(renderer[1])],check=True,stdout=subprocess.DEVNULL,timeout=120)
                    if a2.read_bytes()!=raw:raise ValueError('Actual long file/pipe byte parity failed')
                    parity=True
                role=c.get('isolated_role');source_ids=[c['isolated_source']] if role else [c[k]['id'] for k in ('primary','donor')]
                meta={'index':i,'ratio_db':None if role else c['pair']['requested_ratio_db'],'long_target_sha256':c['long_target_sha256'],
                    'sources':[{'families':families(bank[k][0])} for k in source_ids]}
                # Original physical indicator scorer receives same 4800 context
                # indexing, while actual renderer uses full 220ms genuine history.
                with torch.inference_mode():oracle=full_sequence(Identity(parent),torch.from_numpy(f[None]))[0,0].numpy()
                if np.max(np.abs(oracle-f))>3e-6 or not valid(oracle):raise ValueError('Actual long WOLA oracle failed')
                ref=score_outputs({'clean':clean,'baseline':baseline,'candidate':digital_rms(pipe,oracle)[0]},d[:,EXTRA:],f[:,EXTRA:])
                if (ref['candidate_strict_retained_active_blocks']!=ref['clean_threshold_active_blocks'] or
                    ref['candidate_strict_retained_quiet_blocks']!=ref['quiet_clean_active_blocks'] or
                    ref['candidate_onset_within_5ms']!=ref['visible_onsets']):raise ValueError('Physical reference metric identity failed')
                for name,(head,_) in models.items():
                    with torch.inference_mode():w=full_sequence(SoloStage(head,'n1'),torch.from_numpy(x[None]))[0].numpy()
                    output=w[1];good=valid(output);outputs={'clean':clean,'baseline':baseline}
                    if good:outputs['candidate']=digital_rms(pipe,output)[0]
                    r=score_outputs(outputs,d[:,EXTRA:],f[:,EXTRA:])
                    sc=slice(LONG_CONTEXT,LONG_CONTEXT+SCORE)
                    def err(p,t):
                        den=float(np.sum(t[:,sc].astype(np.float64)**2));return float(np.sum((p[:,sc]-t[:,sc]).astype(np.float64)**2)/den) if den else None
                    def leak(p,t):
                        den=float(np.sum(x[:,sc].astype(np.float64)**2));return float(np.sum(p[:,sc].astype(np.float64)**2)/den) if den and not np.any(t[:,sc]) else None
                    panel_rows[name].append({'stage':'mixed' if not role else role+'-only','index':i,'active':[role] if role else ['dx','fx'],'sources':meta['sources'],
                        'case_sha256':hash_json(meta),'ratio_db':meta['ratio_db'],'candidate_valid':good,
                        'candidate_rejection':None if good else {'nonfinite':int((~np.isfinite(output)).sum()),'pcm_over':int(((output<PCM_MIN)|(output>PCM_MAX)).sum())},
                        'renderer':r,'acoustic':{'dx_error_power_ratio':err(w[0],d),'fx_error_power_ratio':err(w[1],f),'absent_fx_leakage':leak(w[1],f),'absent_dx_leakage':leak(w[0],d)} if np.isfinite(w).all() else None})
            result['panels'][panel]={'rows':panel_rows,'summary':{k:summarize_mixed(v) for k,v in panel_rows.items()}}
        if not parity:raise ValueError('No active case to verify actual pipe/file parity')
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual renderer pipe exit')
    for name,(h,_) in models.items():
        chosen=data['training'][0][1]
        result['mechanics'][name]=mechanics(h,torch.from_numpy(chosen[None]).sum(1))
    if any(model_hash(h)!=r['model_sha256'] for h,r in models.values()) or renderer_identity(renderer)!=result['renderer'] or digest(plan_path.read_bytes())!=result['reserve_sha256']:
        raise ValueError('Frozen model/renderer/reserve plan changed during evaluation')
    with a.output.open('xb') as f:f.write(canonical(result))

if __name__=='__main__':main()
