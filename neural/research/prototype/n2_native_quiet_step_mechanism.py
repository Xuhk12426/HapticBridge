"""Actual one-step N2 quiet-anchor failure mechanism; no persistent training.

Parameter interpolation is a privileged train-only counterfactual along the
exact observed Adam update, NOT a new optimizer step or product gain.
"""
import argparse,copy,subprocess,tempfile
from pathlib import Path
import numpy as np,torch
from train_n2_signed_range_branch import prepare,attach,check_optimizer
from n2_signed_range_branch import inherit,Q99
from n2_teacher_anchor_preflight import freeze,td,clone_step,direct,aux,CAPACITY_RESULT
from train_n2_fixed_moderate import recover_case
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest,model_hash
from train_preliminary import renderer_identity,CONTEXT,SCORE
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed,render_rms
from n1_n2_poc import SoloStage
from causal_separator import full_sequence,pcm16_checked
from poc4_official_n2_diagnostic import pipe_rms
from digital_replay import Renderer

ANCHOR='2b40336e1dc27bd32db48428f9f4ed728285b400443c084ca010a6d50046826d'
GRID=(1.,.5,.25,.125,.0625,.03125,.015625,0.)
PARTITIONS=('joint','shared','branch')


def interp(before,after,alpha,partition):
    h=copy.deepcopy(before);state={}
    a=before.state_dict();b=after.state_dict()
    for k,v in a.items():
        changed=partition=='joint' or (partition=='branch')==k.startswith('correction_branch.')
        if not changed or alpha==0:state[k]=v
        elif alpha==1:state[k]=b[k]
        else:state[k]=v+(b[k]-v)*alpha
    h.load_state_dict(state,strict=True);return h.eval()


def waveform(h,x):
    with torch.inference_mode():return full_sequence(SoloStage(h.eval(),'n2'),torch.from_numpy(x[None]))[0].numpy()


def read_observer(v,renderer,folder):
    if not valid_pcm(v):raise ValueError('Observer input not PCM-valid')
    pcm=pcm16_checked(torch.from_numpy(v[None,:,:CONTEXT+SCORE])).numpy().transpose(0,2,1).astype('<i2').tobytes()
    a=folder/'observe-in.pcm';b=folder/'observe-out.bin'
    a.write_bytes(pcm)
    subprocess.run([renderer[2],str(renderer[0]),'tactile-observe',str(a),str(b),str(renderer[1])],
        check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=120)
    q=np.frombuffer(b.read_bytes(),'<f8').reshape(-1,128).copy()
    if q.shape!=((CONTEXT+SCORE)//240,128) or not np.isfinite(q).all():raise ValueError('Actual full observer shape')
    return q


def broad_margins(obs):
    # Real reference-pipe uses SpatialProfile.Universal (static profile's
    # strength/device only), ProgramGraph.Universal Low/Body .008 routes.
    # Calculated feature margins are diagnostic, not an exact route trace.
    b=obs[:,:4*7].reshape(-1,4,7)
    energy=np.hypot(b[:,:,0],b[:,:,1]);pan=b[:,:,4];corr=b[:,:,5];flux=b[:,:,6]
    direct=np.sqrt(np.maximum(0.,pan*pan+(1-pan*pan)*np.maximum(0,corr)**2))
    klass=np.where(direct<.32,'Ambient',np.where(flux>.012,'Impact',np.array(['Engine','Engine','Bright','Bright'])[None,:]))
    tonal=[];gate=0
    for e in energy:
        gate=min(32,gate+1) if e[1]>.008 and e[2]>.008 and e[0]<e[2]*3 else max(0,gate-3)
        tonal.append(gate)
    return {'broad_energy':energy.tolist(),'direct':direct.tolist(),'class':klass.tolist(),'aggregate_flux':flux.tolist(),
        'approx_direct_weighted_margin_to_universal_008':(energy*direct-.008).tolist(),
        'approx_raw_margin_to_universal_008':(energy-.008).tolist(),'tonal_count':tonal,'timing':obs[:,-2:].tolist()}


def quiet_metrics(h,bank,c,renderer,pipe,folder,clean,obs_clean):
    m,f=recover_case(bank,c);v=waveform(h,f);p=v[2];good=valid_pcm(p)
    ref={'clean':clean,'baseline':clean}
    if good:ref['candidate']=pipe_rms(pipe,p)
    r=score_outputs(ref,m,f)
    q={'candidate_valid':good,'renderer':r,'true_fx_error_full':float(np.sum((p-f).astype(np.float64)**2)/np.sum(f.astype(np.float64)**2))}
    sc=slice(CONTEXT,CONTEXT+SCORE)
    q['true_fx_error_scored']=float(np.sum((p[:,sc]-f[:,sc]).astype(np.float64)**2)/np.sum(f[:,sc].astype(np.float64)**2))
    q['clean_digital_blocks']=clean.tolist()
    if good:
        q['candidate_digital_blocks']=ref['candidate'].tolist()
        obs=read_observer(p,renderer,folder);q['all_actual_observer_fields']=obs.tolist()
        q['broad_diagnostics']=broad_margins(obs)
    return q


def mixed_metrics(h,bank,cases,pipe):
    rows=[];loss=[];teacher=[]
    with torch.inference_mode():
        for i,c in enumerate(cases):
            m,f=recover_case(bank,c);x=m+f;t=torch.from_numpy(np.stack((m,f))[None]);v=waveform(h,x);p=v[2]
            outs={'clean':pipe_rms(pipe,f),'baseline':pipe_rms(pipe,x)};good=valid_pcm(p)
            if good:outs['candidate']=pipe_rms(pipe,p)
            r=score_outputs(outs,m,f);sc=slice(CONTEXT,CONTEXT+SCORE)
            den=float(np.sum(f[:,sc].astype(np.float64)**2));error=float(np.sum((p[:,sc]-f[:,sc]).astype(np.float64)**2)/max(den,1e-30))
            rows.append({'stage':'mixed','index':i,'active':['mx','fx'],'sources':[{'families':bank[c['case'][k]['id']][0]['families']} for k in ('primary','donor')],
                'case_sha256':digest(canonical(c)),'candidate_valid':good,'candidate_rejection':None if good else {'invalid_pcm':True},
                'renderer':r,'true_fx_error':error})
            loss.append(float(direct(h,t)));teacher.append(float(aux(h,t,td(t))))
    return {'summary':summarize_mixed(rows),'rows':rows,'mean_direct_loss':float(np.mean(loss)),'mean_teacher_loss':float(np.mean(teacher))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive-folder','dnr-root','receipt','old-bank-root','new-root','new-manifest','renderer-dll','renderer-profile','prior-preflight','capacity-plan','capacity-result','anchor-preflight','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists():raise ValueError('Fresh mechanism output only')
    parent,opt,bank,_,plan,binding=prepare(a);ready=unique_json(exact_bytes(a.anchor_preflight,expected_sha=ANCHOR))
    cap=unique_json(exact_bytes(a.capacity_result,expected_sha=ready['capacity_result_sha256']));fixed=freeze(plan,cap)
    if ready['binding']!=binding or ready['fixed']!=fixed or ready['retained_optimizer_updates']!=0:raise ValueError('Exact anchor preflight drift')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=renderer_identity(renderer)
    if pin!=binding['renderer_identity']:raise ValueError('Renderer changed')
    init=inherit(parent,Q99);first=next(r for r in fixed['updates'] if r['mixed']);cases=first['batch']
    t=torch.from_numpy(np.stack([recover_case(bank,c) for c in cases]))
    steps={};models={}
    for n,lam in [('identity',0.),('teacher',ready['proposed_weights']['mixed'])]:
        h=inherit(parent,Q99);o=attach(parent,opt,h);r=clone_step(h,o,t,td(t),lam);check_optimizer(h,o,1)
        if r!=ready['discarded_clone_probes'][n]['mixed']:raise ValueError('Exact clone update failed to reproduce')
        steps[n]=r;models[n]=h
    m,f=recover_case(bank,fixed['quiet_anchor'])
    if np.any(m):raise ValueError('Expected zero native quiet music')
    result={'scope':'privileged train-only parameter-delta interpolation; no persistent optimizer step or validation audio',
        'anchor_preflight_sha256':ANCHOR,'renderer_identity':pin,'clone_updates':steps,'grid':GRID,'variants':{},'test_audio_accessed':0,'dev_audio_accessed':0}
    with tempfile.TemporaryDirectory(prefix='hb-n2-quiet-mech-',dir=a.output.parent) as temp,subprocess.Popen(
        [a.dotnet,str(renderer[0]),'reference-pipe',str(renderer[1])],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        folder=Path(temp);pipe=Renderer(proc);ref=pipe_rms(pipe,f);obs_clean=read_observer(f,renderer,folder)
        result['clean_actual_observer']=obs_clean.tolist();result['clean_broad_diagnostics']=broad_margins(obs_clean)
        result['initial']={'quiet':quiet_metrics(init,bank,fixed['quiet_anchor'],renderer,pipe,folder,ref,obs_clean),
            'mixed':mixed_metrics(init,bank,cases,pipe)}
        if result['initial']['quiet']['renderer']['candidate_strict_retained_active_blocks']!=9:raise ValueError('Anchor initial nine blocks not reproduced')
        for arm,h in models.items():
            proposals=[(p,alpha) for p in PARTITIONS for alpha in (GRID if p=='joint' else (1.,.25))]
            rr=[]
            for part,alpha in proposals:
                candidate=interp(init,h,alpha,part)
                quiet=quiet_metrics(candidate,bank,fixed['quiet_anchor'],renderer,pipe,folder,ref,obs_clean)
                mixed=mixed_metrics(candidate,bank,cases,pipe)
                rr.append({'partition':part,'alpha':alpha,'quiet':quiet,'mixed':mixed})
            result['variants'][arm]=rr
        proc.stdin.close()
        if proc.wait(timeout=30):raise ValueError('Actual reference pipeline failed')
    if renderer_identity(renderer)!=pin:raise ValueError('Renderer drift')
    with a.output.open('xb') as f:f.write(canonical(result))


if __name__=='__main__':main()
