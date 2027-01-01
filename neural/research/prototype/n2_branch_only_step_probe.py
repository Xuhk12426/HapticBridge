"""Two discarded actual branch-only Adam proposals, from exact original N2.

Full gradient is clipped identically to the prior actual identity clone,
then shared gradients are cleared before Adam to leave shared parameters
and optimizer moments/steps bit-identical. No new retained model or budget.
All 8 frozen mixed and 17 isolated guards unchanged.
"""
import argparse,copy,subprocess
from pathlib import Path
import numpy as np,torch
from train_n2_quiet_trust_region import evaluate,compare,clone_optimizer,MECHANISM
from train_n2_signed_range_branch import prepare,attach,check_optimizer
from n2_signed_range_branch import inherit,Q99
from n2_teacher_anchor_preflight import freeze,td,direct,aux
from n2_native_quiet_step_mechanism import ANCHOR
from train_n2_fixed_moderate import recover_case
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest,model_hash
from train_preliminary import renderer_identity
from n1_mixture_renderer import valid_pcm
from poc4_official_n2_diagnostic import pipe_rms
from digital_replay import Renderer

def branch_step(h,o,t,teacher,weight):
    before={k:p.detach().clone() for k,p in h.named_parameters() if not k.startswith('correction_branch.')}
    old={k:copy.deepcopy(o.state[p]) for k,p in h.named_parameters() if k in before}
    h.train();o.zero_grad(set_to_none=True)
    for i in (0,2):
        z=t[i:i+2]; a=tuple(v[i:i+2] for v in teacher); loss=direct(h,z)+weight*aux(h,z,a)
        if not torch.isfinite(loss):raise ValueError('Nonfinite branch loss')
        (.5*loss).backward()
    norm=float(torch.nn.utils.clip_grad_norm_(h.parameters(),5.,error_if_nonfinite=True))
    branch_grad=float(h.correction_branch.weight.grad.norm())
    if not np.isfinite(branch_grad) or branch_grad<=0:raise ValueError('No finite correction gradient')
    for k,p in h.named_parameters():
        if k in before:p.grad=None
    o.step()
    for k,p in h.named_parameters():
        if k in before:
            if not torch.equal(p,before[k]) or any(not torch.equal(o.state[p][x],y) for x,y in old[k].items()):raise ValueError('Shared parameter/Adam drift')
        elif not torch.isfinite(p).all() or float(o.state[p]['step'])!=1 or not all(torch.isfinite(o.state[p][x]).all() for x in ('exp_avg','exp_avg_sq')):raise ValueError('Correction Adam state')
    return {'clipped_full_raw_grad_norm':norm,'clipped_branch_grad_norm':branch_grad,'shared_parameters_unchanged':len(before)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive-folder','dnr-root','receipt','old-bank-root','new-root','new-manifest','renderer-dll','renderer-profile','prior-preflight','capacity-plan','capacity-result','anchor-preflight','mechanism','trust-result','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--trust-sha256',required=True);a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists():raise ValueError('Fresh diagnostic only')
    parent,opt,bank,_,plan,binding=prepare(a);ready=unique_json(exact_bytes(a.anchor_preflight,expected_sha=ANCHOR))
    exact_bytes(a.mechanism,expected_sha=MECHANISM)
    tr=unique_json(exact_bytes(a.trust_result,expected_sha=a.trust_sha256))
    if tr['attempted']!=8 or tr['accepted']!=0 or tr['dev_audio_accessed'] or tr['test_audio_accessed'] or tr['config']['binding']!=binding or tr['config']['anchor_preflight']!=ANCHOR or tr['config']['mechanism']!=MECHANISM:raise ValueError('No branch probe without actual rejected trust trial')
    cap=unique_json(exact_bytes(a.capacity_result,expected_sha=ready['capacity_result_sha256']));fixed=freeze(plan,cap)
    if ready['fixed']!=fixed or ready['binding']!=binding or tr['config']['fixed_sha256']!=digest(canonical(fixed)):raise ValueError('Exact parent/frozen plan drift')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet);pin=renderer_identity(renderer)
    if pin!=binding['renderer_identity']:raise ValueError('Renderer mismatch')
    h=inherit(parent,Q99);o=attach(parent,opt,h);check_optimizer(h,o,0);anchor=digest(canonical(fixed['quiet_anchor']))
    with subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        def prepare_cases(rows,mixed):
            result=[]
            for i,c in enumerate(rows):
                target=recover_case(bank,c);m,f=target
                if not all(valid_pcm(x) for x in (m,f,m+f)):raise ValueError('Input PCM')
                sources=[{'families':bank[c['case'][k]['id']][0]['families']} for k in ('primary','donor')] if mixed else [{'families':['fixed-isolate-'+str(i)]}]
                result.append({'stage':'mixed' if mixed else 'isolated','index':i,'active':['mx','fx'] if mixed else [c['role']],
                    'sources':sources,'hash':digest(canonical(c)),'target':target,'clean':pipe_rms(pipe,f),'base':pipe_rms(pipe,m+f)})
            return result
        cases=prepare_cases(fixed['cases'],True);isolates=prepare_cases(fixed['isolates'],False)
        if len(cases)!=8 or len(isolates)!=17:raise ValueError('Frozen scope count')
        start=evaluate(h,cases,isolates,pipe)
        if canonical(start)!=canonical(tr['initial']):raise ValueError('Trust initial not reproduced exactly')
        results=[]
        for mixed in (True,False):
            r=next(x for x in fixed['updates'] if x['mixed']==mixed)
            t=torch.from_numpy(np.stack([recover_case(bank,c) for c in r['batch']]))
            ch,co=clone_optimizer(h,o);step=branch_step(ch,co,t,td(t),0. if mixed else ready['proposed_weights']['identity'])
            ev=evaluate(ch,cases,isolates,pipe);reasons=compare(start,ev,anchor)
            results.append({'mixed_draw':mixed,'draw_sha256':digest(canonical(r)),'candidate_model_sha256':model_hash(ch),'step':step,'evaluation':ev,'reject':reasons})
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual renderer failure')
    check_optimizer(h,o,0)
    if model_hash(h)!=tr['final_model_sha256'] or renderer_identity(renderer)!=pin:raise ValueError('Parent drift')
    result={'scope':'two discarded branch-only real Adam proposals; same exact frozen train safeguards; no retained steps or dev/test',
        'trust_sha256':a.trust_sha256,'source_sha256':digest(Path(__file__).read_bytes()),'initial':start,'proposals':results,
        'retained_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0}
    with a.output.open('xb') as f:f.write(canonical(result))
if __name__=='__main__':main()
