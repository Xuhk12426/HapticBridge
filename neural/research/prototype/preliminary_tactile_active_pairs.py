"""Separate corrected DEV diagnostic: keep physical crop fixed while varying
dialogue interference, select solely on clean renderer output. No training,
test inference, music-overlap or product qualification.
"""
import argparse,hashlib,io,json,math,subprocess,tempfile
from pathlib import Path
import numpy as np
import torch
from train_preliminary import (mixture,load_bank,make_model,full_sequence,tensors,rms,
    actual_renderer,evaluate_row,pcm16_checked,CONTEXT,SCORE,SPAN)

LEVELS=(-18.,-12.,-6.)


def fixed_fx_pair(bank,index,snr,seed=17021,split='val'):
    # No prior quiet attenuation. Same real predeclared independently gained
    # clean crop for every stratum; only nuisance gain sets the SNR.
    x,y,meta=mixture(bank,split,'pairs',2*index,seed,replay=False,channel_mode='matched_mono',quiet_design=False)
    d=rms(y[0,:,CONTEXT:CONTEXT+SCORE]);f=rms(y[2,:,CONTEXT:CONTEXT+SCORE])
    desired=10**(snr/20);gain=f/(desired*max(d,1e-12))
    # Bound additional permitted nuisance source gain relative to its
    # predeclared original crop gain; do not manufacture impossible SNRs.
    if not 1/64<=gain<=16:return None,{'reason':'nuisance_gain_out_of_range','requested_gain':gain,'base_fx_rms':f,'base_dx_rms':d}
    y[0]*=gain
    peak=max(float(np.max(np.abs(y.sum(0)))),float(np.max(np.abs(y))))
    scale=min(1.,.95/max(peak,1e-12));y*=scale;x=y.sum(0)
    actual=20*math.log10(rms(y[2,:,CONTEXT:CONTEXT+SCORE])/rms(y[0,:,CONTEXT:CONTEXT+SCORE]))
    if abs(actual-snr)>1e-4:raise ValueError('SNR mismatch')
    return (x,y,dict(meta,requested_snr=snr,actual_snr=actual,nuisance_gain=gain,
        shared_headroom_scale=scale,base_fx_rms=f,base_dx_rms=d)),None


def eligible_clean(ex,renderer,parent):
    dll,profile,dotnet=renderer
    v=ex[1][2,:,:CONTEXT+SCORE]
    pcm=pcm16_checked(torch.from_numpy(v[None])).numpy().transpose(0,2,1).astype('<i2').tobytes()
    with tempfile.TemporaryDirectory(dir=parent) as d:
        p=Path(d)/'in.pcm';q=Path(d)/'out.pcm';p.write_bytes(pcm)
        subprocess.run([dotnet,str(dll),'reference',str(p),str(q),str(profile)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=120)
        raw=q.read_bytes()
    if len(raw)!=len(pcm):raise ValueError('Clean renderer length mismatch')
    ref=np.sqrt(np.mean(np.frombuffer(raw,'<i2').reshape(-1,2)[CONTEXT:].reshape(-1,240,2).astype(np.float64)**2,axis=1))
    active=ref.max(1)>=max(1.,float(ref.max())*.05)
    def ar(v):return np.sqrt(np.mean(v[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
    fx=ar(ex[1][2]);dx=ar(ex[1][0]);quiet=active&(fx>=10**(-70/20))&(dx>=.001)&(fx<=dx*10**(-6/20))
    return {'clean_active_nonzero':int((ref.max(1)>0).sum()),'clean_active_threshold':int(active.sum()),
        'quiet_clean_active_blocks':int(quiet.sum()),'quiet_clean_energy':float(np.sum(ref[quiet]**2))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','before','after','renderer-dll','renderer-profile','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--before-sha',required=True);p.add_argument('--after-sha',required=True);p.add_argument('--dotnet',default='dotnet')
    args=p.parse_args()
    if args.output.exists():raise ValueError('Frozen fresh corrected diagnostic required')
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    raw=args.manifest.read_bytes();bank,_=load_bank(args.root,raw,decode_splits=('train','val'))
    renderer=(args.renderer_dll.resolve(strict=True),args.renderer_profile.resolve(strict=True),args.dotnet)
    models={}
    for name,path,h in [('before',args.before,args.before_sha),('after',args.after,args.after_sha)]:
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=h:raise ValueError('Checkpoint SHA mismatch')
        state=torch.load(io.BytesIO(data),weights_only=True,map_location='cpu');model=make_model(state['kind'],16);model.load_state_dict(state['model']);model.eval();models[name]=model
    excluded=[];eligible=[];feasible=[]
    # Fixed 2 crops for each of 12 val physical recordings; same 24 crops
    # considered at each of three SNRs BEFORE any model evaluation.
    for level in LEVELS:
        for i in range(24):
            ex,reason=fixed_fx_pair(bank,i,level)
            if ex is None:
                excluded.append({'index':i,'snr':level,**reason});continue
            clean=eligible_clean(ex,renderer,args.output.parent)
            record={'index':i,'snr':level,'clean_reference':clean,'metadata':ex[2]}
            feasible.append(record)
            if clean['quiet_clean_active_blocks']>0:eligible.append((ex,record))
            else:excluded.append(dict(record,reason='no_clean_quiet_active_digital_block'))
    rows=[]
    with torch.no_grad():
        for ex,record in eligible:
            x,_=tensors([ex]);r=dict(record)
            for name,m in models.items():
                pred=full_sequence(m,x)[0].numpy();measured=evaluate_row(pred,ex[1],ex[0],ex[2])
                fx=ex[1][2,:,CONTEXT:CONTEXT+SCORE];res=(pred[1]+pred[2])[:,CONTEXT:CONTEXT+SCORE]
                measured['n1_residual_relative_error']=rms(res-fx)/rms(fx)
                measured['renderer']=actual_renderer(pred,ex[1],ex[0],args.output.parent,record['index'],renderer)
                if measured['renderer']['quiet_clean_active_blocks']!=record['clean_reference']['quiet_clean_active_blocks']:
                    raise ValueError('Eligibility changed between clean-only and comparison render')
                r[name]=measured
            rows.append(r)
    summary={}
    for level in LEVELS:
        rr=[r for r in rows if r['snr']==level]
        v={'requested':24,'gain_feasible':sum(r['snr']==level for r in feasible),'eligible_clean_active':len(rr)}
        for side in ('before','after'):
            renderers=[r[side]['renderer'] for r in rr]
            v[side]={
                'mean_fx_relative_wave_error':float(np.mean([r[side]['fx_relative_error'] for r in rr])) if rr else None,
                'mean_n1_residual_relative_error':float(np.mean([r[side]['n1_residual_relative_error'] for r in rr])) if rr else None,
                'quiet_blocks':sum(q['quiet_clean_active_blocks'] for q in renderers),
                'strict_candidate_quiet':sum(q['candidate_strict_retained_quiet_blocks'] for q in renderers),
                'strict_baseline_quiet':sum(q['baseline_strict_retained_quiet_blocks'] for q in renderers),
                'clean_quiet_energy':sum(q['quiet_clean_energy'] for q in renderers),
                'candidate_quiet_energy':sum(q['candidate_quiet_energy'] for q in renderers),
                'baseline_quiet_energy':sum(q['baseline_quiet_energy'] for q in renderers)}
        summary[str(level)]=v
    report={'scope':'corrected clean-reference-selected development diagnostic; no training, test or qualification',
        'before_sha256':args.before_sha,'after_sha256':args.after_sha,'requested_pairs':72,
        'eligible_pairs':len(rows),'summary':summary,'excluded':excluded,'rows':rows}
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');args.output.chmod(0o600)
    print(json.dumps({'eligible_pairs':len(rows),'summary':summary},allow_nan=False))
if __name__=='__main__':main()
