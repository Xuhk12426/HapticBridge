"""Fixed text queries through pretrained AudioSep and the real NeuralLab renderer.

Research only. Use prepare, freeze, infer. Separator scoring pending. No model or PCM in Git.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly
import torch
from torch import nn
from torch.nn import functional as F

from final_mixture_eval import assess
from local_guard import atomic, digest, read
from semantic_render import PROFILE, run
from teacher_basic_fit import CLIP, make_scenes
from teacher_fit_astra import EVIDENCE, PIN, sources
from teacher_learning_gate import summarize

UPSTREAM = '944583f18b84589dc965de3ad77525c945334252'
WEIGHTS = '9188caa202a0d31845367e4dad8bb5549eddb4ba'
TOKENIZER = 'e2da8e2f811d1448a5b465c236feacd80ffbac7b'
CODE = f'https://raw.githubusercontent.com/Audio-AGI/AudioSep/{UPSTREAM}/'
HF = 'https://huggingface.co/'
ROBERTA = HF + f'FacebookAI/roberta-base/resolve/{TOKENIZER}/'
FILES = {
    'base.py': (CODE+'models/base.py', 'a27aacd64271411f5fe08b109da721be50314340ce93aa0d12d4556339dbb896'),
    'resunet.py': (CODE+'models/resunet.py', '5583de4d980b2a0e7622d8accfcef3480151341186b44595a7787fcb48611a9b'),
    'LICENSE': (CODE+'LICENSE', 'f38c0f36eebc626636decda302388054a78c0e89af440d3936ba626e0db05ead'),
    'vocab.json': (ROBERTA+'vocab.json', '9e7f63c2d15d666b52e21d250d2e513b87c9b713cfa6987a82ed89e5e6e50655'),
    'merges.txt': (ROBERTA+'merges.txt', '1ce1664773c50f3e0cc8842619a93edc4624525b728b188a9e0be33b7726adc5'),
    'config.json': (ROBERTA+'config.json', 'ef0185e2aae6e06c5f105a285006952c340e20c7dbf43c86ec82601b13fc45e9'),
    'pytorch_model.bin': (HF+f'nielsr/audiosep-demo/resolve/{WEIGHTS}/pytorch_model.bin',
                          '37f1691fb067e2575f1ad1cfbfe44b7b3da18e52f33fcb2b0937b72952f11ba1'),
}
QUERIES = ['Sound effects of footsteps, impacts, explosions and machinery',
           'A person speaking', 'Background music']


def verify(root, download=False):
    for name, (url, sha) in FILES.items():
        path = root/name
        if download and not path.exists():
            root.mkdir(exist_ok=True, parents=True)
            tmp = root/(name+'.part')
            with urllib.request.urlopen(url, timeout=120) as response, tmp.open('wb') as f:
                while chunk := response.read(1024*1024):
                    f.write(chunk)
                    if f.tell() > 957134817:
                        raise ValueError('asset too large')
            if digest(tmp) != sha:
                raise ValueError('download mismatch: '+name)
            tmp.replace(path)
        if digest(path) != sha:
            raise ValueError('asset mismatch: '+name)


def upstream(root):
    # The upstream import "models.base" collides with neural/models.py.
    # Supply exactly that verified module while loading the unmodified U-Net.
    def module(key, path):
        spec = importlib.util.spec_from_file_location(key, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    key = 'models.base'
    if key in sys.modules:
        raise RuntimeError('unexpected module collision')
    sys.modules[key] = module(key, root/'base.py')
    try:
        return module('audiosep_resunet', root/'resunet.py').ResUNet30
    finally:
        del sys.modules[key]


@torch.no_grad()
def load(root):
    from transformers import RobertaConfig, RobertaModel, RobertaTokenizer

    verify(root)
    weights = torch.load(root/'pytorch_model.bin', weights_only=True, map_location='cpu', mmap=True)

    def sub(prefix):
        return {k[len(prefix):]: v for k, v in weights.items() if k.startswith(prefix)}

    # AudioSep CLAP_Encoder text-only path. Bypass the unused HTSAT audio
    # query encoder and Lightning training modules. No substitute weights.
    tokenizer = RobertaTokenizer(vocab_file=str(root/'vocab.json'), merges_file=str(root/'merges.txt'))
    tokens = tokenizer(QUERIES, padding='max_length', truncation=True, max_length=512, return_tensors='pt')
    text = RobertaModel(RobertaConfig.from_json_file(str(root/'config.json'))).eval()
    state = sub('query_encoder.model.text_branch.')
    position = state.pop('embeddings.position_ids')
    if not torch.equal(text.embeddings.position_ids, position):
        raise ValueError('position buffer mismatch')
    text.load_state_dict(state, strict=True, assign=True)
    projection = nn.Sequential(nn.Linear(768, 512), nn.ReLU(), nn.Linear(512, 512)).eval()
    projection.load_state_dict(sub('query_encoder.model.text_projection.'), strict=True)
    prompts = F.normalize(projection(text(**tokens).pooler_output), dim=-1)
    del text, state
    model = upstream(root)(1, 1, 512)
    model.load_state_dict(sub('ss_model.'), strict=True, assign=True)
    return model.eval().to(memory_format=torch.channels_last), prompts


def rows(data, split):
    payload = gzip.decompress((EVIDENCE/'teacher/corpus.jsonl.gz').read_bytes())
    if hashlib.sha256(payload).hexdigest() != PIN:
        raise ValueError('corpus changed')
    train = {r['sha256']: r for group in sources() for r in group}
    reserved = {r['group'] for r in train.values()}
    val = [r for r in map(json.loads, payload.splitlines())
           if r['eligible'] and not r['reasons'] and r['confidence'] >= .8
           and not r.get('ambiguous_isolated') and r['credit'] and r['license']
           and r['split'] == 'validation' and r['origin'].startswith('https://raw.githubusercontent.com/')
           and (r['label'] != 'music' or r['license'] == 'CC0-1.0')]
    if len(val) != 99 or any(r['group'] in reserved or r['sha256'] in train for r in val):
        raise ValueError('unexpected validation inventory')
    result = []
    for r in (train.values() if split == 'train' else val):
        path = data/(r['sha256'] + Path(r['path']).suffix)
        if digest(path) != r['sha256']:
            raise ValueError('corpus source changed')
        result.append(dict(r, path=str(path)))
    return result


def freeze(data, root, split):
    count, seed = (12, 861194) if split == 'train' else (24, 861195)
    x, y, cases = make_scenes(rows(data, split), count, 2, seed)
    root.mkdir(exist_ok=False, parents=True)
    x.tofile(root/'mixed.pcm')
    y.tofile(root/'clean.pcm')
    atomic(root/'cases.json', dict(seed=seed, cases=cases, split=split, manifest=PIN,
                                  mixed=digest(root/'mixed.pcm'), clean=digest(root/'clean.pcm')))
    for src, ref, ev in [('mixed', 'v2', 'observed'), ('clean', 'clean-reference', 'clean')]:
        run('semantic-reference', root/(src+'.pcm'), root/(ref+'.raw'), PROFILE)
        run('semantic-observe', root/(src+'.pcm'), root/(ev+'.ev'), PROFILE)
    run('semantic-render', root/'clean.ev', root/'observed.ev', root/'oracle.raw', PROFILE)
    for tag in ('v2', 'oracle'):
        result = assess(root, root/(tag+'.raw'))
        atomic(root/(tag+'.json'), result)
        print(split, tag, summarize(result), flush=True)


def mixed(root):
    report = read(root/'cases.json')
    if digest(root/'mixed.pcm') != report['mixed']:
        raise ValueError('changed mixture')
    wave = np.fromfile(root/'mixed.pcm', '<i2').reshape(-1, CLIP, 2)
    if wave[..., 1].any() or len(wave) != len(report['cases'])*2:
        raise ValueError('expected paired left-only panel')
    return wave[..., 0].astype('f') / 32768


def query_id(root):
    return dict(panel=digest(root/'cases.json'), queries=QUERIES, assets=FILES_HASH)


FILES_HASH = {key: sha for key, (_, sha) in FILES.items()}


@torch.no_grad()
def infer(model, prompts, root):
    # Compute each clip independently. Never present clean PCM, partner,
    # effect identity or timestamps to the separator or text encoder.
    x = mixed(root)
    meta = query_id(root)
    index = root/'queries.json'
    report = read(index, dict(**meta, outputs=[]))
    if any(report[k] != v for k, v in meta.items()):
        raise ValueError('query inputs changed')
    start = time.monotonic()
    for i, wave in enumerate(x):
        path = root/f'query-{i:03d}.npy'
        if i < len(report['outputs']):
            if digest(path) != report['outputs'][i]:
                raise ValueError('cached estimate changed')
            continue
        y = torch.from_numpy(resample_poly(wave, 2, 3))
        batch = y[None, None].expand(len(prompts), 1, -1).contiguous()
        pred = model(dict(mixture=batch, condition=prompts))['waveform'][:, 0]
        if pred.shape != (len(QUERIES), len(y)) or not torch.isfinite(pred).all():
            raise ValueError('invalid AudioSep output')
        estimates = resample_poly(pred.numpy(), 3, 2, axis=1).astype('<f4')
        np.save(path, estimates, allow_pickle=False)
        report['outputs'].append(digest(path))
        atomic(index, report)
        print(root.name, i+1, '/', len(x), round(time.monotonic()-start, 2), 'seconds', flush=True)


def main():
    torch.set_num_threads(2)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('prepare').add_argument('model', type=Path)
    panel = commands.add_parser('freeze')
    panel.add_argument('data', type=Path)
    panel.add_argument('root', type=Path)
    panel.add_argument('--split', choices=['train', 'validation'], required=True)
    query = commands.add_parser('infer')
    query.add_argument('model', type=Path)
    query.add_argument('roots', nargs='+', type=Path)
    args = parser.parse_args()
    if args.command == 'prepare':
        verify(args.model, True)
    elif args.command == 'freeze':
        freeze(args.data, args.root, args.split)
    elif args.command == 'infer':
        model, prompts = load(args.model)
        for root in args.roots:
            infer(model, prompts, root)


if __name__ == '__main__':
    main()
