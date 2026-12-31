"""Single bounded training-only overlap memorization test. No dev/test inference.
Predeclare clean renderer-active train pairs by SNR before model eval; compare
same parent/complex-start/overfit and clean-informed representability. Tests
capacity/optimization, not generalization or qualification. N2 fully frozen.
"""
import argparse,copy,hashlib,io,json,math,time
from pathlib import Path
import numpy as np
import torch
from train_preliminary import load_bank,make_model,full_sequence,tensors,objective,parity,mixture,CONTEXT,SCORE
from preliminary_complex_n1 import ComplexConditionedCascade,N1Only,expand_n1_width
from preliminary_local_band_n1 import make_local_only
from preliminary_gram_retention import gram_retention
from preliminary_phase_sensitive_training import phase_targets
from preliminary_tactile_active_pairs import fixed_fx_pair,eligible_clean
from preliminary_oracle_pairs import oracle,render,digital_metrics,acoustic_metrics
from causal_separator import Stream


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','parent','complex-start','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--parent-sha256',required=True);p.add_argument('--complex-sha256',required=True);p.add_argument('--dotnet',default='dotnet');p.add_argument('--steps',type=int,default=120)
    p.add_argument('--expand-n1',type=int,choices=(32,));p.add_argument('--local-band-head',action='store_true');p.add_argument('--gram-loss',action='store_true');p.add_argument('--selection-receipt',type=Path)
    a=p.parse_args()
    if not 1<=a.steps<=180 or a.output.exists() or sum(bool(v) for v in (a.expand_n1,a.local_band_head,a.gram_loss))>1:raise ValueError('Bounded fresh training-only diagnostic required')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(17021);torch.use_deterministic_algorithms(True)
    raw=a.manifest.read_bytes();bank,_=load_bank(a.root,raw,decode_splits=('train',));renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    examples=[];selection=[]
    # Fixed predeclared indices; first feasible source pair with nonzero
    # quiet actual clean renderer output per SNR. No model predictions used.
    prior_selection=None
    if a.selection_receipt:
        prior=json.loads(a.selection_receipt.read_text())
        if prior['manifest_sha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Fixed pair manifest mismatch')
        prior_selection={r['snr']:r for r in prior['selection'] if 'sources' in r}
    for level in (-18.,-12.,-6.):
        tested=[]
        if prior_selection is not None and level not in prior_selection:
            selection.append({'snr':level,'reason':'No eligible prior matched case; do not add to matched-width comparison'});continue
        indices=[prior_selection[level]['index']] if prior_selection is not None else range(24)
        for index in indices:
            ex,reason=fixed_fx_pair(bank,index,level,split='train')
            if reason:tested.append({'index':index,**reason});continue
            clean=eligible_clean(ex,renderer,a.output.parent)
            tested.append({'index':index,'clean':clean})
            if clean['quiet_clean_active_blocks']>0:
                if prior_selection and (prior_selection[level]['sources']!=ex[2] or prior_selection[level]['clean']!=clean):
                    raise ValueError('Actual fixed pair/clean reference mismatch')
                examples.append(ex);selection.append({'snr':level,'index':index,'sources':ex[2],'clean':clean,'attempts':tested});break
        else:selection.append({'snr':level,'reason':'no eligible training pair in fixed24','attempts':tested})
    if not examples:raise ValueError('No genuine training clean-active support')
    def read(path,sha):
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('Checkpoint SHA mismatch')
        return torch.load(io.BytesIO(data),weights_only=True,map_location='cpu')
    cp=read(a.parent,a.parent_sha256);start=read(a.complex_start,a.complex_sha256)
    if start['manifest_sha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Complex checkpoint bank mismatch')
    parent=make_model(cp['kind'],16);parent.load_state_dict(cp['model']);parent.eval()
    start_model=ComplexConditionedCascade(16);start_model.load_state_dict(start['model']);start_model.eval()
    model=make_local_only(start_model) if a.local_band_head else expand_n1_width(start_model,a.expand_n1) if a.expand_n1 else copy.deepcopy(start_model)
    model.eval()
    with torch.no_grad():
        xa,_=tensors(examples)
        expansion_parity=float((full_sequence(model,xa)-full_sequence(start_model,xa)).abs().max())
    if expansion_parity>2e-6:raise ValueError('Width expansion parent output mismatch')
    n2={k:v.detach().clone() for k,v in model.music.named_parameters()}
    # Fresh Adam explicitly; isolate fixed training ability, do not conflate
    # with exact checkpoint resume or ongoing curriculum.
    frozen={k:v.detach().clone() for k,v in model.named_parameters() if not v.requires_grad}
    optimizer=torch.optim.Adam([v for v in model.dialogue.parameters() if v.requires_grad],lr=.003)
    x,y=tensors(examples)
    def signals(model,ex):
        x,_=tensors([ex]);pred=full_sequence(model,x)[0].detach().numpy()
        return pred[2],pred[1]+pred[2]
    before=[]
    with torch.no_grad():
        for ex in examples:
            x1,_=tensors([ex]);real,cx=oracle(x1,torch.from_numpy(ex[1][2][None]))
            pf,pn=signals(parent,ex);sf,sn=signals(model,ex)
            before.append({'parent_full':pf,'parent_n1':pn,'complex_start_full':sf,'complex_start_n1':sn,
                'real_oracle':real[0].numpy(),'bounded_complex_oracle':cx[0].numpy(),'passthrough':ex[0],'silence':np.zeros_like(ex[1][2])})
    trace=[];t0=time.perf_counter();new_gradients=[];local_gradients=[]
    for step in range(a.steps):
        model.train();optimizer.zero_grad(set_to_none=True)
        p=full_sequence(N1Only(model.dialogue),x);wave,_=objective(p,y);bce,c=phase_targets(model,x,y)
        gram,gram_stats=gram_retention(p,y) if a.gram_loss else (wave.new_zeros(()),None)
        # One predeclared additional source-relative term, matched original
        # phase/wave objective unchanged. No model architecture change.
        loss=wave+bce+c+.5*gram
        if not torch.isfinite(loss):raise ValueError('Nonfinite overfit loss')
        loss.backward()
        if any(v.grad is None or not torch.isfinite(v.grad).all() for v in model.dialogue.parameters() if v.requires_grad):raise ValueError('Missing/nonfinite gradient')
        if any(v.grad is not None for v in model.music.parameters()):raise ValueError('N2 received overfit gradient')
        if a.expand_n1 and step in (0,1,2,10,119):
            h=16;g=model.dialogue
            new_gradients.append({'step':step+1,'new_output_column_grad':float(g.logits.weight.grad[:,h:].norm()),
                'new_projection_row_grad':float(g.project.weight.grad[h:].norm())})
        if a.local_band_head and step in (0,1,2,10,119):
            local_gradients.append({'step':step+1,'output_weight_grad':float(model.dialogue.local_output.weight.grad.norm()),
                'project_weight_grad':float(model.dialogue.local_project.weight.grad.norm())})
        if any(v.grad is not None for v in model.parameters() if not v.requires_grad):
            raise ValueError('Frozen parent received gradient')
        torch.nn.utils.clip_grad_norm_(model.dialogue.parameters(),10.);optimizer.step()
        if step==0 or (step+1)%30==0:
            trace.append({'step':step+1,'wave':float(wave.detach()),'mask_bce':float(bce.detach()),'complex_correction_loss':float(c.detach()),'gram_loss':float(gram.detach()),'gram_support_and_coefficients':gram_stats})
    if any(not torch.equal(v,n2[k]) for k,v in model.music.named_parameters()):raise ValueError('N2 changed during overfit')
    if any(not torch.equal(v,frozen[k]) for k,v in model.named_parameters() if k in frozen):
        raise ValueError('Frozen global/local parent changed')
    model.eval();rows=[]
    with torch.no_grad():
        for ex,signals_before in zip(examples,before):
            af,an=signals(model,ex);values=dict(signals_before,overfit_full=af,overfit_n1=an)
            clean_wave,dx=ex[1][2],ex[1][0]
            clean=render(clean_wave,renderer,a.output.parent);active=clean.max(1)>=max(1.,float(clean.max())*.05)
            def ar(a):return np.sqrt(np.mean(a[...,CONTEXT:CONTEXT+SCORE].reshape(2,-1,240).astype(np.float64)**2,axis=(0,2)))
            f,d=ar(clean_wave),ar(dx);quiet=active&(f>=10**(-70/20))&(d>=.001)&(f<=d*10**(-6/20))
            r={'source_meta':ex[2],'quiet_clean_active':int(quiet.sum()),'quiet_clean_energy':float(np.sum(clean[quiet]**2)),'signals':{}}
            for name,v in values.items():
                item={'acoustic':acoustic_metrics(v,clean_wave,dx)}
                try:item['digital']=digital_metrics(render(v,renderer,a.output.parent),clean,quiet)
                except ValueError as exc:item['digital']={'unavailable':str(exc)}
                r['signals'][name]=item
            rows.append(r)
    if a.local_band_head and not any(r['project_weight_grad']>0 for r in local_gradients):raise ValueError('Local hidden branch never received gradient')
    if a.expand_n1 and not any(r['new_projection_row_grad']>0 for r in new_gradients):
        raise ValueError('New hidden units never received gradient')
    def benchmark(m):
        durations=[];t=torch.cat((x[:1],x[:1],x[:1],x[:1]),dim=-1).contiguous()
        for rep in range(3):
            stream=Stream(m);lat=[];start_time=time.perf_counter()
            for i in range(0,t.shape[-1],240):
                begin=time.perf_counter();stream.push(t[...,i:i+240]);lat.append(time.perf_counter()-begin)
            stream.flush();durations.append((time.perf_counter()-start_time,lat))
        times=np.array([q for _,r in durations for q in r])
        return {'n1_parameters':sum(p.numel() for p in m.dialogue.parameters()),'n2_parameters':sum(p.numel() for p in m.music.parameters()),
            'audio_seconds_per_run':t.shape[-1]/48000,'runs':3,'median_run_seconds':float(np.median([d for d,_ in durations])),
            'call_median_ms':float(np.median(times)*1000),'call_p95_ms':float(np.quantile(times,.95)*1000),'call_max_ms':float(times.max()*1000)}
    stereo=mixture(bank,'train','isolated',2,17021,False,channel_mode='controlled_stereo')
    with torch.no_grad():
        xx,_=tensors([stereo]);sp=full_sequence(model,xx)
        swap=float((full_sequence(model,xx.flip(1))-sp.flip(2)).abs().max())
        polarity=float((full_sequence(model,-xx)+sp).abs().max())
    result={'scope':'training-only fixed pair memorization; no dev/test inference or generalization claim',
        'parent_sha256':a.parent_sha256,'complex_start_sha256':a.complex_sha256,'manifest_sha256':hashlib.sha256(raw).hexdigest(),
        'steps':a.steps,'selection':selection,'train_rows':rows,'loss_trace':trace,'seconds':time.perf_counter()-t0,
        'n2_unchanged':True,'streaming':parity(model,examples[0]),'test_evaluated':False,'dev_evaluated':False,
        'n1_hidden':model.dialogue.rnn.hidden_size,'n2_hidden':model.music.rnn.hidden_size,
        'width_expansion_parent_parity':expansion_parity,'new_unit_gradients':new_gradients,'local_band_head':a.local_band_head,'local_gradients':local_gradients,'joint_gram_loss':a.gram_loss,'joint_gram_coefficient':.5 if a.gram_loss else 0.,
        'trainable_parameters':sum(v.numel() for v in model.dialogue.parameters() if v.requires_grad),'frozen_parent_exact':all(torch.equal(v,frozen[k]) for k,v in model.named_parameters() if k in frozen),
        'controlled_swap_error':swap,'controlled_polarity_error':polarity,
        'cpu_benchmark_unconstrained_diagnostic':{'complex_start16':benchmark(start_model),'trained':benchmark(model)}}
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');a.output.chmod(0o600)
    print(json.dumps({'steps':a.steps,'selected':len(examples),'loss_trace':trace,
        'results':[{'snr':r['source_meta']['requested_snr'],'signals':{k:{'acoustic':v['acoustic'],'digital':v['digital']} for k,v in r['signals'].items()}} for r in rows]},allow_nan=False))
if __name__=='__main__':main()
