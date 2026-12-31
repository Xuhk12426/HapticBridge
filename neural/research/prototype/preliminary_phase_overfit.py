"""Single bounded training-only overlap memorization test. No dev/test inference.
Predeclare clean renderer-active train pairs by SNR before model eval; compare
same parent/complex-start/overfit and clean-informed representability. Tests
capacity/optimization, not generalization or qualification. N2 fully frozen.
"""
import argparse,hashlib,io,json,math,time
from pathlib import Path
import numpy as np
import torch
from train_preliminary import load_bank,make_model,full_sequence,tensors,objective,parity,CONTEXT,SCORE
from preliminary_complex_n1 import ComplexConditionedCascade,N1Only
from preliminary_phase_sensitive_training import phase_targets
from preliminary_tactile_active_pairs import fixed_fx_pair,eligible_clean
from preliminary_oracle_pairs import oracle,render,digital_metrics,acoustic_metrics


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','manifest','parent','complex-start','renderer-dll','renderer-profile','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--parent-sha256',required=True);p.add_argument('--complex-sha256',required=True);p.add_argument('--dotnet',default='dotnet');p.add_argument('--steps',type=int,default=120)
    a=p.parse_args()
    if not 1<=a.steps<=180 or a.output.exists():raise ValueError('Bounded fresh training-only diagnostic required')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(17021);torch.use_deterministic_algorithms(True)
    raw=a.manifest.read_bytes();bank,_=load_bank(a.root,raw,decode_splits=('train',));renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    examples=[];selection=[]
    # Fixed predeclared indices; first feasible source pair with nonzero
    # quiet actual clean renderer output per SNR. No model predictions used.
    for level in (-18.,-12.,-6.):
        tested=[]
        for index in range(24):
            ex,reason=fixed_fx_pair(bank,index,level,split='train')
            if reason:tested.append({'index':index,**reason});continue
            clean=eligible_clean(ex,renderer,a.output.parent)
            tested.append({'index':index,'clean':clean})
            if clean['quiet_clean_active_blocks']>0:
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
    model=ComplexConditionedCascade(16);model.load_state_dict(start['model']);model.eval()
    n2={k:v.detach().clone() for k,v in model.music.named_parameters()}
    # Fresh Adam explicitly; isolate fixed training ability, do not conflate
    # with exact checkpoint resume or ongoing curriculum.
    optimizer=torch.optim.Adam(model.dialogue.parameters(),lr=.003)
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
    trace=[];t0=time.perf_counter()
    for step in range(a.steps):
        model.train();optimizer.zero_grad(set_to_none=True)
        p=full_sequence(N1Only(model.dialogue),x);wave,_=objective(p,y);bce,c=phase_targets(model,x,y);loss=wave+bce+c
        if not torch.isfinite(loss):raise ValueError('Nonfinite overfit loss')
        loss.backward()
        if any(v.grad is None or not torch.isfinite(v.grad).all() for v in model.dialogue.parameters()):raise ValueError('Missing/nonfinite gradient')
        if any(v.grad is not None for v in model.music.parameters()):raise ValueError('N2 received overfit gradient')
        torch.nn.utils.clip_grad_norm_(model.dialogue.parameters(),10.);optimizer.step()
        if step==0 or (step+1)%30==0:
            trace.append({'step':step+1,'wave':float(wave.detach()),'mask_bce':float(bce.detach()),'complex_correction_loss':float(c.detach())})
    if any(not torch.equal(v,n2[k]) for k,v in model.music.named_parameters()):raise ValueError('N2 changed during overfit')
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
    result={'scope':'training-only fixed pair memorization; no dev/test inference or generalization claim',
        'parent_sha256':a.parent_sha256,'complex_start_sha256':a.complex_sha256,'manifest_sha256':hashlib.sha256(raw).hexdigest(),
        'steps':a.steps,'selection':selection,'train_rows':rows,'loss_trace':trace,'seconds':time.perf_counter()-t0,
        'n2_unchanged':True,'streaming':parity(model,examples[0]),'test_evaluated':False,'dev_evaluated':False}
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');a.output.chmod(0o600)
    print(json.dumps({'steps':a.steps,'selected':len(examples),'loss_trace':trace,
        'results':[{'snr':r['source_meta']['requested_snr'],'signals':{k:{'acoustic':v['acoustic'],'digital':v['digital']} for k,v in r['signals'].items()}} for r in rows]},allow_nan=False))
if __name__=='__main__':main()
