"""Independent three-second contextual panel for an offline teacher, using
previously unseen OpenTTD effects. Only the center 0.8s is scored with
unchanged production renderer; teacher sees the longer mixture, not stems.
"""
import argparse,json,os,time
from pathlib import Path
import numpy as np,torch,soundfile as sf
from scipy.signal import resample_poly,butter,sosfilt
from semantic_train import corpus
from local_guard import digest,atomic,read
from teacher_probe import load_model,separate
from final_mixture_eval import assess
from semantic_render import run,PROFILE
from teacher_transfer import snippet
LEN=144000;CENTER=52800;CLIP=38400;SEED=759304

def crop48(row,n,rng):
    v=snippet(row,int(n*44100/48000),rng);v=resample_poly(v,160,147).astype('f')
    return np.pad(v,(0,max(0,n-len(v))))[:n]

def peak(x,rms):return x*rms/max(1e-7,float(np.sqrt(np.mean(x*x))))
def pcm(x):return np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')
def freeze(root,folder,count=12,exclude_annotations=None,exclude_panel=None):
    rows=[r for r in corpus(root) if r['split']=='validation']
    if exclude_annotations:
        ix={r['sha256']:r['group'] for r in rows};excluded={ix[v['sha']] for c in read(exclude_annotations) for v in c['truth'].values()}
        rows=[r for r in rows if r['group'] not in excluded]
    prior_effects={r['effect'] for r in read(exclude_panel)['cases']} if exclude_panel else set()
    phys=sorted([r for r in rows if r['group']=='openttd-opensfx' and r['label']=='physical' and r['sha256'] not in prior_effects],key=lambda r:r['sha256'])
    speech=[r for r in rows if r['label']=='dialogue'];music=[r for r in rows if r['label']=='music' and r['duration']>=3.]
    rng=np.random.default_rng(SEED);folder.mkdir(exist_ok=False)
    ids=rng.choice(len(phys),count,replace=False)
    cases=[];long=[];short=[];clean=[]
    for i,j in enumerate(ids):
        r=phys[j];d=speech[rng.integers(len(speech))];m=music[rng.integers(len(music))]
        for level in (.5,.1):
            # Acoustically realistic long source context, one compact physical
            # event in the center; active speech and music span the event.
            a=crop48(r,14400,rng);f=np.zeros(LEN,dtype='f');f[CENTER+9600:CENTER+24000]=peak(a,.08*level)
            dx=crop48(d,LEN,rng);mx=crop48(m,LEN,rng)
            # Short source may be padded; place actual speech segment over
            # the target to guarantee overlap without making synthetic speech.
            if np.sqrt(np.mean(dx[CENTER:CENTER+CLIP]**2))<1e-5:
                dx=np.roll(dx,CENTER)
            if np.sqrt(np.mean(dx[CENTER:CENTER+CLIP]**2))<1e-5:continue
            dx=peak(dx,.04);mx=peak(mx,.04)
            side=i%2;g=1/max(1.,float(abs(f+dx+mx).max())/.94)
            def stereo(x):
                v=np.zeros((LEN,2),dtype='f');v[:,side]=x*g
                return pcm(v)
            src,ref,bg=map(stereo,(f+dx+mx,f,dx+mx))
            long.extend([src,bg]);short.extend([src[CENTER:CENTER+CLIP],bg[CENTER:CENTER+CLIP]])
            clean.extend([ref[CENTER:CENTER+CLIP],np.zeros((CLIP,2),'<i2')])
            cases.append(dict(side=side,level=level,band='varied',effect=r['sha256'],speech=d['sha256'],music=m['sha256']))
    for name,a in [('context',long),('mixed',short),('clean',clean)]:np.stack(a).tofile(folder/(name+'.pcm'))
    atomic(folder/'cases.json',dict(seed=SEED,manifest=digest(root/'manifest.jsonl'),cases=cases,mixed=digest(folder/'mixed.pcm'),clean=digest(folder/'clean.pcm'),context=digest(folder/'context.pcm'),center=CENTER))
    for src,dst in [('clean','clean-reference'),('mixed','v2')]:run('semantic-reference',folder/(src+'.pcm'),folder/(dst+'.raw'),PROFILE)
    run('semantic-observe',folder/'mixed.pcm',folder/'observed.ev',PROFILE)
    run('semantic-observe',folder/'clean.pcm',folder/'clean.ev',PROFILE)
    run('semantic-render',folder/'clean.ev',folder/'observed.ev',folder/'oracle.raw',PROFILE)
    for tag in ('oracle','v2'):atomic(folder/(tag+'.json'),assess(folder,folder/(tag+'.raw')))
    print('context pairs',len(cases),flush=True)

def infer(folder,weights,kind,threads,tag,adapter=None):
    torch.set_num_threads(threads);model,effect=load_model(weights,kind)
    if adapter:
        c=adapter/'decoder.pt';r=read(adapter/'train.json');state=torch.load(c,weights_only=True,map_location='cpu')
        if r['checkpoint']!=digest(c) or state['teacher']!=digest(weights/'model.safetensors'):raise ValueError('adapter changed')
        model.mask.load_state_dict(state['mask']);model.eval()
    info=read(folder/'cases.json')
    if info['context']!=digest(folder/'context.pcm'):raise ValueError('context changed')
    data=np.fromfile(folder/'context.pcm','<i2').reshape(-1,LEN,2).astype('f')/32768
    p=folder/(tag+'-effects.pcm');start=time.monotonic()
    with p.open('wb') as f:
        for i,x in enumerate(data):
            y=separate(model,effect,x,kind);pcm(y[CENTER:CENTER+CLIP]).tofile(f)
            if (i+1)%8==0:print(tag,i+1,'/',len(data),round(time.monotonic()-start,2),flush=True)
    ev=folder/(tag+'.ev');raw=folder/(tag+'.raw')
    run('semantic-observe',p,ev,PROFILE);run('semantic-render',ev,folder/'observed.ev',raw,PROFILE)
    report=assess(folder,raw);report.update(teacher=kind,weights=digest(weights/'model.safetensors'),inference_seconds=time.monotonic()-start,adapter=digest(adapter/'decoder.pt') if adapter else None)
    atomic(folder/(tag+'.json'),report);print(report['summary'],flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('freeze');q.add_argument('root',type=Path);q.add_argument('folder',type=Path);q.add_argument('--count',type=int,default=12);q.add_argument('--exclude-annotations',type=Path);q.add_argument('--exclude-panel',type=Path)
    q=s.add_parser('infer');q.add_argument('folder',type=Path);q.add_argument('weights',type=Path);q.add_argument('--kind',default='tiger');q.add_argument('--threads',type=int,default=4);q.add_argument('--tag',default='tiger-context');q.add_argument('--adapter',type=Path)
    a=p.parse_args()
    if a.action=='freeze':freeze(a.root.resolve(),a.folder.resolve(),a.count,a.exclude_annotations,a.exclude_panel)
    else:infer(a.folder.resolve(),a.weights.resolve(),a.kind,a.threads,a.tag,a.adapter.resolve() if a.adapter else None)
