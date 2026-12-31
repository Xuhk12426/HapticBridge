"""Bounded, development-only matched comparison. No final test access."""
import argparse
from pathlib import Path
import json
import torch
from train_preliminary import (load_bank, mixture, tensors, full_sequence, make_model,
    parity, resume_equivalence, actual_renderer, atomic, canonical, checkpoint_bytes,
    evaluate, decision, sha, update, ROLES)
from preliminary_isolated_diagnostic import isolated_ce, isolated_metrics, augment_isolated


def run(args):
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    raw = args.manifest.read_bytes()
    bank, _ = load_bank(args.root, raw, ('train','val'))
    args.output.mkdir(mode=0o700)
    renderer = (args.dll, args.profile, 'dotnet')
    def sample(split, i):
        return mixture(bank,split,'isolated',i,17021,replay=split=='train',
                       channel_mode='controlled_stereo')
    examples = [sample('val',i) for i in range(36)]
    batch = [sample('train',i) for i in range(3)]
    for kind in args.models:
        config = dict(model=kind,hidden=16,lr=.003,manifest=sha(raw),seed=17021,
                      steps=args.steps,torch=str(torch.__version__),
                      renderer=sha(args.dll.read_bytes()),profile=sha(args.profile.read_bytes()))
        def fresh():
            torch.manual_seed(config['seed'])
            m = make_model(kind,16)
            return m, torch.optim.Adam(m.parameters(),lr=config['lr'])
        m,opt = fresh()
        fit = [update(m,opt,batch)['loss'] for _ in range(12)]
        report = dict(config=config,fit=fit,parity=parity(m,batch[0]),
                      resume=resume_equivalence(m,opt,batch,config,12,[]),
                      parameters=sum(p.numel() for p in m.parameters()))
        print(kind,fit[0],fit[-1],flush=True)
        if fit[-1] >= fit[0]:
            raise RuntimeError('Small-set optimization failed')
        m,opt = fresh()
        report['initial']=isolated_metrics(m,examples)
        history=[]
        for step in range(args.steps):
            samples=[augment_isolated(sample('train',step*3+j),step,role)
                     for j,role in enumerate(ROLES)]
            history.append(update(m,opt,samples,recognition=True))
        data=checkpoint_bytes(m,opt,args.steps,history,config)
        atomic(args.output/(kind+'.pt'),data)
        report.update(checkpoint=sha(data),loss=[history[0]['loss'],history[-1]['loss']],
                      trained_parity=parity(m,batch[0]),trained=isolated_metrics(m,examples))
        dev=evaluate(m,bank,'val',17021,12,'isolated',channel_mode='controlled_stereo')
        report['gate']=decision('isolated',{'isolated':dev})
        report['renderer']=[]
        with torch.no_grad():
            for i in (0,1,2,5,8,11):
                x,y,_=examples[i]
                p=full_sequence(m,torch.from_numpy(x[None]))[0].numpy()
                report['renderer'].append(dict(index=i,**actual_renderer(
                    p,y,x,args.output,i,renderer)))
        atomic(args.output/(kind+'.json'),canonical(report))
        print(kind,report['gate'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('root','manifest','output','dll','profile'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--models',nargs='+',default=['subband','subband_real','subband_direct','cascade_asinh_magnitude'])
    parser.add_argument('--steps',type=int,choices=range(1,301),default=120)
    run(parser.parse_args())
