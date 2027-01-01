"""Matched Phase1 N1 DX replacement; only fit the exact reviewed frozen plan."""
from pathlib import Path
import argparse,json,random,shutil,sys,time
import numpy as np
import scipy
import torch
import continue_expanded_curriculum as cont
import train_expanded_curriculum as old
import preflight_n1_tactile_envelope as p
from paired_dx_replacement import PairedDXGenerator, PairedIntegrityError, _fingerprint
from on_demand_curriculum import SourceBank, OnDemandGenerator, GeneratorConfig, canonical, digest

SCHEMA='HB-N1-MATCHED-DX-REPLACEMENT-1'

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

def bind_frozen(a,binding,original,plan,support,roster):
    actual={'roster_sha256':a.roster_sha256,'parent_sha256':p.PARENT,
            'candidate_index_sha256':old.sha(a.candidate_index),
            'utility_sha256':old.sha(Path(__file__).with_name('paired_dx_replacement.py'))}
    cb=plan.get('control_binding',plan['binding'])
    require(plan['binding']==actual and canonical(roster['binding'])==canonical(binding),'current plan/roster binding drift')
    require(set(cb)==set(actual) and all(cb[k]==actual[k] for k in actual if k!='candidate_index_sha256')
            and len(cb['candidate_index_sha256'])==64,'control receipt binding drift')
    A=plan['attempts'];require(type(A) is int and 0<A<=roster['attempt_horizon'],'attempt horizon')
    rows=[json.loads((a.control_slots/f'attempt-{i:04}.json').read_bytes()) for i in range(A)]
    require(digest(canonical(rows))==support['all_attempts_receipt_sha256'],'attempt receipts drift')
    good=[r['attempt'] for r in rows if not r['failed']];bad=[r for r in rows if r['failed']]
    require([r['attempt'] for r in rows]==list(range(A)) and all(r['binding']==cb for r in rows)
            and good==[s['index'] for s in plan['slots']] and bad==plan['failed_attempts']
            and len(good)==plan['successful_attempts']==support['successful'] and support['attempts']==A and bool(good),
            'attempt/step contract')
    slots={s['index']:s for s in plan['slots']}
    rs={(r['attempt']-1,r['role'],r['draw']):(r['id'],r['sha256']) for r in roster['slots']}
    require(len(rs)==len(roster['slots']),'duplicate roster slot')
    for row in rows:
        i=row['attempt'];active=[r for r in binding['roles'] if not(r=='music' and i%4)]
        require(sorted([x['role'] for x in row['roles']]+[x['role'] for x in row['failed']])==sorted(active),'role coverage')
        for role in active:
            draw=i//4 if role=='music' else i
            source,_=original.deck_bank.sample_family('train',role,draw,binding['seed'])
            require(rs[(i,role,draw)]==(source.id,source.sha256),'original deck drift')
        if i in slots:require(slots[i]['control']==row['dx'],'DX control hash drift')
    require(support['matched']==sum(s['replacement'] is not None for s in plan['slots']),'matched support mismatch')
    return rows,slots,len(good)

def frozen_attempt(i,row,slots,original,paired,roles,arm):
    use=original if row['failed'] else paired
    expected={x['role']:x for x in row['roles']};bad_expected={x['role']:x['error'] for x in row['failed']}
    examples=[];bad=[]
    for role in roles:
        if role=='music' and i%4:continue
        draw=i//4 if role=='music' else i
        try:s=use.sample(1,'train',draw,roles=(role,))
        except ValueError as exc:
            if role not in bad_expected or str(exc)!=bad_expected[role] or not str(exc).startswith('Frozen source selection failed'):
                raise PairedIntegrityError('unexpected generation failure') from exc
            bad.append({'role':role,'error':str(exc)});continue
        require(role in expected and draw==expected[role]['draw'],'unexpected successful role/draw')
        pin=expected[role]['hashes']
        if not row['failed'] and role=='speech' and arm=='candidate' and slots[i]['replacement'] is not None:
            pin=slots[i]['replacement']['sample']
        require(_fingerprint(s)==pin,'frozen input drift')
        examples.append((role,s))
    require(bad==row['failed'],'frozen failures drift')
    return examples,bad

def validate_history_prefix(history,rows,slots,arm):
    cont.history_check(history,len(history),sum('step' in h for h in history))
    require(len(history)<=len(rows),'history outside planned attempts')
    for h,row in zip(history,rows):
        if row['failed']:
            require(h.get('failed')==row['failed'],'history failure drift');continue
        x=h.get('exposure',[])
        require([v['role'] for v in x]==[v['role'] for v in row['roles']],'history role sequence drift')
        for v,pin in zip(x,row['roles']):
            e=pin['hashes'];m=v['metadata'];s=slots[row['attempt']]
            if arm=='candidate' and v['role']=='speech' and s['replacement'] is not None:e=s['replacement']['sample']
            require(m['mixture_sha256']==e['mixture'] and m['target_sha256']==e['target']
                    and digest(canonical(m))==e['metadata']
                    and [m['context_samples'],m['context_samples']+m['score_samples']]==e['score'],
                    'historical exposure drift')

def compare_histories(control,candidate,rows,slots):
    for st,arm in ((control,'control'),(candidate,'candidate')):
        require(st['config']['arm']==arm,'wrong paired arm')
        validate_history_prefix(st['history'],rows,slots,arm)
        require(st['attempts']==len(rows)==len(st['history']) and st['step']==sum(not r['failed'] for r in rows),'incomplete paired boundary')
    a,b=dict(control['config']),dict(candidate['config']);a.pop('arm');b.pop('arm')
    require(a==b and control['step']==candidate['step'] and control['attempts']==candidate['attempts'],'paired contract drift')
    return {'paired':True,'attempts':len(rows),'updates':control['step'],
            'replacement_count':sum(x['replacement'] is not None for x in slots.values()),
            'control_history_sha256':digest(canonical(control['history'])),
            'candidate_history_sha256':digest(canonical(candidate['history']))}

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);p.common_args(ap)
    ap.add_argument('--arm',choices=('control','candidate'),required=True)
    for flag in ('candidate-index','plan','support','roster','control-slots','output'):
        ap.add_argument('--'+flag,type=Path,required=True)
    for flag in ('plan-sha256','support-sha256','roster-sha256'):
        ap.add_argument('--'+flag,required=True)
    ap.add_argument('--resume-sha256');ap.add_argument('--validate-only',action='store_true')
    ap.add_argument('--reviewed-plan',action='store_true');a=ap.parse_args(argv)
    require(a.validate_only or a.reviewed_plan,'exact reviewed plan required')
    plan=verified_json(a.plan,a.plan_sha256);support=verified_json(a.support,a.support_sha256)
    roster=verified_json(a.roster,a.roster_sha256)
    parent,cfg,train,original,renderer,binding,prior,panel_bytes,panel,parent_eval=p.load_context(a)
    combined=SourceBank.from_indexes([*a.base_index,*a.train_index,a.candidate_index],cache_bytes=384*1024*1024)
    paired=PairedDXGenerator(original,combined,plan,a.arm)
    rows,slots,budget=bind_frozen(a,binding,original,plan,support,roster)
    base=SourceBank.from_indexes(a.base_index,cache_bytes=128*1024*1024)
    dev=OnDemandGenerator(base,seed=cfg['dev_seed'],config=GeneratorConfig())
    roles=binding['roles'];global_parent=920
    source_files={**p.files(),**{f:old.sha(Path(__file__).with_name(f)) for f in ('paired_dx_replacement.py','train_n1_paired_replacement.py')}}
    config={'schema':SCHEMA,'scope':'isolated Phase1 matched DX replacement; not qualification','arm':a.arm,
            'stage':'n1','phase':1,'parent_checkpoint_sha256':p.PARENT,'parent_global_step':920,
            'original_parent_config':cfg,'parent_panel_sha256':binding['panel_sha256'],
            'base_index_sha256':binding['base_index_sha256'],'additive_train_index_sha256':binding['additive_train_index_sha256'],
            'candidate_index_sha256':old.sha(a.candidate_index),'combined_index_sha256':[i['sha256'] for i in combined.indexes],
            'prior_exposure_sha256':binding['prior_exposure_sha256'],'train_census':combined.census(),
            'plan_sha256':a.plan_sha256,'support_sha256':a.support_sha256,'roster_sha256':a.roster_sha256,
            'control_receipts_sha256':support['all_attempts_receipt_sha256'],'runtime':runtime_identity(a.dotnet),
            'roles':roles,'seed':cfg['seed'],'dev_seed':cfg['dev_seed'],'renderer':binding['renderer'],'source_files':source_files,
            'additional_update_budget':budget,'attempt_budget':len(rows),'check_every':budget,
            'loss':cfg['loss'],'lr':cfg['lr'],'threads':cfg['threads'],'quiet_rms':cfg['quiet_rms'],
            'music_replay_every':cfg['music_replay_every'],'checkpoint_every':25}
    torch.set_num_threads(cfg['threads']);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    head,opt=cont.model_and_optimizer(parent,cfg)
    if a.resume_sha256:
        state=cont.load_exact_checkpoint(a.output/'current.pt',a.resume_sha256)
        step,attempts=cont.contract_resume(state,config,(a.output/'dev-plan.json').read_bytes(),panel_bytes,
            (a.output/'prior-exposures.json').read_bytes(),old.canonical(prior),budget)
        history,evals=state['history'],state['evaluations'];validate_history_prefix(history,rows,slots,a.arm)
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
    while attempts<len(rows):
        i=attempts;head.train();opt.zero_grad(set_to_none=True)
        examples,bad=frozen_attempt(i,rows[i],slots,original,paired,roles,a.arm);attempts+=1
        if bad:
            history.append({'attempt':attempts,'failed':bad});continue
        vals=np.zeros(3);exposure=[]
        for role,s in examples:
            losses=old.terms(head,s,'n1');loss=losses[0]+losses[1]+20*losses[2]
            require(bool(torch.isfinite(loss)),'nonfinite original objective')
            (loss/len(examples)).backward();vals+=np.array([float(v.detach()) for v in losses])/len(examples)
            exposure.append({'role':role,'score_seconds':(s.score_stop-s.score_start)/48000,'metadata':s.metadata})
        norm=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();step+=1
        history.append({'attempt':attempts,'step':step,'loss':vals.tolist(),'raw_gradient_norm':norm,'exposure':exposure})
        if step%20==0:print('step',a.arm,step,'attempts',attempts,'global',920+step,'loss',vals.tolist(),'seconds',round(time.monotonic()-start,2),flush=True)
        if step%25==0:checkpoint()
    require(attempts==len(rows) and step==budget,'incomplete frozen paired boundary')
    validate_history_prefix(history,rows,slots,a.arm)
    if not any(v['step']==budget for v in evals):
        checkpoint();ev=old.evaluate(head,dev,panel,'n1',renderer)
        evals.append({'step':step,'global_step':global_parent+step,'evaluation':ev});h=checkpoint()
    else:
        require(bool(a.resume_sha256),'unexpected existing final evaluation');h=a.resume_sha256
    cont.publish_evaluated_checkpoint(a.output,h)
    old.save_json(a.output/'result.json',{'config':config,'step':step,'global_step':920+step,'attempts':attempts,
        'evaluations':evals,'checkpoint_sha256':h,'exposure_sha256':old.sha(a.output/'exposure.json')})
if __name__=='__main__':main()
