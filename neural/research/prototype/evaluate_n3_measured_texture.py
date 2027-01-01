"""Frozen N3 relative-shape and active native-stereo regression.
No optimizer update; measured proxy and physical reference-only cases remain
separate. Native stereo windows are fixed by prior frozen metadata.
"""
import argparse,json,tempfile,math
from pathlib import Path
import numpy as np
import torch
from train_n3_measured_texture import (GROUPS,WINDOW,TRAIN_IDS,DEV_IDS,SEED,UPDATES,
    source_hash,manifest,collect,preflight_receipt,bridge,cli_identity,canonical,sha,
    model_for,attenuation,predicted_windows,projected_evidence,score)
from n1_native_stereo_diagnostic import file_receipt,decode,RECEIPTS
from train_dnr_prototype import exact_bytes

SELECTED=sorted({i for group in GROUPS for i in group})

def fixed_gain(params,bound):
    z=torch.minimum(bound*torch.tanh(params),torch.zeros_like(params)).exp()
    base=torch.ones(18)
    for i,group in enumerate(GROUPS):base[list(group)]=z[i]
    return base

def gain_audit(head,et):
    with torch.inference_mode():
        _,_,details=head(et[None],return_details=True)
        raw=details['gain'][0];g,_=attenuation(head,et[None]);g=g[0]
        selected=g[:,SELECTED];raw_selected=raw[:,SELECTED]
        b=et[:,:126].reshape(-1,18,7)
        lower=head.max_log_gain[SELECTED].neg().exp()
        report={'selected_entries':selected.numel(),'positive_raw_projected_to_unity':int((raw_selected>1).sum()),
                'selected_exact_unity':int((selected==1).sum()),
                'selected_near_lower_bound':int((selected<=lower*(1+1e-4)).sum()),
                'minimum_gain':float(selected.min()),'maximum_gain':float(selected.max()),
                'other_gains_nonunity':int((g[:,[i for i in range(18) if i not in SELECTED]]!=1).sum()),
                'selected_rows_gain_ranges':{str(i):[float(g[:,i].min()),float(g[:,i].max())] for i in SELECTED}}
        state=None;parts=[]
        for start in range(0,len(et),37):
            z,state=attenuation(head,et[None,start:start+37],state);parts.append(z)
        stream=torch.cat(parts,1)[0]
        cut=max(1,len(et)//2)
        fresh,_=attenuation(head,et[None])
        prefix,_=attenuation(head,et[None,:cut])
        changed=et.clone();changed[cut:,:126]=0;changed[cut:,-2:]=0
        perturbed,_=attenuation(head,changed[None])
        _,carry=attenuation(head,et[None,:cut]);continued,_=attenuation(head,et[None,cut:],carry)
        reset,_=attenuation(head,et[None,cut:])
        report.update({'chunk_max_abs':float((stream-g).abs().max()),'fresh_reset_repeat_max_abs':float((fresh[0]-g).abs().max()),
                       'prefix_max_abs':float((prefix[0]-g[:cut]).abs().max()),
                       'future_perturb_prefix_max_abs':float((perturbed[0,:cut]-g[:cut]).abs().max()),
                       'continued_suffix_max_abs':float((continued[0]-g[cut:]).abs().max()),
                       'reset_vs_continued_suffix_max_abs':float((reset-continued).abs().max())})
    if report['other_gains_nonunity'] or report['maximum_gain']>1 or any(report[x]>2e-6 for x in ('chunk_max_abs','fresh_reset_repeat_max_abs','prefix_max_abs','future_perturb_prefix_max_abs','continued_suffix_max_abs')):
        raise ValueError('Frozen N3 state/safety parity failure')
    return g.numpy(),report

def identity_feature_audit(e,g):
    y=projected_evidence(e,g)
    b=e[:,:126].reshape(-1,18,7);z=y[:,:126].reshape(-1,18,7)
    err=np.abs(z[...,:4]-b[...,:4]*g[...,None]).max(initial=0)
    # Equal side gain per band; never assert unchanged aggregate direction.
    return {'max_side_scale_error':float(err),'unchanged_pan_correlation':bool(np.array_equal(z[...,4:6],b[...,4:6])),
            'unchanged_timing':bool(np.array_equal(y[:,-2:],e[:,-2:])),
            'level_or_rise_increased':int((z[...,:4]>b[...,:4]).sum())+int((z[...,6]>b[...,6]).sum())}

def frame_rms(x):return np.sqrt(np.mean(x.reshape(-1,240,2).astype(np.float64)**2,axis=1))

def active_metrics(ref,candidate,pcm):
    r=frame_rms(ref);y=frame_rms(candidate);active=r.max(1)>=max(1.,float(r.max())*.05)
    direction=lambda z:(z[:,1]-z[:,0])/np.maximum(z.sum(1),1e-9)
    rd=direction(r);yd=direction(y);directional=active&(abs(rd)>.1)
    retained=active&(np.linalg.norm(y-r,axis=1)<=.1*np.maximum(np.linalg.norm(r,axis=1),1e-9))
    acoustic=np.sqrt(np.mean((pcm.reshape(-1,240,2).astype(np.float64)/32768)**2,axis=(1,2)))
    absquiet=active&(acoustic>=10**(-70/20))&(acoustic<10**(-40/20))
    on=(y.max(1)>=max(1.,float(r.max())*.05));rs=np.flatnonzero(active[1:]&~active[:-1])+1;ys=np.flatnonzero(on[1:]&~on[:-1])+1
    return {'strict_active':[int(retained.sum()),int(active.sum())],
            'strict_directional':[int((retained&directional&(abs(yd-rd)<=.1)).sum()),int(directional.sum())],
            'reversed_directional_blocks':int((directional&(rd*yd<0)).sum()),
            'silent_directional_blocks':int((directional&(y.max(1)==0)).sum()),
            'strict_absolute_quiet':[int((retained&absquiet).sum()),int(absquiet.sum())],
            'true_quiet_overlap_denominator':0,
            'onsets_within_5ms':[sum(int(np.any(abs(ys-i)<=1)) for i in rs),len(rs)],
            'reference_per_grip_energy':np.sum(r**2,axis=0).tolist(),'candidate_per_grip_energy':np.sum(y**2,axis=0).tolist(),
            'candidate_inactive_excess_energy':float(np.maximum(y[~active]**2-r[~active]**2,0).sum())}

def aggregate(rows):
    # Equal-family macro, not pseudo-independent windows or repeats.
    fam={}
    for row in rows:
        material=str(row['material']);fam.setdefault(material,[]).append(row)
    result={}
    for method in ('identity','fixed','tcn'):
        by={}
        for material,group in fam.items():
            v=np.asarray([r['metrics'][method]['mean_l1_by_shift'] for r in group]);w=np.asarray([r['windows'] for r in group])
            by[material]=np.average(v,axis=0,weights=w).tolist()
        result[method]={'per_family_l1_by_shift':by,'family_macro_l1_by_shift':np.mean(list(by.values()),axis=0).tolist() if by else None}
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('data','n3-dll','renderer-dll','profile','preflight','run','native-root','native-plan','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--dotnet',required=True);p.add_argument('--preflight-sha256',required=True);p.add_argument('--checkpoint-sha256',required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh numeric output required')
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.manual_seed(SEED)
    pf=json.loads(exact_bytes(a.preflight,expected_sha=a.preflight_sha256));config=json.loads((a.run/'config.json').read_bytes())
    if pf['source_sha256']!=source_hash() or config['source_sha256']!=source_hash() or config['preflight_sha256']!=a.preflight_sha256 or config['renderer_identity']!=cli_identity(a):
        raise ValueError('Source or renderer lineage changed')
    ckpath=a.run/f'checkpoint-{UPDATES}.pt'
    import io
    ck=torch.load(io.BytesIO(exact_bytes(ckpath,expected_sha=a.checkpoint_sha256)),weights_only=True,map_location='cpu')
    completed=json.loads((a.run/'result.json').read_bytes())
    if (config!=ck['config'] or completed['config']!=config or completed['checkpoints'][str(UPDATES)]!=a.checkpoint_sha256 or ck['step']!=UPDATES or
        [z['step'] for z in ck['losses']]!=list(range(1,UPDATES+1))):raise ValueError('Completed checkpoint receipt drift')
    bound=config['gain_bound'];head=model_for(bound);initial={k:v.detach().clone() for k,v in head.named_parameters()}
    head.load_state_dict(ck['model'],strict=True);head.eval();fg=fixed_gain(ck['fixed'],bound)
    for state in (ck['optimizer'],ck['fixed_optimizer']):
        if any(int(s['step'])!=UPDATES or any(not torch.isfinite(s[k]).all() for k in ('exp_avg','exp_avg_sq')) for s in state['state'].values()):raise ValueError('Optimizer lineage invalid')
    rows=[];robust=[];active=[]
    with tempfile.TemporaryDirectory(prefix='hb-n3-frozen-private-') as tmp:
        folder=Path(tmp);doc,ms=manifest();records=collect(a,'development',doc,folder)
        if preflight_receipt(a,doc,ms,records)!=pf:raise ValueError('Exact train preflight changed')
        records+=collect(a,'holdout',doc,folder);stable=iter(pf['training_geometry']['resolvable_mask'])
        for rec,e,ref in records:
            et=torch.from_numpy(e.astype(np.float32));g,ga=gain_audit(head,et)
            w=rec['target_windows'];train=rec['material'] in TRAIN_IDS
            stable_rows=[z for z in w if next(stable)] if train else []
            for name,subset,out in [('all',w,rows),('robust-train',stable_rows,robust)]:
                if not subset:continue
                y=np.array([z['targets'] for z in subset])
                with torch.inference_mode():
                    preds={'identity':np.array([z['input_shape'] for z in subset]),'fixed':predicted_windows(et,fg.expand(len(et),18),subset).numpy(),
                           'tcn':predicted_windows(et,torch.from_numpy(g),subset).numpy()}
                out.append({'trial':rec['trial'],'material':rec['material'],'split':'development' if train else 'previously-exposed-holdout',
                            'windows':len(subset),'metrics':{k:score(v,y) for k,v in preds.items()},'audit':ga})
            if stable_rows:
                gt,_=attenuation(head,et[None]);target=torch.tensor([z['targets'][1] for z in stable_rows],dtype=torch.float32)
                loss=(predicted_windows(et,gt[0],stable_rows)-target).square().mean();loss.backward()
        grad={k:float(v.grad.norm()) if v.grad is not None else None for k,v in head.named_parameters()}
        if any(v is None or not math.isfinite(v) for v in grad.values()):raise ValueError('Nonfinite exact final gradient')
        # Original native physical panel, one actual second of lead. No
        # mechanical texture labels for these external recordings.
        plan=json.loads(exact_bytes(a.native_plan,expected_sha='df0cef44c72fb1454ca05e99094ad40ed1b7e5910fd9e929fcbbdf1f2400c65e'))
        entries={v['name']:v for v in json.loads(exact_bytes(a.native_root/'RECEIPT.json',expected_sha=RECEIPTS['native-stereo-candidates']))['files']}
        wav={}
        for row in plan['candidates']:
            if row['role']!='fx':continue
            name=row['family'];s=row['selection']['score_start']
            if name not in wav:wav[name]=decode(file_receipt(a.native_root,entries[name]),48000)
            pcm=wav[name][s-48000:s+9600]
            if len(pcm)!=57600 or pcm.min()<-1 or pcm.max()>32767/32768:raise ValueError('Unrepresentable exact active source context')
            pcm=np.rint(pcm*32768).astype('<i2')
            e=bridge(a,'--continuous-observe',pcm,folder);r=bridge(a,'reference',pcm,folder);identity=bridge(a,'--continuous-render',e,folder)
            if not np.array_equal(r,identity):raise ValueError('Actual native identity renderer changed')
            g,ga=gain_audit(head,torch.from_numpy(e.astype(np.float32)));controls={}
            for name,gain in [('fixed',fg.expand(len(e),18).numpy()),('tcn',g)]:
                audit=identity_feature_audit(e,gain);y=bridge(a,'--continuous-render',projected_evidence(e,gain),folder)
                controls[name]={'evidence_audit':audit,'renderer':active_metrics(r[48000:],y[48000:],pcm[48000:])}
            active.append({'label':row['label'],'input_pcm_sha256':sha(pcm.tobytes()),'evidence_sha256':sha(e.tobytes()),'causal_audit':ga,'arms':controls})
    result={'scope':'Relative shape proxy fixed-set/exposed dev plus real active reference-preservation diagnostics; no measured mechanical target for native cases, no production activation.',
            'checkpoint_sha256':a.checkpoint_sha256,'preflight_sha256':a.preflight_sha256,'renderer_identity':cli_identity(a),
            'robust_train_windows':sum(x['windows'] for x in robust),'robust_train_macro':aggregate(robust),'robust_train_rows':robust,
            'development_all_macro':aggregate([r for r in rows if r['split']=='development']),
            'exposed_holdout_macro':aggregate([r for r in rows if r['split']=='previously-exposed-holdout']),
            'all_proxy_rows':rows,'actual_active_native':active,'selected_output_rows':SELECTED,
            'output_row_nonzero_weights':{str(i):int((head.output.weight[i]!=0).sum()) for i in range(18)},
            'output_row_bias':{str(i):float(head.output.bias[i].detach()) for i in range(18)},
            'changed_parameter_tensors':{k:bool(not torch.equal(initial[k],v.detach())) for k,v in head.named_parameters()},
            'final_train_only_gradient_norms':grad,'optimizer_steps_verified':UPDATES,'optimizer_updates':0,'test_audio_accessed':0}
    if result['robust_train_windows']!=pf['training_geometry']['resolvable_windows']:raise ValueError('Robust denominator mismatch')
    with a.output.open('xb') as f:f.write(canonical(result))
if __name__=='__main__':main()
