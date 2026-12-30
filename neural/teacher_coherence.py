"""Private offline mixture-only acoustic teacher. See COHERENCE.md."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from final_mixture_eval import render_frozen_panel, verify_render_identity
from local_guard import atomic, digest, read
from teacher_basic_fit import CLIP, HOP
from teacher_learning_gate import compare, summarize
from teacher_source_adapter import field, bounded, paired_recovery_contrast
from teacher_source_conditioned import score_wave

TRAIN = '0a80aa8c96ff6670202e72129151cf882aca00851e30c3c1c351fd7a6e6e18d8'
RESERVE = 'ccc18c973facc1a30e209c6b14f53e45c4b66b5b9908d71d2da1145fa525861f'
DEV = (7,12,17,33,38,42,43,73,84,88,92,93)
SEED = 17077
PIN = {'train':'ed6f2a6702e7b0887d88382a720e80975dc1c7a262273d7066f0305053eb339a',
       'dev':'e230c2e216b3e80d55687e8f5b9f7e203589c3976c0141a89095d77ac645c818'}


def identity(rows):
    return {r[k] for r in rows for k in ('effect_group','speech_group','effect','speech') if r.get(k)}


def split(cases):
    dev = [cases[k] for k in DEV]
    held = identity(dev)
    train = [k for k,r in enumerate(cases) if identity([r]).isdisjoint(held)]
    if len(train)!=58 or len(dev)!=12 or len(cases)!=96:
        raise ValueError('training split mismatch')
    return {'train':train,'dev':list(DEV)}


def prepare(src,work,reserved=False):
    if digest(src/'cases.json') != (RESERVE if reserved else TRAIN):
        raise ValueError('source identity changed')
    meta = read(src/'cases.json')
    cases = meta['cases']
    if any(digest(src/(k+'.pcm'))!=meta[k] for k in ('mixed','clean')):
        raise ValueError('frozen PCM mismatch')
    if reserved:
        frozen = read(work/'selection.json')
        if not frozen or frozen['checkpoint']!=digest(work/frozen['file']):
            raise ValueError('select before reserved replay')
        if identity(cases).intersection(frozen['blocked']):
            raise ValueError('reserve overlaps training or development')
        panels = {'reserved':list(range(len(cases)))}
    else:
        panels = split(cases)
    for name,indices in panels.items():
        folder = work/name
        folder.mkdir(parents=True,exist_ok=False)
        pair = [2*k+s for k in indices for s in range(2)]
        paths = {}
        for key in ('mixed','clean'):
            dst = folder/(key+'.pcm')
            x = np.fromfile(src/dst.name,'<i2').reshape(2*len(cases),CLIP,2)
            x[pair].tofile(dst)
            paths[key] = digest(dst)
        atomic(folder/'cases.json',dict(cases=[cases[i] for i in indices],parent=digest(src/'cases.json'),
                                       indices=indices,**paths))
        # Local DLL identities can differ across builders. Re-render new
        # subsets and cross-check against the original byte slices.
        render_frozen_panel(folder)
        for file in ('observed.ev','clean.ev','clean-reference.raw','v2.raw','oracle.raw'):
            a = np.fromfile(src/file,'u1').reshape(2*len(cases),-1)
            if hashlib.sha256(a[pair].tobytes()).hexdigest()!=digest(folder/file):
                raise ValueError('original renderer replay differs: '+file)
        print('verified',name,digest(folder/'cases.json'),flush=True)


def conv(cin,cout,stride=1,dilation=1):
    return nn.Sequential(nn.Conv2d(cin,cout,3,stride,padding=(1,dilation),dilation=(1,dilation),bias=False),
                         nn.GroupNorm(4,cout),nn.SiLU())


class Separator(nn.Module):
    """Local harmonic structure and demodulated cross-frame phase coherence.

    Polar components lie in the disk centered on half the mixture. Hence
    neither source can exceed the observed bin and their sum is exact.
    """
    def __init__(self):
        super().__init__()
        self.register_buffer('window',torch.hann_window(960))
        k = torch.arange(481)
        self.register_buffer('phase',torch.polar(torch.ones(481),-torch.pi*(k%4)/2)[None,:,None])
        # Fine resolution through the speech harmonics, coarser at high f.
        groups = torch.cat([torch.arange(48),torch.arange(48,72).repeat_interleave(4),
                            torch.arange(72,96).repeat_interleave(14),torch.tensor([95])])
        self.register_buffer('bands',groups)
        self.register_buffer('size',torch.bincount(groups).float()[None,:,None])
        self.a = nn.Sequential(conv(7,16),conv(16,16))
        self.b = nn.Sequential(conv(16,24,2),conv(24,24))
        self.c = nn.Sequential(conv(24,32,2),conv(32,32))
        self.d = nn.Sequential(conv(32,48,2),conv(48,48),conv(48,48,dilation=3),conv(48,48,dilation=6))
        self.u = nn.Sequential(conv(80,32),conv(32,32))
        self.v = nn.Sequential(conv(56,24),conv(24,24))
        self.w = nn.Sequential(conv(40,16),conv(16,16),nn.Conv2d(16,2,1))

    def analyse(self,x):
        return torch.stft(x,960,HOP,window=self.window,return_complex=True)

    def pool(self,x):
        empty = x.new_zeros((len(x),96,x.shape[2]))
        return empty.index_add_(1,self.bands,x)/self.size

    def descriptors(self,z):
        power = z.abs().square()
        total = self.pool(power)
        magnitude = (total+1e-12).sqrt()
        log = torch.log1p(100*magnitude/magnitude.mean((1,2),keepdim=True).clamp_min(.01))
        # A repeated tone at bin k advances k*pi/2 radians each hop.
        prev = F.pad(z[:,:,:-1],(1,0))
        cross = z*prev.conj()*self.phase
        norm = (total*F.pad(total[:,:,:-1],(1,0))).sqrt().clamp_min(1e-7)
        coherence = self.pool(cross)/norm
        tonal = self.pool(z.abs())/magnitude
        pos = torch.linspace(-1,1,96,device=z.device)[None,:,None].expand_as(log)
        return torch.stack((log/5,log-log.mean(-1,keepdim=True),log-log.mean(1,keepdim=True),
                            coherence.real,coherence.imag,tonal,pos),1).contiguous(memory_format=torch.channels_last)

    def partition(self,z):
        def up(x,skip):
            return torch.cat([F.interpolate(x,size=skip.shape[2:]),skip],1)
        a = self.a(self.descriptors(z))
        b = self.b(a)
        c = self.c(b)
        u = self.u(up(self.d(c),c))
        v = self.v(up(u,b))
        mask = self.w(up(v,a)).permute(0,2,3,1).contiguous()
        disk = torch.view_as_complex(mask)/(1+mask.square().sum(-1)).sqrt()
        return .5+.5*disk

    def forward(self,z):
        return z*self.partition(z).index_select(1,self.bands)

    def wave(self,x):
        y = self(self.analyse(x))
        return torch.istft(y,960,HOP,window=self.window,length=x.shape[-1])


def pair_data(root):
    meta = read(root/'cases.json')
    if meta['parent']!=TRAIN or digest(root/'cases.json')!=PIN['train']:
        raise ValueError('fit only verified training subset')
    def source(k):
        path = root/(k+'.pcm')
        if digest(path)!=meta[k]:
            raise ValueError('corrupt training source')
        x = np.fromfile(path,'<i2').reshape(-1,CLIP,2).astype('f')/32768
        if np.any(np.count_nonzero(x,axis=2)>1):
            raise ValueError('expected one grip')
        return torch.from_numpy(x.sum(2))
    effect,voice = source('clean')[::2],source('mixed')[1::2]
    return effect,voice


def batch(pool,size):
    effect,voice = pool
    i = torch.randint(len(effect),(size,))
    j = torch.randint(len(voice),(size,))
    # Intervene on source identity independently. Keep original pairs too.
    j = torch.where(torch.rand(size)<.25,i,j)
    def shift(w):
        amount = torch.randint(-6000,6001,(size,1))
        ix = torch.arange(CLIP)+amount
        return torch.where((ix>=0)&(ix<CLIP),w.gather(1,ix.clamp(0,CLIP-1)),0.)
    a,b = shift(effect[i]),shift(voice[j])
    # Preserve dynamic range, vary relative levels and polarity.
    for v in (a,b):
        v *= torch.exp(torch.rand(size,1)*1.4-.7)*torch.sign(torch.randn(size,1))
    scale = .94/torch.maximum((a+b).abs().amax(1,keepdim=True),b.abs().amax(1,keepdim=True)).clamp_min(.94)
    return torch.cat(((a+b)*scale,b*scale)),a*scale


def objective(net,x,effect):
    z = net.analyse(x)
    clean = net.analyse(effect)
    mix,control = net(z).chunk(2)
    speech = z.chunk(2)[1]
    def norm(x):
        return x.abs().square().mean((1,2),keepdim=True).sqrt().clamp_min(.012)
    def compressed(x):
        return x/(x.abs()+.01).sqrt()
    def distance(a,b,scale):
        return (compressed(a/scale)-compressed(b/scale)).abs().mean()
    # Complex response to adding only the effect, including initially
    # inverted source assignments. Separate targets for the speech controls.
    scale = norm(clean)
    delta = paired_recovery_contrast(mix,control,'signed-v1')
    return (distance(mix,clean,scale)+.7*distance(delta,clean,scale)
            +.4*distance(speech-control,speech,norm(speech))
            +.25*compressed(control/norm(speech)).abs().mean())


def feasible(net,z,target):
    energy = net.pool(z.abs().square())
    ratio = net.pool(target*z.conj())/energy.clamp_min(1e-15)
    offset = ratio-.5
    return .5+.5*offset/offset.abs().clamp_min(.5)


def intervention(net,x,effect):
    """Directly supervise the attainable complex assignment per TF group.

    Each source contributes one distribution of sampled cells per clip.
    This prevents the majority of speech-only bins drowning the concurrent
    effect. No query labels or independent source waveforms at inference.
    """
    z = net.analyse(x)
    mix,control = z.chunk(2)
    y = net.analyse(effect)
    estimate,negative = net.partition(z).chunk(2)
    truth = feasible(net,mix,y)
    def expectation(err,source):
        mass = net.pool(source.abs().square()).sqrt()
        norm = mass.sum((1,2),keepdim=True).clamp_min(1e-8)
        return (err*mass/norm).sum((1,2)).mean()
    def deviation(pred,target):
        # Cross-entropy on the projected in-phase share prevents vanishing
        # gradients for a strongly misassigned component near zero.
        real = F.binary_cross_entropy(pred.real.clamp(1e-6,1-1e-6),target.real,reduction='none')
        return real+(pred.imag-target.imag).abs()
    local = deviation(estimate,truth)
    signed = paired_recovery_contrast(mix*estimate.index_select(1,net.bands),
                                      control*negative.index_select(1,net.bands),'signed-v1')
    delta = net.pool((signed-y).abs()).mean((1,2))
    scale = net.pool(y.abs()+control.abs()).mean((1,2)).clamp_min(.01)
    return (expectation(local,y)+expectation(local,control)
            +expectation(deviation(negative,torch.zeros_like(negative)),control)
            +(delta/scale).mean())


def fit(work,steps=600,resume=None,correct=False):
    import time
    torch.manual_seed(SEED)
    net = Separator().to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(net.parameters(),lr=.002)
    pool = pair_data(work/'train')
    start = 0
    if resume:
        state = torch.load(resume,map_location='cpu',weights_only=True)
        if state['source']!=digest(work/'train/cases.json'):
            raise ValueError('resume data changed')
        net.load_state_dict(state['net'])
        opt.load_state_dict(state['opt'])
        torch.set_rng_state(state['rng'])
        start = state['step']
    if correct and (not resume or start<100):
        raise ValueError('correction requires a saved base checkpoint')
    t = time.monotonic()
    for step in range(start+1,steps+1):
        opt.zero_grad(set_to_none=True)
        loss = (intervention if correct else objective)(net,*batch(pool,3))
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(),5.,error_if_nonfinite=True)
        opt.step()
        if step%100==0 or step==steps or step==20:
            prefix = 'assignment' if correct else 'step'
            filename = work/f'{prefix}-{step:04d}.pt'
            tmp = filename.with_suffix('.tmp')
            torch.save(dict(net=net.state_dict(),opt=opt.state_dict(),rng=torch.get_rng_state(),
                            step=step,correct=correct,source=digest(work/'train/cases.json')),tmp)
            tmp.replace(filename)
        if step in (1,5,20) or step%50==0:
            print(step,round(loss.item(),5),round(time.monotonic()-t,2),flush=True)


@torch.no_grad()
def infer(net, mixed):
    # Each waveform is independent, no pairing and no case or level metadata.
    x = mixed.transpose(1,2).reshape(-1,CLIP)
    y = torch.zeros_like(x)
    active = x.abs().amax(1)>0
    if active.any():
        y[active] = torch.cat([net.wave(v) for v in x[active].split(4)])
    return y.reshape(-1,2,CLIP).transpose(1,2)


def trace(root,out,tag,mixed,clean,y):
    observed = field(root/'observed.ev')
    ref = bounded(field(root/'clean.ev'),observed)[::2]
    predicted = bounded(field(out/(tag+'.ev')),observed)
    result = []
    for i,c in enumerate(read(root/'cases.json')['cases']):
        j = 2*i
        target = clean[j]
        speech = mixed[j+1]
        est = y[j]-y[j+1]
        level = ref[i]
        v = predicted[j]
        contrast = (v-predicted[j+1]).clamp_min(0)
        def rel(a,b):
            return float(a.norm()/b.norm()) if b.norm()>1e-8 else None
        def cosine(a,b):
            return float(F.cosine_similarity(a.flatten(),b.flatten(),dim=0)) if b.norm()>1e-8 else None
        result.append(dict(index=i,quiet=c['level']==.1,dialogue=c['dialogue_active'],
            speech_only_residual=rel(y[j+1],speech),
            effect_projection=float((est*target).sum()/target.square().sum()) if target.norm()>1e-8 else None,
            wave_error=rel(y[j]-target,target),field_error=rel(v-level,level),
            field_cosine=cosine(v,level),rise_cosine=cosine(contrast[...,1],level[...,1]),
            raw_rise_cosine=cosine((observed[j]-observed[j+1]).clamp_min(0)[...,1],level[...,1]),
            control_field=rel(predicted[j+1],observed[j+1])))
    return result


def score(work,ck,name):
    root = work/name
    out = work/(ck.stem+'-'+name)
    meta = read(root/'cases.json')
    if name in PIN and digest(root/'cases.json')!=PIN[name]:
        raise ValueError('panel identity changed')
    if name=='reserved' and digest(ck)!=read(work/'selection.json')['checkpoint']:
        raise ValueError('reserved checkpoint changed')
    verify_render_identity(root,required=True)
    state = torch.load(ck,weights_only=True,map_location='cpu')
    if state['source']!=digest(work/'train/cases.json'):
        raise ValueError('training changed')
    net = Separator().to(memory_format=torch.channels_last)
    net.load_state_dict(state['net'])
    net.eval()
    def wave(key):
        path = root/(key+'.pcm')
        if digest(path)!=meta[key]:
            raise ValueError('altered waveform')
        return torch.from_numpy(np.fromfile(path,'<i2').reshape(-1,CLIP,2).astype('f')/32768)
    mixed = wave('mixed')
    y = infer(net,mixed)
    out.mkdir(exist_ok=True)
    tag = 'candidate'
    summary = score_wave(root,out,tag,y.numpy())
    candidate = read(out/(tag+'.json'))
    comp = compare(read(root/'v2.json'),candidate)
    report = dict(checkpoint=digest(ck),step=state['step'],comparison=comp,
                  planned=len(meta['cases']),planned_quiet=sum(c['level']==.1 for c in meta['cases']),
                  oracle=summarize(read(root/'oracle.json')),evaluation=candidate,
                  trace=trace(root,out,tag,mixed,wave('clean'),y))
    atomic(out/'report.json',report)
    print(name,ck.name,summary['all'],summary['quiet'],flush=True)
    return report


def select(work,files):
    def rank(r):
        comp = r['comparison']
        a,b = comp['candidate']['all'],comp['candidate']['quiet']
        return (comp['credible_learnability'],a['strict']+b['strict'],a['relaxed']+b['relaxed'],
                min(12,a['attenuation_db']),-r['step'])
    rows = []
    for ck in files:
        path = work/(ck.stem+'-dev')/'report.json'
        report = read(path)
        if not report:
            report = score(work,ck,'dev')
        if report['checkpoint']!=digest(ck) or report['evaluation']['cases']!=digest(work/'dev/cases.json'):
            raise ValueError('development results changed')
        rows.append(report)
    best = files[max(range(len(rows)),key=lambda i:rank(rows[i]))]
    score(work,best,'train')
    original = work/'hb-corrected-training/cases.json'
    if digest(original)!=TRAIN:
        raise ValueError('training parent changed')
    blocked = identity(read(original)['cases'])
    sel = dict(file=best.name,checkpoint=digest(best),blocked=sorted(blocked),
               ranked={ck.name:rank(r) for ck,r in zip(files,rows)})
    if (work/'selection.json').exists():
        raise ValueError('checkpoint already frozen')
    atomic(work/'selection.json',sel)
    print('frozen',best.name,sel['checkpoint'])


@torch.no_grad()
def availability(work):
    """Clean-informed development check for the constrained complex disk.
    Least squares per local group projected to the same feasible disk.
    Not an inference path or a strict-score upper bound.
    """
    root = work/'dev'
    out = work/'available'
    out.mkdir(exist_ok=True)
    verify_render_identity(root,required=True)
    net = Separator()
    def spectra(key):
        x = torch.from_numpy(np.fromfile(root/(key+'.pcm'),'<i2').reshape(-1,CLIP,2).astype('f')/32768)
        return net.analyse(x.transpose(1,2).reshape(-1,CLIP))
    x, target = spectra('mixed'), spectra('clean')
    disk = feasible(net,x,target)
    y = torch.istft(x*disk.index_select(1,net.bands),960,HOP,window=net.window,length=CLIP)
    summary = score_wave(root,out,'clean-informed',y.reshape(-1,2,CLIP).transpose(1,2).numpy())
    print('privileged feasibility only',summary,flush=True)


def main():
    torch.set_num_threads(2)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('work',type=Path)
    cmd = p.add_subparsers(dest='action',required=True)
    cmd.add_parser('prepare')
    cmd.add_parser('availability')
    t = cmd.add_parser('fit')
    t.add_argument('--steps',type=int,default=600)
    t.add_argument('--resume',type=Path)
    t.add_argument('--correct',action='store_true')
    d = cmd.add_parser('diagnose')
    d.add_argument('panel',choices=('train','dev'))
    d.add_argument('file',type=Path)
    cmd.add_parser('select').add_argument('files',nargs='+',type=Path)
    cmd.add_parser('reserved').add_argument('src',type=Path)
    a = p.parse_args()
    w = a.work
    if a.action=='prepare':
        prepare(w/'hb-corrected-training',w)
    elif a.action=='availability':
        availability(w)
    elif a.action=='fit':
        fit(w,a.steps,a.resume,a.correct)
    elif a.action=='diagnose':
        score(w,a.file,a.panel)
    elif a.action=='select':
        select(w,a.files)
    else:
        prepare(a.src,w,reserved=True)
        score(w,w/read(w/'selection.json')['file'],'reserved')


if __name__=='__main__':
    main()
