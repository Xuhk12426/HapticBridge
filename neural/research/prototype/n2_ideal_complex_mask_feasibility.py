"""Actual N2-specific mask capacity on frozen train-only M+FX and quiet anchor."""
import argparse,subprocess,tempfile
from pathlib import Path
import numpy as np,torch
from train_n2_fixed_moderate import n2_bank,recover_mix,recover_case
from train_dnr_prototype import exact_bytes,unique_json
from train_n1_gain_diversity import canonical,digest
from n1_ideal_complex_mask_feasibility import build_case,distribution,measure_variant,bounded,weighted_quantiles,R,BOUND_QUANTILES,REPORT_QUANTILES
from mask_panel import spectrum,synth
from train_preliminary import families,renderer_identity
from n1_mixture_renderer import valid_pcm,score_outputs,summarize_mixed,render_rms
from digital_replay import Renderer
from poc4_official_n2_diagnostic import pipe_rms
from poc4_residual_diagnostic import measure
PREFLIGHT='96337278a8d60c74b6765171ec1d496a42a58c6e294bb27b56d59fa3ed6e8926'

def rename(obj):
    if isinstance(obj,dict):return {k.replace('dialogue','music').replace('dx_','music_').replace('_dx','_music'):rename(v) for k,v in obj.items()}
    if isinstance(obj,list):return [rename(x) for x in obj]
    return obj

def split_correction_quantiles(geometries):
    real=[];imag=[];joint=[];fx=[];mx=[]
    for x,m,f,z,y,zfx,a,b,s in geometries:
        mm=a[:,s];re=torch.maximum((-mm.real).clamp_min(0),(mm.real-1).clamp_min(0));im=mm.imag.abs();nz=z[:,s].abs()>0
        real.append(re.numpy().reshape(-1));imag.append(im.numpy().reshape(-1));joint.append(torch.maximum(re,im).numpy().reshape(-1))
        fx.append((zfx[:,s].abs().square()*nz).numpy().reshape(-1));mx.append((y[:,s].abs().square()*nz).numpy().reshape(-1))
    weights={'fx':np.concatenate(fx),'music':np.concatenate(mx)}
    return {name:{k:weighted_quantiles(np.concatenate(v),w,REPORT_QUANTILES) for k,w in weights.items()} for name,v in [('real_expansion',real),('imag_expansion',imag),('joint_expansion',joint)]}


def main():
    p=argparse.ArgumentParser()
    for k in ('dnr-root','receipt','old-bank-root','new-root','new-manifest','preflight','renderer-dll','renderer-profile','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);a=p.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    if a.output.exists() or any(a.output.resolve().is_relative_to(v.resolve()) for v in (a.dnr_root,a.old_bank_root,a.new_root)):
        raise ValueError('Fresh output outside sources')
    pf=unique_json(exact_bytes(a.preflight,expected_sha=PREFLIGHT));cfg=pf['binding'];plan=pf['plan']
    if (cfg['evaluator_source_sha256']!=digest((Path(__file__).resolve().parent/'train_n2_fixed_moderate.py').read_bytes()) or
        digest(canonical(plan))!=pf['plan_sha256'] or any(pf[k]!=0 for k in ('optimizer_updates','dev_audio_accessed','test_audio_accessed'))):
        raise ValueError('Exact N2 preflight mismatch')
    bank,receipts=n2_bank(a.dnr_root,a.receipt,a.old_bank_root,a.new_root,a.new_manifest)
    if receipts!=cfg['source_receipts']:raise ValueError('Exact reviewed source mismatch')
    cases=[c['case'] for c in plan['mixed']]
    if len(cases)!=16 or len({c['target_sha256'] for c in cases})!=16 or len({c['primary']['id'] for c in cases})!=4:raise ValueError('N2 source case drift')
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet);pin=renderer_identity(renderer)
    if pin!=cfg['renderer_identity']:raise ValueError('Actual renderer mismatch')
    with torch.inference_mode():
        targets=[recover_mix(bank,c) for c in cases];gs=[build_case(t) for t in targets];dist=rename(distribution(gs));split=split_correction_quantiles(gs)
        q=split['joint_expansion']['fx'];bounds={'original':R}
        for level in BOUND_QUANTILES:
            v=q[str(level)]
            if v is not None and v>R and v not in bounds.values():bounds['n2_fx_energy_q'+str(level)]=v
        design={'scope':'N2 true M+FX train-only source-derived empirical box probes; not learned/production','preflight_sha256':PREFLIGHT,
            'source_sha256':digest(Path(__file__).read_bytes()),'renderer':pin,'case_target_hashes':[c['target_sha256'] for c in cases],
            'bounds':bounds,'distribution':dist,'separate_real_imag_quantiles':split,
            'distribution_by_music_family':{str(i):rename(distribution(gs[4*i:4*i+4])) for i in range(4)},
            'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0}
        bp=a.output.with_name(a.output.stem+'-bound-plan.json')
        with bp.open('xb') as o:o.write(canonical(design))
        modes=list(bounds)+['ideal_tied_real_nyquist','ideal_independent_real_nyquist','direct_clean_spectrum'];rows={k:[] for k in modes}
        dll,profile,dotnet=renderer;quiet=None
        with tempfile.TemporaryDirectory(dir=a.output.parent) as tmp,subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            pipe=Renderer(proc)
            for i,(t,g,c) in enumerate(zip(targets,gs,cases)):
                m,f=t;cx=pipe_rms(pipe,f);bx=pipe_rms(pipe,m+f)
                if i in (0,15) and (not np.array_equal(cx,render_rms(f,renderer,Path(tmp))) or not np.array_equal(bx,render_rms(m+f,renderer,Path(tmp)))):
                    raise ValueError('Pipe/file parity drift')
                variants={k:bounded(g[6],r,True) for k,r in bounds.items()}
                variants.update(ideal_tied_real_nyquist=g[6],ideal_independent_real_nyquist=g[7],direct_clean_spectrum=None)
                for name,mask in variants.items():
                    mh,fh,ac=measure_variant(g,mask);good=valid_pcm(fh);outs={'clean':cx,'baseline':bx}
                    if good:outs['candidate']=pipe_rms(pipe,fh)
                    dr=score_outputs(outs,m,f)
                    if dr['clean_threshold_active_blocks']!=c['clean_digital']['active'] or dr['quiet_clean_active_blocks']!=c['clean_digital']['quiet'] or dr['clean_energy']!=c['clean_digital']['energy']:
                        raise ValueError('Frozen N2 source support mismatch')
                    rows[name].append({'index':i,'pair':i//4,'ratio_db':c['pair']['requested_ratio_db'],'target_sha256':c['target_sha256'],
                        'sources':[{'families':families(bank[c[k]['id']][0])} for k in ('primary','donor')],
                        'candidate_valid':good,'music_valid_pcm':valid_pcm(mh),'renderer':dr,**rename(ac)})
                print(i,len(cases),flush=True)
            if plan['quiet_native_fx']:
                c=plan['quiet_native_fx'];m,f=recover_case(bank,c)
                if np.any(m):raise ValueError('Expected no music in actual quiet-native anchor')
                x=torch.from_numpy(f[None]).double();fh=synth(spectrum(x),x.shape[-1])[0].float().numpy()
                if not valid_pcm(fh):raise ValueError('Exact zero-MX mask output invalid')
                ref=pipe_rms(pipe,f);candidate=pipe_rms(pipe,fh);dr=score_outputs({'clean':ref,'baseline':ref,'candidate':candidate},m,f)
                quiet={'target_sha256':c['target_sha256'],'source_family':families(bank[c['source']['id']][0]),'exact_zero_music_mask':True,
                    'acoustic':measure(fh,f,f),'renderer':dr}
            proc.stdin.close()
            if proc.wait(timeout=30):raise ValueError('Renderer failure')
    if renderer_identity(renderer)!=pin:raise ValueError('Renderer drift')
    result={'scope':design['scope'],'bound_plan_sha256':digest(bp.read_bytes()),'design':design,'rows':rows,
        'summary':{k:summarize_mixed(v) for k,v in rows.items()},'quiet_native_zero_music_reference':quiet,
        'optimizer_updates':0,'dev_audio_accessed':0,'test_audio_accessed':0}
    with a.output.open('xb') as o:o.write(canonical(result))

if __name__=='__main__':main()
