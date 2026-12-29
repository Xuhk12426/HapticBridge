"""Offline evaluation of bounded, confidence-triggered deterministic fallback.
No gain beyond observed evidence; no clean information at inference.
Selection uses development data only, never the locked final panel."""
import argparse
from pathlib import Path
import numpy as np,torch
from teacher_curriculum import Absolute,acoustic,PAD,CLIP,FR,load_cache,output_render
from semantic_render import run,PROFILE
from teacher_learning_gate import summarize
from local_guard import atomic,digest,read
from final_mixture_eval import assess
import mixed as m

def conservative(p,r,o,threshold,fraction):
    # The classifier has separate physical labels. Restore only a bounded
    # fraction of the observed evidence where it identifies physical activity.
    # This is fallback to the observed signal, not invented clean energy.
    g=(r[...,:1].sigmoid()>=threshold).float()*fraction
    l,flux=p.chunk(2,-1);ol,of=o.chunk(2,-1)
    level=l+(ol-l)*g
    rise=torch.minimum(flux+(of-flux)*g,level)
    return torch.cat((level,rise),-1)
def candidate(cp,threads):
    torch.set_num_threads(threads);s=torch.load(cp,weights_only=True,map_location='cpu')
    net=Absolute(s['dim'],s['width']).eval();net.load_state_dict(s['model']);return net
def score(dev,cp,out,threads):
    net=candidate(cp,threads);d=load_cache(dev,'validation');out.mkdir(exist_ok=False)
    p=[];r=[];n=[];nr=[]
    with torch.no_grad():
        for i in range(0,len(d['x']),16):
            a,b=net(d['x'][i:i+16].float(),d['o'][i:i+16]);p.append(a);r.append(b)
            a,b=net(d['b'][i:i+16].float(),d['no'][i:i+16]);n.append(a);nr.append(b)
    p,r,n,nr=map(torch.cat,(p,r,n,nr));base=summarize(read(dev/'v2.json'));options=[]
    for threshold,fraction in ((.15,.25),(.15,.5),(.30,.5),(.30,.75),(.5,1.)):
        a=conservative(p,r,d['o'],threshold,fraction);b=conservative(n,nr,d['no'],threshold,fraction)
        tag='fallback-'+str(threshold)+'-'+str(fraction)
        metric=output_render(dev,a,b,tag)
        q=metric['all'];quiet=metric['quiet'];rank=min(q['relaxed']/max(1,base['all']['relaxed']),quiet['relaxed']/max(1,base['quiet']['relaxed']),max(0,min(1,q['attenuation_db']/6)))
        options.append(dict(threshold=threshold,fraction=fraction,metrics=metric,score=rank,tag=tag))
        print(options[-1],flush=True)
    best=max(options,key=lambda x:(x['score'],x['metrics']['all']['strict'],x['metrics']['quiet']['strict']))
    atomic(out/'fallback-selection.json',dict(checkpoint=digest(cp),options=options,best=best,baseline=base))
def evaluate(root,cp,tag,threshold,fraction,threads):
    net=candidate(cp,threads);info=read(root/'cases.json')
    if digest(root/'context.pcm')!=info['context']:raise ValueError('panel changed')
    x=np.fromfile(root/'context.pcm','<i2').reshape(-1,144000,2)
    center=info['center'];x=x[:,center-PAD:center+CLIP+PAD]
    obs=np.fromfile(root/'observed.ev','<f8').reshape(-1,FR,128);e=obs.copy();q=m.bands(e)
    with torch.no_grad():
        for side in (0,1):
            for i in range(0,len(x),16):
                o=torch.from_numpy(m.side_state(obs[i:i+16],side));f=acoustic(x[i:i+16,:,side].astype('f')/32768);p,r=net(f,o)
                a,b=np.split(conservative(p,r,o,threshold,fraction).numpy(),2,-1)
                q[i:i+16,...,side]=a;q[i:i+16,...,side+2]=b
    q[...,6]=np.hypot(q[...,2],q[...,3]);ev=root/(tag+'.ev');raw=root/(tag+'.raw');e.tofile(ev)
    run('semantic-render',ev,root/'observed.ev',raw,PROFILE)
    rep=assess(root,raw);atomic(root/(tag+'.json'),rep);print(summarize(rep));ev.unlink();raw.unlink()
if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True);q=s.add_parser('score');q.add_argument('dev',type=Path);q.add_argument('checkpoint',type=Path);q.add_argument('out',type=Path)
    q=s.add_parser('evaluate');q.add_argument('root',type=Path);q.add_argument('checkpoint',type=Path);q.add_argument('--tag',default='selected-fallback');q.add_argument('--threshold',type=float,required=True);q.add_argument('--fraction',type=float,required=True)
    a=p.parse_args()
    if a.action=='score':score(a.dev,a.checkpoint,a.out,2)
    else:evaluate(a.root,a.checkpoint,a.tag,a.threshold,a.fraction,4)
