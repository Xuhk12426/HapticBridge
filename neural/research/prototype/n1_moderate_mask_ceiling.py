"""Train-only privileged signed-mask diagnostic on frozen moderate new32.
Exact projected spectral mask closure and feasible WOLA point, not a learned
result or globally optimal digital ceiling. Actual reference renderer and
observed pre-routing bands; no training, test or development audio.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import torch

from n1_easy_mask_ceiling import measure
from n1_mixture_renderer import valid_pcm, score_outputs, summarize_mixed
from causal_separator import pcm16_checked
from digital_replay import Renderer
from train_preliminary import decode, renderer_identity, families, CONTEXT, SCORE
from train_n1_moderate_diversity import SCHEMA,source_manifest,source_hash
from train_n1_mixture_fork import recover_target
from train_n1_gain_diversity import canonical,digest
from train_dnr_prototype import exact_bytes,unique_json

EXPECTED_PREFLIGHT='ca2c95ef60eb7ff16ef4020d636f51c1e040c6f086f713a0c0164c1deffd3042'
EXPECTED_MANIFEST='3092f354a72ec2a61ad2b614f7e820fe7953ef33f604c8640b6853b340bac9e3'
BLOCK=240
HOPS=(CONTEXT+SCORE)//BLOCK
OBS_HOPS=100
CENTERS=[82,310,1300,4800,32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000]
FIELDS=7
OBS_FIELDS=18*FIELDS+2


def pcm(v):
    if not valid_pcm(v):raise ValueError('Cannot send invalid candidate to renderer')
    return pcm16_checked(torch.from_numpy(v[None,:,:CONTEXT+SCORE])).numpy().transpose(0,2,1).astype('<i2').tobytes()


def pipe_render(pipe,b):
    raw=b''.join(pipe.exchange(b[i:i+960],i==0) for i in range(0,len(b),960))
    if len(raw)!=len(b):raise ValueError('Reference pipe returned wrong length')
    return raw


def rms(raw):
    return np.sqrt(np.mean(np.frombuffer(raw,'<i2').reshape(-1,2).astype(np.float64)[CONTEXT:].reshape(-1,BLOCK,2)**2,axis=1))


def direct_render(b,renderer,tmp):
    dll,profile,dotnet=renderer
    f=tmp/'ref-input.pcm';out=tmp/'ref-output.pcm'
    f.write_bytes(b)
    subprocess.run([dotnet,str(dll),'reference',str(f),str(out),str(profile)],check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    return out.read_bytes()


def observe(pcms,renderer,tmp,padded):
    """Actual tactile-observe resets every 500ms; append only trailing zeros.
    All 60 input hops are unchanged. Later padding cannot influence causal
    evidence; compare a genuine clip standalone to batched evidence.
    """
    if any(len(x)!=HOPS*960 for x in pcms):raise ValueError('Unexpected score PCM')
    if not padded and len(pcms)!=1:raise ValueError('Standalone observation requires one clip')
    dll,profile,dotnet=renderer
    i=tmp/'obs-input.pcm';o=tmp/'obs-output.bin'
    tail=bytes((OBS_HOPS-HOPS)*960) if padded else b''
    i.write_bytes(b''.join(x+tail for x in pcms))
    subprocess.run([dotnet,str(dll),'tactile-observe',str(i),str(o),str(profile)],check=True,timeout=90,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    span=OBS_HOPS if padded else HOPS
    a=np.frombuffer(o.read_bytes(),'<f8').reshape(len(pcms),span,OBS_FIELDS)[:,:HOPS,:]
    if not np.isfinite(a).all():raise ValueError('Nonfinite observation')
    return a


def coarse_routes(e):
    """Reconstruct *eligible broad route evidence*, not output. Pure mono
    input has no resolvable opposite-side splits. Detail and stateful tails
    can still produce output without these broad routes. Exact feature units
    follow Routing.cs (82/310 Hz, .008 level, .012 flux, 12-hop tonal gate).
    """
    v=e[:,:4*FIELDS].reshape(HOPS,4,FIELDS)
    amp=np.linalg.norm(v[:,:,:2],axis=2)
    direct=np.sqrt(np.maximum(0,v[:,:,4]**2+(1-v[:,:,4]**2)*np.maximum(v[:,:,5],0)**2))
    impact=v[:,:,6]>.012
    gate=[];n=0
    for lo,body,pres,air in amp:
        n=min(32,n+1) if body>.008 and pres>.008 and lo<pres*3 else max(0,n-3)
        gate.append(n>=12)
    gate=np.array(gate)
    # Default low impact, low sustained engine, body impact.
    low_level=(amp[:,0]*direct[:,0]>=.008)&(direct[:,0]>=.32)
    body_level=(amp[:,1]*direct[:,1]>=.008)&(direct[:,1]>=.45)
    route=np.stack((low_level&impact[:,0],low_level&~impact[:,0]&~gate,
                    body_level&impact[:,1]),1)
    return amp,direct,impact,gate,route


def discrepancy(c,p,y,yp):
    """Quantitative correlation in actual pre-routing evidence, not causal
    attribution of exact failures. Coarse eligibility crossing, per-band
    amplitude error, and score threshold dropouts all retain original units.
    """
    cut=CONTEXT//BLOCK
    va=c[:, :18*FIELDS].reshape(HOPS,18,FIELDS)[cut:]
    vb=p[:, :18*FIELDS].reshape(HOPS,18,FIELDS)[cut:]
    ac,bc=np.linalg.norm(va[:,:,:2],axis=2),np.linalg.norm(vb[:,:,:2],axis=2)
    flux_c,flux_b=va[:,:,6],vb[:,:,6]
    band_clean=np.sum(ac**2,axis=0)
    band_err=np.sum((bc-ac)**2,axis=0)
    band_output=np.sum(bc**2,axis=0)
    flux_clean=np.sum(flux_c**2,axis=0)
    flux_error=np.sum((flux_b-flux_c)**2,axis=0)
    a,_,i,g,r=coarse_routes(c); b,_,j,h,q=coarse_routes(p)
    active=y.max(1)>=max(1.,float(y.max())*.05)
    strict=active&(np.linalg.norm(yp-y,axis=1)/np.maximum(np.linalg.norm(y,axis=1),1e-9)<=.1)
    fail=active&~strict
    proj_active=yp.max(1)>=max(1.,float(y.max())*.05)
    # Mono on this exact bank is declared and checked separately.
    r,q=r[cut:],q[cut:];g,h=g[cut:],h[cut:]
    route_difference=(r!=q).any(1)
    lost=(r&~q).any(1); gained=(~r&q).any(1)
    return {
        'band_clean_amplitude_power':band_clean.tolist(),
        'band_projected_amplitude_power':band_output.tolist(),
        'band_amplitude_error_power':band_err.tolist(),
        'band_clean_flux_power':flux_clean.tolist(),'band_flux_error_power':flux_error.tolist(),
        'clean_active':int(active.sum()),'strict_fail':int(fail.sum()),
        'active_below_clean_threshold':int((active&~proj_active).sum()),
        'strict_fail_candidate_zero':int((fail&(yp.max(1)==0)).sum()),
        'strict_fail_any_coarse_route_eligibility_change':int((fail&route_difference).sum()),
        'strict_fail_any_coarse_route_eligibility_loss':int((fail&lost).sum()),
        'strict_fail_any_coarse_route_eligibility_gain':int((fail&gained).sum()),
        'strict_fail_tonal_gate_change':int((fail&(g!=h)).sum()),
        'strict_fail_low_energy_threshold_cross':int((fail&((a[cut:,0]>=.008)!=(b[cut:,0]>=.008))).sum()),
        'strict_fail_body_energy_threshold_cross':int((fail&((a[cut:,1]>=.008)!=(b[cut:,1]>=.008))).sum()),
        'strict_fail_low_impact_flux_class_change':int((fail&(i[cut:,0]!=j[cut:,0])).sum()),
        'strict_fail_body_impact_flux_class_change':int((fail&(i[cut:,1]!=j[cut:,1])).sum()),
        'strict_fail_relative_digital_under':int((fail&(np.linalg.norm(yp,axis=1)<.9*np.linalg.norm(y,axis=1))).sum()),
        'strict_fail_relative_digital_over':int((fail&(np.linalg.norm(yp,axis=1)>1.1*np.linalg.norm(y,axis=1))).sum())}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('new-root','new-manifest','preflight','renderer-dll','renderer-profile','output'):ap.add_argument('--'+k,type=Path,required=True)
    ap.add_argument('--dotnet',required=True)
    a=ap.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or a.output.resolve().is_relative_to(a.new_root.resolve()):raise ValueError('Fresh output outside input')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=EXPECTED_PREFLIGHT));cfg=pf['config']
    if cfg['schema']!=SCHEMA or cfg['source_sha256']!=source_hash() or cfg['new_manifest_sha256']!=EXPECTED_MANIFEST or cfg['plan_sha256']!=digest(canonical(pf['plan'])) or any(pf[k]!=0 for k in ('optimizer_updates','dev_audio_accessed','test_audio_accessed')):
        raise ValueError('Exact moderate preflight drift')
    plan=pf['plan']['novel_fixed_cases'];ids={c[k]['id'] for c in plan for k in ('primary','donor')}
    if len(plan)!=32 or len(ids)!=16 or len({c['target_sha256'] for c in plan})!=32:raise ValueError('Unexpected source/case counts')
    rows=source_manifest(exact_bytes(a.new_manifest,expected_sha=EXPECTED_MANIFEST))
    needed={r['id']:r for r in rows if r['id'] in ids}
    if set(needed)!=ids or any(r['split']!='train' or r['reserve'] for r in needed.values()):raise ValueError('Train-only scope mismatch')
    bank={};receipts={}
    for id_,r in needed.items():
        v,receipt=decode(a.new_root,r)
        if receipt!=pf['decoded_train_receipts'][id_] or receipt['decoded_sha256']!=r['expected_decoded_sha256']:raise ValueError('Decode receipt drift')
        if not np.array_equal(v[0],v[1]):raise ValueError('Expected exact declared matched mono')
        bank[id_]=(r,v);receipts[id_]=receipt
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet);pin=renderer_identity(renderer)
    if pin!=cfg['renderer_identity']:raise ValueError('Reference renderer drift')
    rr=[];clean_pcms=[];candidate_pcms=[];rendered=[];parity=0
    with tempfile.TemporaryDirectory(prefix='hb-moderate-mask-oracle-',dir=a.output.parent) as temp,torch.inference_mode():
        tmp=Path(temp);dll,profile,dotnet=renderer
        with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            pipe=Renderer(proc)
            for n,c in enumerate(plan):
                d,f=recover_target(bank,c);x=d+f
                m,estimated=measure(np.stack((d,f)))
                if not all(valid_pcm(v) for v in (x,d,f)):raise ValueError('Invalid frozen target')
                if not np.array_equal(estimated[0],estimated[1]):raise ValueError('Unexpected asymmetric signed oracle')
                clean=pcm(f);baseline=pcm(x);good=valid_pcm(estimated)
                b=pcm(estimated) if good else None
                outputs={}
                for k,v in [('clean',clean),('baseline',baseline),('candidate',b)]:
                    if v is None:continue
                    raw=pipe_render(pipe,v)
                    if n in (0,31):
                        if raw!=direct_render(v,renderer,tmp):raise ValueError('Reference file/pipe byte parity failed')
                        parity+=1
                    outputs[k]=rms(raw)
                metrics=score_outputs(outputs,d,f)
                if (metrics['clean_threshold_active_blocks']!=c['clean_digital']['active']
                    or metrics['quiet_clean_active_blocks']!=c['clean_digital']['quiet']
                    or metrics['clean_energy']!=c['clean_digital']['energy']):raise ValueError('Actual clean renderer receipt drift')
                rr.append({'index':n,'pair':n//4,'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256'],
                    'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')],
                    'candidate_valid':good,'renderer':metrics,'oracle':m})
                if good:
                    clean_pcms.append(clean);candidate_pcms.append(b);rendered.append((n,outputs['clean'],outputs['candidate']))
            proc.stdin.close()
            if proc.wait(timeout=30):raise ValueError('Reference pipe failed')
        if rendered:
            ca=observe(clean_pcms,renderer,tmp,True);cb=observe(candidate_pcms,renderer,tmp,True)
            if not np.array_equal(ca[0],observe(clean_pcms[:1],renderer,tmp,False)[0]) or not np.array_equal(cb[-1],observe(candidate_pcms[-1:],renderer,tmp,False)[0]):
                raise ValueError('Batched actual observation reset/causal parity changed')
            for s,(n,y,yp) in enumerate(rendered):rr[n]['actual_observation_discrepancy']=discrepancy(ca[s],cb[s],y,yp)
    if renderer_identity(renderer)!=pin:raise ValueError('Renderer changed during audit')
    report={'scope':'exact new32 train-only privileged signed mask, actual renderer and broad band evidence; spectral projection is feasible point, not global WOLA or digital optimum; no fit or generalized claim','preflight_sha256':EXPECTED_PREFLIGHT,'manifest_sha256':EXPECTED_MANIFEST,
        'decoded_train_receipts':receipts,'source_sha256':digest(Path(__file__).read_bytes()),
        'renderer_identity':pin,'file_pipe_byte_parity_streams':parity,'batched_observation_file_parity_clips':2 if rendered else 0,
        'band_centers_hz':CENTERS,'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0,
        'summary':summarize_mixed(rr),'rows':rr}
    with a.output.open('xb') as f:f.write(canonical(report))


if __name__=='__main__':main()
