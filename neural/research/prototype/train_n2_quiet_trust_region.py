"""Bounded actual Adam backtracking with exact existing renderer training guards.

Eight attempted frozen draws; rejected candidate models AND optimizer states
are discarded. Training-only mechanistic diagnostic, not qualification.
"""
import argparse,copy,random,time,subprocess
from pathlib import Path
import numpy as np,torch
from train_n2_signed_range_branch import prepare,attach,check_optimizer
from n2_signed_range_branch import inherit,Q99
from n2_teacher_anchor_preflight import freeze,td,clone_step,direct
from n2_native_quiet_step_mechanism import ANCHOR,waveform
from train_n2_fixed_moderate import recover_case
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest,model_hash
from train_preliminary import renderer_identity
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed
from poc4_official_n2_diagnostic import pipe_rms
from digital_replay import Renderer

GRID=(1.,.5,.25,.125,.0625,.03125,.015625)
ATTEMPTS=8
MECHANISM='dc69fd3479aa98c00d9d1062c2e2ce89cf0af71ec8461c6cbe28447973bae1c9'
EPS=1e-9

def evaluate(h,cases,isolates,pipe):
    out=[]
    with torch.inference_mode():
        for r in cases+isolates:
            m,f=r['target'];v=waveform(h,m+f)
            # Both roles must be valid, not merely the rendered effects.
            good=valid_pcm(v[1]) and valid_pcm(v[2])
            signals={'clean':r['clean'],'baseline':r['base']}
            if good:signals['candidate']=pipe_rms(pipe,v[2])
            out.append({'stage':r['stage'],'index':r['index'],'active':r['active'],'sources':r['sources'],
                'case_sha256':r['hash'],'candidate_valid':bool(good),
                'renderer':score_outputs(signals,m,f),'direct_loss':float(direct(h,torch.from_numpy(r['target'][None])))})
    mixed=out[:len(cases)];iso=out[len(cases):]
    return {'mixed':mixed,'isolates':iso,'summary':summarize_mixed(mixed),
        'mean_direct_loss':float(np.mean([r['direct_loss'] for r in mixed]))}

def compare(prev,new,anchor):
    reasons=[]
    if not all(r['candidate_valid'] for r in new['mixed']+new['isolates']):return ['PCM']
    for a,b in zip(prev['mixed']+prev['isolates'],new['mixed']+new['isolates']):
        if a['case_sha256']!=b['case_sha256']:raise ValueError('Case order drift')
        x,y=a['renderer'],b['renderer']
        for k in ('clean_threshold_active_blocks','quiet_clean_active_blocks','visible_onsets','clean_energy'):
            if x[k]!=y[k]:raise ValueError('Changing reference')
        if b['stage']=='isolated':
            for k in ('strict_retained_active_blocks','strict_retained_quiet_blocks','onset_within_5ms','strict_retained_directional_blocks'):
                if y['candidate_'+k]<x['candidate_'+k]:reasons.append('isolate:'+str(b['index'])+':'+k)
            for k in ('reversed_direction_blocks','nuisance_only_positive_blocks','nuisance_only_energy','inactive_excess_energy'):
                if y['candidate_'+k]>x['candidate_'+k]+EPS:reasons.append('isolate:'+str(b['index'])+':'+k)
            if b['active']==['mx'] and y['candidate_energy']>x['candidate_energy']+EPS:reasons.append('music_energy:'+str(b['index']))
            if b['case_sha256']==anchor and (y['candidate_strict_retained_active_blocks']!=9 or y['candidate_onset_within_5ms']!=1 or y['candidate_reversed_direction_blocks']):reasons.append('anchor')
    a=prev['summary']['candidate'];b=new['summary']['candidate']
    for k in ('all_case_strict_retained_blocks','all_case_quiet_retained_blocks','all_case_onsets_within_5ms'):
        if b[k]<a[k]:reasons.append('mixed:'+k)
    # Strict per-case quiet guard is stronger than no family aggregate loss.
    for x,y in zip(prev['mixed'],new['mixed']):
        if y['renderer']['candidate_strict_retained_quiet_blocks']<x['renderer']['candidate_strict_retained_quiet_blocks']:reasons.append('mixed_case_quiet:'+str(y['index']))
        if y['renderer']['candidate_reversed_direction_blocks']>x['renderer']['candidate_reversed_direction_blocks']:reasons.append('mixed_case_reversal:'+str(y['index']))
    if not new['mean_direct_loss']<prev['mean_direct_loss']-1e-6:reasons.append('no_objective_improvement')
    return reasons

def clone_optimizer(h,o):
    ch=copy.deepcopy(h);co=torch.optim.Adam(ch.parameters(),lr=o.param_groups[0]['lr'])
    co.load_state_dict(copy.deepcopy(o.state_dict()));return ch,co

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive-folder','dnr-root','receipt','old-bank-root','new-root','new-manifest','renderer-dll','renderer-profile','prior-preflight','capacity-plan','capacity-result','anchor-preflight','mechanism','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists():raise ValueError('Fresh diagnostic only')
    parent,opt,bank,_,plan,binding=prepare(a)
    ready=unique_json(exact_bytes(a.anchor_preflight,expected_sha=ANCHOR))
    exact_bytes(a.mechanism,expected_sha=MECHANISM)
    cap=unique_json(exact_bytes(a.capacity_result,expected_sha=ready['capacity_result_sha256']));fixed=freeze(plan,cap)
    if ready['fixed']!=fixed or ready['binding']!=binding or ready['retained_optimizer_updates']!=0:raise ValueError('Exact parent plan drift')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=renderer_identity(renderer)
    if pin!=binding['renderer_identity']:raise ValueError('Renderer mismatch')
    h=inherit(parent,Q99);o=attach(parent,opt,h);check_optimizer(h,o,0)
    lr=o.param_groups[0]['lr'];anchor=digest(canonical(fixed['quiet_anchor']))
    a.output.mkdir(mode=0o700);history=[];accepted=0
    config={'scope':'fixed train only constrained actual Adam; no dev/test; no production','anchor_preflight':ANCHOR,'mechanism':MECHANISM,'fixed_sha256':digest(canonical(fixed)),'source_sha256':digest(Path(__file__).read_bytes()),'grid':GRID,'attempts':ATTEMPTS,'nominal_lr':lr,'renderer':pin,'binding':binding,'guard':'all isolated per-case strict quiet onset direction nondecreasing, no increased inactive excess/nuisance; music energy nonincrease; mixed pooled strict quiet onset plus per-case quiet and reversal; mean direct decrease >1e-6; both roles PCM'}
    (a.output/'config.json').write_bytes(canonical(config));(a.output/'fixed.json').write_bytes(canonical(fixed))
    def save(attempt,ev):
        tmp=a.output/'current.pt.partial';dst=a.output/'current.pt'
        check_optimizer(h,o,accepted)
        torch.save({'config':config,'accepted':accepted,'attempted':attempt,'model':h.state_dict(),'optimizer':o.state_dict(),'history':history,'evaluation':ev,'python_rng':random.getstate(),'torch_rng':torch.get_rng_state()},tmp)
        tmp.chmod(0o600);tmp.replace(dst)
        return digest(dst.read_bytes())
    with subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        def prepare_cases(rows,mixed):
            result=[]
            for i,c in enumerate(rows):
                target=recover_case(bank,c);m,f=target
                if not all(valid_pcm(x) for x in (m,f,m+f)):raise ValueError('Input PCM')
                if mixed:
                    sources=[{'families':bank[c['case'][k]['id']][0]['families']} for k in ('primary','donor')];active=['mx','fx']
                else:
                    active=[c['role']];sources=[{'families':['fixed-isolate-'+str(i)]}]
                result.append({'stage':'mixed' if mixed else 'isolated','index':i,'active':active,'sources':sources,'hash':digest(canonical(c)),
                    'target':target,'clean':pipe_rms(pipe,f),'base':pipe_rms(pipe,m+f)})
            return result
        cases=prepare_cases(fixed['cases'],True);isolates=prepare_cases(fixed['isolates'],False)
        if len(cases)!=8 or len(isolates)!=17:raise ValueError('Frozen guard count')
        start=evaluate(h,cases,isolates,pipe);last=start
        anchor_initial=next(r for r in start['isolates'] if r['case_sha256']==anchor)
        if anchor_initial['renderer']['candidate_strict_retained_active_blocks']!=9:raise ValueError('Native anchor not reproduced')
        if not all(r['candidate_valid'] for r in start['mixed']+start['isolates']):raise ValueError('Invalid parent PCM')
        sha=save(0,start)
        print('initial',start['mean_direct_loss'],start['summary']['candidate']['all_case_strict_retained_blocks'],flush=True)
        for attempt,r in enumerate(fixed['updates'][:ATTEMPTS],1):
            t=torch.from_numpy(np.stack([recover_case(bank,c) for c in r['batch']]))
            teacher=td(t);weight=0. if r['mixed'] else ready['proposed_weights']['identity']
            tr=[];rng=torch.get_rng_state();py=random.getstate();before=model_hash(h)
            selected=None
            for alpha in GRID:
                ch,co=clone_optimizer(h,o);torch.set_rng_state(rng);random.setstate(py)
                co.param_groups[0]['lr']=lr*alpha
                update=clone_step(ch,co,t,teacher,weight);co.param_groups[0]['lr']=lr
                check_optimizer(ch,co,accepted+1)
                ev=evaluate(ch,cases,isolates,pipe);reasons=compare(last,ev,anchor)
                tr.append({'alpha':alpha,'step':update,'evaluation':ev,'reject':reasons})
                if not reasons:
                    h,o,last=ch,co,ev;accepted+=1;selected=alpha;break
            if selected is None:
                torch.set_rng_state(rng);random.setstate(py)
                if model_hash(h)!=before:raise ValueError('Rejected weights changed')
                check_optimizer(h,o,accepted)
            history.append({'attempt':attempt,'draw_sha256':digest(canonical(r)),'mixed_draw':r['mixed'],'accepted_alpha':selected,'trials':tr,'accepted_cursor':accepted})
            sha=save(attempt,last)
            print('attempt',attempt,'alpha',selected,'accepted',accepted,'rejections',[x['reject'][:3] for x in tr if x['reject']],flush=True)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual renderer failed')
    final={'config':config,'initial':start,'final':last,'history':history,'accepted':accepted,'attempted':ATTEMPTS,
        'final_checkpoint_sha256':sha,'final_model_sha256':model_hash(h),'dev_audio_accessed':0,'test_audio_accessed':0}
    (a.output/'result.json').write_bytes(canonical(final))
if __name__=='__main__':main()
