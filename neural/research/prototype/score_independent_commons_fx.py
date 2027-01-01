"""Frozen source-specific Commons FX dev extension; no training.

Freeze actual clean-renderer support before inference using the same existing
Phase 1 generator, PCM path, metric, and unchanged renderer. Score each
acquired ORIGINAL recording once. Missing/unsupported originals remain
visible; this cohort cannot replace the main development support gate.
"""
import argparse
import json
import io
from pathlib import Path
import subprocess
from collections import Counter,defaultdict

import numpy as np
import torch
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig
from train_expanded_curriculum import (SEED,PARENT_N1,PARENT_N2,sha,canonical,digest,
    predict,digital,metric,summarize,valid_pcm)
from train_preliminary import renderer_identity
from digital_replay import Renderer
from subband import Head

SCHEMA='HB-COMMONS-FX-DEV-SOURCE-1'
FROZEN_SHA='6ebf7c514fa4718bdba1eea2b2c23e8414a5aac75db7f37bf0c2ddff0729f7e6'

def checked_read(path,pin):
    raw=Path(path).read_bytes()
    if digest(raw)!=pin:raise ValueError('Pinned file differs')
    return raw

def bank_and_rows(index,metadata,review):
    original=json.loads(checked_read(metadata,FROZEN_SHA))
    review_doc=json.loads(Path(review).read_bytes())
    if review_doc['frozen_panel_sha256']!=FROZEN_SHA:
        raise ValueError('Review not bound to frozen panel')
    flags={x['id']:x for x in review_doc['metadata_strata']}
    bank=SourceBank.from_indexes([index])
    groups={k:g for k,g in bank.groups.get(('dev','effects'),[])}
    if len(groups)!=len(bank.rows) or any(len(g)!=1 for g in groups.values()):
        raise ValueError('Every original needs a distinct explicit dev family')
    frozen={f'commons-fx:{r["page_id"]}':r for r in original['records']}
    if not set(bank.by_id).issubset(frozen) or any(r.split!='dev' or r.role!='effects' for r in bank.rows):
        raise ValueError('Bank includes unregistered/nondev source')
    return bank,frozen,flags

def support_summary(rows):
    def one(rr):
        usable=[r for r in rr if r.get('clean_renderer_support') is not None]
        return {'frozen_originals':len(rr),'realized_originals':len(usable),
            'missing_originals':sum(r.get('status')=='acquisition_pending' for r in rr),
            'unavailable_draws':sum(r.get('status')=='draw_unavailable' for r in rr),
            'supported_families':sum(r['clean_renderer_support']['active']>0 for r in usable),
            'quiet_supported_families':sum(r['clean_renderer_support']['quiet']>0 for r in usable),
            'active_blocks':sum(r['clean_renderer_support']['active'] for r in usable),
            'quiet_blocks':sum(r['clean_renderer_support']['quiet'] for r in usable),
            'directional_blocks':sum(r['clean_renderer_support']['directional_blocks'] for r in usable),
            'onsets':sum(r['clean_renderer_support']['onsets'] for r in usable)}
    return {'overall':one(rows),'by_category':{k:one([r for r in rows if r['category']==k])
        for k in sorted({r['category'] for r in rows})},
        'by_metadata_stratum':{k:one([r for r in rows if r['metadata_stratum']==k])
        for k in sorted({r['metadata_stratum'] for r in rows})}}

def freeze(bank,frozen,flags,renderer):
    gen=OnDemandGenerator(bank,seed=SEED+79,config=GeneratorConfig())
    rows=[]
    with subprocess.Popen([renderer[2],str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        for index,(ident,source) in enumerate(frozen.items()):
            flag=flags.get(ident,{})
            row={'id':ident,'category':source['category'],'metadata_stratum':flag.get('stratum','direct_original'),
                'metadata_reason':flag.get('reason'),'index':index,'role':'effects','publisher_sha1':source['publisher_sha1']}
            if ident not in bank.by_id:
                rows.append(row|{'status':'acquisition_pending'});continue
            family=bank.component[ident];row['family']=family
            try:s=gen.sample(1,'dev',index,roles=('effects',),family=family)
            except ValueError as e:
                rows.append(row|{'status':'draw_unavailable','reason':str(e)});continue
            if s.metadata['sources'][0]['id']!=ident or not np.array_equal(s.mixture,s.targets[2]):
                raise ValueError('Wrong source or nonisolated effect draw')
            lo,hi=s.score_start,s.score_stop
            ref=digital(pipe,s.targets[2],lo,hi)
            support=metric(ref,ref,ref,s.targets[2],lo,hi,'retained')
            rows.append(row|{'status':'ready','metadata':s.metadata,'leakage_family':bank.leakage_component[ident],
                'mixture_sha256':digest(s.mixture.tobytes()),'target_sha256':digest(s.targets.tobytes()),
                'score_start':lo,'score_stop':hi,'renderer_reference_sha256':digest(ref.tobytes()),
                'clean_renderer_support':{k:support[k] for k in ('active','quiet','onsets','directional_blocks','clean_energy')}})
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual renderer failed during source-only freeze')
    return rows

def load_head(path,expected,stage):
    raw=checked_read(path,expected)
    z=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True)
    head=Head(48,1,phase=True,signed=True,frequency_layout='ordered')
    if expected==PARENT_N1 and stage=='n1':
        if z['global_step']!=720:raise ValueError('Parent global step mismatch')
        params=z['model'];step=720
    elif expected==PARENT_N2 and stage=='n2':
        if z['cursor']!=200:raise ValueError('Parent step mismatch')
        params={k.removeprefix('n2.'):v for k,v in z['model'].items() if k.startswith('n2.')};step=200
    else:
        cfg=z['config']
        if cfg['stage']!=stage or cfg['phase']!=1:
            raise ValueError('Expected exact expanded Phase 1 checkpoint')
        parent=PARENT_N1 if stage=='n1' else PARENT_N2
        if cfg['parent_checkpoint_sha256']!=parent or not any(v['step']==z['step'] for v in z['evaluations']):
            raise ValueError('Checkpoint not an evaluated canonical Phase1 snapshot')
        params=z['model'];step=cfg['parent_step']+z['step']
    head.load_state_dict(params,strict=True)
    return head.eval(),step

def fx_checks(fx):
    return {'independent_support':fx['supported_families']>=30 and fx['quiet_supported_families']>=20,
      'physical_retention':all(fx[k] is not None and fx[k]>=.9 for k in ('strict_recall','family_macro_strict')),
      'quiet_retention':all(fx[k] is not None and fx[k]>=.9 for k in ('quiet_recall','family_macro_quiet')),
      'no_invented_output':fx['unsupported_active_blocks']==0,
      'onsets':fx['onsets'][1]>0 and fx['onsets'][0]/fx['onsets'][1]>=.9,
      'direction_if_supported':fx['direction_reversed']==0 and (fx['directional_blocks']==0 or fx['direction_retained']/fx['directional_blocks']>=.9)}

def score(bank,rows,head,stage,renderer):
    gen=OnDemandGenerator(bank,seed=SEED+79,config=GeneratorConfig())
    measured=[]
    with subprocess.Popen([renderer[2],str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc)
        with torch.inference_mode():
            for r in rows:
                if r['status']!='ready':continue
                s=gen.sample(1,'dev',r['index'],roles=('effects',),family=r['family'])
                if (s.metadata['sources'][0]['id']!=r['id'] or digest(s.mixture.tobytes())!=r['mixture_sha256']
                    or digest(s.targets.tobytes())!=r['target_sha256'] or (s.score_start,s.score_stop)!=(r['score_start'],r['score_stop'])):
                    raise ValueError('Frozen draw drift')
                lo,hi=s.score_start,s.score_stop
                target=s.targets[2];ref=digital(pipe,target,lo,hi)
                if digest(ref.tobytes())!=r['renderer_reference_sha256']:raise ValueError('Frozen renderer clean reference drift')
                _,_,w=predict(head,torch.from_numpy(s.mixture[None]));out=w[0,1].numpy()
                cand=digital(pipe,out,lo,hi) if valid_pcm(out) and valid_pcm(w[0,0].numpy()) else None
                err=float(np.sum((out[:,lo:hi].astype(np.float64)-target[:,lo:hi])**2)/max(np.sum(s.mixture[:,lo:hi].astype(np.float64)**2),1e-30))
                measured.append({'id':r['id'],'role':'effects','category':r['category'],'metadata_stratum':r['metadata_stratum'],
                    'family':r['family'],'leakage_family':r['leakage_family'],'index':r['index'],
                    'digital':metric(ref,ref,cand,target,lo,hi,'retained'),'waveform_error':err})
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual renderer failed')
    if not measured:raise ValueError('No verified actual sources scored')
    fx=summarize(measured,stage)['effects']
    by_category={k:summarize([r for r in measured if r['category']==k],stage)['effects'] for k in sorted({r['category'] for r in measured})}
    by_metadata={k:summarize([r for r in measured if r['metadata_stratum']==k],stage)['effects'] for k in sorted({r['metadata_stratum'] for r in measured})}
    checks=fx_checks(fx)|{'no_invalid_or_missing':len(measured)==len(rows) and fx['invalid']==0}
    return {'summary':fx,'by_category':by_category,'by_metadata_stratum':by_metadata,'rows':measured,
        'unscored_originals':[r for r in rows if r['status']!='ready'],'fx_component_checks':checks,
        'fx_component_pass':all(checks.values()),
        'full_phase1_pass':False,'note':'FX-only extension cannot establish nuisance gate or full Phase1/representative qualification'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=('freeze','score'),required=True)
    for k in ('index','metadata','review','receipt','renderer-dll','renderer-profile'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--panel',type=Path);p.add_argument('--panel-sha256')
    p.add_argument('--checkpoint',type=Path);p.add_argument('--checkpoint-sha256');p.add_argument('--stage',choices=('n1','n2'))
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('New immutable receipt required')
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=renderer_identity(renderer);bank,frozen,flags=bank_and_rows(a.index,a.metadata,a.review)
    binding={'schema':SCHEMA,'index_sha256':sha(a.index),'metadata_sha256':FROZEN_SHA,'review_sha256':sha(a.review),
        'renderer':pin,'source_files':{n:sha(Path(__file__).with_name(n)) for n in ('score_independent_commons_fx.py','on_demand_curriculum.py','train_expanded_curriculum.py','causal_separator.py','subband.py')}}
    if a.mode=='freeze':
        rows=freeze(bank,frozen,flags,renderer)
        out=binding|{'scope':'pre-score actual clean renderer support, no model loaded','support':support_summary(rows),'rows':rows}
    else:
        if not all((a.panel,a.panel_sha256,a.checkpoint,a.checkpoint_sha256,a.stage)):raise ValueError('Exact bound panel and evaluated checkpoint mandatory')
        panel=json.loads(checked_read(a.panel,a.panel_sha256))
        if any(panel[k]!=v for k,v in binding.items()):raise ValueError('Scope, code, renderer or index changed since freeze')
        head,step=load_head(a.checkpoint,a.checkpoint_sha256,a.stage)
        out=binding|{'scope':'actual model FX-only dev scoring','stage':a.stage,'model_global_step':step,
            'checkpoint_sha256':a.checkpoint_sha256,'frozen_panel_receipt_sha256':a.panel_sha256,'support':panel['support'],
            'evaluation':score(bank,panel['rows'],head,a.stage,renderer)}
    with a.receipt.open('xb') as f:f.write(canonical(out))
    a.receipt.chmod(0o600)
    print('receipt',sha(a.receipt),'support',json.dumps(out['support']['overall']))
if __name__=='__main__':main()
