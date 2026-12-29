"""Recreate a small preselected subset from each curriculum stage.
Inputs are the exact training scenes (not held-out validation).
Source identities must match cache and acoustic feature bytes."""
import argparse
from pathlib import Path
import numpy as np,torch
from teacher_curriculum import Mixer,DEV_GROUPS,SEED,FR,CLIP,PAD,LENGTH,acoustic,Absolute,output_render
from semantic_train import corpus
from semantic_render import run,PROFILE
from local_guard import atomic,read,digest
from teacher_learning_gate import summarize
from final_mixture_eval import assess
import mixed as m

def build(root,cache,out,count):
    torch.set_num_threads(1);out.mkdir(exist_ok=False)
    info=read(cache/'cache.json');total=info['counts']['train']['scenes']
    rows=[r for r in corpus(root) if r['split']=='train' and r['group'] not in DEV_GROUPS]
    mixer=Mixer(rows,SEED);ids=set()
    for stage in range(3):
        # Skip isolated examples; choose first mixed pairs of each difficulty.
        ids.update(i for i,v in enumerate(info['records']['train']) if v['stage']==stage and sum(v['roles'])>0 and i<total)
    keep=[]
    for stage in range(3):keep.extend(sorted(i for i in ids if info['records']['train'][i]['stage']==stage)[:count])
    chunks={};xs=[];bs=[];ys=[];scenes=[]
    for i in range(max(keep)+1):
        w,meta=mixer.one(min(2,(3*i)//total))
        if meta!=info['records']['train'][i]:raise ValueError('nonreproducible mixture')
        if i in keep:
            xs.append(w[0]);bs.append(w[1]);ys.append(w[2]);scenes.append(meta)
    waves=np.stack((xs,bs),axis=1).reshape(-1,LENGTH);targets=np.stack((ys,np.zeros_like(ys)),axis=1).reshape(-1,LENGTH)
    z=acoustic(waves.astype('f')/32768).half().numpy()
    # The actual training feature cache is the identity check; recomputing
    # FFT in a different batch can introduce FP16 rounding differences.
    maxdiff=0.
    for j,i in enumerate(keep):
        k=i//64
        if k not in chunks:chunks[k]=dict(np.load(cache/f'train-{k:03d}.npz'))
        ch=chunks[k]
        maxdiff=max(maxdiff,float(abs(z[2*j]-ch['x'][i%64]).max()),float(abs(z[2*j+1]-ch['b'][i%64]).max()))
    if maxdiff>.02:raise ValueError('feature mismatch '+str(maxdiff))
    for tag,data in [('mixed',waves),('clean',targets)]:
        a=np.zeros((len(data),CLIP,2),dtype='<i2');a[:,:,0]=data[:,PAD:PAD+CLIP];a.tofile(out/(tag+'.pcm'))
    np.save(out/'features.npy',z)
    cases=[dict(side=0,level=v['level'],band=v['band'],effect=v['sources']['physical'],speech=v['sources'].get('dialogue',''),music=v['sources'].get('music',''),stage=v['stage']) for v in scenes]
    atomic(out/'cases.json',dict(cases=cases,mixed=digest(out/'mixed.pcm'),clean=digest(out/'clean.pcm'),manifest=info['manifest'],indices=keep,cache_feature_maxdiff=maxdiff))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:run('semantic-reference',out/(src+'.pcm'),out/(dst+'.raw'),PROFILE)
    for src,dst in [('clean','clean'),('mixed','observed')]:run('semantic-observe',out/(src+'.pcm'),out/(dst+'.ev'),PROFILE)
    run('semantic-render',out/'clean.ev',out/'observed.ev',out/'oracle.raw',PROFILE)
    for tag in ('v2','oracle'):atomic(out/(tag+'.json'),assess(out,out/(tag+'.raw')))
    print('training probe ready',keep,flush=True)
def evaluate(root,checkpoint,tag):
    torch.set_num_threads(2);s=torch.load(checkpoint,weights_only=True,map_location='cpu');net=Absolute(s['dim'],s['width']).eval();net.load_state_dict(s['model'])
    z=torch.from_numpy(np.load(root/'features.npy')).float();o=torch.tensor(m.side_state(np.fromfile(root/'observed.ev','<f8').reshape(-1,FR,128),0))
    with torch.no_grad():p,_=net(z,o)
    output_render(root,p[::2],p[1::2],tag)
    r=read(root/(tag+'.json'))
    for stage in range(3):
        q={'rows':[v for v in r['rows'] if v['stage']==stage]}
        print('stage',stage,summarize(q),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True);q=s.add_parser('build');q.add_argument('root',type=Path);q.add_argument('cache',type=Path);q.add_argument('out',type=Path);q.add_argument('--count',type=int,default=8)
    q=s.add_parser('evaluate');q.add_argument('root',type=Path);q.add_argument('checkpoint',type=Path);q.add_argument('--tag',default='candidate')
    a=p.parse_args()
    if a.action=='build':build(a.root.resolve(),a.cache.resolve(),a.out.resolve(),a.count)
    else:evaluate(a.root.resolve(),a.checkpoint.resolve(),a.tag)
