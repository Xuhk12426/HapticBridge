"""Direct isolated binary-mask pretraining for separate N1/N2 POC heads.

N1 learns dialogue=1 on isolated DX and 0 on MX/FX. N2 learns music=1 on
isolated MX and 0 on FX. This is a training-set representation diagnostic, not
mixed-source acceptance or representative DnR qualification.
"""
import argparse,hashlib,json,random,sys,time
from pathlib import Path
import numpy as np,torch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from causal_separator import FRAME,HOP,_window,_analyse
from n1_n2_poc import TwoStageCascade
from train_preliminary import exact_bytes,load_bank,mixture,validate_manifest


def spectrum(wave):
    x=torch.from_numpy(wave[None])
    pad=FRAME-HOP
    tail=(-x.shape[-1])%HOP+pad
    frames=torch.nn.functional.pad(x,(pad,tail)).unfold(-1,FRAME,HOP).transpose(1,2)
    return _analyse(frames,_window(x))


def examples(bank,split,head,seed,per_role):
    out=[]
    for i in range(3*per_role):
        wave,_,meta=mixture(bank,split,'isolated',i,seed,replay=False,channel_mode='matched_mono')
        role=meta['active'][0]
        if head=='n2' and role=='dx': continue
        label=int(role==('dx' if head=='n1' else 'mx'))
        out.append({'z':spectrum(wave),'label':label,'role':role,'sources':meta['sources']})
    if head=='n1' and set(x['role'] for x in out)!={'dx','mx','fx'}:
        raise ValueError('N1 binary panel lacks a role')
    if head=='n2' and set(x['role'] for x in out)!={'mx','fx'}:
        raise ValueError('N2 binary panel lacks MX/FX')
    return out


def bounded_panel(raw):
    """Keep the exact deterministic rows used below, not unused audio files."""
    manifest=json.loads(raw)
    buckets=validate_manifest(raw)
    selected=[]
    limits={'train':12,'val':6,'test':1}
    receipt={}
    for split,limit in limits.items():
        for role in ('dx','mx','fx'):
            chosen=[];families=set()
            for row in buckets[(split,role)]:
                row_families=set(row.get('families',[row.get('family')]))
                if families.intersection(row_families):
                    continue
                chosen.append(row);families.update(row_families)
                if len(chosen)==limit:
                    break
            if not chosen:
                raise ValueError(f'No eligible {split}/{role} source')
            selected.extend(chosen)
            receipt[f'{split}_{role}']=[row['id'] for row in chosen]
    manifest['sources']=selected
    panel_raw=(json.dumps(manifest,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
    validate_manifest(panel_raw)
    return panel_raw,receipt


def evaluate(head,rows,batch_size=4):
    head.eval();correct=total=0;class_rows={0:[],1:[]};class_correct={0:0,1:0};class_total={0:0,1:0}
    class_weight_correct={0:0.,1:0.};class_weight_total={0:0.,1:0.};loss_sum=0.;weighted_loss=0.;complex_weighted_loss=0.;weight_sum=0.;per_example=[]
    with torch.no_grad():
        for start in range(0,len(rows),batch_size):
            batch=rows[start:start+batch_size]
            z=torch.cat([r['z'] for r in batch],0)
            labels=torch.tensor([r['label'] for r in batch],dtype=z.real.dtype)[:,None,None,None]
            _,_,mask=head(z,None,return_mask=True);complex_mask=mask[:,:,0];real=complex_mask.real
            pred=(real>=.5)
            truth=labels.bool().expand_as(pred)
            weights=z.abs().square()
            complex_target=labels.to(complex_mask.dtype)
            correct+=int((pred==truth).sum());total+=truth.numel()
            loss_sum+=float((real-labels).square().sum())
            weighted_loss+=float((weights*(real-labels).square()).sum())
            complex_weighted_loss+=float((weights*(complex_mask-complex_target).abs().square()).sum())
            weight_sum+=float(weights.sum())
            for label in (0,1):
                selected=labels[:,0,0,0].bool()==bool(label)
                if bool(selected.any()):
                    class_correct[label]+=int((pred[selected]==truth[selected]).sum())
                    class_total[label]+=int(truth[selected].numel())
                    class_weight_correct[label]+=float((weights[selected]*(pred[selected]==truth[selected])).sum())
                    class_weight_total[label]+=float(weights[selected].sum())
            for i,r in enumerate(batch):
                sample=real[i]
                class_rows[r['label']].append(float(sample.mean()))
                expected=truth[i]
                weight=z[i].abs().square();denominator=float(weight.sum())
                families=r['sources'][0].get('families',[r['sources'][0].get('family','unknown')])
                per_example.append({'role':r['role'],'label':r['label'],'families':families,
                    'bin_accuracy':float((pred[i]==expected).to(z.real.dtype).mean()),
                    'energy_weighted_bin_accuracy':float((weight*(pred[i]==expected)).sum())/max(denominator,1e-30),
                    'real_mask_mse':float((weight*(real[i]-labels[i]).square()).sum())/max(denominator,1e-30),
                    'complex_output_error':float((weight*(complex_mask[i]-complex_target[i]).abs().square()).sum())/max(denominator,1e-30),
                    'output_to_input_energy_ratio':float((weight*complex_mask[i].abs().square()).sum())/max(denominator,1e-30),
                    'mean_predicted_mask':float(sample.mean())})
    class_accuracy={str(k):class_correct[k]/max(class_total[k],1) for k in (0,1)}
    class_weighted_accuracy={str(k):class_weight_correct[k]/max(class_weight_total[k],1e-30) for k in (0,1)}
    family_roles={}
    for role in sorted({r['role'] for r in per_example}):
        grouped={}
        for r in per_example:
            if r['role']!=role:continue
            for family in r['families']:
                grouped.setdefault(family,[]).append(r)
        family_values=[]
        for family,group in sorted(grouped.items()):
            family_values.append({'family':family,'examples':len(group),
                'energy_weighted_bin_accuracy':float(np.mean([r['energy_weighted_bin_accuracy'] for r in group])),
                'complex_output_error':float(np.mean([r['complex_output_error'] for r in group])),
                'output_to_input_energy_ratio':float(np.mean([r['output_to_input_energy_ratio'] for r in group]))})
        family_roles[role]={'n_examples':sum(v['examples'] for v in family_values),'n_families':len(family_values),
            'family_macro_energy_weighted_bin_accuracy':float(np.mean([v['energy_weighted_bin_accuracy'] for v in family_values])),
            'family_macro_complex_output_error':float(np.mean([v['complex_output_error'] for v in family_values])),
            'family_macro_output_to_input_energy_ratio':float(np.mean([v['output_to_input_energy_ratio'] for v in family_values])),
            'families':family_values}
    return {'bin_accuracy':correct/max(total,1),'balanced_accuracy':float(np.mean(list(class_accuracy.values()))),
            'class_bin_accuracy':class_accuracy,'energy_weighted_bin_accuracy':sum(class_weight_correct.values())/max(sum(class_weight_total.values()),1e-30),
            'class_energy_weighted_bin_accuracy':class_weighted_accuracy,'mean_mask_mse':loss_sum/max(total,1),
            'energy_weighted_mask_mse':weighted_loss/max(weight_sum,1e-30),
            'energy_weighted_complex_output_error':complex_weighted_loss/max(weight_sum,1e-30),
            'examples':len(rows),'role_mean_predicted_mask':{
                str(label):float(np.mean(vals)) if vals else None for label,vals in class_rows.items()},
            'family_macro_by_role':family_roles,'per_example':per_example}


def objective(head,z,labels):
    _,_,mask=head(z,None,return_mask=True)
    target=torch.tensor(labels,dtype=z.real.dtype,device=z.device)[:,None,None,None,None]
    target=target.expand_as(mask.real).to(mask.dtype)
    weights=z.abs().square().unsqueeze(2)
    denominator=weights.sum(dim=(1,2,3,4)).clamp_min(1e-12)
    error=(weights*(mask-target).abs().square()).sum(dim=(1,2,3,4))/denominator
    labels=torch.as_tensor(labels,device=z.device,dtype=torch.bool)
    positive=error[labels];negative=error[~labels]
    if positive.numel()==0 or negative.numel()==0:
        raise ValueError('Binary training batches must include both classes')
    return .5*positive.mean()+.5*negative.mean()


def feature_summary(rows):
    by_role={}
    for role in sorted({row['role'] for row in rows}):
        values=[];spectral=[];channel_means=[];channel_stds=[]
        for row in rows:
            if row['role']!=role:continue
            magnitude=row['z'].abs()
            scaled=row['z'][...,:-1]*(128/(row['z'].shape[-1]-1))
            planes=torch.cat([scaled.real.asinh(),scaled.imag.asinh(),scaled.abs().log1p()],2)
            values.append([float(magnitude.mean()),float(magnitude.std()),
                           float(torch.quantile(magnitude.flatten(),.95))])
            spectral.append(torch.log1p(magnitude).mean(dim=(0,1,2)).cpu().numpy())
            channel_means.append(planes.mean(dim=(0,1,3)).cpu().numpy())
            channel_stds.append(planes.std(dim=(0,1,3)).cpu().numpy())
        by_role[role]={'n':len(values),'mean_abs_stft':float(np.mean([v[0] for v in values])),
                       'mean_within_example_abs_stft_std':float(np.mean([v[1] for v in values])),
                       'mean_abs_stft_p95':float(np.mean([v[2] for v in values])),
                       'mean_logmag_spectrum_std_across_examples':float(np.std(np.stack(spectral),axis=0).mean()),
                       'exact_input_plane_means':np.mean(np.stack(channel_means),axis=0).tolist(),
                       'exact_input_plane_stds':np.mean(np.stack(channel_stds),axis=0).tolist()}
    return by_role


def gradient_summary(head,rows):
    positive=[row for row in rows if row['label']==1]
    negative=[row for row in rows if row['label']==0]
    if len(positive)<2 or len(negative)<2:raise ValueError('Need two examples per binary class')
    chosen=positive[:2]+negative[:2]
    z=torch.cat([row['z'] for row in chosen],0)
    labels=[row['label'] for row in chosen]
    head.zero_grad(set_to_none=True)
    loss=objective(head,z,labels);loss.backward()
    groups={}
    modules=[('entry',head.entry),('down',head.down),('temporal',head.temporal)]
    if head.dilated is not None:modules.extend([('dilated',head.dilated),('multiscale_fuse',head.multiscale_fuse)])
    modules.extend([('up',head.up),('out',head.out)])
    for name,module in modules:
        norms=[float(p.grad.norm()) for p in module.parameters() if p.grad is not None]
        groups[name]=float(np.sqrt(np.square(norms).sum())) if norms else 0.
    head.zero_grad(set_to_none=True)
    return {'loss':float(loss.detach()),'group_grad_l2':groups}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--variant',choices=('baseline','multiscale'),default='baseline')
    p.add_argument('--updates',type=int,default=200);p.add_argument('--batch',type=int,default=4)
    p.add_argument('--lr',type=float,default=.001);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--resume',action='store_true');a=p.parse_args()
    if not 1<=a.updates<=400 or not 2<=a.batch<=8 or a.batch%2 or not 0<a.lr<=.01:raise ValueError('balanced binary diagnostic requires an even bounded batch')
    width=48 if a.variant=='baseline' else 40
    raw=exact_bytes(a.manifest);panel_raw,panel_ids=bounded_panel(raw)
    bank,receipts=load_bank(a.root,panel_raw,decode_splits=('train','val'))
    train={'n1':examples(bank,'train','n1',a.seed,12),'n2':examples(bank,'train','n2',a.seed,12)}
    val={'n1':examples(bank,'val','n1',a.seed+1,6),'n2':examples(bank,'val','n2',a.seed+1,6)}
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.manual_seed(a.seed)
    model=TwoStageCascade(width,multiscale=a.variant=='multiscale',frequency_layout='ordered')
    opts={'n1':torch.optim.Adam(model.n1.parameters(),lr=a.lr),'n2':torch.optim.Adam(model.n2.parameters(),lr=a.lr)}
    source_root=Path(__file__).resolve().parent
    source_files=('train_n1_n2_binary.py','subband.py','n1_n2_poc.py','train_preliminary.py','causal_separator.py','train_dnr_prototype.py')
    source_hash=hashlib.sha256()
    for name in source_files:
        source_hash.update(name.encode()+b'\0'+(source_root/name).read_bytes())
    config={'schema':'HB-N1N2-BINARY-POC-4','manifest_sha256':hashlib.sha256(raw).hexdigest(),
            'training_panel_sha256':hashlib.sha256(panel_raw).hexdigest(),
            'variant':a.variant,'width':width,'parameters_per_head':sum(p.numel() for p in model.n1.parameters()),
            'total_parameters':sum(p.numel() for p in model.parameters()),'updates':a.updates,'batch':a.batch,
            'lr':a.lr,'seed':a.seed,'loss':'class-balanced per-example energy-normalized complex STFT reconstruction MSE',
            'sampling':'balanced labels, half positive and half negative per head/update',
            'source_sha256':source_hash.hexdigest()}
    a.output.mkdir(parents=True,exist_ok=True)
    runfile=a.output/'run.json'; ckpt=a.output/'current.pt';cursor=0;history=[];checks=[]
    rng=random.Random(a.seed);elapsed_before=0.
    if a.resume:
        if json.loads(runfile.read_text())!=config:raise ValueError('resume config differs')
        state=torch.load(ckpt,map_location='cpu',weights_only=False)
        model.load_state_dict(state['model']);
        for k in ('n1','n2'):opts[k].load_state_dict(state['optimizers'][k])
        cursor=state['cursor'];history=state['history'];checks=state['checks']
        if 'rng_state' not in state or 'torch_rng_state' not in state:
            raise ValueError('checkpoint lacks exact random generator state')
        rng.setstate(state['rng_state']);torch.set_rng_state(state['torch_rng_state'])
        elapsed_before=float(state.get('elapsed_seconds',0.))
        if state['config']!=config or cursor<0 or cursor>a.updates:raise ValueError('invalid checkpoint')
    else:
        if runfile.exists() or ckpt.exists():raise ValueError('output exists; use exact resume')
        runfile.write_text(json.dumps(config,indent=2)+'\n')
        (a.output/'training_panel.json').write_bytes(panel_raw)
        (a.output/'panel_ids.json').write_text(json.dumps(panel_ids,indent=2)+'\n')
    started=time.time()
    if not checks:checks.append({'update':cursor,'n1_train':evaluate(model.n1,train['n1']),'n1_validation':evaluate(model.n1,val['n1']),
                                 'n2_train':evaluate(model.n2,train['n2']),'n2_validation':evaluate(model.n2,val['n2']),
                                 'input_feature_summary':{'train':feature_summary(train['n1']),
                                                          'validation':feature_summary(val['n1'])},
                                 'initial_gradient_norms':{'n1':gradient_summary(model.n1,train['n1']),
                                                           'n2':gradient_summary(model.n2,train['n2'])}})
    for step in range(cursor+1,a.updates+1):
        for name in ('n1','n2'):
            rows=train[name];positive=[row for row in rows if row['label']==1];negative=[row for row in rows if row['label']==0]
            half=a.batch//2
            chosen=[rng.choice(positive) for _ in range(half)]+[rng.choice(negative) for _ in range(half)]
            rng.shuffle(chosen)
            z=torch.cat([r['z'] for r in chosen],0);labels=[r['label'] for r in chosen]
            model_part=model.n1 if name=='n1' else model.n2
            model_part.train();opts[name].zero_grad(set_to_none=True);loss=objective(model_part,z,labels)
            loss.backward();torch.nn.utils.clip_grad_norm_(model_part.parameters(),5,error_if_nonfinite=True);opts[name].step()
            history.append({'update':step,'head':name,'loss':float(loss.detach())})
        if step%25==0 or step==a.updates:
            check={'update':step,'n1_train':evaluate(model.n1,train['n1']),'n1_validation':evaluate(model.n1,val['n1']),
                   'n2_train':evaluate(model.n2,train['n2']),'n2_validation':evaluate(model.n2,val['n2'])}
            checks.append(check);print(json.dumps(check,allow_nan=False),flush=True)
            payload={'cursor':step,'model':model.state_dict(),'optimizers':{k:v.state_dict() for k,v in opts.items()},
                     'history':history,'checks':checks,'config':config,'rng_state':rng.getstate(),
                     'torch_rng_state':torch.get_rng_state(),'elapsed_seconds':elapsed_before+time.time()-started}
            tmp=a.output/'current.pt.partial';torch.save(payload,tmp);tmp.replace(ckpt)
    result={'scope':'isolated binary head pretraining diagnostic; no mixed-source acceptance or DnR qualification',
            'manifest_sha256':config['manifest_sha256'],
            'decoded_source_count':sum(len(v) for (split,_),v in bank.items() if split in ('train','val')),
            'train_counts':{k:len(v) for k,v in train.items()},'validation_counts':{k:len(v) for k,v in val.items()},
            'validation_music_source_families':len({family for r in val['n2'] if r['role']=='mx'
                                                    for family in r['sources'][0].get('families',[])}),
            'config':config,'elapsed_seconds':elapsed_before+time.time()-started,'checks':checks,
            'heads':{'n1':model.n1.state_dict(),'n2':model.n2.state_dict()}}
    torch.save({'n1':model.n1.state_dict(),'n2':model.n2.state_dict(),'config':config},a.output/'pretrained_heads.pt')
    (a.output/'result.json').write_text(json.dumps({k:v for k,v in result.items() if k!='heads'},indent=2)+'\n')
    print('RESULT',json.dumps({k:v for k,v in result.items() if k not in ('heads','checks')},allow_nan=False),flush=True)

if __name__=='__main__':main()
