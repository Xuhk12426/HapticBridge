"""Prepare an exact next TRAIN batch reference for a validated pinned CPU checkpoint.

No model construction, inference, optimizer updates, DEV/test decode, or data retrieval.
The dataset gate inspects all required role-file hashes without decoding held test.
"""
from __future__ import annotations
import argparse, hashlib, json, os, sys
from pathlib import Path

from gpu_migration import (sha, read_checkpoint, validate_cpu_source, verify_base_code,
                           batch_identity, compare_cloud_batch, verify_cloud_batch_receipt,
                           np, sf, torch)
from data import PaperDNrDataset
from train import atomic_json

GPU_MIGRATION_SHA = '303530ea97b585c7fa5da49b129ae1ba8f96a8a4de369751d85d2da0e1d5c5f1'


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('root-flac','manifest','netflix-metadata','hf-metadata','review-evidence',
                 'source-checkpoint','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--source-sha256',required=True)
    p.add_argument('--expected-cursor',type=int,required=True)
    return p.parse_args()


def main():
    args = arguments()
    os.umask(0o077)
    if args.output.exists():
        raise ValueError('new private output directory required')
    if sys.byteorder != 'little' or sha(Path(__file__).with_name('gpu_migration.py')) != GPU_MIGRATION_SHA:
        raise ValueError('unsupported encoding or reviewed batch-identity code changed')
    code = verify_base_code()
    old = read_checkpoint(args.source_checkpoint,args.source_sha256)
    cfg = validate_cpu_source(old,args.source_sha256)
    if old['cursor'] != args.expected_cursor:
        raise ValueError('validated source cursor differs from explicit authorization')
    if (torch.version.cuda is not None or str(torch.__version__) != cfg['versions']['torch']
        or np.__version__ != cfg['versions']['numpy'] or sf.__version__ != cfg['versions']['soundfile']):
        raise ValueError('exact original CPU/stereo preprocessing runtime required')
    for name,digest in cfg['input_pins'].items():
        if sha(getattr(args,name)) != digest:
            raise ValueError(f'source input pin mismatch: {name}')
    torch.set_num_threads(cfg['threads'])
    torch.set_num_interop_threads(1)
    # Only training instantiated, as the prior exact source configuration requires.
    train = PaperDNrDataset(args.root_flac,args.manifest,args.netflix_metadata,
                            args.hf_metadata,args.review_evidence,split='train',epoch=0,
                            master_seed=cfg['seed'],scene_cache_bytes=cfg['scene_cache_mib']*1024*1024)
    if train.gate_receipt != cfg['role_gate'] or len(train) != cfg['train_segments_per_epoch']:
        raise ValueError('source data gate or training segment count differs')
    mix,stems,identity = batch_identity(train,cfg,old['cursor'])
    if len(identity['source_segments']) != 2 or any(not v['path'].startswith('flac/train/')
        for s in identity['source_segments'] for v in s['source_role_files'].values()):
        raise ValueError('only same exact B2 training source roles are permitted')
    if mix.dtype != torch.float32 or stems.dtype != torch.float32:
        raise ValueError('source tensor precision changed')
    arrays = {'mix':mix.contiguous().numpy(),'stems':stems.contiguous().numpy()}
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False)
    npz = args.output/'next-batch.private.npz'
    partial = args.output/'next-batch.partial.npz'
    with partial.open('xb') as f:
        np.savez_compressed(f,**arrays)
        f.flush()
        os.fsync(f.fileno())
    partial.chmod(0o600)
    os.replace(partial,npz)
    # Explicit roundtrip even though the comparison's bit-exact fast path can skip decoding the NPZ.
    with np.load(npz,allow_pickle=False) as z:
        if set(z.files) != set(arrays):
            raise ValueError('unexpected private tensor archive entries')
        for name,x in arrays.items():
            y=z[name]
            if (y.shape != x.shape or y.dtype != np.float32 or not np.isfinite(y).all()
                or hashlib.sha256(y.tobytes()).hexdigest() != identity[name+'_sha256']
                or not np.array_equal(y,x)):
                raise ValueError(f'private tensor archive roundtrip mismatch: {name}')
    receipt = {
        'scope':'only exact next two training segments decoded and transformed; no model, inference, optimizer or held test decode',
        'checkpoint_sha256':args.source_sha256,'cursor':old['cursor'],
        'input_pins':cfg['input_pins'],'code_pins':code,
        'identity':{k:v for k,v in identity.items() if k!='source_segments'},
        'source_segments':identity['source_segments'],
        'tensor_reference_npz_sha256':sha(npz),
        'tensor_reference_shapes':{k:list(x.shape) for k,x in arrays.items()},
        'dtypes':'float32','encoding':'contiguous native little-endian FP32 raw bytes SHA256',
        'runtime':{'torch':str(torch.__version__),'numpy':np.__version__,'soundfile':sf.__version__},
        'gpu_migration_code_sha256':GPU_MIGRATION_SHA,
        'reference_generator_sha256':sha(Path(__file__)),
    }
    p=args.output/'next-batch.private.json'
    atomic_json(p,receipt)
    digest=sha(p)
    verify_cloud_batch_receipt(p,digest,args.source_sha256,old,identity)
    proof=compare_cloud_batch(p,digest,npz,receipt['tensor_reference_npz_sha256'],
                             args.source_sha256,old,mix,stems,identity)
    if proof.get('pass') is not True or proof.get('exact') is not True or sha(args.source_checkpoint)!=args.source_sha256:
        raise ValueError('reference consumer or immutable source checkpoint failed verification')
    print(json.dumps({'reference_json':str(p),'reference_json_sha256':digest,
        'reference_npz':str(npz),'reference_npz_sha256':receipt['tensor_reference_npz_sha256'],
        'source_cursor':old['cursor'],'identity':receipt['identity'],
        'consumer_exact_roundtrip':True,'test_sealed':True},indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
