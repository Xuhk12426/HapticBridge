"""Dev-only overfit diagnostic: can the causal mask network memorize 3 real
isolated source crops when explicitly supervised by their true role masks?
No test examples loaded for evaluation (manifest integrity only), no shipping.
"""
import argparse,json,time,hashlib,random,math,io
from pathlib import Path
import numpy as np
import torch
from causal_separator import _analyse,_window,FRAME,HOP,PREFIX,full_sequence
from train_preliminary import (make_model,load_bank,mixture,tensors,objective,
    rms,ROLES,CONTEXT,SCORE,RIGHT,RATE,parity,update)


def isolated_ce(model,x,y):
    # Frame alignment: frame j covers j*HOP-PREFIX through j*HOP+HOP.
    # Restrict classification supervision to frame centers inside scored
    # region; all context and suffix are real.
    padded=torch.nn.functional.pad(x,(PREFIX,PREFIX+(-x.shape[-1])%HOP))
    frames=padded.unfold(-1,FRAME,HOP).transpose(1,2)
    spectrum=_analyse(frames,_window(x));pred,_=model(spectrum)
    center=torch.arange(spectrum.shape[1])*HOP-PREFIX+FRAME//2
    keep=(center>=CONTEXT)&(center<CONTEXT+SCORE)
    spectrum=spectrum[:,keep];pred=pred[:,keep]
    activity=y[...,CONTEXT:CONTEXT+SCORE].abs().sum((2,3))
    if (activity.gt(0).sum(1)!=1).any():raise ValueError('Isolated CE requires exactly one nonzero role per example')
    valid_role=activity.argmax(1)
    out=pred.abs()
    fractions=out/(out.sum(2,keepdim=True)+1e-12)
    selected=fractions.gather(2,valid_role[:,None,None,None,None].expand(-1,fractions.shape[1],1,2,fractions.shape[-1])).squeeze(2)
    weight=spectrum.abs()
    # Normalize spectral weights per example only inside supervised loss.
    # Input waveform, model features and inference remain untouched.
    losses=-(weight*torch.log(selected.clamp_min(1e-8))).sum((1,2,3))/weight.sum((1,2,3)).clamp_min(1e-12)
    return losses.mean()


@torch.no_grad()
def isolated_metrics(model,examples):
    model.eval();rows=[]
    for ex in examples:
        x,y=tensors([ex]);ref=ex[0][...,CONTEXT:CONTEXT+SCORE];pred=full_sequence(model,x)[0,...,CONTEXT:CONTEXT+SCORE].numpy()
        role=ROLES.index(ex[2]['active'][0]);g=[rms(v)/max(rms(ref),1e-12) for v in pred]
        target=ref
        wave=rms(pred[role]-target)/max(rms(target),1e-12)
        def env(v):return np.sqrt(np.mean(v.reshape(2,-1,960).astype(np.float64)**2,axis=(0,2)))
        reference=env(target);actual=env(pred[role]);active=reference>=10**(-70/20)
        strict=int(np.sum(np.abs(actual[active]-reference[active])<=.1*reference[active]))
        rows.append({'true_role':role,'rms_output_ratios':g,'dominant_correct':int(np.argmax(g)==role),
            'relative_wave_error':wave,'strict_bins':strict,'active_bins':int(active.sum()),'family':ex[2]['sources'][0]['families']})
    return {name:{'count':sum(v['true_role']==i for v in rows),
        'mean_output_ratios':np.mean([v['rms_output_ratios'] for v in rows if v['true_role']==i],axis=0).tolist(),
        'correct_dominant':sum(v['dominant_correct'] for v in rows if v['true_role']==i),
        'mean_relative_wave_error':float(np.mean([v['relative_wave_error'] for v in rows if v['true_role']==i])),
        'strict_retained_bins':sum(v['strict_bins'] for v in rows if v['true_role']==i),
        'eligible_bins':sum(v['active_bins'] for v in rows if v['true_role']==i),
        'family_count':len({tuple(v['family']) for v in rows if v['true_role']==i})}
        for i,name in enumerate(ROLES)}


def augment_isolated(ex,index,role):
    # New training-only condition, not deployment normalization. For every
    # role, use the SAME independently drawn target RMS range and exactly
    # the same 50/50 activation schedule. Preserve signed temporal/spatial
    # waveform and scale both input and target together; never clip.
    if index%2==0:return ex
    x,y,meta=ex
    key=f'common-isolated-level/17021/{index}/{role}'.encode()
    rng=random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8],'big'))
    desired=10**(rng.uniform(-56,-18)/20)
    gain=max(1/64,min(16.,desired/max(rms(x[...,CONTEXT:CONTEXT+SCORE]),1e-12)))
    gain=min(gain,.95/max(float(np.max(np.abs(x))),1e-12))
    return x*gain,y*gain,dict(meta,training_only_augmentation_gain=gain)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','manifest','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--steps',type=int,default=120);p.add_argument('--model',choices=('cascade_asinh','cascade_asinh_magnitude'),default='cascade_asinh_magnitude')
    p.add_argument('--diverse',action='store_true');p.add_argument('--amplitude-augmentation',action='store_true')
    p.add_argument('--initial-checkpoint',type=Path);p.add_argument('--initial-checkpoint-sha256');p.add_argument('--parent-manifest',type=Path)
    a=p.parse_args()
    # Both choices are bounded; same actual train and development partition.
    if not 1<=a.steps<=300:raise ValueError('Diagnostic step cap')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(17021);torch.use_deterministic_algorithms(True)
    manifest_raw=a.manifest.read_bytes();manifest_sha=hashlib.sha256(manifest_raw).hexdigest()
    bank,_=load_bank(a.root,manifest_raw,decode_splits=('train','val'));model=make_model(a.model,16);opt=torch.optim.Adam(model.parameters(),lr=.003)
    start_cursor=0
    parent_sha=None
    old_bank=bank;new_fx_bank=None
    if a.parent_manifest is not None:
        # Changed-distribution arm: exact retained source rows, additions
        # restricted to training FX, no renamed test/dev source, preserve
        # SHA- and family-validated original input corpus.
        parent_raw=a.parent_manifest.read_bytes()
        old_rows={r['id']:r for r in json.loads(parent_raw)['sources']}
        new_rows={r['id']:r for r in json.loads(manifest_raw)['sources']}
        if not old_rows.keys()<=new_rows.keys() or any(new_rows[k]!=v for k,v in old_rows.items()):
            raise ValueError('Train-only expansion cannot modify old source rows')
        additions=set(new_rows)-set(old_rows)
        if not additions or any(new_rows[k]['split']!='train' or new_rows[k]['role']!='fx' for k in additions):
            raise ValueError('Only train FX source expansion allowed in this bounded arm')
        original_fx=[v for v in bank['train','fx'] if v[0]['id'] in old_rows]
        supplement_fx=[v for v in bank['train','fx'] if v[0]['id'] in additions]
        old_bank=dict(bank);old_bank['train','fx']=original_fx
        new_fx_bank=dict(bank);new_fx_bank['train','fx']=supplement_fx
        if not a.initial_checkpoint or not a.diverse:raise ValueError('Expansion requires explicit verified warm start')
    if a.initial_checkpoint is not None:
        if not a.diverse or not a.initial_checkpoint_sha256:raise ValueError('Explicit private checkpoint SHA and diverse condition required')
        data=a.initial_checkpoint.read_bytes();parent_sha=hashlib.sha256(data).hexdigest()
        if parent_sha!=a.initial_checkpoint_sha256:raise ValueError('Parent checkpoint SHA mismatch')
        state=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
        expected_parent_manifest=hashlib.sha256(a.parent_manifest.read_bytes()).hexdigest() if a.parent_manifest else manifest_sha
        if state['kind']!=a.model or state['manifest_sha256']!=expected_parent_manifest or not 0<state['steps']<=900:
            raise ValueError('Parent checkpoint model/manifest/cursor mismatch')
        start_cursor=state['steps'];model.load_state_dict(state['model']);opt.load_state_dict(state['optimizer'])
    if a.amplitude_augmentation and not a.diverse:raise ValueError('Amplitude augmentation requires diverse condition')
    train=[mixture(old_bank,'train','isolated',i,17021,False,channel_mode='matched_mono') for i in range(3)]
    val=[mixture(bank,'val','isolated',i,17021,False,channel_mode='matched_mono') for i in range(36)]
    initial={'fixed_train':isolated_metrics(model,train),'development':isolated_metrics(model,val)}
    start=time.perf_counter();losses=[];checkpoints=[];levels=[[],[],[]]
    for step in range(a.steps):
        cursor=start_cursor+step
        # Half old FX, half fresh eligible transients, independently of
        # augmentation parity (separate alternating 2-step blocks).
        sample_bank=new_fx_bank if new_fx_bank is not None and (cursor//2)%2 else old_bank
        sample=[mixture(sample_bank,'train','isolated',cursor*3+i,17021,True,channel_mode='matched_mono') for i in range(3)] if a.diverse else train
        if a.amplitude_augmentation:sample=[augment_isolated(ex,cursor,i) for i,ex in enumerate(sample)]
        for i,ex in enumerate(sample):levels[i].append(rms(ex[0][...,CONTEXT:CONTEXT+SCORE]))
        model.train();x,y=tensors(sample);opt.zero_grad(set_to_none=True)
        pred=full_sequence(model,x);wave,_=objective(pred,y)
        ce=isolated_ce(model,x,y)
        loss=wave+ce
        if not bool(torch.isfinite(loss)):raise ValueError('Nonfinite isolated CE objective')
        loss.backward()
        if any(p.grad is None or not bool(torch.isfinite(p.grad).all()) for p in model.parameters()):raise ValueError('Missing or nonfinite gradient')
        torch.nn.utils.clip_grad_norm_(model.parameters(),10.);opt.step()
        if step==0 or (step+1)%30==0:losses.append({'step':cursor+1,'wave':float(wave.detach()),'ce':float(ce.detach())})
        if a.amplitude_augmentation and (step+1)%60==0:
            checkpoints.append({'global_step':cursor+1,'development':isolated_metrics(model,val)})
    final={'fixed_train':isolated_metrics(model,train),'development':isolated_metrics(model,val)}
    report={'scope':'DEV-ONLY three-crop train overfit' if not a.diverse else 'DEV-ONLY diverse isolated curriculum','model':a.model,
        'steps':a.steps,'start_cursor':start_cursor,'parent_checkpoint_sha256':parent_sha,'manifest_sha256':manifest_sha,
        'amplitude_augmentation':a.amplitude_augmentation,'new_train_fx_count':len(new_fx_bank['train','fx']) if new_fx_bank else 0,'initial':initial,'final':final,'loss_trace':losses,
        'development_checkpoints':checkpoints,
        'training_scored_rms_quantiles':{ROLES[i]:np.quantile(v,[0,.1,.5,.9,1]).tolist() for i,v in enumerate(levels)},
        'measured_seconds':time.perf_counter()-start,'streaming':parity(model,val[0]),'test_evaluated':False}
    if a.output.exists():raise ValueError('Diagnostic result already exists')
    if a.diverse:
        weights=a.output.with_suffix('.pt')
        if weights.exists():raise ValueError('Private diagnostic checkpoint exists')
        torch.save({'model':model.state_dict(),'optimizer':opt.state_dict(),'steps':a.steps+start_cursor,
            'kind':a.model,'manifest_sha256':manifest_sha,
            'scope':'private dev-only model; never deployment'},weights)
        weights.chmod(0o600);report['private_checkpoint_sha256']=hashlib.sha256(weights.read_bytes()).hexdigest()
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');a.output.chmod(0o600);print(json.dumps(report))
if __name__=='__main__':main()
