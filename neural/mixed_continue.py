"""One bounded paired continuation on the expanded audit. No standalone retraining."""
import mixed as m
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import argparse

import torch
import numpy as np

AUDIT = '91d59794ae8d6423b44a2d708c6b20f8d9dd9a144e8e28c87a79599906d190f0'
UPDATES = 450


def checked(manifest):
    records = [json.loads(line) for line in manifest.open()]
    rows = [r for r in records if r['eligible'] and not r['reasons']]
    identities = [(r['sha256'],r['split'],r['group'],r['fingerprint'],r['label'],
                   r.get('ambiguous_isolated',False),r['license'],r['credit']) for r in rows]
    if m.sha(json.dumps(identities).encode())!=AUDIT:
        raise ValueError('combined audit changed')
    for r in rows:
        if r['split'] not in ('train','validation') or m.digest(r['path'])!=r['sha256']:
            raise ValueError('unexpected record')
        if r['label']=='music' and r['license']!='CC0-1.0':
            raise ValueError('unexpected license')
    for k in ('group','sha256','fingerprint'):
        if {r[k] for r in rows if r['split']=='train'} & {r[k] for r in rows if r['split']=='validation'}:
            raise ValueError('split overlap')
    return rows


class Paired(m.Scenes):
    def __init__(self,rows,rng):
        # Sample Warzone game dialogue as a domain alongside the read speakers.
        # Exclude ambiguous percussion from both positive and negative targets.
        safe = [r for r in rows if not r.get('ambiguous_isolated')]
        super().__init__([r for r in safe if r['label']!='dialogue' or r['source']!='warzone2100'],rng)
        war = [(r['sha256'],m.decode(r)) for r in safe if r['source']=='warzone2100'
               and r['label']=='dialogue' and r['split']=='train']
        self.pools[1].extend([war]*len(self.pools[1]))


def triples(rows,rng,folder):
    maker = Paired(rows,rng)
    arrays = []
    for _ in range(10):
        mix,fx,y = map(np.stack,zip(*(maker.make(rng.choice([3,4,6,7,8]))
                                     for _ in range(64))))
        labels = np.concatenate((y,y.copy(),y.copy()))
        labels[64:128,:,1:] = False
        labels[128:,:,0] = False
        x = np.concatenate((mix,fx,mix-fx))
        audio = m.pcm(x,np.zeros(len(x),int))
        obs = m.side_state(m.observe(audio,folder),0)
        inputs = np.stack([m.encode(a,b) for a,b in zip(x,obs)])
        arrays.append([v.reshape(3,64,*v.shape[1:]) for v in (inputs,obs,labels.astype('float32'))])
    return [torch.from_numpy(np.concatenate(t,axis=1)) for t in zip(*arrays)],maker.used


def load(path):
    state = torch.load(path/'checkpoint.pt',map_location='cpu',weights_only=True)
    if m.digest(path/'checkpoint.pt')!=m.read(path/'train.json')['checkpoint'] or state['pin']!=m.PIN:
        raise ValueError('checkpoint mismatch')
    net = m.Predictor()
    net.load_state_dict(state['net'])
    return net,state


def adapt(rows,parent,out):
    net,state = load(parent)
    if state['step']!=m.STEPS:
        raise ValueError('requires original completed pilot')
    out.mkdir()
    start = time.monotonic()
    rng = np.random.default_rng(6204)
    with TemporaryDirectory(dir=out) as tmp:
        data,used = triples(rows,rng,Path(tmp))
    opt = torch.optim.AdamW(net.parameters(),lr=.0007)
    report = dict(parent=m.digest(parent/'checkpoint.pt'),audit=AUDIT,qualified=False,
        curve=[],triplets=data[0].shape[1],source=m.digest(__file__),base=m.digest(m.__file__),
        used=dict(m.Counter(r['source'] for r in rows if r['sha256'] in used)))
    history = []
    for step in range(1,UPDATES+1):
        ix = rng.choice(data[0].shape[1],8,replace=False)
        a,obs,y = [v[:,ix].flatten(0,1) for v in data]
        _,fx,bg = obs.chunk(3)
        target = torch.cat((fx,fx,torch.zeros_like(bg)))
        logits,outcome = net(a,obs)
        task,_ = m.objective(logits,outcome,obs,target,y)
        mix,solo,null = outcome.chunk(3)
        # Counterfactual paired contrast before nonlinear rendering. Matched
        # clean-intensity error guards against solving it by muting all cues.
        scale = torch.linalg.vector_norm(fx,dim=(1,2)).clamp_min(.002)
        def relative(err):
            return (torch.linalg.vector_norm(err,dim=(1,2))/scale).mean()
        anchor = relative(solo-fx)
        paired = relative(mix-null-fx)
        loss = task+.85*anchor+.4*paired
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),2,error_if_nonfinite=True)
        opt.step()
        history.append([loss.item(),anchor.item(),paired.item()])
        if step in (1,150,300,UPDATES):
            avg,amplitude,contrast = np.mean(history,axis=0).tolist()
            history.clear()
            report['curve'].append(dict(step=step,loss=avg,solo_error=amplitude,
                                         contrast_error=contrast,seconds=time.monotonic()-start))
            print(report['curve'][-1],flush=True)
            torch.save(dict(net=net.state_dict(),step=m.STEPS+step,pin=m.PIN,audit=AUDIT),
                       out/'checkpoint.new')
            (out/'checkpoint.new').replace(out/'checkpoint.pt')
            report['checkpoint'] = m.digest(out/'checkpoint.pt')
            m.atomic(out/'train.json',report)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('manifest',type=Path)
    parser.add_argument('parent',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    adapt(checked(args.manifest),args.parent,args.out)

