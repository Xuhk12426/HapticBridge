"""Actual renderer on repeated fixed-set teacher stages; no dev/test audio."""
import argparse,io,subprocess,tempfile
from pathlib import Path
import numpy as np,torch
from train_n1_fixed_teacher import prepare_fixed,source_hash,BASE_SHARED,BASE_BRANCH,range_optimizer,teacher_data,measure,RANGE_PREFLIGHT
from n1_signed_range_branch import RangeHead,Q99
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest,model_hash
from train_preliminary import renderer_identity,families,CONTEXT,SCORE
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed,render_rms
from n1_mask_attribution import Identity
from poc4_official_n2_diagnostic import pipe_rms
from poc4_renderer_diagnostic import hash_json
from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from digital_replay import Renderer


def load_stage(folder,expected,stage,sha=None):
    run=unique_json(exact_bytes(folder/'run.json'))
    if run!=expected:raise ValueError('Stage config drift')
    path=folder/f'evaluated-{stage:03d}.pt';raw=exact_bytes(path,expected_sha=sha,cap=128*1024**2)
    cp=torch.load(io.BytesIO(raw),weights_only=True,map_location='cpu')
    plan=unique_json(exact_bytes(folder/'plan.json',expected_sha=run['plan_sha256']))
    if (cp['config']!=run or cp['cursor']!=stage or cp['global_step']!=BASE_SHARED+stage or len(cp['history'])!=stage or
        any(h['case_sha256']!=digest(canonical(r)) for h,r in zip(cp['history'],plan['updates'])) or
        [z['step'] for z in cp['evaluations']]!=list(range(48,stage+1,48))):
        raise ValueError('Exact retained stage lineage mismatch')
    h=RangeHead(Q99);opt=torch.optim.Adam(h.parameters(),lr=run['lr']);h.load_state_dict(cp['model'],strict=True);opt.load_state_dict(cp['optimizer'])
    range_optimizer(h,opt,BASE_BRANCH+stage)
    if not all(torch.isfinite(p).all() for p in h.parameters()):raise ValueError('Nonfinite model')
    return h.eval(),{'sha256':digest(raw),'model_sha256':model_hash(h)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent-checkpoint-sha256','census-sha256','new-manifest-sha256','moderate-preflight-sha256','moderate-parent-sha256','expanded-parent-sha256','dev-protocol-sha256','preflight-sha256','direct-sha256','teacher-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    for k in ('root','manifest','selection','parent-folder','census','new-root','new-manifest','moderate-preflight','moderate-parent','capacity-plan',
              'range-preflight','expanded-parent','dev-protocol','oracle','preflight','direct-folder','teacher-folder','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--stage',type=int,choices=(96,192,288),required=True)
    a=p.parse_args();a.threads=4
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or any(a.output.resolve().is_relative_to(v.resolve()) for v in (a.root,a.new_root,a.expanded_parent,a.direct_folder,a.teacher_folder)):
        raise ValueError('Fresh output outside inputs')
    parent,_,plan,targets,bank,common=prepare_fixed(a)
    ready=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    teachers={c['target_sha256']:teacher_data(torch.from_numpy(targets[c['target_sha256']][None])) for c in plan['fixed_cases']}
    common={**common,'teacher_mask_hashes':{k:digest(v[0].numpy().tobytes()) for k,v in teachers.items()}}
    if ready['config']!=common or ready['plan']!=plan or source_hash()!=common['source_sha256']:raise ValueError('Exact fixed plan mismatch')
    models={'parent':(parent.eval(),{'sha256':a.expanded_parent_sha256,'model_sha256':model_hash(parent)})}
    for arm,folder,sha in [('direct',a.direct_folder,a.direct_sha256),('teacher',a.teacher_folder,a.teacher_sha256)]:
        cfg={**common,'arm':arm,'lambda':0. if arm=='direct' else ready['lambda'],'preflight_sha256':a.preflight_sha256}
        res=unique_json(exact_bytes(folder/f'result-{a.stage:03d}.json'))
        if res['config']!=cfg or res['checkpoint_sha256']!=sha or res['cursor']!=a.stage or res['test_audio_accessed'] or res['dev_audio_accessed']:
            raise ValueError('Completed matched stage mismatch')
        models[arm+'-mid']=load_stage(folder,cfg,a.stage-48)
        models[arm]=load_stage(folder,cfg,a.stage,sha)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet);pin=renderer_identity(renderer)
    cap=unique_json(exact_bytes(a.capacity_plan))
    if pin!=cap['renderer_identity']:raise ValueError('Renderer drift')
    panels={'mixed':plan['fixed_cases'],'isolated-dx-fx':[c for c in plan['isolated_cases'] if c['primary']['role'] in ('dx','fx')]}
    result={'scope':'actual frozen training-only repeated fixed cases, no independent generalization/promotion',
        'stage':a.stage,'models':{n:r for n,(_,r) in models.items()},'preflight_sha256':a.preflight_sha256,'renderer':pin,
        'panels':{},'optimizer_updates':0,'test_audio_accessed':0,'dev_audio_accessed':0}
    # All exact training source identities in target hashes; no old-bank raw
    # read for evaluation beyond prepare_fixed's verified original source set.
    with tempfile.TemporaryDirectory(prefix='hb-fixed-teacher-render-',dir=a.output.parent) as temp,subprocess.Popen(
        [a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);parity=False
        for name,cases in panels.items():
            rs={k:[] for k in models}
            for i,c in enumerate(cases):
                d,f=targets[c['target_sha256']];x=d+f
                clean,base=pipe_rms(pipe,f),pipe_rms(pipe,x)
                if not parity and np.any(clean):
                    if not np.array_equal(clean,render_rms(f,renderer,Path(temp))):raise ValueError('Actual pipe/file parity failed')
                    parity=True
                with torch.inference_mode():o=full_sequence(Identity(parent),torch.from_numpy(f[None]))[0,0].numpy()
                if not valid_pcm(o) or np.max(np.abs(o-f))>3e-6:raise ValueError('Clean oracle WOLA error')
                ref=score_outputs({'clean':clean,'baseline':base,'candidate':pipe_rms(pipe,o)},d,f)
                if ref['candidate_strict_retained_active_blocks']!=ref['clean_threshold_active_blocks'] or ref['candidate_strict_retained_quiet_blocks']!=ref['quiet_clean_active_blocks'] or ref['candidate_onset_within_5ms']!=ref['visible_onsets']:
                    raise ValueError('Actual clean oracle failed')
                role=None if c['mixed'] else c['primary']['role']
                src=[{'families':[c[k]['component']]} for k in ('primary','donor') if k in c]
                m={'index':i,'target_sha256':c['target_sha256'],'role':role,'sources':src,'ratio_db':c['pair']['requested_ratio_db'] if c['mixed'] else None}
                for n,(h,_) in models.items():
                    with torch.inference_mode():w=full_sequence(SoloStage(h,'n1'),torch.from_numpy(x[None]))[0].numpy()
                    v=w[1];good=valid_pcm(v);outs={'clean':clean,'baseline':base}
                    if good:outs['candidate']=pipe_rms(pipe,v)
                    met=score_outputs(outs,d,f);sc=slice(CONTEXT,CONTEXT+SCORE)
                    e=float(np.sum(f[:,sc].astype(np.float64)**2));out=float(np.sum(v[:,sc].astype(np.float64)**2))
                    rs[n].append({'stage':'mixed' if not role else role+'-only','active':[role] if role else ['dx','fx'],'index':i,
                        'case_sha256':hash_json(m),'sources':m['sources'],'candidate_valid':good,'candidate_rejection':None if good else {'invalid_pcm':True},
                        'ratio_db':m['ratio_db'],'renderer':met,'physical_acoustic_rms':float(np.sqrt(e/(2*SCORE))),
                        'physical_output_power_ratio':out/e if e>0 else None})
            result['panels'][name]={'oracle_cases':len(cases),'rows':rs,'summary':{k:summarize_mixed(v) for k,v in rs.items()}}
        proc.stdin.close()
        if proc.wait(timeout=30) or not parity:raise ValueError('Renderer probe failed')
    if any(model_hash(h)!=r['model_sha256'] for h,r in models.values()) or renderer_identity(renderer)!=pin:raise ValueError('Frozen stage changed')
    with a.output.open('xb') as f:f.write(canonical(result))

if __name__=='__main__':main()
