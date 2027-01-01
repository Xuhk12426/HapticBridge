"""Scoped moderate-overlap continuation: fixed repeat vs diversified exposure.

Keeps exact N1 causal signed Head architecture, Adam state, isolated replay,
clean-mean objective and equal update budget. New sources require independent
metadata review; only train rows are decoded. Development/test rows stay sealed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import shutil
import time

import numpy as np
import torch
from subband import Head
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import bank_from_selection,canonical,digest,model_hash
from train_n1_mixture_fork import parent_artifacts,recover_target,aligned_pair,geometry,real_crop
from train_n1_easy_objective_fork import (verify_easy_lineage,easy_source_hash,SCHEMA as EASY_SCHEMA,
    UPDATES as EASY_STEPS, support, update, fixed_metrics, RATIOS)
from train_n1_waveform_fork import fork_payload,restore_fork,snapshot_receipts
from train_preliminary import decode, families, renderer_identity, SCORE, SPAN, CONTEXT
from n1_mixture_renderer import render_rms, valid_pcm
from digital_replay import Renderer
from causal_separator import pcm16_checked

SCHEMA='HB-N1-MODERATE-DIVERSITY-1'
UPDATES=96
PARENT_GLOBAL=816
MILESTONES=(48,96)
SEED='HB-N1-moderate-diversity-2027-01-01'
PAIR_COUNT=8
WINDOWS_PER_PAIR=2
MIN_SHARED=10
MIN_DIGITAL_ACTIVE=5
REVIEWED_ROWS_SHA="405a0d6f300589fa247023a5ec366f6af57275310bf9ae14e87c358dd7f99ffe"


def source_hash():
    return digest(canonical({'self':digest(Path(__file__).read_bytes()),'easy':easy_source_hash()}))


def source_manifest(raw):
    m=unique_json(raw)
    rows=m['rows']
    if (m['schema']!='HB-N1-EXPANDED-SOURCE-1' or m['rows_sha256']!=REVIEWED_ROWS_SHA or digest(json.dumps(rows,sort_keys=True,separators=(',',':'),allow_nan=False).encode())!=REVIEWED_ROWS_SHA or len(rows)!=40):raise ValueError('Exact independently reviewed rows required')
    ids=set(); by_family={}; paths=set(); raw=set(); decoded=set()
    for r in rows:
        if (r['id'] in ids or r['role'] not in ('dx','fx') or r['split'] not in ('train','dev')
                or not r['families'] or any(not isinstance(f,str) or not f for f in r['families'])
                or r['path'] in paths or r['sha256'] in raw or r['expected_decoded_sha256'] in decoded
                or any(len(r[k])!=64 or any(c not in '0123456789abcdef' for c in r[k]) for k in ('sha256','expected_decoded_sha256'))
                or (r['reserve'] and r['split']!='dev') or Path(r['path']).is_absolute() or '..' in Path(r['path']).parts):
            raise ValueError('Invalid reviewed source row')
        ids.add(r['id']);paths.add(r['path']);raw.add(r['sha256']);decoded.add(r['expected_decoded_sha256'])
        for f in r['families']:
            if f in by_family and by_family[f]!=r['split']:raise ValueError('Source family crossed splits')
            by_family[f]=r['split']
    counts={(sp,role):sum(r['split']==sp and r['role']==role and not r['reserve'] for r in rows) for sp in ('train','dev') for role in ('dx','fx')}
    if counts!={('train','dx'):17,('train','fx'):14,('dev','dx'):4,('dev','fx'):4} or sum(r['reserve'] for r in rows)!=1:raise ValueError('Reviewed partition drift')
    return rows


def new_bank(root,rows,prior):
    bank={}; receipts={}; seen={r['decoded_sha256'] for r in prior.values()}
    for r in rows:
        if r['split']!='train' or r['reserve']:continue
        pcm,rc=decode(root,r)
        if rc['decoded_sha256']!=r['expected_decoded_sha256'] or rc['decoded_sha256'] in seen:
            raise ValueError('Reviewed decoded bytes or duplicate check changed')
        seen.add(rc['decoded_sha256']);bank[r['id']]=(r,pcm);receipts[r['id']]=rc
    return bank,receipts


def order(label,values):
    return sorted(values,key=lambda x:digest((SEED+'/'+label+'/'+str(x)).encode()))


def digital_support(t,pipe):
    d,f=t
    if not valid_pcm(f):raise ValueError('Unrepresentable clean target')
    pcm=pcm16_checked(torch.from_numpy(f[None,:,:CONTEXT+SCORE])).numpy().transpose(0,2,1).astype('<i2').tobytes()
    raw=b''.join(pipe.exchange(pcm[i:i+960],i==0) for i in range(0,len(pcm),960))
    y=np.sqrt(np.mean(np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)[CONTEXT:].reshape(-1,240,2)**2,axis=1))
    active=y.max(1)>=max(1.,float(y.max())*.05)
    df=np.sqrt(np.mean(d[:,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
    ff=np.sqrt(np.mean(f[:,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
    quiet=active&(ff>=10**(-70/20))&(df>=.001)&(ff<=df*10**(-6/20))
    return {'active':int(active.sum()),'quiet':int(quiet.sum()),'energy':float(np.sum(y**2))},y


def eligible_pair(bank,d,f,cache,pipe):
    # Source-only bounded candidates on actual supported windows; use high
    # native score RMS first as the native effect has to survive attenuation.
    # No artificial amplification, no prediction involved.
    def options(r,label):
        starts,masks,_=geometry(bank,r['id'],cache)
        eligible=starts[masks.sum(1)>=MIN_SHARED]
        if len(eligible)==0:return []
        # Spread candidates across unique nonoverlapping score intervals.
        # Rank native 200ms energy, not inferred semantics or model output.
        _,source=bank[r['id']]
        c=np.concatenate(([0.],np.cumsum(source[0].astype(np.float64)**2)))
        e=c[eligible+CONTEXT+SCORE]-c[eligible+CONTEXT]
        ranked=eligible[np.argsort(-e,kind='stable')]
        chosen=[]
        for i in ranked:
            if all(abs(int(i)-j)>=SCORE for j in chosen):
                chosen.append(int(i))
                if len(chosen)>=12:break
        return chosen
    ds=options(d,'dx/'+d['id']);fs=options(f,'fx/'+f['id'])
    found=[];used_d=[];used_f=[]
    for dstart in ds:
        if any(abs(dstart-i)<SCORE for i in used_d):continue
        dc={'id':d['id'],'role':'dx','component':d['families'][0],'crop_seed':0,'gain_db':0,
            'requested_shift_samples':0}
        dw,dm=real_crop(bank,dc,forced_start=dstart)
        for fstart in fs:
            if any(abs(fstart-i)<SCORE for i in used_f):continue
            fc={'id':f['id'],'role':'fx','component':f['families'][0],'crop_seed':0,'gain_db':0}
            fw,fm=real_crop(bank,fc,forced_start=fstart)
            if len(set(dm['native_active_block_indices'])&set(fm['native_active_block_indices']))<MIN_SHARED:continue
            cases=[]
            # First check quieter ratio to avoid duplicate renderer work when
            # attenuation makes the reference silent.
            for ratio in reversed(RATIOS):
                t,info=aligned_pair(dw,fw,ratio,dm,fm)
                s=support(t)
                if any(s[k] is None or abs(s[k]-ratio)>3. for k in ('waveform_fx_dx_db','spectral_fx_dx_db')):break
                dsupp,_=digital_support(t,pipe)
                if dsupp['active']<MIN_DIGITAL_ACTIVE:break
                cases.append({'mixed':True,'primary':dc,'donor':fc,'primary_pcm':dm,'donor_pcm':fm,
                    'pair':info,'target_sha256':digest(t.tobytes()),'score_support':s,'clean_digital':dsupp})
            if len(cases)==len(RATIOS):
                found.extend(reversed(cases));used_d.append(dstart);used_f.append(fstart);break
        if len(found)==WINDOWS_PER_PAIR*len(RATIOS):return found
    return None


def build_plan(bank,old,renderer,folder):
    rows={k:r for k,(r,_) in bank.items()}
    dx=order('dx-sources',[k for k,r in rows.items() if r['role']=='dx'])
    fx=order('fx-sources',[k for k,r in rows.items() if r['role']=='fx'])
    cache={}; novel=[]; used=set();rejects=[];parity=False
    dll,profile,dotnet=renderer
    with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for d in dx:
            if set(rows[d]['families'])&used:continue
            for f in order('fx-for/'+d,fx):
                fam=set(rows[d]['families'])|set(rows[f]['families'])
                if fam&used or set(rows[d]['families'])&set(rows[f]['families']):continue
                cases=eligible_pair(bank,rows[d],rows[f],cache,pipe)
                if not cases:
                    rejects.append([d,f]);continue
                # Verify actual stream vs file command on one selected target.
                if not parity:
                    t=recover_target(bank,cases[0]);_,y=digital_support(t,pipe)
                    if not np.array_equal(y,render_rms(t[1],renderer,folder)):raise ValueError('Reference-pipe/file mismatch')
                    parity=True
                novel.extend(cases);used|=fam;break
            if len(novel)==PAIR_COUNT*WINDOWS_PER_PAIR*2:break
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Reference pipe failed')
    if len(novel)!=32 or len({c['target_sha256'] for c in novel})!=32:
        raise ValueError('Source-supported 8 family pairs / 2 nonoverlap windows / both ratios quota not met: '+str(len(novel)))
    # Choose nested four by input-only aggregate clean digital energy ranks,
    # one pair per adjacent rank bin with fixed seed tie-break, no predictions.
    blocks=[novel[i:i+4] for i in range(0,32,4)]
    ranked=sorted(range(8),key=lambda i:(sum(c['clean_digital']['energy'] for c in blocks[i]),i))
    a_pairs=[order('nested-stratum/'+str(i),ranked[i:i+2])[0] for i in range(0,8,2)]
    a_cases=[c for i in a_pairs for c in blocks[i]]
    updates={'fixed':[],'diverse':[]};cursor=0
    for r in old['updates']:
        fixed=[{**c,'bank':'old'} for c in r['batch']];diverse=fixed
        if r['mixed'] and (r['step']//2)%2==1:
            fa=cursor%len(a_cases);fb=cursor%len(novel)
            fixed=[{**c,'bank':'new'} for c in a_cases[fa:fa+4]]
            diverse=[{**c,'bank':'new'} for c in novel[fb:fb+4]]
            cursor+=4
        for arm,batch in (('fixed',fixed),('diverse',diverse)):
            updates[arm].append({'step':r['step'],'global_step':PARENT_GLOBAL+r['step'],
                                 'mixed':r['mixed'],'batch':batch})
    if cursor!=96:raise ValueError('Unexpected matched exposure count')
    return {'novel_fixed_cases':novel,'source_pair_rejections':rejects,'new_families':sorted(used),'fixed_nested_pairs':a_pairs,
        'reference_pipe_file_parity':parity,'updates':updates,
        'scope':'48 identical isolated batches; 24 identical old mixed batches; 24 new mixed: nested4 or all8 family pairs / 2 nonoverlapping score windows'}

def get_targets(oldbank,newbank,r):
    return torch.from_numpy(np.stack([recover_target(newbank if c['bank']=='new' else oldbank,c) for c in r['batch']]))


def recover_parent(a,ready):
    run,plan,head=verify_easy_lineage(a.easy_parent,a.easy_parent_sha256,ready)
    if run['objective']!='clean-mean':raise ValueError('Reviewed mean-normalized parent required')
    opt=torch.optim.Adam(head.parameters(),lr=run['lr'])
    state=restore_fork(a.easy_parent/'current.pt',a.easy_parent_sha256,head,opt,run)
    if state['global_step']!=PARENT_GLOBAL:raise ValueError('Parent Adam continuity drift')
    return head,opt,plan


def checkpoint(out,config,head,opt,step,history,ev,elapsed):
    path=out/'current.pt'; tmp=path.with_suffix('.partial')
    torch.save(fork_payload(head,opt,config,step,history,ev,elapsed),tmp);tmp.replace(path)
    sha=digest(path.read_bytes())
    if step in MILESTONES:
        to=out/f'evaluated-local{step:03d}-global{PARENT_GLOBAL+step:04d}.pt'
        if not to.exists():shutil.copyfile(path,to)
        exact_bytes(to,expected_sha=sha,cap=128*1024**2)
        receipts=snapshot_receipts(out)
        if str(step) in receipts and receipts[str(step)]!=sha:raise ValueError('Checkpoint drift')
        receipts[str(step)]=sha
        temp=out/'evaluated_receipts.json.partial';temp.write_bytes(canonical(receipts));temp.replace(out/'evaluated_receipts.json')
    return sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('mode','parent-checkpoint-sha256','census-sha256','easy-preflight-sha256','easy-parent-sha256','new-manifest-sha256','dotnet'):
        p.add_argument('--'+k,required=True)
    for k in ('root','manifest','selection','parent-folder','census','easy-preflight','easy-parent','new-root','new-manifest','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--preflight',type=Path);p.add_argument('--preflight-sha256')
    p.add_argument('--arm',choices=('fixed','diverse'));p.add_argument('--resume-checkpoint-sha256')
    a=p.parse_args();a.threads=4
    if any(a.output.resolve().is_relative_to(x.resolve()) for x in (a.parent_folder,a.easy_parent,a.root,a.new_root)):raise ValueError('Output outside input roots')
    torch.set_num_threads(4);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    run,selected,_,prior,_,_,_,_,binding=parent_artifacts(a)
    ready=unique_json(exact_bytes(a.easy_preflight,expected_sha=a.easy_preflight_sha256))
    if (ready['schema']!=EASY_SCHEMA or ready['optimizer_updates']!=0 or ready['binding']['updates']!=EASY_STEPS
        or ready['binding']['easy_source_sha256']!=easy_source_hash()
        or any(ready['binding'][k]!=v for k,v in binding.items() if k!='updates')
        or digest(canonical(ready['plan']))!=ready['binding']['easy_plan_sha256']):
        raise ValueError('Invalid exact easy input binding')
    head,opt,old=recover_parent(a,ready)
    ids={c[k]['id'] for r in old['updates'] for c in r['batch'] for k in ('primary','donor') if k in c}
    chosen={k:[r for r in rr if r['id'] in ids] for k,rr in selected.items() if k[0]=='train'}
    oldbank,oldrc=bank_from_selection(a.root,chosen)
    if set(oldbank)!=ids or oldrc!={i:prior[i] for i in ids}:raise ValueError('Old decoded source provenance drift')
    rows=source_manifest(exact_bytes(a.new_manifest,expected_sha=a.new_manifest_sha256))
    original_families={f for rr in selected.values() for r in rr for f in families(r)}
    if any(set(r['families'])&original_families for r in rows):raise ValueError('Declared source family overlap with historic bank')
    bank,rc=new_bank(a.new_root,rows,prior)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1]))['Strength']!=.35:raise ValueError('Exact renderer strength required')
    pin=renderer_identity(renderer)
    if a.mode=='preflight':
        with tempfile.TemporaryDirectory(prefix='hb-n1-new-reference-',dir=a.output.parent) as temp:
            plan=build_plan(bank,old,renderer,Path(temp))
    else:
        if not a.preflight or not a.preflight_sha256:raise ValueError('Frozen source-only preflight required')
        plan=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))['plan']
        for arm in plan['updates']:
            for r in plan['updates'][arm]:get_targets(oldbank,bank,r)
    plan_sha=digest(canonical(plan))
    common={'schema':SCHEMA,'source_sha256':source_hash(),'parent_checkpoint_sha256':a.easy_parent_sha256,
        'parent_global_step':PARENT_GLOBAL,'parent_model_sha256':model_hash(head),'new_manifest_sha256':a.new_manifest_sha256,
        'easy_preflight_sha256':a.easy_preflight_sha256,'renderer_identity':pin,'plan_sha256':plan_sha,'updates':UPDATES,'evaluated_local_steps':list(MILESTONES),
        'lr':run['lr'],'batch':4,'microbatch':2,'threads':4,'objective':'clean-mean','weights':{'spectral':1.,'waveform':1.,'pcm':20.}}
    if a.mode=='preflight':
        if a.arm or a.resume_checkpoint_sha256 or a.output.exists():raise ValueError('Fresh preflight only')
        for arm in plan['updates']:
            for r in plan['updates'][arm]:get_targets(oldbank,bank,r)
        result={'config':common,'plan':plan,'decoded_train_receipts':rc,'decoded_old_receipts':oldrc,
            'initial_old_fixed_metrics':fixed_metrics(head,oldbank,old),
            'initial_new_fixed_metrics':fixed_metrics(head,bank,{'fixed_pairs':[{**c,'easy_pair':i//4} for i,c in enumerate(plan['novel_fixed_cases'])]}),
            'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0}
        with a.output.open('xb') as f:f.write(canonical(result))
        return
    if a.mode!='train' or not a.arm or not a.preflight or not a.preflight_sha256:
        raise ValueError('Reviewed exact preflight required')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=a.preflight_sha256))
    if (pf['config']!=common or pf['plan']!=plan or pf['decoded_train_receipts']!=rc or pf['decoded_old_receipts']!=oldrc or
        pf['optimizer_updates']!=0):raise ValueError('Frozen preflight mismatch')
    config={**common,'arm':a.arm,'preflight_sha256':a.preflight_sha256}
    out=a.output
    if a.resume_checkpoint_sha256:
        if (out/'result.json').exists() or exact_bytes(out/'run.json')!=canonical(config) or exact_bytes(out/'plan.json')!=canonical(plan):
            raise ValueError('Resume plan mismatch')
        cp=restore_fork(out/'current.pt',a.resume_checkpoint_sha256,head,opt,config)
        cursor,history,ev,elapsed=cp['cursor'],cp['history'],cp['evaluations'],cp['elapsed_training_seconds']
        if any(h['case_sha256']!=digest(canonical(r)) for h,r in zip(history,plan['updates'][a.arm])):
            raise ValueError('Resume case drift')
        receipts=snapshot_receipts(out)
        if cursor in MILESTONES and str(cursor) not in receipts:
            dest=out/f'evaluated-local{cursor:03d}-global{PARENT_GLOBAL+cursor:04d}.pt'
            if not dest.exists():shutil.copyfile(out/'current.pt',dest)
            exact_bytes(dest,expected_sha=a.resume_checkpoint_sha256,cap=128*1024**2)
            receipts[str(cursor)]=a.resume_checkpoint_sha256
            tmp=out/'evaluated_receipts.json.partial';tmp.write_bytes(canonical(receipts));tmp.replace(out/'evaluated_receipts.json')
        if set(receipts)!={str(i) for i in MILESTONES if i<=cursor}:raise ValueError('Milestone set drift')
        for i,h in receipts.items():exact_bytes(out/f'evaluated-local{int(i):03d}-global{PARENT_GLOBAL+int(i):04d}.pt',expected_sha=h,cap=128*1024**2)
    else:
        if out.exists():raise ValueError('Fresh run required')
        out.mkdir(parents=True)
        for n,obj in [('run',config),('plan',plan)]: (out/(n+'.json')).write_bytes(canonical(obj))
        cursor,history,ev,elapsed=0,[],[],0.
        checkpoint(out,config,head,opt,0,history,ev,elapsed)
    start=time.perf_counter()
    for r in plan['updates'][a.arm][cursor:]:
        t=get_targets(oldbank,bank,r);loss,norm=update(head,opt,t,'clean-mean');step=r['step']
        history.append({'step':step,'global_step':r['global_step'],'case_sha256':digest(canonical(r)),'mixed_input':r['mixed'],
            'loss':loss,'gradient_norm':norm})
        if step in MILESTONES:
            old_metrics=fixed_metrics(head,oldbank,old)
            novel=[{**c,'easy_pair':i//4} for i,c in enumerate(plan['novel_fixed_cases'])]
            new_metrics=fixed_metrics(head,bank,{'fixed_pairs':novel})
            ev.append({'step':step,'global_step':r['global_step'],'evaluations':{'old_fixed':old_metrics,'new_fixed':new_metrics}})
        if step%24==0:
            sha=checkpoint(out,config,head,opt,step,history,ev,elapsed+time.perf_counter()-start)
            print({'arm':a.arm,'step':step,'sha256':sha},flush=True)
    result={'config':config,'checkpoint_sha256':digest((out/'current.pt').read_bytes()),'evaluated_checkpoint_sha256':snapshot_receipts(out),
        'final':ev[-1]['evaluations'],'interim':ev[:-1],'elapsed_training_seconds':elapsed+time.perf_counter()-start,
        'test_audio_accessed':0,'dev_audio_accessed':0,'scope':'matched moderate training; not representative qualification'}
    with (out/'result.json').open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
