"""N2-specific bounded zero-init correction, matched original Adam200 ancestor.

Run alongside exact original POC4 runtime. Same 96 prior N2 source-only
M+FX/isolated draws, explicit separate q99 and original radius. No production.
"""
import argparse,copy,io,random,shutil,time,subprocess,tempfile
from pathlib import Path
import numpy as np
import torch

from n2_signed_range_branch import RangeHead,inherit,LEGACY,Q99
from train_n2_fixed_moderate import (n2_parent,n2_bank,recover_case,n2_terms,fixed_metrics,score_fixed,freeze_schedule,
    native_isolated,RECEIPT,CP,EXPANSION,SRC)
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest,model_hash
from train_n1_moderate_diversity import eligible_pair
from train_n1_mixture_fork import stft,PCM_MIN,PCM_MAX
from train_preliminary import renderer_identity,decode
from causal_separator import full_sequence,Stream,MAX_LOOKAHEAD_SAMPLES
from n1_n2_poc import SoloStage
from digital_replay import Renderer

SCHEMA='HB-N2-SIGNED-RANGE-BRANCH-1'
PARENT=200;UPDATES=96;MILESTONES=(48,96)
N2_PREFLIGHT='96337278a8d60c74b6765171ec1d496a42a58c6e294bb27b56d59fa3ed6e8926'
CAPACITY_PLAN='66c5402fe16c2d9685444f853192144c53ae9cbb60bb0c5ecd9c69b93e334678'


def source_hash():
    here=Path(__file__).resolve().parent
    return digest(canonical({'self':digest(Path(__file__).read_bytes()),'branch':digest((here/'n2_signed_range_branch.py').read_bytes()),
        'prior':digest((here/'train_n2_fixed_moderate.py').read_bytes())}))


def check_optimizer(h,opt,cursor):
    named=dict(h.named_parameters());expected={p for name,p in named.items() if cursor or not name.startswith('correction_branch.')}
    if set(opt.state)!=expected:raise ValueError('Named Adam partition changed')
    for name,p in named.items():
        if p not in expected:continue
        st=opt.state[p];step=cursor if name.startswith('correction_branch.') else PARENT+cursor
        if float(st['step'])!=step or any(st[k].shape!=p.shape or st[k].dtype!=p.dtype or not torch.isfinite(st[k]).all()
            for k in ('exp_avg','exp_avg_sq')):raise ValueError('Invalid N2 Adam step/moment')


def attach(parent,old,h):
    if len(old.param_groups)!=1:raise ValueError('One old N2 group expected')
    opt=torch.optim.Adam(h.parameters(),lr=old.param_groups[0]['lr'])
    for k,v in old.param_groups[0].items():
        if k!='params':opt.param_groups[0][k]=copy.deepcopy(v)
    names=dict(parent.named_parameters())
    for n,p in h.named_parameters():
        if n in names:
            if not torch.equal(p,names[n]):raise ValueError('Inherited N2 tensor mismatch')
            opt.state[p]=copy.deepcopy(old.state[names[n]])
        elif not n.startswith('correction_branch.'):raise ValueError('Unexpected N2 branch')
    check_optimizer(h,opt,0)
    return opt


def prepare(a):
    parent,old,n1=n2_parent(a.archive_folder)
    source=unique_json(exact_bytes(a.prior_preflight,expected_sha=N2_PREFLIGHT));plan=source['plan'];cfg=source['binding']
    capacity=unique_json(exact_bytes(a.capacity_plan,expected_sha=CAPACITY_PLAN))
    if capacity['bounds']['n2_fx_energy_q0.99']!=Q99 or capacity['preflight_sha256']!=N2_PREFLIGHT:
        raise ValueError('N2 source-specific range provenance mismatch')
    bank,rc=n2_bank(a.dnr_root,a.receipt,a.old_bank_root,a.new_root,a.new_manifest)
    if (rc!=cfg['source_receipts'] or cfg['parent_checkpoint_sha256']!=CP or cfg['parent_model_sha256']!=model_hash(parent) or
        cfg['unchanged_n1_sha256']!=n1 or digest(canonical(plan))!=source['plan_sha256'] or source['optimizer_updates']!=0):raise ValueError('Exact N2 preflight parent/source mismatch')
    pin=renderer_identity((a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet))
    if pin!=cfg['renderer_identity']:raise ValueError('Actual renderer mismatch')
    common={'schema':SCHEMA,'source_sha256':source_hash(),'parent_checkpoint_sha256':CP,'parent_global_step':PARENT,'parent_model_sha256':model_hash(parent),
        'unchanged_n1_sha256':n1,'prior_preflight_sha256':N2_PREFLIGHT,'capacity_plan_sha256':CAPACITY_PLAN,'plan_sha256':source['plan_sha256'],
        'renderer_identity':pin,'source_receipts':rc,'updates':UPDATES,'evaluated_local_steps':list(MILESTONES),'weights':{'spectral':1.,'waveform':1.,'pcm':20.},
        'gradient_clip':5.,'threads':4,'lr':old.param_groups[0]['lr'],'legacy_radius':LEGACY,'expanded_radius':Q99}
    targets={}
    for r in plan['updates']:
        for c in r['batch']:
            t=recover_case(bank,c);targets[digest(canonical(c))]=t
    return parent,old,bank,targets,plan,common


def update(h,opt,t):
    h.train();opt.zero_grad(set_to_none=True);total=np.zeros(4)
    for i in (0,2):
        b=t[i:i+2];vals=n2_terms(h,b.sum(1),b);loss=vals[0]+vals[1]+20*vals[2]
        if not torch.isfinite(loss):raise ValueError('Nonfinite N2 correction objective')
        (.5*loss).backward();total+=.5*np.asarray([float(v.detach()) for v in (*vals,loss)])
    g=h.correction_branch.weight.grad
    if g is None or not torch.isfinite(g).all():raise ValueError('N2 correction gradient missing/nonfinite')
    row=g.flatten(1).double().norm(dim=1).tolist()
    norm=float(torch.nn.utils.clip_grad_norm_(h.parameters(),5.,error_if_nonfinite=True));opt.step()
    return {'loss':total.tolist(),'gradient_norm':norm,'branch_weight_row_grad_norms':row}


def telemetry(head,bank,plan):
    out=[]
    with torch.inference_mode():
        for c in plan['mixed']:
            target=recover_case(bank,c);x=torch.from_numpy(target[None]).sum(1)
            _,_,m=head(stft(x),return_mask=True)
            if not torch.isfinite(m).all():raise ValueError('Nonfinite signed N2 mask')
            if isinstance(head,RangeHead) and (float(m.real.min()) < -head.radius-1e-6 or float(m.real.max())>1+head.radius+1e-6 or float(m.imag.abs().max())>head.radius+1e-6):
                raise ValueError('N2 finite bound escaped')
            if bool((m.imag[...,0]!=0).any() or (m.imag[...,-1]!=0).any() or (m.real[...,-1]!=m.real[...,-2]).any()):raise ValueError('N2 Nyquist/DC changed')
            w=full_sequence(SoloStage(head,'n2'),x)[0,1:3]
            r=torch.maximum(torch.maximum((-m.real).clamp_min(0),(m.real-1).clamp_min(0)),m.imag.abs())
            out.append({'case_sha256':digest(canonical(c)),'radius_max':float(r.max()),'outside_legacy':int((r>LEGACY+1e-6).sum()),
                'bins':r.numel(),'role_overrails':[int(((z<PCM_MIN)|(z>PCM_MAX)).sum()) for z in w]})
    return out


def save(out,h,opt,config,step,hist,ev,elapsed):
    check_optimizer(h,opt,step)
    payload={'config':config,'cursor':step,'global_step':PARENT+step,'model':h.state_dict(),'optimizer':opt.state_dict(),
        'history':hist,'evaluations':ev,'elapsed_training_seconds':elapsed,'python_rng_state':random.getstate(),'torch_rng_state':torch.get_rng_state()}
    tmp=out/'current.pt.partial';p=out/'current.pt';torch.save(payload,tmp);tmp.replace(p);sha=digest(p.read_bytes())
    if step in MILESTONES:
        dst=out/f'evaluated-{step:03d}.pt';tmp=dst.with_suffix('.partial')
        if not dst.exists():shutil.copyfile(p,tmp);exact_bytes(tmp,expected_sha=sha,cap=128*1024**2);tmp.replace(dst)
        exact_bytes(dst,expected_sha=sha,cap=128*1024**2)
    return sha


def finish(folder,sha,config,plan):
    run=unique_json(exact_bytes(folder/'run.json'));res=unique_json(exact_bytes(folder/'result.json'))
    if run!=config or res['config']!=run or res['checkpoint_sha256']!=sha or res['test_audio_accessed'] or res['dev_audio_accessed']:
        raise ValueError('Exact N2 final config mismatch')
    if unique_json(exact_bytes(folder/'plan.json',expected_sha=run['plan_sha256']))!=plan:raise ValueError('Final plan drift')
    h=RangeHead(run['radius']);opt=torch.optim.Adam(h.parameters(),lr=run['lr'])
    state=torch.load(io.BytesIO(exact_bytes(folder/'current.pt',expected_sha=sha,cap=128*1024**2)),map_location='cpu',weights_only=True)
    if (state['cursor']!=96 or state['global_step']!=296 or state['config']!=run or [z['step'] for z in state['history']]!=list(range(1,97)) or
        any(z['case_sha256']!=digest(canonical(r)) for z,r in zip(state['history'],plan['updates'])) or res['evaluations']!=state['evaluations'] or
        [z['step'] for z in state['evaluations']]!=list(MILESTONES)):raise ValueError('N2 final checkpoint history mismatch')
    h.load_state_dict(state['model'],strict=True);opt.load_state_dict(state['optimizer']);check_optimizer(h,opt,96)
    if not all(torch.isfinite(p).all() for p in h.parameters()):raise ValueError('Nonfinite N2 model')
    exact_bytes(folder/'evaluated-096.pt',expected_sha=sha,cap=128*1024**2)
    raw=exact_bytes(folder/'evaluated-048.pt',cap=128*1024**2)
    c48=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True);hm=RangeHead(run['radius']);om=torch.optim.Adam(hm.parameters(),lr=run['lr'])
    if c48['config']!=run or c48['cursor']!=48 or c48['history']!=state['history'][:48] or c48['evaluations']!=state['evaluations'][:1]:raise ValueError('N2 earlier snapshot mismatch')
    hm.load_state_dict(c48['model'],strict=True);om.load_state_dict(c48['optimizer']);check_optimizer(hm,om,48)
    return h.eval(),{'checkpoint_sha256':sha,'middle_sha256':digest(raw),'model_sha256':model_hash(h)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=('preflight','train','evaluate'),required=True)
    for k in ('archive-folder','dnr-root','receipt','old-bank-root','new-root','new-manifest','renderer-dll','renderer-profile','prior-preflight','capacity-plan','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--arm',choices=('legacy','expanded'));p.add_argument('--preflight',type=Path)
    p.add_argument('--preflight-sha256');p.add_argument('--resume-checkpoint-sha256');p.add_argument('--legacy-folder',type=Path);p.add_argument('--legacy-sha256')
    p.add_argument('--expanded-folder',type=Path);p.add_argument('--expanded-sha256')
    p.add_argument('--dev-protocol',type=Path);p.add_argument('--dev-protocol-sha256');p.add_argument('--dev-root',type=Path)
    a=p.parse_args();torch.set_num_threads(4 if a.mode=='train' else 1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if any(a.output.resolve().is_relative_to(v.resolve()) for v in (a.archive_folder,a.dnr_root,a.old_bank_root,a.new_root)):raise ValueError('Output outside exact input roots')
    parent,old,bank,targets,plan,common=prepare(a)
    if a.mode=='preflight':
        if a.arm or a.output.exists():raise ValueError('Fresh N2 preflight')
        t=torch.from_numpy(np.stack([targets[digest(canonical(c))] for c in plan['updates'][1]['batch']]))
        v=t.sum(1)
        with torch.inference_mode():y=full_sequence(SoloStage(parent.eval(),'n2'),v);_,_,m=parent(stft(v),return_mask=True)
        checks={}
        for arm,rad in [('legacy',LEGACY),('expanded',Q99)]:
            h=inherit(parent,rad);opt=attach(parent,old,h)
            with torch.inference_mode():q=full_sequence(SoloStage(h.eval(),'n2'),v);_,_,mask=h(stft(v),return_mask=True)
            if not torch.equal(y,q) or not torch.equal(m,mask):raise ValueError('N2 inherited bit parity failed')
            z=update(h,opt,t);check_optimizer(h,opt,1)
            if min(z['branch_weight_row_grad_norms'])<=0:raise ValueError('N2 extension row dead')
            checks[arm]={'initial_exact_wola_and_mask':True,'parameters':sum(p.numel() for p in h.parameters()),'discarded_clone_update':z}
        with a.output.open('xb') as f:f.write(canonical({'config':common,'plan':plan,'checks':checks,
            'initial_metrics':fixed_metrics(parent,bank,plan),'retained_parent_optimizer_updates':0,'test_audio_accessed':0,'dev_audio_accessed':0}))
        return
    if not a.preflight or not a.preflight_sha256:raise ValueError('Reviewed N2 preflight required')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if pf['config']!=common or pf['plan']!=plan or pf['retained_parent_optimizer_updates']!=0:raise ValueError('Exact freeze mismatch')
    # Fixed-only permitted if genuinely no new music sources. In that case
    # lack of independent qualification is explicit and immutable.
    dev={'dev_protocol_sha256':None,'dev_scope':'fixed-only; no independent N2 generalization'}
    if a.dev_protocol:
        if not a.dev_protocol_sha256:raise ValueError('Frozen fresh protocol hash required')
        dp=unique_json(exact_bytes(a.dev_protocol,expected_sha=a.dev_protocol_sha256))
        ids={r['id'] for r in dp['rows']};famil=set()
        if len(ids)!=8 or len(dp['pairs'])!=4 or {i for v in dp['pairs'] for i in v}!=ids:raise ValueError('Fresh N2 source pair partition')
        by={r['id']:r for r in dp['rows']}
        for m,f in dp['pairs']:
            if by[m]['role']!='mx' or by[f]['role']!='fx':raise ValueError('Fresh N2 role mismatch')
        for r in dp['rows']:
            if set(r['families'])&famil:raise ValueError('Repeated independent N2 source family')
            famil|=set(r['families'])
        dev={'dev_protocol_sha256':a.dev_protocol_sha256,'dev_scope':'predeclared fresh PD music and nonmusic FX; no representative DnR'}
    def cfg(arm):return {**common,**dev,'preflight_sha256':a.preflight_sha256,'arm':arm,'radius':LEGACY if arm=='legacy' else Q99}
    if a.mode=='train':
        if not a.arm:raise ValueError('Explicit matched N2 arm')
        config=cfg(a.arm);h=inherit(parent,config['radius']);opt=attach(parent,old,h);out=a.output
        if a.resume_checkpoint_sha256:
            if (out/'result.json').exists() or exact_bytes(out/'run.json')!=canonical(config) or exact_bytes(out/'plan.json')!=canonical(plan):raise ValueError('Resume drift')
            cp=torch.load(io.BytesIO(exact_bytes(out/'current.pt',expected_sha=a.resume_checkpoint_sha256,cap=128*1024**2)),weights_only=True,map_location='cpu')
            cursor,hist,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
            if (cp['config']!=config or cp['global_step']!=PARENT+cursor or not 0<=cursor<=96 or len(hist)!=cursor or
                any(z['case_sha256']!=digest(canonical(r)) for z,r in zip(hist,plan['updates'])) or [e['step'] for e in ev]!=[s for s in MILESTONES if s<=cursor]):
                raise ValueError('Resume history changed')
            h.load_state_dict(cp['model'],strict=True);opt.load_state_dict(cp['optimizer']);check_optimizer(h,opt,cursor)
            random.setstate(cp['python_rng_state']);torch.set_rng_state(cp['torch_rng_state'])
        else:
            out.mkdir(exist_ok=False);(out/'run.json').write_bytes(canonical(config));(out/'plan.json').write_bytes(canonical(plan))
            cursor,hist,ev,elapsed=0,[],[],0.;save(out,h,opt,config,0,hist,ev,0.)
        started=time.perf_counter()
        for r in plan['updates'][cursor:]:
            t=torch.from_numpy(np.stack([targets[digest(canonical(c))] for c in r['batch']]))
            z=update(h,opt,t);step=r['step'];hist.append({'step':step,'global_step':PARENT+step,'case_sha256':digest(canonical(r)),**z})
            if step in MILESTONES:ev.append({'step':step,'metrics':fixed_metrics(h,bank,plan),'range':telemetry(h,bank,plan)})
            if step%24==0:
                sha=save(out,h,opt,config,step,hist,ev,elapsed+time.perf_counter()-started);print(step,sha,flush=True)
        with (out/'result.json').open('xb') as f:f.write(canonical({'config':config,'checkpoint_sha256':digest((out/'current.pt').read_bytes()),
            'evaluations':ev,'elapsed_training_seconds':elapsed+time.perf_counter()-started,'test_audio_accessed':0,'dev_audio_accessed':0}))
        return
    if not a.legacy_folder or not a.expanded_folder or not a.legacy_sha256 or not a.expanded_sha256 or a.output.exists():raise ValueError('Fresh completed eval')
    h1,r1=finish(a.legacy_folder,a.legacy_sha256,cfg('legacy'),plan)
    h2,r2=finish(a.expanded_folder,a.expanded_sha256,cfg('expanded'),plan)
    models={'parent':parent.eval(),'legacy':h1,'expanded':h2}
    modelreceipts={'parent':{'checkpoint_sha256':CP,'model_sha256':model_hash(parent)},'legacy':r1,'expanded':r2}
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    a.output.mkdir();result={'scope':'actual bounded N2 range fixed-set + optional independent supplementary dev; no cascade, production or DnR qualification',
        'config':common,'models':modelreceipts,'dev':dev,'optimizer_updates':0,'test_audio_accessed':0}
    fixed=a.output/'fixed';fixed.mkdir();result['fixed']=score_fixed(bank,plan,models,renderer,fixed)
    if a.dev_protocol:
        dp=unique_json(exact_bytes(a.dev_protocol,expected_sha=a.dev_protocol_sha256));fresh={};decoded={}
        if not a.dev_root:raise ValueError('Exact dev root required')
        known={x['decoded_sha256'] for x in common['source_receipts'].values()}
        for r in dp['rows']:
            r={**r,'split':'val'};w,rc=decode(a.dev_root,r)
            if rc['decoded_sha256'] in known or rc['decoded_sha256'] in {v['decoded_sha256'] for v in decoded.values()}:
                raise ValueError('Duplicate fresh N2 source')
            fresh[r['id']]=(r,w);decoded[r['id']]=rc
        cases=[];rejects=[]
        with subprocess.Popen([a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            pipe=Renderer(proc);cache={}
            for m,f in dp['pairs']:
                try:cc=eligible_pair(fresh,fresh[m][0],fresh[f][0],cache,pipe)
                except ValueError as e:rejects.append({'pair':[m,f],'reason':str(e)});continue
                if not cc:rejects.append({'pair':[m,f],'reason':'no native supported moderate windows'});continue
                for c in cc:cases.append({**c,'primary':{**c['primary'],'role':'mx'},'primary_pcm':{**c['primary_pcm'],'role':'mx'},'positive_axis':'music'})
            proc.stdin.close()
            if proc.wait(timeout=30):raise ValueError('Fresh N2 reference pipe')
        native=[c for c in cases if c['pair']['requested_ratio_db']==0]
        fplan={'mixed':[{'mode':'mixed','case':c} for c in cases],'isolated':{r:[native_isolated(fresh,c,r) for c in native] for r in ('mx','fx')},'quiet_native_fx':None}
        with (a.output/'fresh-realized.json').open('xb') as f:f.write(canonical({'protocol_sha256':a.dev_protocol_sha256,'plan':fplan,'rejects':rejects,'decoded':decoded}))
        result['fresh_realized_sha256']=digest((a.output/'fresh-realized.json').read_bytes());result['fresh_rejected_pairs']=rejects
        if cases:
            tmp=a.output/'fresh';tmp.mkdir();result['fresh']=score_fixed(fresh,fplan,models,renderer,tmp)
    if any(model_hash(h)!=modelreceipts[n]['model_sha256'] for n,h in models.items()) or renderer_identity(renderer)!=common['renderer_identity']:
        raise ValueError('Frozen N2 model/renderer changed')
    with (a.output/'renderer.json').open('xb') as f:f.write(canonical(result))

if __name__=='__main__':main()
