"""Offline, train-only 12-pair fit diagnostic. No teacher labels or live path.

Use 'freeze' once, then 'fit' and 'replay'. Inference receives one grip's
mixture features and production observations, never the target or control.
"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from scipy.signal import butter, resample_poly, sosfilt
from torch import nn
from torch.nn import functional as F

from evaluate import envelope
from final_mixture_eval import assess, strength
from local_guard import atomic, digest, read
from mix import HOP, RATE, pcm
from mixed import bands, side_state
from semantic_render import PROFILE, run
from semantic_train import FRAMES
from teacher_basic_fit import bounds as bound
from teacher_learning_gate import summarize

EVIDENCE = Path(__file__).resolve().parent / 'evidence'
PIN = 'dbf291fd7262c360f8794843024974c00c005e90ea7d6769c9d13326c2d0cf22'
CASE_PIN = '0a3d76506dad287e7dc10743bf51cde5318891061dc9b44bd180b42285d37aa1'
SEED = 1061
CLIP = HOP * FRAMES
EFFECTS = """dsbarexp.wav powerhum.ogg mstep114.ogg dsmetal.wav bldfall.ogg
fs_gravel7.ogg dsdorcls.wav richet1.ogg fs_wood3.ogg dshoof.wav con-move.ogg
stonegate_open_21.ogg""".split()
SPEECH = """col011a.ogg col012a.ogg col013a.ogg col015a.ogg col016a.ogg
col017a.ogg col019a.ogg col020a.ogg 10min.ogg 10to1.ogg 1min.ogg 20min.ogg""".split()
MUSIC = ['Beeper.mp3', 'bg_music_happy.ogg', 'Mysterious.mp3']


def reviewed():
    payload = gzip.decompress((EVIDENCE / 'teacher/corpus.jsonl.gz').read_bytes())
    if hashlib.sha256(payload).hexdigest() != PIN:
        raise ValueError('teacher corpus changed')
    return {r['sha256']: r for r in map(json.loads, payload.splitlines())
            if r['split'] == 'train' and r['eligible'] and not r['reasons']
            and not r.get('ambiguous_isolated') and r['confidence'] >= .8
            and r['credit'] and r['license']
            and (r['label'] != 'music' or r['license'] == 'CC0-1.0')}


def sources():
    rows = reviewed().values()
    for names in zip(EFFECTS, SPEECH, MUSIC * 4):
        result = []
        for name, role in zip(names, ('physical', 'dialogue', 'music')):
            row, = [r for r in rows if r['label'] == role and Path(r['path']).name == name]
            result.append(row)
        yield result


def crop(root, row, length, rng):
    # teacher_restore_corpus.py writes digest-named files. Also support the
    # original reviewed directory layout. Verify either before decoding.
    path = root/row['path']
    if not path.exists():
        path = root/(row['sha256'] + path.suffix)
    if digest(path) != row['sha256']:
        raise ValueError('source identity changed: ' + row['path'])
    audio, rate = sf.read(path, dtype='float32', always_2d=True)
    n = math.ceil(length * rate / RATE)
    pieces = []
    for offset in rng.integers(max(1, len(audio) - n + 1), size=4):
        a = audio[offset:offset+n]
        pieces.append(a[:, np.argmax((a*a).mean(0))])
    x = resample_poly(max(pieces, key=lambda v: np.mean(v*v)), RATE, rate)
    return np.pad(x, (0, max(0, length-len(x))))[:length]


def mixtures(root, out):
    rng = np.random.default_rng(SEED)
    mixed, clean, cases = [], [], []
    for i, rows in enumerate(sources()):
        level = .1 if i % 2 else .5
        common = i % 4 < 2
        start = int(rng.integers(4800, 17281))
        fx, dx, mx = [crop(root, r, n, rng)
                      for r, n in zip(rows, (14400, CLIP, CLIP))]
        if common:
            sos = butter(4, [250, 2500], btype='bandpass', fs=RATE, output='sos')
            fx, dx, mx = [sosfilt(sos, x).astype('f') for x in (fx, dx, mx)]
        if min(np.std(x) for x in (fx, dx, mx)) < 1e-6:
            raise ValueError('silent source')
        f = np.zeros(CLIP, np.float32)
        f[start:start+len(fx)] = strength(fx, .08*level)
        b = strength(dx, .045) + strength(mx, .045)
        gain = min(1., .94 / max(abs(x).max() for x in (f+b, f, b)))
        mixed.extend([pcm((f+b)*gain), pcm(b*gain)])
        clean.extend([pcm(f*gain), np.zeros(CLIP, '<i2')])
        effect, speech, music = (r['sha256'] for r in rows)
        cases.append(dict(effect=effect, speech=speech, music=music, side=0,
                          band='common' if common else 'varied', level=level, onset_sample=start))
    for name, waves in [('mixed', mixed), ('clean', clean)]:
        np.stack([waves, np.zeros_like(waves)], -1).tofile(out/(name+'.pcm'))
    return dict(cases=cases, manifest=PIN, seed=SEED, mixed=digest(out/'mixed.pcm'),
                clean=digest(out/'clean.pcm'))


def prior():
    return json.loads(gzip.decompress((EVIDENCE/'curriculum/fit12-cases.json.gz').read_bytes()))


def freeze(root, out, original):
    out.mkdir(parents=True, exist_ok=False)
    if original:
        report = prior()
        allowed = reviewed()
        for case in report['cases']:
            for name in ('effect', 'speech', 'music'):
                if case[name] and case[name] not in allowed:
                    raise ValueError('unreviewed source')
        for name in ('mixed', 'clean'):
            path = root/(name+'.pcm')
            if digest(path) != report[name]:
                raise ValueError('original fixture changed')
            (out/path.name).write_bytes(path.read_bytes())
    else:
        report = mixtures(root, out)
    atomic(out/'cases.json', report)
    if not original and digest(out/'cases.json') != CASE_PIN:
        raise ValueError('source decode or mixture differs from the pinned panel')
    for name, ref, ev in [('clean', 'clean-reference', 'clean'), ('mixed', 'v2', 'observed')]:
        run('semantic-reference', out/(name+'.pcm'), out/(ref+'.raw'), PROFILE)
        run('semantic-observe', out/(name+'.pcm'), out/(ev+'.ev'), PROFILE)
    run('semantic-render', out/'clean.ev', out/'observed.ev', out/'oracle.raw', PROFILE)
    atomic(out/'fixture.json', identity(out))
    for tag in ('v2', 'oracle'):
        score = assess(out, out/(tag+'.raw'))
        atomic(out/(tag+'.json'), score)
        print(tag, summarize(score), flush=True)


def features(wave, mode):
    """Nonoverlapping 5 ms blocks. No dataset, pair or batch normalization."""
    x = wave.reshape(len(wave), FRAMES, HOP)
    if mode == 'wave':
        return x / (x.square().mean(-1, keepdim=True) + 1e-8).sqrt()
    z = torch.fft.rfft(x, norm='ortho')
    mag = torch.log1p(1000*z.abs())
    if mode == 'magnitude':
        x = mag
    elif mode == 'complex':
        x = torch.view_as_real(z.sgn()*mag).flatten(-2)
    else:
        raise ValueError(mode)
    return x / (x.square().mean(-1, keepdim=True) + 1e-8).sqrt()


# Root amplitudes use sqrt(100 * level). Limit the residual head to
# frames where the base predicts a peak above 0.000049 in native units.
SUPPORT = .07


class Physical(nn.Module):
    """Local ±10 ms context. Regress signed root amplitudes before clipping."""
    def __init__(self, dim):
        super().__init__()
        self.frame = nn.Sequential(nn.Linear(dim, 128), nn.SiLU())
        self.context = nn.Sequential(nn.Linear(5*128, 256), nn.SiLU(),
                                     nn.Linear(256, 256), nn.SiLU(), nn.Linear(256, 36))

        self.detail = None

    def forward(self, x):
        h = F.pad(self.frame(x), (0, 0, 2, 2))
        q = self.context(h.unfold(1, 5, 1).flatten(2))
        if self.detail is not None:
            peak = q.amax(-1, keepdim=True)
            q = q + self.detail(x) / 5
            q = q * (peak > SUPPORT)
        return q


class Sine(nn.Module):
    def forward(self, x):
        return (x*6).sin()


def detail_head(dim):
    return nn.Sequential(nn.Linear(dim, 512), Sine(), nn.Linear(512, 36))


def fit_detail(net, x, t):
    # Put small residuals in a useful numerical range for optimization,
    # then undo this in forward(). Support uses predictions only.
    with torch.no_grad():
        q = net(x)
        peak = q.amax(-1, keepdim=True)
        active = peak.squeeze(-1) > SUPPORT
        w = (t * 100).sqrt()
        inv_peak = w.amax((1, 2), keepdim=True).clamp_min(1e-6).reciprocal()
        weight = inv_peak.expand(-1, FRAMES, -1)[active]
        inp = x[active]
    if not len(inp):
        raise ValueError('no predicted physical activity')
    target = (w-q)[active]*5
    head = detail_head(x.shape[-1])
    optimize(head, lambda: ((head(inp) - target) * weight).square().mean(), 320, .0007, .000005)
    net.detail = head


def physical_loss(q, target):
    # Include inactive frames. Compute each case's level and rise relative
    # squared error independently so weak attacks still influence training.
    root = (target * 100).sqrt()
    def energy(v):
        return v.reshape(len(v), FRAMES, 2, 18).square().sum((1, 3))
    return (energy(q - root) / energy(root).clamp_min(1e-6)).mean()


def decode(q, obs):
    return bound(q.relu().square() / 100, obs)


def data(root, mode):
    wave = np.fromfile(root/'mixed.pcm', '<i2').reshape(-1, CLIP, 2)
    obs = np.fromfile(root/'observed.ev', '<f8').reshape(len(wave), FRAMES, 128)
    clean = np.fromfile(root/'clean.ev', '<f8').reshape(obs.shape)
    o = torch.from_numpy(side_state(obs, 0))
    t = bound(torch.from_numpy(side_state(clean[::2], 0)), o[::2])
    x = features(torch.from_numpy(wave[..., 0].astype('f') / 32768), mode)
    return x, o, t


def relative(p, t):
    return ((p - t).flatten(1).norm(dim=1) / t.flatten(1).norm(dim=1).clamp_min(1e-9))


@torch.no_grad()
def render(root, out, tag, pred, target):
    ev = np.fromfile(root/'observed.ev', '<f8').reshape(len(pred), FRAMES, 128)
    b = bands(ev)
    b[..., 0], b[..., 2] = np.split(pred.numpy(), 2, -1)
    b[..., 6] = b[..., 2]
    path, raw = out/(tag+'.ev'), out/(tag+'.raw')
    ev.tofile(path)
    run('semantic-render', path, root/'observed.ev', raw, PROFILE)
    score = assess(root, raw)
    atomic(out/(tag+'.json'), score)
    def positive(path):
        env = envelope(path, len(pred)*FRAMES).reshape(len(pred), FRAMES, 2)
        return torch.from_numpy(env[::2, :, 0])
    # Measure positive waveform envelope fit separately. Neither this
    # diagnostic nor training modifies the paired controls used by assess().
    oracle = positive(root/'oracle.raw')
    # If the oracle is digitally silent, report absolute RMS in PCM units.
    def rms(x):
        return x.square().mean(1).sqrt()
    norm = rms(oracle)
    error = rms(positive(raw) - oracle) / torch.where(norm > 0, norm, 1.)
    path.unlink()
    raw.unlink()
    return dict(paired=summarize(score), output=score['output'],
                envelope_error=error.tolist(), field_error=relative(pred[::2], target).tolist(),
                control_ratio=(pred[1::2].flatten(1).norm(dim=1) /
                               target.flatten(1).norm(dim=1).clamp_min(1e-9)).tolist())


def optimize(net, fn, steps, lr, floor):
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps, eta_min=floor)
    for _ in range(steps):
        loss = fn()
        if not torch.isfinite(loss):
            raise ValueError('nonfinite training loss')
        opt.zero_grad()
        loss.backward()
        opt.step()
        schedule.step()


def physical_ready(metrics):
    return all(len(metrics[key]) == 12 and all(0 <= v <= .1 for v in metrics[key])
               for key in ('field_error', 'envelope_error'))


def identity(root):
    # Do not accept arbitrary PCM or an unverified source list as exact data.
    case_id = digest(root/'cases.json')
    report = read(root/'cases.json')
    if case_id != CASE_PIN and report != prior():
        raise ValueError('unknown training fixture')
    for name in ('clean', 'mixed'):
        if digest(root/(name+'.pcm')) != report[name]:
            raise ValueError('fixture changed')
    files = ['cases.json', 'observed.ev', 'clean.ev', 'clean-reference.raw', 'v2.raw', 'oracle.raw']
    return {name: digest(root/name) for name in files}


def save(out, stage, net, mode, panel, metrics, gate=None):
    path = out/(stage+'.pt')
    state = dict(model=net.state_dict(), mode=mode, panel=panel, stage=stage,
                 gate=None if gate is None else gate.state_dict(), output=metrics['output'])
    torch.save(state, path.with_suffix('.new'))
    path.with_suffix('.new').replace(path)
    metrics['checkpoint'] = digest(path)
    print(stage, metrics['paired'], 'max field error', max(metrics['field_error']),
          'max envelope error', max(metrics['envelope_error']), flush=True)


@torch.no_grad()
def predict(net, x, o, gate=None):
    pred = decode(net(x), o)
    if gate is not None:
        pred = pred * gate(pooled(x, pred)).sigmoid().reshape(-1, 1, 1)
    return pred


def replay(root, checkpoint, out, check_polarity=False):
    state = torch.load(checkpoint, map_location='cpu', weights_only=True)
    if identity(root) != state['panel']:
        raise ValueError('checkpoint panel mismatch')
    x, o, t = data(root, state['mode'])
    net = Physical(x.shape[-1])
    if 'detail.0.weight' in state['model']:
        net.detail = detail_head(x.shape[-1])
    net.load_state_dict(state['model'])
    gate = None
    if state['gate'] is not None:
        gate = suppression(x.shape[-1])
        gate.load_state_dict(state['gate'])
    out.mkdir(parents=True, exist_ok=False)
    original = predict(net, x, o, gate)
    result = render(root, out, 'replay', original, t)
    if result['output'] != state['output']:
        raise ValueError('rendered PCM digest differs')
    print(result['output'], result['paired'])
    if check_polarity:
        # Same scene under simultaneous polarity inversion. Prove observer
        # invariance first, so we can retain the original fixture and scorer.
        for src, ev in [('mixed', 'observed'), ('clean', 'clean')]:
            wave = np.fromfile(root/(src+'.pcm'), '<i2').reshape(-1, CLIP, 2)
            if (wave == -32768).any():
                raise ValueError('cannot invert saturated PCM16')
            flipped = -wave
            flipped.tofile(out/'inverted.pcm')
            run('semantic-observe', out/'inverted.pcm', out/'inverted.ev', PROFILE)
            if not np.array_equal(np.fromfile(out/'inverted.ev', '<f8'),
                                  np.fromfile(root/(ev+'.ev'), '<f8')):
                raise ValueError('polarity changed the observed evidence')
            if src == 'mixed':
                x = features(torch.from_numpy(flipped[..., 0].astype('f') / 32768), state['mode'])
            (out/'inverted.ev').unlink()
            (out/'inverted.pcm').unlink()
        reversed_sign = predict(net, x, o, gate)
        inverted = render(root, out, 'polarity', reversed_sign, t)
        print('polarity', inverted['paired'])
        # Post hoc symmetry experiment. Identical selection for every clip,
        # including controls. This can increase nuisance response.
        positive = symmetric(original, reversed_sign)
        negative = symmetric(reversed_sign, original)
        if not torch.equal(positive, negative):
            raise ValueError('sign dependence after symmetrization')
        for tag, pred in [('symmetric', positive), ('symmetric-inverted', negative)]:
            print(tag, render(root, out, tag, pred, t)['paired'])


def symmetric(a, b):
    """Prefer the orientation with more predicted physical energy, per clip."""
    power_a, power_b = (v.square().sum((1, 2), keepdim=True) for v in (a, b))
    return torch.where(power_a > power_b, a,
                       torch.where(power_b > power_a, b, (a+b)/2))


def pooled(x, pred):
    # Pool signed features where the frozen detector found evidence. This
    # offline gate sees a single clip. There is no pair or position input.
    weight = pred[..., :18].norm(dim=-1, keepdim=True)
    return F.layer_norm((x * weight).sum(1), (x.shape[-1],))


def suppression(dim):
    return nn.Sequential(nn.Linear(dim, 128), nn.SiLU(), nn.Linear(128, 1))


def fit_gate(x, pred, t):
    inputs = pooled(x, pred)
    labels = torch.zeros(len(x))
    labels[::2] = 1.
    gate = suppression(x.shape[-1])

    def loss():
        logits = gate(inputs).flatten()
        p = pred * logits.sigmoid()[:, None, None]
        # Scale the frozen detector uniformly across an entire clip.
        retention = relative(p[::2], t).square().mean()
        control = (p[1::2].square().sum((1, 2)) / t.square().sum((1, 2)).clamp_min(1e-12)).mean()
        return F.binary_cross_entropy_with_logits(logits, labels) + retention + control

    optimize(gate, loss, 300, .01, .0005)
    return gate


def fit(root, out, mode, base_only):
    torch.manual_seed(SEED)
    panel = identity(root)
    if panel != read(root/'fixture.json'):
        raise ValueError('observer or reference outputs changed')
    x, o, t = data(root, mode)
    out.mkdir(parents=True, exist_ok=False)
    net = Physical(x.shape[-1])
    report = dict(mode=mode, seed=SEED, panel=panel, train_pairs=len(t),
                  production_qualified=False, stages={})

    def measure(stage, gate=None):
        metrics = render(root, out, stage, predict(net, x, o, gate), t)
        save(out, stage, net, mode, panel, metrics, gate)
        report['stages'][stage] = metrics
        atomic(out/'train.json', report)
        return metrics

    optimize(net, lambda: physical_loss(net(x[::2]), t), 400, .002, .0001)
    measure('base')
    if base_only:
        return
    fit_detail(net, x[::2], t)
    metrics = measure('physical')
    if not physical_ready(metrics):
        print('Physical recovery failed. Skipping suppression.')
        return
    gate = fit_gate(x, predict(net, x, o), t)
    measure('paired', gate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('sources')
    build = sub.add_parser('freeze')
    build.add_argument('root', type=Path)
    build.add_argument('out', type=Path)
    build.add_argument('--original', action='store_true', help='use existing exact fit12 PCM')
    train = sub.add_parser('fit')
    train.add_argument('root', type=Path)
    train.add_argument('out', type=Path)
    train.add_argument('--mode', choices=('magnitude', 'complex', 'wave'), default='complex')
    train.add_argument('--base-only', action='store_true')
    verify = sub.add_parser('replay')
    verify.add_argument('root', type=Path)
    verify.add_argument('checkpoint', type=Path)
    verify.add_argument('out', type=Path)
    verify.add_argument('--check-polarity', action='store_true')
    args = parser.parse_args()
    torch.set_num_threads(2)
    if args.action == 'sources':
        for r in {r['sha256']: r for group in sources() for r in group}.values():
            print(json.dumps(r, sort_keys=True))
    elif args.action == 'freeze':
        freeze(args.root, args.out, args.original)
    elif args.action == 'fit':
        fit(args.root, args.out, args.mode, args.base_only)
    else:
        replay(args.root, args.checkpoint, args.out, args.check_polarity)


if __name__ == '__main__':
    main()
