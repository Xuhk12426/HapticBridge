"""Matched 16-step fixed teacher probe; exact saved prefix, no dev audio.

No model selection by intermediate scores. Report 8/16 actual numerical
and 16-step actual renderer metrics; continuation requires independent review.
"""
import argparse,subprocess,tempfile,time
from pathlib import Path
import numpy as np,torch
from train_n1_fixed_teacher import prepare_fixed,source_hash,teacher_data,clone,optimize,measure,save,range_optimizer
from train_n1_gain_diversity import canonical,digest,model_hash
from train_dnr_prototype import exact_bytes,unique_json
from train_preliminary import renderer_identity,CONTEXT,SCORE
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed,render_rms
from n1_mask_attribution import Identity
from poc4_official_n2_diagnostic import pipe_rms
from poc4_renderer_diagnostic import hash_json
from causal_separator import full_sequence
from n1_n2_poc import SoloStage
from digital_replay import Renderer


def score(hs,plan,targets,renderer,folder):
    panels={'mixed':plan['fixed_cases'],'isolated-dx-fx':[c for c in plan['isolated_cases'] if c['primary']['role'] in ('dx','fx')]}
    results={};pin=renderer_identity(renderer);parity=False
    with subprocess.Popen([renderer[2],str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for name,cases in panels.items():
            rows={k:[] for k in hs}
            for i,c in enumerate(cases):
                d,f=targets[c['target_sha256']];x=d+f;clean=pipe_rms(pipe,f);base=pipe_rms(pipe,x)
                if not parity and np.any(clean):
                    if not np.array_equal(clean,render_rms(f,renderer,folder)):raise ValueError('File/pipe parity changed')
                    parity=True
                with torch.inference_mode():o=full_sequence(Identity(hs['parent']),torch.from_numpy(f[None]))[0,0].numpy()
                if not valid_pcm(o) or np.max(np.abs(o-f))>3e-6:raise ValueError('WOLA clean oracle failed')
                ref=score_outputs({'clean':clean,'baseline':base,'candidate':pipe_rms(pipe,o)},d,f)
                if ref['candidate_strict_retained_active_blocks']!=ref['clean_threshold_active_blocks'] or ref['candidate_strict_retained_quiet_blocks']!=ref['quiet_clean_active_blocks']:
                    raise ValueError('Actual clean oracle scoring failed')
                role=None if c['mixed'] else c['primary']['role']
                src=[{'families':[c[k]['component']]} for k in ('primary','donor') if k in c]
                meta={'target_sha256':c['target_sha256'],'ratio_db':c['pair']['requested_ratio_db'] if c['mixed'] else None,
                    'sources':src,'role':role}
                for arm,h in hs.items():
                    with torch.inference_mode():p=full_sequence(SoloStage(h.eval(),'n1'),torch.from_numpy(x[None]))[0].numpy()[1]
                    good=valid_pcm(p);outputs={'clean':clean,'baseline':base}
                    if good:outputs['candidate']=pipe_rms(pipe,p)
                    dr=score_outputs(outputs,d,f)
                    rows[arm].append({'stage':'mixed' if not role else role+'-only','index':i,'active':[role] if role else ['dx','fx'],
                        'case_sha256':hash_json(meta),'sources':src,'ratio_db':meta['ratio_db'],'candidate_valid':good,
                        'candidate_rejection':None if good else {'invalid':True},'renderer':dr})
            results[name]={'oracle_cases':len(cases),'summary':{arm:summarize_mixed(rr) for arm,rr in rows.items()},'rows':rows}
        proc.stdin.close()
        if proc.wait(timeout=30) or not parity:raise ValueError('Renderer probe failed')
    if renderer_identity(renderer)!=pin:raise ValueError('Renderer drift')
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent-checkpoint-sha256','census-sha256','new-manifest-sha256','moderate-preflight-sha256','moderate-parent-sha256','expanded-parent-sha256','dev-protocol-sha256','preflight-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    for k in ('root','manifest','selection','parent-folder','census','new-root','new-manifest','moderate-preflight','moderate-parent','capacity-plan',
              'range-preflight','expanded-parent','dev-protocol','oracle','preflight','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();a.threads=4
    torch.set_num_threads(4);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or any(a.output.resolve().is_relative_to(q.resolve()) for q in (a.root,a.new_root,a.expanded_parent)):raise ValueError('Fresh isolated output required')
    parent,old,plan,targets,bank,common=prepare_fixed(a)
    teachers={c['target_sha256']:teacher_data(torch.from_numpy(targets[c['target_sha256']][None])) for c in plan['fixed_cases']}
    common={**common,'teacher_mask_hashes':{k:digest(v[0].numpy().tobytes()) for k,v in teachers.items()}}
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if pf['config']!=common or pf['plan']!=plan or pf['retained_parent_optimizer_updates']!=0:raise ValueError('Exact fixed preflight mismatch')
    a.output.mkdir()
    models={'parent':parent.eval()};receipts={}
    initial_hash=model_hash(parent)
    for arm,lam in [('direct',0.),('teacher',pf['lambda'])]:
        h,opt=clone(parent,old);out=a.output/arm;out.mkdir()
        cfg={**common,'arm':arm,'lambda':lam,'preflight_sha256':a.preflight_sha256}
        (out/'run.json').write_bytes(canonical(cfg));(out/'plan.json').write_bytes(canonical(plan))
        hist=[];metrics={};started=time.perf_counter()
        for r in plan['updates'][:16]:
            t=torch.from_numpy(np.stack([targets[c['target_sha256']] for c in r['batch']]))
            td=tuple(torch.cat([teachers[c['target_sha256']][i] for c in r['batch']],0) for i in range(4)) if r['mixed'] and lam else None
            z=optimize(h,opt,t,td,lam);step=r['step']
            hist.append({'step':step,'global_step':1008+step,'case_sha256':digest(canonical(r)),**z})
            if step in (8,16):
                metrics[str(step)]=measure(h,plan['fixed_cases']+plan['isolated_cases'],targets,teachers)
        sha=save(out,cfg,h,opt,16,hist,[],time.perf_counter()-started)
        range_optimizer(h,opt,112);models[arm]=h.eval()
        receipts[arm]={'checkpoint_sha256':sha,'model_sha256':model_hash(h),'metrics':metrics,'gradient_clip_count':sum(z['gradient_norm']>5 for z in hist)}
    if model_hash(parent)!=initial_hash:raise ValueError('Parent mutated')
    torch.set_num_threads(1)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    cap=unique_json(exact_bytes(a.capacity_plan))
    if renderer_identity(renderer)!=cap['renderer_identity']:raise ValueError('Actual renderer mismatch')
    results=score(models,plan,targets,renderer,a.output)
    if any(model_hash(models[n])!=r['model_sha256'] for n,r in receipts.items()):raise ValueError('Prefix model changed')
    result={'scope':'matched 16-step actual research prefix; no further optimization until independent improvement review',
        'preflight_sha256':a.preflight_sha256,'receipts':receipts,'renderer':renderer_identity(renderer),
        'actual_16_step_renderer':results,'test_audio_accessed':0,'dev_audio_accessed':0}
    with (a.output/'result.json').open('xb') as f:f.write(canonical(result))

if __name__=='__main__':main()
