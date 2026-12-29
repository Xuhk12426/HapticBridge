"""Small actual-renderer memorization test for gain-logit supervision."""
import argparse,time
from pathlib import Path
import numpy as np,torch
from teacher_curriculum import Direct,acoustic,decode,logit_loss,Absolute,absolute_decode,absolute_loss,paired_retention,bounds,PAD,CLIP,output_render
from local_guard import atomic,digest
import mixed as m

def main(root,out,steps,threads,absolute,resume=None):
    torch.set_num_threads(threads);torch.manual_seed(1061);rng=np.random.default_rng(1061)
    out.mkdir(exist_ok=False)
    x=np.fromfile(root/'mixed.pcm','<i2').reshape(-1,CLIP,2)[:,:,0].astype('f')/32768
    f=acoustic(np.pad(x,((0,0),(PAD,PAD))))
    ev=np.fromfile(root/'observed.ev','<f8').reshape(-1,160,128)
    y=torch.tensor(m.side_state(np.fromfile(root/'clean.ev','<f8').reshape(-1,160,128)[::2],0))
    o,no=torch.tensor(m.side_state(ev[::2],0)),torch.tensor(m.side_state(ev[1::2],0))
    net=Absolute() if absolute else Direct();loss_fn=absolute_loss if absolute else logit_loss;decode_fn=absolute_decode if absolute else decode;opt=torch.optim.AdamW(net.parameters(),lr=.0007)
    report=dict(curve=[],parameters=sum(p.numel() for p in net.parameters()),parent=digest(resume) if resume else None)
    if resume:
        state=torch.load(resume,weights_only=True);net.load_state_dict(state['model']);opt=torch.optim.AdamW(net.parameters(),lr=.00035)
    for step in range(steps+1):
        if step in (0,steps) or step%60==0:
            with torch.no_grad():
                q,_=net.logits(f[::2],o);n,_=net.logits(f[1::2],no)
                p,z=decode_fn(q,o),decode_fn(n,no)
                row=dict(step=step,loss=float(loss_fn(q,y,o)),renderer=output_render(root,p,z,('paired-continue-' if resume else 'absolute-overfit-' if absolute else 'logit-overfit-')+str(step)))
                report['curve'].append(row);print(row,flush=True)
                cp=out/'decoder.pt';torch.save(dict(model=net.state_dict(),optimizer=opt.state_dict(),step=step),cp);report['checkpoint']=digest(cp);atomic(out/'train.json',report)
        if step==steps:break
        ids=rng.choice(len(y),4,replace=False)
        q,_=net.logits(f[2*ids],o[ids]);n,_=net.logits(f[2*ids+1],no[ids])
        w=(0.0 if step<steps//3 else .02) if absolute else (.02 if step<steps//3 else .10)
        loss=loss_fn(q,y[ids],o[ids])+w*loss_fn(n,torch.zeros_like(y[ids]),no[ids],True)
        if resume:
            p=decode_fn(q,o[ids]);z=decode_fn(n,no[ids]);t=bounds(y[ids],o[ids])
            peak=t.amax((1,2),keepdim=True).clamp_min(.00005)
            w=(t/peak).sqrt()
            noise=(z/peak*w).sum((1,2))/w.sum((1,2)).clamp_min(1e-8)
            loss+=2*paired_retention(p,z,t,o[ids])+.7*noise.mean()+.15*loss_fn(n,torch.zeros_like(t),no[ids],True)

        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),3,error_if_nonfinite=True);opt.step()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('out',type=Path);p.add_argument('--steps',type=int,default=360);p.add_argument('--threads',type=int,default=4);p.add_argument('--absolute',action='store_true');p.add_argument('--resume',type=Path);a=p.parse_args();main(a.root.resolve(),a.out.resolve(),a.steps,a.threads,a.absolute,a.resume)
