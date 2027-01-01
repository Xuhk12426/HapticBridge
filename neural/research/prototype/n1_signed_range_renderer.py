"""Actual finite signed-range descendants; frozen fresh authorized sources."""
import argparse
import io
from pathlib import Path
import subprocess
import tempfile
import numpy as np
import torch

from train_n1_signed_range_branch import (SCHEMA,UPDATES,PARENT,MILESTONES,source_hash,prepare,dev_binding,check_optimizer)
from n1_signed_range_branch import RangeHead,LEGACY,Q99
from train_n1_mixture_fork import recover_target,real_crop,stft
from train_n1_moderate_diversity import eligible_pair
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest,model_hash
from train_preliminary import decode,families,renderer_identity,CONTEXT,SCORE
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed,render_rms
from n1_mask_attribution import Identity
from causal_separator import full_sequence,Stream,MAX_LOOKAHEAD_SAMPLES
from n1_n2_poc import SoloStage
from digital_replay import Renderer
from poc4_official_n2_diagnostic import pipe_rms
from poc4_renderer_diagnostic import hash_json


def final_model(folder,sha,expected):
    run=unique_json(exact_bytes(folder/'run.json'));res=unique_json(exact_bytes(folder/'result.json'))
    if run!=expected or res['config']!=run or res['checkpoint_sha256']!=sha or res['dev_audio_accessed'] or res['test_audio_accessed']:
        raise ValueError('Exact completed range provenance mismatch')
    plan=unique_json(exact_bytes(folder/'plan.json',expected_sha=run['plan_sha256']))
    head=RangeHead(run['radius']);opt=torch.optim.Adam(head.parameters(),lr=run['lr'])
    cp=torch.load(io.BytesIO(exact_bytes(folder/'current.pt',expected_sha=sha,cap=128*1024**2)),weights_only=True,map_location='cpu')
    if (cp['config']!=run or cp['cursor']!=UPDATES or cp['global_step']!=PARENT+UPDATES or
        [z['step'] for z in cp['history']]!=list(range(1,UPDATES+1)) or
        [z['global_step'] for z in cp['history']]!=list(range(PARENT+1,PARENT+UPDATES+1)) or
        any(z['case_sha256']!=digest(canonical(r)) for z,r in zip(cp['history'],plan['updates'])) or
        res['evaluations']!=cp['evaluations'] or [z['step'] for z in cp['evaluations']]!=list(MILESTONES)):
        raise ValueError('Completed lineage drift')
    head.load_state_dict(cp['model'],strict=True);opt.load_state_dict(cp['optimizer']);check_optimizer(head,opt,UPDATES)
    if not all(torch.isfinite(p).all() for p in head.parameters()):raise ValueError('Nonfinite model')
    exact_bytes(folder/'evaluated-096.pt',expected_sha=sha,cap=128*1024**2)
    raw=exact_bytes(folder/'evaluated-048.pt',cap=128*1024**2);middle=torch.load(io.BytesIO(raw),weights_only=True,map_location='cpu')
    hm=RangeHead(run['radius']);om=torch.optim.Adam(hm.parameters(),lr=run['lr'])
    if middle['config']!=run or middle['cursor']!=48 or middle['history']!=cp['history'][:48] or middle['evaluations']!=cp['evaluations'][:1]:
        raise ValueError('Earlier checkpoint history mismatch')
    hm.load_state_dict(middle['model'],strict=True);om.load_state_dict(middle['optimizer']);check_optimizer(hm,om,48)
    return head.eval(),{'checkpoint_sha256':sha,'middle_sha256':digest(raw),'model_sha256':model_hash(head)}


def mechanics(h,x):
    s=SoloStage(h.eval(),'n1')
    with torch.inference_mode():
        ref=full_sequence(s,x);errors={}
        for size in (128,240,701):
            stream=Stream(s);chunks=[];offset=0
            for start in range(0,x.shape[-1],size):
                r=stream.push(x[...,start:start+size])
                if r.start!=offset:raise ValueError('Stream indexing drift')
                offset+=r.samples.shape[-1];chunks.append(r.samples)
            r=stream.flush()
            if r.start!=offset:raise ValueError('Flush drift')
            chunks.append(r.samples);v=torch.cat(chunks,-1);err=float((ref-v).abs().max())
            if err>3e-6:raise ValueError('Actual final chunk parity drift')
            errors[str(size)]=err
        cut=CONTEXT+SCORE//2;other=x.clone();other[...,cut:]*=-.5
        w=full_sequence(s,other);err=float((ref[...,:cut-MAX_LOOKAHEAD_SAMPLES]-w[...,:cut-MAX_LOOKAHEAD_SAMPLES]).abs().max())
        if err>3e-6:raise ValueError('Actual final future prefix leak')
    return {'chunk_max_abs':errors,'future_prefix_max_abs':err,'lookahead_samples':MAX_LOOKAHEAD_SAMPLES}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','selection','parent-folder','census','new-root','new-manifest','moderate-preflight','moderate-parent','capacity-plan',
              'preflight','dev-root','dev-protocol','legacy-folder','expanded-folder','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('parent-checkpoint-sha256','census-sha256','new-manifest-sha256','moderate-preflight-sha256','moderate-parent-sha256',
              'preflight-sha256','dev-protocol-sha256','legacy-sha256','expanded-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    a=p.parse_args();a.threads=4
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or any(a.output.resolve().is_relative_to(v.resolve()) for v in (a.root,a.new_root,a.dev_root,a.legacy_folder,a.expanded_folder,a.moderate_parent)):
        raise ValueError('Fresh output outside input roots')
    parent,_,plan,targets,bank,common,selected,rows=prepare(a)
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if pf['config']!=common or pf['plan']!=plan or pf['retained_parent_optimizer_updates']!=0:raise ValueError('Exact range preflight mismatch')
    db=dev_binding(a,selected,rows);models={'parent':(parent.eval(),{'checkpoint_sha256':a.moderate_parent_sha256,'model_sha256':model_hash(parent)})}
    for arm,folder,sha,radius in [('legacy',a.legacy_folder,a.legacy_sha256,LEGACY),('expanded',a.expanded_folder,a.expanded_sha256,Q99)]:
        config={**common,**db,'arm':arm,'radius':radius,'preflight_sha256':a.preflight_sha256}
        models[arm]=final_model(folder,sha,config)
    proto=unique_json(exact_bytes(a.dev_protocol,expected_sha=a.dev_protocol_sha256))
    prior_raw={r['sha256'] for rr in selected.values() for r in rr}|{r['sha256'] for r in rows}
    if any(r['sha256'] in prior_raw for r in proto['rows']):raise ValueError('Fresh raw bytes duplicate prior sources')
    prior_run=unique_json(exact_bytes(a.parent_folder/'run.json'))
    prior_receipts=unique_json(exact_bytes(a.parent_folder/'decoded_receipts.json',expected_sha=prior_run['selected_decode_sha256']))
    prior_decode={r['decoded_sha256'] for r in prior_receipts.values()}
    for fn in ('TRAIN_DECODE_RECEIPT.json','LIBRISPEECH_TRAIN_DECODE_RECEIPT.json'):
        previous=unique_json(exact_bytes(a.new_root/fn))
        prior_decode|={r['decoded']['decoded_sha256'] for r in previous['records']}
    # Only after completed lineage validation. No model-based selection.
    dev={};decoded={}
    for r in proto['rows']:
        r={**r,'split':'val'};v,rc=decode(a.dev_root,r)
        if rc['decoded_sha256'] in prior_decode or rc['decoded_sha256'] in {q['decoded_sha256'] for q in decoded.values()}:raise ValueError('Fresh exact decoded duplicate')
        dev[r['id']]=(r,v);decoded[r['id']]=rc
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=renderer_identity(renderer)
    panels={'training':[(c,targets[c['target_sha256']],bank,None) for c in plan['fixed_pairs']],
        'fresh-mixed-dev':[],'fresh-native-isolated':[]}
    realized=[];rejects=[];iso_seen=set()
    with subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);cache={}
        for d,f in proto['pairs']:
            try:cs=eligible_pair(dev,dev[d][0],dev[f][0],cache,pipe)
            except ValueError as e:
                rejects.append({'pair':[d,f],'reason':'source-only input error: '+str(e)});continue
            if cs is None:rejects.append({'pair':[d,f],'reason':'no exact actual moderate window'});continue
            for c in cs:
                t=recover_target(dev,c);realized.append(c);panels['fresh-mixed-dev'].append((c,t,dev,None))
                for k,role in [('primary','dx'),('donor','fx')]:
                    meta=c[k+'_pcm'];id=c[k]['id'];key=(id,meta['start'])
                    if key in iso_seen:continue
                    iso_seen.add(key)
                    w,got=real_crop(dev,c[k],forced_start=meta['start'])
                    if got!=meta:raise ValueError('Native isolated frozen geometry mismatch')
                    q=np.stack((w,np.zeros_like(w))) if role=='dx' else np.stack((np.zeros_like(w),w))
                    iso={'target_sha256':digest(q.tobytes()),'source':id,'source_pcm':meta}
                    panels['fresh-native-isolated'].append((iso,q,dev,role))
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual reference pipe failure')
    realized_path=a.output.with_name(a.output.stem+'-realized-dev.json')
    with realized_path.open('xb') as f:f.write(canonical({'protocol_sha256':a.dev_protocol_sha256,'decoded':decoded,
        'cases':realized,'rejects':rejects,'native_isolated':[c for c,_,_,_ in panels['fresh-native-isolated']]}))
    result={'scope':'actual signed range learnability and fresh source diagnostics, not representative DnR or production',
        'preflight_sha256':a.preflight_sha256,'dev_protocol_sha256':a.dev_protocol_sha256,'dev_realized_sha256':digest(realized_path.read_bytes()),
        'models':{n:r for n,(_,r) in models.items()},'renderer':pin,'panels':{},'mechanics':{},'test_audio_accessed':0,'optimizer_updates':0,
        'prior_decoded_hashes_checked':len(prior_decode),'evaluator_source_sha256':digest(Path(__file__).read_bytes())}
    with tempfile.TemporaryDirectory(prefix='hb-signed-range-render-',dir=a.output.parent) as temp,subprocess.Popen(
        [a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);parity=False
        for name,cases in panels.items():
            if not cases:result['panels'][name]={'cases':0};continue
            actual={n:[] for n in models}
            for i,(c,t,b,role) in enumerate(cases):
                d,f=t;x=d+f
                clean=pipe_rms(pipe,f);base=pipe_rms(pipe,x)
                if not parity and np.any(clean):
                    if not np.array_equal(clean,render_rms(f,renderer,Path(temp))):raise ValueError('Reference file/pipe parity changed')
                    parity=True
                with torch.inference_mode():oracle=full_sequence(Identity(parent),torch.from_numpy(f[None]))[0,0].numpy()
                if np.max(np.abs(oracle-f))>3e-6 or not valid_pcm(oracle):raise ValueError('Actual clean WOLA error')
                ref=score_outputs({'clean':clean,'baseline':base,'candidate':pipe_rms(pipe,oracle)},d,f)
                if (ref['candidate_strict_retained_active_blocks']!=ref['clean_threshold_active_blocks'] or
                    ref['candidate_strict_retained_quiet_blocks']!=ref['quiet_clean_active_blocks'] or ref['candidate_onset_within_5ms']!=ref['visible_onsets']):
                    raise ValueError('Clean reference scoring drift')
                sources=[c['source']] if role else [c[k]['id'] for k in ('primary','donor')]
                meta={'index':i,'ratio_db':None if role else c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256'],
                    'sources':[{'families':families(b[k][0])} for k in sources]}
                for arm,(h,_) in models.items():
                    with torch.inference_mode():
                        v=torch.from_numpy(x[None]);w=full_sequence(SoloStage(h,'n1'),v)[0].numpy();_,_,m=h(stft(v),return_mask=True)
                    p=w[1];good=valid_pcm(p);outputs={'clean':clean,'baseline':base}
                    if good:outputs['candidate']=pipe_rms(pipe,p)
                    met=score_outputs(outputs,d,f);sc=slice(CONTEXT,CONTEXT+SCORE)
                    def err(z,u):
                        e=float(np.sum(u[:,sc].astype(np.float64)**2))
                        return float(np.sum((z[:,sc]-u[:,sc]).astype(np.float64)**2)/e) if e else None
                    def leak(z,u):
                        e=float(np.sum(x[:,sc].astype(np.float64)**2))
                        return float(np.sum(z[:,sc].astype(np.float64)**2)/e) if not np.any(u[:,sc]) and e else None
                    r=torch.maximum(torch.maximum((-m.real).clamp_min(0),(m.real-1).clamp_min(0)),m.imag.abs())
                    actual[arm].append({'stage':'mixed' if not role else role+'-only','index':i,'active':[role] if role else ['dx','fx'],
                        'sources':meta['sources'],'ratio_db':meta['ratio_db'],'case_sha256':hash_json(meta),'candidate_valid':good,
                        'candidate_rejection':None if good else {'nonfinite':int((~np.isfinite(p)).sum()),'pcm_over':int(((p<-1)|(p>32767/32768)).sum())},
                        'role_pcm_overrail_counts':[int(((z<-1)|(z>32767/32768)).sum()) for z in w[:2]],'mask_required_max':float(r.max()),
                        'mask_outside_legacy_bins':int((r>LEGACY+1e-6).sum()),'mask_bins':r.numel(),'renderer':met,
                        'acoustic':{'dx_error_power_ratio':err(w[0],d),'fx_error_power_ratio':err(p,f),'absent_fx_leakage':leak(p,f),
                         'absent_dx_leakage':leak(w[0],d)} if np.isfinite(w).all() else None})
            result['panels'][name]={'oracle_cases':len(cases),'rows':actual,'summary':{n:summarize_mixed(v) for n,v in actual.items()}}
        proc.stdin.close()
        if proc.wait(timeout=30) or not parity:raise ValueError('Reference pipe verification failed')
    for name,(h,_) in models.items():result['mechanics'][name]=mechanics(h,torch.from_numpy(panels['training'][0][1][None]).sum(1))
    if any(model_hash(h)!=r['model_sha256'] for h,r in models.values()) or renderer_identity(renderer)!=pin or digest(realized_path.read_bytes())!=result['dev_realized_sha256']:
        raise ValueError('Frozen model or renderer drift')
    with a.output.open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
