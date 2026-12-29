"""Research falsification: does blind separation preserve useful sources at all?
FUSS dry baseline separates unordered sources rather than assigning fixed roles.
The scorer explicitly uses clean labels to choose a *single* subset per grip
per clip. It is an optimistic source-availability diagnostic, never inference
performance, and no production code or model has been added.
"""
import argparse,hashlib,json,time
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
RATE=48000;CONTEXT=115200;CLIP=38400;CENTER=38400


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def infer(panel,model,out,threads):
    import tensorflow.compat.v1 as tf
    tf.disable_eager_execution()
    graph=tf.Graph();cfg=tf.ConfigProto(intra_op_parallelism_threads=threads,inter_op_parallelism_threads=1,device_count={'GPU':0})
    out.mkdir(exist_ok=True,parents=True)
    x=np.fromfile(panel/'context.pcm','<i2').reshape(-1,CONTEXT,2)[::2].astype('f')/32768
    with tf.Session(graph=graph,config=cfg) as sess:
        with graph.as_default():
            saver=tf.train.import_meta_graph(str(model/'baseline_dry_inference.meta'),clear_devices=True)
            saver.restore(sess,str(model/'baseline_dry_model'))
        inp=graph.get_tensor_by_name('input_audio/receiver_audio:0');pred=graph.get_tensor_by_name('denoised_waveforms:0')
        print('official FUSS graph',inp.shape,pred.shape,flush=True)
        results=np.zeros((len(x),4,CLIP,2),'f');start=time.monotonic()
        for i,v in enumerate(x):
            for ch in range(2):
                if np.max(np.abs(v[:,ch]))<1e-7:continue
                a=resample_poly(v[:,ch],1,3).astype('f');n=len(a);fixed=inp.shape.as_list()[-1]
                if fixed is not None:
                    if fixed<n:raise ValueError('fixed graph context too short')
                    a=np.pad(a,(0,fixed-n))
                y=sess.run(pred,{inp:a[None,None,:]})[0,:,:n]
                if y.shape!=(4,n) or not np.isfinite(y).all():raise ValueError('unexpected model output')
                b=resample_poly(y,3,1,axis=-1)[:,CENTER:CENTER+CLIP]
                results[i,:,:,ch]=b
            if i%4==0:print('blind sources',i+1,len(x),round(time.monotonic()-start,1),flush=True)
        np.save(out/'sources.npy',results,allow_pickle=False)
    (out/'identity.json').write_text(json.dumps(dict(panel=sha(panel/'cases.json'),context=sha(panel/'context.pcm'),model={p.name:sha(p) for p in model.iterdir() if p.is_file()},sources=sha(out/'sources.npy'),sample_rate=16000,seconds=time.monotonic()-start)))


def score(panel,out):
    from teacher_source_adapter import field,bounded,render
    from teacher_source_conditioned import pcm,score_wave
    from semantic_render import run,PROFILE
    from teacher_learning_gate import summarize
    from final_mixture_eval import assess
    from local_guard import atomic,read
    import torch
    torch.set_num_threads(2)
    identity=read(out/'identity.json')
    if identity['panel']!=sha(panel/'cases.json') or identity['context']!=sha(panel/'context.pcm') or identity['sources']!=sha(out/'sources.npy'):raise ValueError('blind cache mismatch')
    z=np.load(out/'sources.npy',allow_pickle=False);clean=np.fromfile(panel/'clean.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    # Resampling-only clean control; the model has an 8 kHz analysis ceiling.
    # Not a permissible full-spectrum deployment substitute.
    low=resample_poly(resample_poly(clean,1,3,axis=1),3,1,axis=1)
    lc=score_wave(panel,out,'lowband-clean-reference',low)
    mixtures=np.fromfile(panel/'mixed.pcm','<i2').reshape(-1,CLIP,2).astype('f')/32768
    observed=field(panel/'observed.ev');target=bounded(field(panel/'clean.ev'),observed)
    candidates=[]
    for pattern in range(16):
        selected=[b for b in range(4) if pattern&(1<<b)]
        candidates.append(z[:,selected].sum(1) if selected else np.zeros_like(z[:,0]))
    # Each candidate is observed through actual production observer. No learned
    # or per-frame oracle mask; choose one subset across the entire clip/grip.
    a=np.stack(candidates,axis=1);pcm(a).tofile(out/'all-subsets.pcm')
    run('semantic-observe',out/'all-subsets.pcm',out/'all-subsets.ev',PROFILE)
    v=field(out/'all-subsets.ev').reshape(len(z),16,2,160,18,2)
    o=observed[::2,None].expand_as(v);vv=bounded(v,o)
    ref=target[::2,None];err=(vv-ref).square().sum((-1,-2,-3));idx=err.argmin(1)
    result=torch.zeros_like(observed)
    for i in range(len(z)):
        for ch in range(2):result[2*i,ch]=vv[i,idx[i,ch],ch]
    # Perfect knowledge deliberately sets paired nuisance-only controls to 0;
    # this is optimistic diagnostic only, NOT suppression achieved by a model.
    stats=render(panel,out,'blind-availability-oracle',result)
    r=read(out/'blind-availability-oracle.json');lowr=read(out/'lowband-clean-reference.json');c=read(panel/'cases.json')['cases']
    atomic(out/'bound.json',dict(identity=identity,stats=stats,lowband=lc,chosen_subsets=idx.tolist(),rows=r['rows'],lowband_rows=lowr['rows'],mixture_consistency_relative=[float(np.linalg.norm(z[i].sum(0)-mixtures[2*i])/max(float(np.linalg.norm(mixtures[2*i])),1e-9)) for i in range(len(z))],explicit_clean_informed=True,qualified=False))
    print('blind availability',stats,'16k clean reference',lc,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    q=s.add_parser('infer');q.add_argument('panel',type=Path);q.add_argument('model',type=Path);q.add_argument('out',type=Path);q.add_argument('--threads',type=int,default=3)
    q=s.add_parser('score');q.add_argument('panel',type=Path);q.add_argument('out',type=Path)
    a=p.parse_args()
    if a.action=='infer':infer(a.panel.resolve(),a.model.resolve(),a.out.resolve(),a.threads)
    else:score(a.panel.resolve(),a.out.resolve())
