"""Frozen historical N2 clean-input and original cascade on two official train scenes.

Run from a private copy alongside the six hash-pinned historical runtime
sources and verified stream_model.py. No waveform output beyond renderer IPC.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import subprocess

import numpy as np
import torch
from torch import nn
from train_dnr_prototype import exact_bytes,unique_json,load_scene
from train_preliminary import CONTEXT,SCORE,SPAN,renderer_identity
from causal_separator import full_sequence,pcm16_checked
from n1_n2_poc import SoloStage
from stream_model import load_stream_model,poc4_source_sha256
from poc4_residual_diagnostic import measure,model_hash
from n1_mixture_renderer import score_outputs, valid_pcm, render_rms, summarize_mixed
from poc4_renderer_diagnostic import hash_json
from digital_replay import Renderer

SRC='dbfc306af0b0399f3a70790f6ae85016361d73149fbf15c9649ab292628a3805'
RECEIPT='e94ad3b93b5fd888b353b3a1fcde0b8688b49c308f2ff07187f962364f722dcb'
CP={'baseline':'5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e','multiscale':'04d7094267f585e7dc4772a3c00b63b7dd96cf882ebf33f192240aa8749f788a'}
SCENES=('002919','004453')
STARTS=tuple(90000+180000*k for k in range(16))
MODES=('music-only','fx-only','clean-music-fx','actual-full')
h=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda o:(json.dumps(o,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()


def power(v):return float(np.sum(v[...,CONTEXT:CONTEXT+SCORE].astype(np.float64)**2))


def make_scene(root,ref,scene):
    rr=[x for x in ref['checked'] if x['split']=='train' and x['scene']==scene]
    if len(rr)!=1:raise ValueError('Exact official train scene required')
    files=rr[0]['files']
    return load_scene(root,{'split':'train','scene':scene,'files':{k:v|{'path':f'flac/train/{scene}/{k}.flac'} for k,v in files.items()}},
        {k:v['pcm_sha256'] for k,v in files.items()})


def inputs(v,mode):
    x,d,m,f,_,_=v;z=np.zeros_like(f)
    if mode=='music-only':return m,np.stack((z,m,z))
    if mode=='fx-only':return f,np.stack((z,z,f))
    if mode=='clean-music-fx':return m+f,np.stack((z,m,f))
    if mode=='actual-full':return x,np.stack((d,m,f))
    raise ValueError(mode)


def prepare(root,ref):
    waves={};rows=[]
    for scene in SCENES:
        a=make_scene(root,ref,scene)
        for start in STARTS:
            v=np.repeat(a[:,None,start-CONTEXT:start-CONTEXT+SPAN],2,axis=1)
            if v.shape!=(6,2,SPAN):raise ValueError('Unexpected native interval shape')
            for mode in MODES:
                x,t=inputs(v,mode);idx=len(rows)
                meta={'index':idx,'scene':scene,'score_start':start,'mode':mode,'input_sha256':h(x.tobytes()),
                    'target_sha256':h(t.tobytes()),'input_power':power(x),'music_power':power(t[1]),'fx_power':power(t[2]),
                    'dialogue_power':power(t[0]),'reference_representable':valid_pcm(x) and valid_pcm(t[2])}
                rows.append(meta);waves[idx]=(x,t)
    return rows,waves


class Identity(nn.Module):
    def __init__(self,head):super().__init__();self.head=head
    def forward(self,z,state=None):return z.unsqueeze(2).expand(-1,-1,3,-1,-1),state


def pipe_rms(pipe,v):
    if not valid_pcm(v):raise ValueError('Unrepresentable reference/candidate')
    pcm=pcm16_checked(torch.from_numpy(v[None,:,:CONTEXT+SCORE])).numpy().transpose(0,2,1).astype('<i2').tobytes()
    raw=b''.join(pipe.exchange(pcm[i:i+960],i==0) for i in range(0,len(pcm),960))
    return np.sqrt(np.mean(np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)[CONTEXT:].reshape(-1,240,2)**2,axis=1))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=('freeze','evaluate'),required=True)
    for k in ('archive-root','dnr-root','receipt','renderer-dll','renderer-profile','plan','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--plan-sha256');a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if poc4_source_sha256()!=SRC:raise ValueError('Exact original runtime required')
    if any(a.output.resolve().is_relative_to(v.resolve()) for v in (a.archive_root,a.dnr_root)):raise ValueError('Output outside input roots')
    for name,sha in CP.items():exact_bytes(a.archive_root/f'n1n2-complex-{name}/current.pt',expected_sha=sha,cap=128*1024**2)
    ref=unique_json(exact_bytes(a.receipt,expected_sha=RECEIPT))
    if ref['revision']!='24b089134ed926a364e4d165c47938cc76afbbd1':raise ValueError('Official revision mismatch')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    if unique_json(exact_bytes(renderer[1]))['Strength']!=.35:raise ValueError('Renderer strength drift')
    pin=renderer_identity(renderer);rows,waves=prepare(a.dnr_root,ref)
    plan={'scope':'two correlated official TRAIN scenes; fixed native score windows; no test/heldout',
        'source_sha256':SRC,'evaluator_sha256':h(Path(__file__).read_bytes()),'checkpoint_hashes':CP,
        'official_receipt_sha256':RECEIPT,'renderer_identity':pin,'cases':rows}
    if a.mode=='freeze':
        with a.plan.open('xb') as f:f.write(canon(plan))
        return
    if not a.plan_sha256 or unique_json(exact_bytes(a.plan,expected_sha=a.plan_sha256))!=plan:raise ValueError('Frozen source-only plan drift')
    if a.output.exists():raise ValueError('Fresh output required')
    models={k:load_stream_model(a.archive_root/f'n1n2-complex-{k}','poc4-'+k,v)[0] for k,v in CP.items()}
    before={k:model_hash(v) for k,v in models.items()};out={k:[] for k in models};oracles=[]
    with tempfile.TemporaryDirectory(prefix='hb-n2-official-private-',dir=a.output.parent) as tmp, subprocess.Popen(
        [a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        pipe=Renderer(proc);head=models['baseline'].n2;parity=False
        for row in rows:
            x,t=waves[row['index']]
            if not row['reference_representable']:
                oracles.append({'case_sha256':hash_json(row),'available':False,'reason':'unrepresentable native reference; no clip'});continue
            nuisance=t[1] # compare music-relative quiet consistently; full nuisance additionally scored below
            with torch.inference_mode():f=full_sequence(Identity(head),torch.from_numpy(t[2][None]))[0,0].numpy()
            err=float(np.max(np.abs(f-t[2])))
            if err>3e-6 or not valid_pcm(f):raise ValueError('Clean FX WOLA oracle failed')
            clean=pipe_rms(pipe,t[2]);base=pipe_rms(pipe,x);fc=pipe_rms(pipe,f)
            if not parity and np.any(clean):
                if not np.array_equal(clean,render_rms(t[2],renderer,Path(tmp))) or not np.array_equal(base,render_rms(x,renderer,Path(tmp))):
                    raise ValueError('Actual reference stream/file parity failed')
                parity=True
            r=score_outputs({'clean':clean,'baseline':base,'candidate':fc},nuisance,t[2])
            if (r['candidate_strict_retained_active_blocks']!=r['clean_threshold_active_blocks'] or
                r['candidate_strict_retained_quiet_blocks']!=r['quiet_clean_active_blocks'] or
                r['candidate_onset_within_5ms']!=r['visible_onsets']):raise ValueError('Clean renderer oracle failed')
            oracles.append({'case_sha256':hash_json(row),'available':True,'max_abs_wola':err,'renderer':r})
        if not parity:raise ValueError('No positive clean reference for pipe/file parity')
        oracle_path=a.output.with_name(a.output.stem+'-oracle.json')
        with oracle_path.open('xb') as q:q.write(canon({'plan_sha256':a.plan_sha256,'renderer':pin,'oracles':oracles}))
        for name,model in models.items():
            for row,o in zip(rows,oracles):
                x,t=waves[row['index']]
                with torch.inference_mode():p=full_sequence(model if row['mode']=='actual-full' else SoloStage(model.n2,'n2'),torch.from_numpy(x[None]))[0].numpy()
                finite=bool(np.isfinite(p).all());good=finite and valid_pcm(p[2]);r=None;combined=None
                if o['available']:
                    outputs={'clean':pipe_rms(pipe,t[2]),'baseline':pipe_rms(pipe,x)}
                    if good:outputs['candidate']=pipe_rms(pipe,p[2])
                    r=score_outputs(outputs,t[1],t[2])
                    if row['mode']=='actual-full':combined=score_outputs(outputs,t[0]+t[1],t[2])
                    for key,value in o['renderer'].items():
                        if not key.startswith('candidate_') and r.get(key)!=value:raise ValueError('Reference drift')
                ac=None if not finite else {'music':measure(p[1],t[1],x),'fx':measure(p[2],t[2],x),
                    'dialogue':measure(p[0],t[0],x) if row['mode']=='actual-full' else None,
                    'max_conservation_error':float(np.max(np.abs(p.sum(0)-x)))}
                out[name].append({'stage':row['mode'],'index':row['index'],'active':['mx','fx'],
                    'sources':[{'families':['correlated-two-train-scenes']}],'case_sha256':hash_json(row),'scene':row['scene'],
                    'score_start':row['score_start'],'reference_available':o['available'],'candidate_valid':good and o['available'],
                    'candidate_rejection':None if good and o['available'] else {'nonfinite':int((~np.isfinite(p[2])).sum()),
                    'over_pcm16':int(((p[2]<-1)|(p[2]>32767/32768)).sum()),'reference_unavailable':not o['available']},
                    'renderer':r,'combined_nuisance_renderer':combined,'acoustic':ac})
            print(name,len(out[name]),'cases',flush=True)
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Renderer pipe failed')
    if pin!=renderer_identity(renderer) or any(model_hash(v)!=before[k] for k,v in models.items()):raise ValueError('Frozen model/renderer changed')
    summaries={}
    for k,rr in out.items():
        summaries[k]={}
        for mode in MODES:
            matching=[x for x in rr if x['stage']==mode and x['reference_available']]
            summaries[k][mode]=summarize_mixed(matching) if matching else None
    result={'scope':plan['scope']+'; native mono; clean N2 vs actual historical full cascade; music-relative and combined nuisance separate; no representative POC or N2 upper bound',
        'plan_sha256':a.plan_sha256,'checkpoint_hashes':CP,'model_hashes':before,'reference_oracles':oracles,
        'summaries':summaries,'oracle_sha256':h(oracle_path.read_bytes()),'rows':out,'optimizer_updates':0,'test_audio_accessed':0,'validation_audio_accessed':0}
    with a.output.open('xb') as f:f.write(canon(result))


if __name__=='__main__':main()
