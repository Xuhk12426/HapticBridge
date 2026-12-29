"""Bounded isolated semantic qualification for the direct tactile ABI.
No overlapping curriculum may start until unseen-family recognition passes.
No production model, live routing change or locked test corpus use."""
import argparse, hashlib, json, math, os, time
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly, butter, sosfilt
import soundfile as sf
import torch
from torch import nn
from local_guard import Guard, atomic, digest, read

RATE=16000; HOP=80; FRAMES=160; N=HOP*FRAMES
ROLES=('physical','dialogue','music')
FIXED_CUTOFF=3500
SEED=1907

def corpus(root,include_ambiguous=False,required_splits=('train','validation'),required_roles=ROLES):
    with (root/'manifest.jsonl').open(encoding='utf8') as stream:
        rows=[json.loads(l) for l in stream]
    from mix import semantic_role,valid_confidence,verify
    eligible=[]
    for original in rows:
        role=semantic_role(original['label'])
        if (original['eligible'] is True and not original.get('reasons') and
            original['split'] in ('train','validation') and role in ROLES and
            (include_ambiguous or not original.get('ambiguous_isolated'))):
            row=dict(original,label=role)
            if role!=original['label']:row['original_label']=original['label']
            eligible.append(row)
    if not eligible:raise ValueError('no eligible data')
    groups={};hashes={};fingerprints={}
    # Only metadata from the locked test partition is inspected. A test-only
    # source family must not silently leak into training even when not decoded.
    for row in rows:
        if row['eligible'] is not True or row.get('reasons') or row['split']=='quarantine':continue
        if row['split'] not in ('train','validation','test'):raise ValueError('unknown eligible partition')
        for key,table in [('group',groups),('sha256',hashes),('fingerprint',fingerprints)]:
            if not row.get(key) or table.setdefault(row[key],row['split'])!=row['split']:raise ValueError('cross-partition '+key)
    if any(r.get('distribution')=='private only' or 'parent_sha256' in r for r in eligible):
        verify(root,verify_assets_in=('train','validation'))
    for row in eligible:
        if not row.get('license') or not row.get('credit') or not valid_confidence(row.get('confidence')):
            raise ValueError('missing reviewed source attribution')
        if row['label']=='music' and row['license'] not in (
            'CC0-1.0','PD-US pre-1923 composition and recording','PD-US government performance and pre-1923 composition'):
            raise ValueError('music is not explicitly public-domain eligible')
        if digest(Path(row['path']))!=row['sha256']:raise ValueError('audio identity changed')
    for split in required_splits:
        for role in required_roles:
            if len({r['group'] for r in eligible if r['split']==split and r['label']==role})<1:
                raise ValueError(f'missing role: {split} {role}')
    return eligible

def decode(row):
    with sf.SoundFile(row['path']) as f:
        rate=f.samplerate
        # Bound longest recordings to 180 seconds. Only source snippets are
        # materialized; no music is generated or distributed.
        data=f.read(min(len(f),rate*180),always_2d=True,dtype='float32')
    # Select strongest channel to avoid cancellation during semantic training,
    # random spatial placement belongs to the later mixture stage.
    y=data[:,np.mean(data**2,axis=0).argmax()]
    d=math.gcd(rate,RATE)
    return resample_poly(y,RATE//d,rate//d).astype('float32')

def sample(y,rng,panel,diverse=False):
    if len(y)<1:raise ValueError('empty source')
    # Common duration, level and channel transformations across all classes.
    # A duration-matched panel deliberately removes the trivial length cue.
    length=3200 if panel=='matched' else int(rng.integers(2400,9600))
    if len(y)<length:
        y=np.pad(y,(0,length-len(y)))
    # Find active candidate crops using a class-independent energy threshold.
    starts=rng.integers(max(1,len(y)-length+1),size=12)
    candidates=[y[i:i+length] for i in starts]
    if diverse:
        # Uniform among usable fragments, rather than always choosing the
        # loudest 1 of 12 (which overrepresents a few chorus/beat fragments).
        powers=np.array([np.sqrt(np.mean(a*a)) for a in candidates])
        usable=np.flatnonzero(powers>=max(1e-5,.08*powers.max()))
        z=candidates[int(rng.choice(usable)) if len(usable) else int(powers.argmax())].copy()
    else:
        z=max(candidates,key=lambda a:np.sqrt(np.mean(a*a))).copy()
    rms=np.sqrt(np.mean(z*z))
    z*=rng.uniform(.005,.025) / max(rms,1e-6) if diverse and rng.random()<.2 else rng.uniform(.03,.20)/max(rms,1e-6)
    z/=max(1.,abs(z).max()/.95)
    # Identical cutoff across all roles in matched evaluation; random common
    # distribution for training/general panel. All inputs decode to PCM.
    cutoff=FIXED_CUTOFF if panel=='matched' else int(rng.choice([2500,3500,4500,5500,7000]))
    z=sosfilt(butter(4,cutoff,fs=RATE,output='sos'),z).astype('float32')
    start=int(rng.integers(0,N-length+1))
    x=np.zeros(N,dtype='float32');x[start:start+length]=z
    # Random high/low resolution PCM quantization, shared across roles.
    bits=int(rng.choice([10,12,16]));x=np.round(x*2**(bits-1))/2**(bits-1)
    # Independent noise/color nuisance common to every role. Targets derive
    # from the clean isolated source, not the added noise.
    e=np.sqrt(np.mean(x.reshape(FRAMES,HOP)**2,axis=1))
    active=e>max(.001,.025*e.max())
    if panel!='matched' and rng.random()<.5:
        noise=rng.normal(0,rng.uniform(.00005,.001),N)
        x=np.clip(x+noise,-1,1).astype('float32')
    return x,active,e,cutoff

# 40 triangular log-frequency filters, 25 ms causal analysis with 5 ms hop.
freq=np.fft.rfftfreq(512,1/RATE)
edges=np.geomspace(60,7900,42)
FILTERS=np.stack([np.maximum(0,np.minimum((freq-a)/(b-a),(c-freq)/(c-b))) for a,b,c in zip(edges,edges[1:],edges[2:])],0).astype('float32')
FILTERS/=np.maximum(FILTERS.sum(1,keepdims=True),1e-8)

def features(x):
    z=np.pad(x,(320,0))
    w=np.lib.stride_tricks.sliding_window_view(z,400)[::HOP]
    spec=abs(np.fft.rfft(w*np.hanning(400),512,axis=1))**2
    energy=np.sqrt(spec@FILTERS.T)/200
    # Spectral shape is separated from absolute level, to reduce loudness and
    # codec shortcuts. Time-local only: no future clip normalization.
    shape=np.log(np.maximum(energy,1e-6))
    relative=np.clip((shape-shape.max(1,keepdims=True))/8,-2,0)
    level=np.log1p(100*np.sqrt(np.mean(w*w,axis=1)))/np.log(101)
    instant=np.log1p(100*np.sqrt(np.mean(x.reshape(FRAMES,HOP)**2,axis=1)))/np.log(101)
    rise=np.maximum(0,instant-np.r_[0,instant[:-1]])
    out=np.concatenate((relative,level[:,None],instant[:,None],rise[:,None]),axis=1)
    return out.astype('float32')

def prepare(root,rows,diverse=False,feature_fn=None):
    feature_fn=feature_fn or features
    arrays=defaultdict(list);meta=defaultdict(list)
    for i,row in enumerate(rows):
        y=decode(row);role=ROLES.index(row['label'])
        # A small music pack still has many actual distinct time fragments.
        # All groups stay disjoint; only training crops expand.
        n=(48 if role==2 else 12) if diverse else 7
        for j in range(n if row['split']=='train' else 8):
            panel='matched' if j%2==0 else 'varied'
            rng=np.random.default_rng([SEED,int(row['sha256'][:8],16),j])
            x,active,e,cut=sample(y,rng,panel,diverse and row["split"]=="train")
            if active.sum()<3:continue
            # True isolated target: can later represent co-occurring labels
            # with independent sigmoids, never softmax across overlapping roles.
            target=np.zeros((FRAMES,3),dtype='float32');target[:,role]=active
            arrays[row['split']].append((feature_fn(x),target))
            meta[row['split']].append(dict(role=role,group=row['group'],source=row['source'],sha=row['sha256'],cutoff=cut,panel=panel,
                active_frames=int(active.sum()),rms=float(np.sqrt(np.mean(x*x))),native_rate=row['rate'],bandwidth=row['bandwidth_hz'],native_duration=row['duration']))
        if i%70==0:print('features',i,'/',len(rows),flush=True)
    out={}
    for split,items in arrays.items():
        x,y=map(np.stack,zip(*items))
        out[split]=(torch.from_numpy(x),torch.from_numpy(y),meta[split])
    return out

class Block(nn.Module):
    def __init__(self,width,dilation):
        super().__init__()
        self.pad=2*dilation
        self.depth=nn.Conv1d(width,width,3,dilation=dilation,groups=width)
        self.point=nn.Conv1d(width,width,1)

    def forward(self,x):
        z=self.depth(nn.functional.pad(x,(self.pad,0)))
        # Normalize across channels per hop, never across time.
        z=nn.functional.layer_norm(z.transpose(1,2),(z.shape[1],)).transpose(1,2)
        return x+nn.functional.silu(self.point(z))

class Semantic(nn.Module):
    def __init__(self,width=64):
        super().__init__();self.embed=nn.Conv1d(43,width,1)
        self.blocks=nn.Sequential(*(Block(width,d) for d in (1,2,4,8,16)))
        self.head=nn.Conv1d(width,3,1)
    def forward(self,x):
        return self.head(self.blocks(nn.functional.silu(self.embed(x.transpose(1,2))))).transpose(1,2)

def evaluate(net,dataset):
    x,t,meta=dataset;roles=np.array([m['role'] for m in meta]);target=t.numpy()
    with torch.no_grad():
        logits=torch.cat([net(a) for a in x.split(64,0)]).numpy()
    p=1/(1+np.exp(-np.clip(logits,-40,40)))
    active=target.sum(-1)>0
    pooled=(p*active[...,None]).sum(1)/np.maximum(1,active.sum(1,keepdims=True))
    pred=pooled.argmax(1)
    def view(ix):
        groups={}
        for i in ix:
            m=meta[i];g=groups.setdefault((m['role'],m['group']),[0,0]);g[0]+=pred[i]==roles[i];g[1]+=1
        matrix=np.zeros((3,3),dtype=int)
        for i in ix:matrix[roles[i],pred[i]]+=1
        recall=np.diag(matrix)/np.maximum(1,matrix.sum(1))
        fam={f'{ROLES[k[0]]}:{k[1]}':dict(hits=int(v[0]),n=int(v[1]),recall=v[0]/v[1]) for k,v in groups.items()}
        family_role=[np.mean([v['recall'] for k,v in fam.items() if k.startswith(r+':')]) for r in ROLES]
        physically=p[ix,:,0]>=.5;truth=target[ix,:,0]>0
        tp=int((physically&truth).sum());fp=int((physically&~truth).sum());fn=int((~physically&truth).sum())
        # Physical onset test: one isolated labeled event per clip; do not
        # award threshold-coincident speech/music activation.
        onset=[];dur=[]
        for i in ix:
            if roles[i]!=0:continue
            a=np.flatnonzero(target[i,:,0]>0);b=np.flatnonzero(p[i,:,0]>=.5)
            onset.append(None if not len(b) else int(b[0]-a[0])*5)
            dur.append(float(len(b)/len(a)))
        # Frame predictions are scored without oracle activity masking.
        # Pooled clip classification above uses known active frames and is
        # strictly a diagnostic, not a real-time qualification.
        role_frames={}
        for role,name in enumerate(ROLES):
            predicted=p[ix,:,role]>=.5;actual=target[ix,:,role]>0
            positives=int((predicted&actual).sum());wrong=int((predicted&~actual).sum())
            missed=int((~predicted&actual).sum());lags=[];ratios=[]
            for i in ix:
                if roles[i]!=role:continue
                a=np.flatnonzero(target[i,:,role]>0);b=np.flatnonzero(p[i,:,role]>=.5)
                lags.append(None if not len(b) else int(b[0]-a[0])*5)
                ratios.append(float(len(b)/len(a)))
            role_frames[name]=dict(recall=positives/max(1,positives+missed),
                precision=positives/max(1,positives+wrong),
                onset_within_5ms=sum(v is not None and abs(v)<=5 for v in lags)/max(1,len(lags)),
                median_duration_ratio=float(np.median(ratios)) if ratios else None)
        return dict(role_frames=role_frames,n=len(ix),matrix=matrix.tolist(),recall=recall.tolist(),
            macro=float(recall.mean()),family_balanced=[float(v) for v in family_role],
            worst_family=min(v['recall'] for v in fam.values()),families=fam,
            physical_frame_recall=tp/max(1,tp+fn),physical_frame_precision=tp/max(1,tp+fp),
            onset_within_5ms=sum(v is not None and abs(v)<=5 for v in onset)/max(1,len(onset)),
            median_duration_ratio=float(np.median(dur)) if dur else None)
    ix=np.arange(len(meta))
    return dict(all=view(ix),matched=view(np.array([i for i,m in enumerate(meta) if m['panel']=='matched'])),
                varied=view(np.array([i for i,m in enumerate(meta) if m['panel']=='varied'])))

def group_gate(result):
    # A necessary isolated recognition gate, not controller qualification.
    # Must pass both bandwidth-matched and varied unseen-family panels,
    # including physical false-positive and actual frame onset performance.
    for name in ('matched','varied'):
        r=result[name]
        values=[*r['recall'],*r['family_balanced'],r['physical_frame_recall'],
                r['physical_frame_precision'],r['onset_within_5ms']]
        if len(r['recall'])!=3 or len(r['family_balanced'])!=3 or any(not .9<=v<=1 for v in values):
            return False
        if set(r.get('role_frames',{}))!=set(ROLES) or any(not .9<=v[k]<=1 for v in r['role_frames'].values() for k in ('precision','recall')):
            return False
    return True

def nuisance_baseline(train,val):
    # Probe only engineered nuisance variables: no frequency shape or audio.
    def f(meta,raw):
        if raw:return np.array([[np.log(m['native_rate']),np.log1p(m['bandwidth']),np.log1p(m['native_duration'])] for m in meta],dtype=np.float32)
        return np.array([[np.log(m['cutoff']),np.log1p(m['active_frames']),np.log(m['rms']+1e-9)] for m in meta],dtype=np.float32)
    out={}
    for raw in (True,False):
        a,b=f(train[2],raw),f(val[2],raw);mu=a.mean(0);sd=a.std(0)+1e-6
        x=torch.tensor((a-mu)/sd);v=torch.tensor((b-mu)/sd)
        y=torch.tensor([r['role'] for r in train[2]]);vy=np.array([r['role'] for r in val[2]])
        net=nn.Sequential(nn.Linear(3,12),nn.Tanh(),nn.Linear(12,3));opt=torch.optim.AdamW(net.parameters(),lr=.02)
        weight=1/torch.bincount(y).float();weight/=weight.mean()
        for i in range(150):
            opt.zero_grad();loss=nn.functional.cross_entropy(net(x),y,weight=weight);loss.backward();opt.step()
        p=net(v).detach().argmax(1).numpy()
        out['native' if raw else 'processed']=dict(recalls=[float(np.mean(p[vy==k]==k)) for k in range(3)])
    return out

def nuisance_strata(meta):
    # Bins describe nuisance measures only, not frequency content. Choose
    # simultaneous class-balanced training examples from common support.
    buckets=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for i,m in enumerate(meta):
        key=(m['panel'],m['cutoff'],int(m['active_frames']//8),
             int(np.floor(np.log2(max(m['rms'],1e-6))*1.0)))
        buckets[key][m['role']][m['group']].append(i)
    return {key:roles for key,roles in buckets.items() if len(roles)==len(ROLES)}

def select_features(mode):
    if mode=='original':return features
    if mode=='texture':
        from semantic_alternative import features as texture
        return texture
    raise ValueError('unknown feature mode')

def hard_negative_weights(y):
    # Semantic-negative transients are harder than silence. Do not suppress
    # a physical event merely because a dialogue/music source is also active.
    n=(y[:,:,1:].sum(-1)>0)&(y[:,:,0]==0)
    onset=n & ~nn.functional.pad(n[:,:-1],(1,0))
    onset=onset|nn.functional.pad(onset[:,:-1],(1,0))
    return n.float()*(1+onset.float())

def run(root,steps,diverse=False,balance=False,mode='original',hard_negative=False,domain_balance=False):
    torch.set_num_threads(1);torch.manual_seed(SEED);rng=np.random.default_rng(SEED)
    rows=corpus(root);sets=prepare(root,rows,diverse,select_features(mode));train,val=sets['train'],sets['validation']
    tx,ty,tm=train;roles=np.array([m['role'] for m in tm]);groups={}
    for i,m in enumerate(tm):groups.setdefault((m['role'],m['group']),[]).append(i)
    byrole={k:[g for g in groups if g[0]==k] for k in range(3)}
    # Otherwise 33 audiobook speaker groups swamp an entire game's dialogue
    # family. Sample the recording domain, then a disjoint source family.
    domain_groups=defaultdict(list)
    for g,ids in groups.items():
        domain_groups[(g[0],tm[ids[0]]['source'])].append(g)
    def choose_group(pool,k):
        if not domain_balance:return pool[rng.integers(len(pool))]
        domain=[d for d,gs in domain_groups.items() if d[0]==k and any(g in pool for g in gs)]
        d=domain[rng.integers(len(domain))]
        gs=[g for g in domain_groups[d] if g in pool]
        return gs[rng.integers(len(gs))]

    # Fixed representative training probe, selected independently of the optimizer.
    probe_rng=np.random.default_rng(911)
    probe_ix=sorted(i for ids in groups.values() for panel in ('matched','varied')
        for i in probe_rng.choice([i for i in ids if tm[i]['panel']==panel],
            size=min(6,sum(tm[i]['panel']==panel for i in ids)),replace=False))
    probe=(tx[probe_ix],ty[probe_ix],[tm[i] for i in probe_ix])

    strata=nuisance_strata(tm)
    if balance and not strata:raise ValueError('no shared nuisance support')
    keys=sorted(strata)
    net=Semantic();opt=torch.optim.AdamW(net.parameters(),lr=.0015)
    coverage={f'{split}/{role}':len({r['group'] for r in rows if r['split']==split and r['label']==role}) for split in ('train','validation') for role in ROLES}
    report=dict(feature_mode=mode,diverse_crops=diverse,balanced_nuisance=balance,hard_negative=hard_negative,domain_balance=domain_balance,common_nuisance_strata=len(strata),
        common_nuisance_examples=sum(len(ids) for r in strata.values() for g in r.values() for ids in g.values()),manifest=digest(root/'manifest.jsonl'),family_coverage=coverage,source_counts=dict(Counter(f"{r['split']}/{r['label']}" for r in rows)),
        train_examples=len(tx),validation_examples=len(val[0]),parameters=sum(p.numel() for p in net.parameters()),
        nuisance=nuisance_baseline(train,val),curve=[],qualified=False)
    folder=root/'semantic';folder.mkdir(exist_ok=True)
    begin=time.monotonic()
    for step in range(1,steps+1):
        ix=[]
        if balance:
            # 6/8 draws per role from matched strata, same bin across roles.
            # Remaining 2 retain rare legitimate source characteristics.
            for _ in range(6):
                buckets=strata[keys[rng.integers(len(keys))]]
                for k in range(3):
                    pool=[g for g in buckets[k] if not g.startswith('hyak')] or list(buckets[k])
                    group=pool[rng.integers(len(pool))]
                    ix.append(rng.choice(buckets[k][group]))
        for k in range(3):
            genuine=[g for g in byrole[k] if not g[1].startswith('hyak')]
            for j in range(2 if balance else 8):
                pool=genuine if genuine and (balance or j<6) else byrole[k]
                ix.append(rng.choice(groups[choose_group(pool,k)]))
        x,y=tx[ix],ty[ix]
        logits=net(x);lossmap=nn.functional.binary_cross_entropy_with_logits(logits,y,reduction='none')
        pos=(lossmap*y).sum()/y.sum().clamp_min(1)
        neg=(lossmap*(1-y)).sum()/(1-y).sum().clamp_min(1)
        # Independent frame role heads, plus clip recognition on active frames.
        a=y.sum(-1,keepdim=True)
        pooled=(logits*a).sum(1)/a.sum(1).clamp_min(1)
        clip=nn.functional.cross_entropy(pooled,torch.tensor(roles[ix]))
        loss=.5*(pos+neg)+.4*clip
        if hard_negative:
            # Penalize physical false positives on active dialogue/music,
            # rather than easy silence. Prioritize the first two hops of
            # nuisance onsets, which the previous model misclassified.
            w=hard_negative_weights(y)
            penalty=(lossmap[:,:,0]*w).sum()/w.sum().clamp_min(1)
            loss=loss+.5*penalty
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),2);opt.step()
        if step in (1,50,150,300,600,1000,1500,steps):
            net.eval();score=evaluate(net,val);training=evaluate(net,probe);net.train()
            report['curve'].append(dict(step=step,loss=float(loss.detach()),validation=score,training_probe=training))
            report['qualified']=min(coverage.values())>=2 and group_gate(score)
            report['elapsed_seconds']=time.monotonic()-begin
            atomic(folder/'isolated.json',report)
            # Resume point private, not a production checkpoint or published model.
            checkpoint=folder/'isolated.pt';temp=folder/'isolated.pt.new'
            with temp.open('wb') as stream:
                torch.save(dict(model=net.state_dict(),optimizer=opt.state_dict(),step=step,manifest=report['manifest'],feature_mode=mode,rng=rng.bit_generator.state),stream)
                stream.flush();os.fsync(stream.fileno())
            os.replace(temp,checkpoint)
            r=score['all'];print(step,round(float(loss.detach()),4),'recall',r['recall'],'family',r['family_balanced'],'frame',r['physical_frame_recall'],r['physical_frame_precision'],'onset',r['onset_within_5ms'],'gate',report['qualified'],flush=True)
            if report['qualified']:break
    print('ISOLATED GATE',report['qualified'],'no overlap training in this command',flush=True)

def threshold_frontier(net,dataset):
    # Diagnostic sweep on exposed validation; never selects a deployment
    # threshold. Can falsify a pure probability-calibration explanation.
    x,t,_=dataset;truth=t.numpy()[:,:,0]>0
    with torch.no_grad():
        logits=torch.cat([net(v) for v in x.split(64)])[:,:,0].numpy()
    p=1/(1+np.exp(-np.clip(logits,-40,40)))
    out=[]
    for threshold in np.linspace(.05,.95,19):
        f=p>=threshold
        hit=int((f&truth).sum());false=int((f&~truth).sum());miss=int((~f&truth).sum())
        onset=[]
        for i in np.flatnonzero(truth.any(1)):
            a=np.flatnonzero(truth[i]);b=np.flatnonzero(f[i])
            onset.append(bool(len(b) and abs(int(a[0]-b[0]))<=1))
        out.append(dict(threshold=float(threshold),precision=hit/max(1,hit+false),
                        recall=hit/max(1,hit+miss),onset_5ms=sum(onset)/max(1,len(onset))))
    return out

def assess(root,checkpoint,out,mode=None):
    torch.set_num_threads(1)
    c=torch.load(checkpoint,weights_only=True,map_location='cpu')
    if c['manifest']!=digest(root/'manifest.jsonl'):raise ValueError('checkpoint corpus changed')
    rows=[r for r in corpus(root) if r['split']=='validation']
    net=Semantic();net.load_state_dict(c['model']);net.eval()
    dataset=prepare(root,rows,feature_fn=select_features(mode or c.get('feature_mode','original')))['validation']
    result=evaluate(net,dataset)
    atomic(out,dict(manifest=c['manifest'],step=c['step'],metrics=result,
        qualified=group_gate(result),checkpoint=digest(checkpoint),threshold_frontier=threshold_frontier(net,dataset)))
    print(result['all']['role_frames'])

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--steps',type=int,default=1500);p.add_argument('--diverse-crops',action='store_true');p.add_argument('--balance-nuisance',action='store_true');p.add_argument('--assess',type=Path);p.add_argument('--assessment-output',type=Path);p.add_argument('--features',choices=('original','texture'));p.add_argument('--hard-negative',action='store_true');p.add_argument('--domain-balance',action='store_true')
 a=p.parse_args()
 if a.assess:
    if not a.assessment_output:raise ValueError('assessment output required')
    assess(a.root.resolve(),a.assess,a.assessment_output,a.features)
 else:
    if not 1<=a.steps<=1500:raise ValueError('bounded isolated experiment only')
    run(a.root.resolve(),a.steps,a.diverse_crops,a.balance_nuisance,a.features or 'original',a.hard_negative,a.domain_balance)
