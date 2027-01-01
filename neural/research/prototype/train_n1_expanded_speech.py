"""Ordinary expanded Phase1 N1 learning; new and existing speech alternate."""
from pathlib import Path
import argparse,json,random,shutil,sys,time
import numpy as np
import scipy
import torch
import continue_expanded_curriculum as cont
import train_expanded_curriculum as old
import preflight_n1_tactile_envelope as p
from paired_dx_replacement import PairedIntegrityError, _fingerprint, _bank_guard
from train_n1_paired_replacement import bind_frozen
from recording_deck_curriculum import RecordingDeckOnDemandGenerator
from on_demand_curriculum import SourceBank, OnDemandGenerator, GeneratorConfig, canonical, digest

SCHEMA='HB-N1-ORDINARY-EXPANDED-DX-1'

def require(ok,message):
    if not ok:raise PairedIntegrityError(message)

def verified_json(path,sha):
    raw=path.read_bytes();require(digest(raw)==sha,'approved artifact SHA mismatch')
    return json.loads(raw)

def runtime_identity(dotnet):
    def exe(name):
        x=shutil.which(name);require(x is not None,'runtime executable unavailable: '+name)
        return old.sha(Path(x))
    return {'python':sys.version,'torch':str(torch.__version__),'numpy':np.__version__,
            'scipy':scipy.__version__,'ffmpeg_sha256':exe('ffmpeg'),
            'ffprobe_sha256':exe('ffprobe'),'dotnet_sha256':exe(dotnet)}

def expanded_attempt(i,row,original,expanded,roles):
    """Original FX/MX, old DX every even attempt; new source every odd attempt.
    A geometry failure in the supplemental candidate is recorded and falls back
    to the exact old speech, not an outcome-selected replacement.
    """
    expected={x['role']:x for x in row['roles']}
    bad_expected={x['role']:x['error'] for x in row['failed']}
    examples=[];bad=[];extra=None
    for role in roles:
        if role=='music' and i%4:continue
        draw=i//4 if role=='music' else i
        if role=='speech' and i%2 and not row['failed']:
            dxdraw=i//2
            try:
                s=expanded.sample(1,'train',dxdraw,roles=('speech',))
            except ValueError as exc:
                if not str(exc).startswith('Frozen source selection failed'):raise
                extra={'draw':dxdraw,'fallback':str(exc)}
            else:
                pin=_fingerprint(s)
                extra={'draw':dxdraw,'sample':pin}
                examples.append((role,s))
                continue
        try:s=original.sample(1,'train',draw,roles=(role,))
        except ValueError as exc:
            require(role in bad_expected and str(exc)==bad_expected[role]
                    and str(exc).startswith('Frozen source selection failed'),'unexpected original generation failure')
            bad.append({'role':role,'error':str(exc)});continue
        require(role in expected and expected[role]['draw']==draw and _fingerprint(s)==expected[role]['hashes'],'original input drift')
        examples.append((role,s))
    require(bad==row['failed'],'original failure drift')
    return examples,bad,extra

def validate_history_prefix(history,rows,expanded,seed):
    cont.history_check(history,len(history),sum('step' in h for h in history))
    require(len(history)<=len(rows),'history outside frozen attempts')
    for h,row in zip(history,rows):
        i=row['attempt']
        if row['failed']:
            require(h.get('failed')==row['failed'],'history failure drift');continue
        extra=h.get('supplemental')
        require((extra is not None)==bool(i%2),'speech alternation drift')
        if extra is not None:require(extra['draw']==i//2 and ('sample' in extra)!=('fallback' in extra),'supplemental receipt')
        x=h.get('exposure',[])
        require([v['role'] for v in x]==[v['role'] for v in row['roles']],'history role sequence drift')
        for v,pin in zip(x,row['roles']):
            e=pin['hashes'];m=v['metadata']
            if v['role']=='speech' and extra is not None and 'sample' in extra:
                e=extra['sample']
                s,_=expanded.deck_bank.sample_family('train','speech',i//2,seed)
                require(m['sources'][0]['id']==s.id and m['sources'][0]['source_sha256']==s.sha256,'supplemental frozen deck drift')
            require(m['mixture_sha256']==e['mixture'] and m['target_sha256']==e['target']
                    and digest(canonical(m))==e['metadata']
                    and [m['context_samples'],m['context_samples']+m['score_samples']]==e['score'],'historical exposure drift')

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);p.common_args(ap)
    ap.add_argument('--candidate-support',type=Path,required=True)
    ap.add_argument('--candidate-support-sha256',required=True)
    ap.add_argument('--updates',type=int,choices=(200,400),required=True)
    for flag in ('candidate-index','plan','support','roster','control-slots','output'):
        ap.add_argument('--'+flag,type=Path,required=True)
    for flag in ('plan-sha256','support-sha256','roster-sha256'):
        ap.add_argument('--'+flag,required=True)
    ap.add_argument('--resume-sha256');ap.add_argument('--validate-only',action='store_true')
    ap.add_argument('--ordinary-expanded',action='store_true');a=ap.parse_args(argv)
    require(a.validate_only or a.ordinary_expanded,'reviewed ordinary expansion required')
    plan=verified_json(a.plan,a.plan_sha256);support=verified_json(a.support,a.support_sha256)
    roster=verified_json(a.roster,a.roster_sha256)
    parent,cfg,train,original,renderer,binding,prior,panel_bytes,panel,parent_eval=p.load_context(a)
    combined=SourceBank.from_indexes([*a.base_index,*a.train_index,a.candidate_index],cache_bytes=384*1024*1024)
    candidate=SourceBank.from_indexes([a.candidate_index],cache_bytes=384*1024*1024)
    _bank_guard(original.bank,combined,sorted(candidate.by_id))
    src_support=verified_json(a.candidate_support,a.candidate_support_sha256)
    require({z['id'] for z in src_support}==set(candidate.by_id),'candidate support coverage')
    for z in src_support:
        require(candidate.by_id[z['id']].sha256==z['sha256'],'candidate support hash')
    expanded=RecordingDeckOnDemandGenerator(candidate,seed=cfg['seed'],config=GeneratorConfig(),
        prior_exposed_ids=[z['id'] for z in src_support if z['prior_exact_train']],
        prior_exposed_families=prior['families'])
    rows,slots,full_budget=bind_frozen(a,binding,original,plan,support,roster)
    require(full_budget==len(rows)==400,'exact 400 original successful controls required')
    budget=400;run_to=a.updates

    base=SourceBank.from_indexes(a.base_index,cache_bytes=128*1024*1024)
    dev=OnDemandGenerator(base,seed=cfg['dev_seed'],config=GeneratorConfig())
    roles=binding['roles'];global_parent=920
    source_files={**p.files(),**{f:old.sha(Path(__file__).with_name(f)) for f in ('paired_dx_replacement.py','train_n1_paired_replacement.py','train_n1_expanded_speech.py')}}
    config={'schema':SCHEMA,'scope':'isolated Phase1 ordinary alternating new speech expansion; not causal corpus comparison or qualification',
            'stage':'n1','phase':1,'parent_checkpoint_sha256':p.PARENT,'parent_global_step':920,
            'original_parent_config':cfg,'parent_panel_sha256':binding['panel_sha256'],
            'base_index_sha256':binding['base_index_sha256'],'additive_train_index_sha256':binding['additive_train_index_sha256'],
            'candidate_index_sha256':old.sha(a.candidate_index),'combined_index_sha256':[i['sha256'] for i in combined.indexes],
            'prior_exposure_sha256':binding['prior_exposure_sha256'],'train_census':combined.census(),
            'candidate_support_sha256':a.candidate_support_sha256,'speech_schedule':'even original; odd supplemental alternating seeded family and recording deck; geometry failure original fallback','plan_sha256':a.plan_sha256,'support_sha256':a.support_sha256,'roster_sha256':a.roster_sha256,
            'control_receipts_sha256':support['all_attempts_receipt_sha256'],'runtime':runtime_identity(a.dotnet),
            'roles':roles,'seed':cfg['seed'],'dev_seed':cfg['dev_seed'],'renderer':binding['renderer'],'source_files':source_files,
            'additional_update_budget':budget,'attempt_budget':len(rows),'check_every':200,
            'loss':cfg['loss'],'lr':cfg['lr'],'threads':cfg['threads'],'quiet_rms':cfg['quiet_rms'],
            'music_replay_every':cfg['music_replay_every'],'checkpoint_every':25}
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    head,opt=cont.model_and_optimizer(parent,cfg)
    if a.resume_sha256:
        state=cont.load_exact_checkpoint(a.output/'current.pt',a.resume_sha256)
        step,attempts=cont.contract_resume(state,config,(a.output/'dev-plan.json').read_bytes(),panel_bytes,
            (a.output/'prior-exposures.json').read_bytes(),old.canonical(prior),budget)
        history,evals=state['history'],state['evaluations'];validate_history_prefix(history,rows,expanded,cfg['seed'])
        require(attempts<=len(rows),'resumed attempts outside plan')
        head.load_state_dict(state['model'],strict=True);opt.load_state_dict(state['optimizer']);old.verify_opt(head,opt,global_parent+step)
        torch.set_rng_state(state['torch_rng']);random.setstate(state['python_rng'])
    else:
        step=attempts=0;history=[];evals=[{'step':0,'global_step':920,'evaluation':parent_eval,'receipt':'exact evaluated parent'}]
        torch.set_rng_state(parent['torch_rng']);random.setstate(parent['python_rng'])
    if a.validate_only:
        print(json.dumps({'validated':True,'config':config,'step':step,'attempts':attempts},indent=2));return
    if not a.resume_sha256:
        a.output.mkdir(mode=0o700,parents=True,exist_ok=False)
        (a.output/'dev-plan.json').write_bytes(panel_bytes);old.save_json(a.output/'config.json',config)
        old.save_json(a.output/'prior-exposures.json',prior)
    def checkpoint():
        old.verify_opt(head,opt,global_parent+step)
        z={'config':config,'panel_sha256':binding['panel_sha256'],'step':step,'attempts':attempts,'model':head.state_dict(),
            'optimizer':opt.state_dict(),'history':history,'evaluations':evals,'torch_rng':torch.get_rng_state(),'python_rng':random.getstate()}
        h=cont.atomic_checkpoint(a.output/'current.pt',z)
        old.save_json(a.output/'exposure.json',cont.exposure_receipt(parent['history'],history,combined));return h
    if not a.resume_sha256:checkpoint()
    else:old.save_json(a.output/'exposure.json',cont.exposure_receipt(parent['history'],history,combined))
    start=time.monotonic()
    def evaluate_current():
        ev=old.evaluate(head,dev,panel,'n1',renderer)
        evals.append({'step':step,'global_step':global_parent+step,'evaluation':ev});h=checkpoint()
        cont.publish_evaluated_checkpoint(a.output,h)
        print('evaluated',step,json.dumps(ev['summary']),h,flush=True)
    if step in (200,400) and not any(v['step']==step for v in evals):evaluate_current()
    elif step in (200,400) and a.resume_sha256:cont.publish_evaluated_checkpoint(a.output,a.resume_sha256)
    require(step<=run_to,'cannot reverse optimizer progress')
    while attempts<len(rows) and step<run_to:
        i=attempts;head.train();opt.zero_grad(set_to_none=True)
        examples,bad,extra=expanded_attempt(i,rows[i],original,expanded,roles);attempts+=1
        if bad:
            history.append({'attempt':attempts,'failed':bad});continue
        vals=np.zeros(3);exposure=[]
        for role,s in examples:
            losses=old.terms(head,s,'n1');loss=losses[0]+losses[1]+20*losses[2]
            require(bool(torch.isfinite(loss)),'nonfinite original objective')
            (loss/len(examples)).backward();vals+=np.array([float(v.detach()) for v in losses])/len(examples)
            exposure.append({'role':role,'score_seconds':(s.score_stop-s.score_start)/48000,'metadata':s.metadata})
        norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();step+=1
        history.append({'attempt':attempts,'step':step,'loss':vals.tolist(),'raw_gradient_norm':norm,'exposure':exposure,'supplemental':extra})
        if step%20==0:print('step','expanded',step,'attempts',attempts,'global',920+step,'loss',vals.tolist(),'seconds',round(time.monotonic()-start,2),flush=True)
        if step%25==0:checkpoint()
    require(step==run_to,'incomplete planned checkpoint')
    validate_history_prefix(history,rows,expanded,cfg['seed'])
    if not any(v['step']==step for v in evals):
        checkpoint();evaluate_current()
    h=old.sha(a.output/'current.pt')
    old.save_json(a.output/'result.json',{'config':config,'step':step,'global_step':920+step,'attempts':attempts,
        'evaluations':evals,'checkpoint_sha256':h,'exposure_sha256':old.sha(a.output/'exposure.json')})
if __name__=='__main__':main()
