"""Private exact one-epoch mmap cache for the existing TRAIN scene generator.

This operational cache preserves the full original decode/mastering pipeline.
No audio acquisition, alternative resampling, crop mastering or test decode.
"""
from __future__ import annotations
import hashlib,json,os,re,shutil,stat,sys
from dataclasses import asdict
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
import data
from train import atomic_json,config_digest,sha

SCHEMA='litecass_exact_original_epoch_cache_v1'
DATA_SHA='8f81a2f66d642dc252961951a181e326f37b9ee05c5e3b86e693bc190d44eaa4'
MAX_SCENES=60
DISK_RESERVE_BYTES=3*1024**3
STEMS=('speech','music','sfx')


def regular(path,directory=False):
    p=Path(path);m=p.lstat()
    if stat.S_ISLNK(m.st_mode) or getattr(m,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0) or not (stat.S_ISDIR(m.st_mode) if directory else stat.S_ISREG(m.st_mode)):
        raise ValueError(f'unsafe cache path: {p}')
    return m


def signature(path):
    m=regular(path)
    return (m.st_size,m.st_mtime_ns,m.st_ctime_ns,m.st_ino,m.st_dev)


def array_hash(array):
    h=hashlib.sha256()
    # Inputs are original contiguous full arrays or strided frame slices.
    # Hash in C order without materializing a full-scene duplicate.
    for row in array.reshape((-1,array.shape[-1])):
        h.update(memoryview(np.ascontiguousarray(row)).cast('B'))
    return h.hexdigest()


def scene_nbytes():
    return data.SCENE_SAMPLES*8*4


class EpochCacheSession:
    """Exclusive owned cache directory; only known prior epoch entries are pruned."""
    def __init__(self,root,owner):
        self.root=Path(root);self.owner=owner;self.lock=None;self.epoch_dir=None

    def __enter__(self):
        # Native cache must be private D: storage, not OneDrive, junctions,
        # symlinks, reparse paths or a redirected parent.
        if os.name=='nt':
            self.root=self.root.absolute()
            if self.root.drive.upper()!='D:' or any(part.casefold().startswith('onedrive') for part in self.root.parts):
                raise ValueError('cache root must be native private D: outside OneDrive')
            for ancestor in (self.root,*self.root.parents):
                if ancestor.exists():regular(ancestor,True)
        if self.root.exists():regular(self.root,True)
        else:self.root.mkdir(mode=0o700,parents=True,exist_ok=False)
        marker=self.root/'owner.json'
        if marker.exists():
            regular(marker)
            if json.loads(marker.read_text())!=self.owner:raise ValueError('cache root belongs to another exact experiment')
        else:
            if any(self.root.iterdir()):raise ValueError('new cache root must be empty')
            atomic_json(marker,self.owner)
        self.lock=self.root/'active.lock'
        with self.lock.open('x',encoding='ascii') as f:f.write(str(os.getpid()))
        self.lock.chmod(0o600)
        return self

    def __exit__(self,*args):
        # Only the exclusive lock we just acquired; never delete another path.
        if self.lock is not None:self.lock.unlink()
        self.lock=None

    def clear_owned_epochs(self):
        if self.lock is None:raise ValueError('cache cleanup requires exclusive owned session')
        for p in self.root.iterdir():
            if p.name in ('owner.json','active.lock'):continue
            if not re.fullmatch(r'epoch-[0-9]{4}',p.name):raise ValueError('unexpected owned-root entry')
            regular(p,True)
            entries=list(p.iterdir())
            for f in entries:
                if not re.fullmatch(r'[0-9]{6}\.(raw|json|raw\.partial|partial)',f.name):raise ValueError('unknown cache file; refuse deletion')
                regular(f)
            for f in entries:f.unlink()
            p.rmdir()

    def prepare(self,epoch,allow_prune):
        if type(epoch) is not int or epoch<0 or self.lock is None:raise ValueError('invalid cache epoch/session')
        dest=self.root/f'epoch-{epoch:04d}'
        for p in self.root.iterdir():
            if p.name in ('owner.json','active.lock'):continue
            if not re.fullmatch(r'epoch-[0-9]{4}',p.name):raise ValueError('unexpected owned-root entry')
            regular(p,True);previous=int(p.name.split('-')[1])
            if previous>epoch:raise ValueError('future cache epoch exists; refuse rollback overwrite')
            if previous<epoch:
                if not allow_prune:raise ValueError('prior epoch cleanup requires verified next-epoch checkpoint')
                # Strictly whitelist generated scene files; never recursive deletion.
                entries=list(p.iterdir())
                for f in entries:
                    if not re.fullmatch(r'[0-9]{6}\.(raw|json|raw\.partial|partial)',f.name):raise ValueError('unknown prior epoch file; refuse deletion')
                    regular(f)
                for f in entries:f.unlink()
                p.rmdir()
        if dest.exists():regular(dest,True)
        else:dest.mkdir(mode=0o700,exist_ok=False)
        for f in dest.iterdir():
            if not re.fullmatch(r'[0-9]{6}\.(raw|json)',f.name):raise ValueError('unexpected/incomplete active cache; preserve for review')
            regular(f)
        self.epoch_dir=dest
        return dest


class ExactEpochTrain:
    """Original TRAIN dataset gate retained; immutable exact scene slices on disk."""
    def __init__(self,original,session,epoch,allow_prune):
        if original.split!='train' or len(original.scenes)!=MAX_SCENES or sys.byteorder!='little':raise ValueError('only exact approved TRAIN split and little-endian runtime')
        self.original=original;self.session=session;self.dir=session.prepare(epoch,allow_prune);self.epoch=epoch
        self.scenes=original.scenes;self.gate_receipt=original.gate_receipt;self.master_seed=original.master_seed
        self.verified={};self.hits=0;self.misses=0;self.peak=0
        self.max_bytes=MAX_SCENES*scene_nbytes()
        already=len(list(self.dir.glob('*.raw')))*scene_nbytes()
        if already>self.max_bytes or shutil.disk_usage(self.dir).free<self.max_bytes-already+DISK_RESERVE_BYTES:
            raise ValueError('insufficient private disk for one bounded epoch plus reserve')

    def __len__(self):return len(self.original)

    def set_epoch(self,epoch):
        if epoch!=self.epoch:raise ValueError('one exact epoch cache cannot cross original epoch boundary')
        self.original.set_epoch(epoch)

    @property
    def scene_cache_stats(self):
        # Disk cache counters, explicitly not persistent RAM.
        return {'hits':self.hits,'misses':self.misses,'evictions':0,'current_bytes':len(list(self.dir.glob('*.raw')))*scene_nbytes(),'peak_bytes':self.peak,'capacity_bytes':self.max_bytes}

    def key(self,scene):
        paths={k:data._local_file(self.original.root,v['path'],may_be_missing=True) for k,v in scene['files'].items()}
        present={k:p.exists() for k,p in paths.items()}
        if any(not present[k] for k in STEMS):raise ValueError('mandatory source disappeared')
        used=[*STEMS]+(['mixture'] if present['mixture'] else [])+(['sfx_fg','sfx_bg'] if present['sfx_fg'] and present['sfx_bg'] else [])
        sig={k:signature(paths[k]) for k in used}
        key={'schema':SCHEMA,'data_code_sha256':DATA_SHA,'cache_code_sha256':sha(Path(__file__)),'split':'train','scene':scene['scene'],'source_files':scene['files'],'present':present,'audited_files':used,'epoch':self.epoch,'seed':self.master_seed,'spatial_params':[asdict(x) for x in data.spatial_params('train',scene['scene'],self.epoch,self.master_seed)],'role_gate_sha256':config_digest(self.gate_receipt),'runtime':{'numpy':np.__version__,'soundfile':sf.__version__,'libsndfile':sf.__libsndfile_version__},'dtype':'<f4','mix_shape':[2,data.SCENE_SAMPLES],'stems_shape':[3,2,data.SCENE_SAMPLES]}
        return key,paths,sig

    def create(self,scene,key,paths,sig,raw,meta):
        if len(list(self.dir.glob('*.raw')))>=MAX_SCENES or shutil.disk_usage(self.dir).free<scene_nbytes()+DISK_RESERVE_BYTES+65536:raise ValueError('bounded epoch cache disk capacity exhausted')
        # Original full source decode does exact SHA/PCM24 and optional align audits.
        mono,alignment=data.decode_scene(self.original.root,scene)
        mix,stems,mastering=data.make_stereo(mono,data.spatial_params('train',scene['scene'],self.epoch,self.master_seed))
        del mono
        for arr,shape in ((mix,tuple(key['mix_shape'])),(stems,tuple(key['stems_shape']))):
            if arr.dtype!=np.float32 or arr.shape!=shape or not arr.flags.c_contiguous or not np.isfinite(arr).all():raise ValueError('original full-scene output shape/dtype/contiguity differs')
        if {k:signature(paths[k]) for k in sig}!=sig:raise ValueError('source changed during original full decode')
        crop_hashes=[]
        for start in data.segment_starts('train',scene['scene'],self.epoch,self.master_seed):
            end=start+data.SEGMENT_SAMPLES
            crop_hashes.append({'mix':array_hash(mix[:,start:end]),'stems':array_hash(stems[:,:,start:end])})
        partial=raw.with_suffix('.raw.partial')
        h=hashlib.sha256()
        with partial.open('xb') as f:
            for arr in (mix,stems):
                view=memoryview(arr).cast('B');h.update(view);f.write(view)
            f.flush();os.fsync(f.fileno())
        partial.chmod(0o600)
        if partial.stat().st_size!=scene_nbytes() or sha(partial)!=h.hexdigest():raise ValueError('atomic original scene cache write verification failed')
        if raw.exists() or meta.exists():raise ValueError('unexpected cache destination already exists')
        os.replace(partial,raw)
        record={'key':key,'key_sha256':config_digest(key),'raw_sha256':h.hexdigest(),'raw_bytes':scene_nbytes(),'crop_hashes':crop_hashes,'alignment':alignment,'original_mastering':mastering}
        atomic_json(meta,record)
        del mix,stems
        return record

    def validate_entry(self,key,paths,sig,raw,meta):
        regular(raw);regular(meta)
        record=json.loads(meta.read_text())
        if record.get('key')!=key or record.get('key_sha256')!=config_digest(key) or record.get('raw_bytes')!=scene_nbytes() or raw.stat().st_size!=scene_nbytes() or len(record.get('crop_hashes',[]))!=data.SEGMENTS_PER_SCENE or any(set(x)!={'mix','stems'} or any(not re.fullmatch('[a-f0-9]{64}',v) for v in x.values()) for x in record['crop_hashes']):
            raise ValueError('stale or malformed epoch cache')
        for k in sig:data.verify_hash(key['source_files'][k],paths[k])
        if {k:signature(paths[k]) for k in sig}!=sig or sha(raw)!=record.get('raw_sha256'):
            raise ValueError('source or cache integrity failure')
        return record

    def __getitem__(self,index):
        if not 0<=index<len(self):raise IndexError(index)
        i,j=divmod(int(index),data.SEGMENTS_PER_SCENE);scene=self.scenes[i]
        sid=scene['scene']
        if not re.fullmatch('[0-9]{6}',sid):raise ValueError('invalid scene identifier')
        key,paths,sig=self.key(scene);raw=self.dir/(sid+'.raw');meta=self.dir/(sid+'.json')
        if sid in self.verified:
            oldkey,oldsig,rawsig,metasig,record=self.verified[sid]
            if key!=oldkey or sig!=oldsig or signature(raw)!=rawsig or signature(meta)!=metasig:raise ValueError('source/cache modified within active invocation')
            self.hits+=1
        else:
            if raw.exists()!=meta.exists():raise ValueError('incomplete cache entry; preserve for review')
            if not raw.exists():
                record=self.create(scene,key,paths,sig,raw,meta);self.misses+=1
            else:
                record=self.validate_entry(key,paths,sig,raw,meta);self.hits+=1
            self.verified[sid]=(key,sig,signature(raw),signature(meta),record)
            self.peak=max(self.peak,len(list(self.dir.glob('*.raw')))*scene_nbytes())
            if self.peak>self.max_bytes:raise ValueError('cache exceeded one-epoch footprint')
        start=data.segment_starts('train',sid,self.epoch,self.master_seed)[j];end=start+data.SEGMENT_SAMPLES
        mapping=np.memmap(raw,dtype='<f4',mode='r',shape=(8,data.SCENE_SAMPLES))
        try:
            mix=mapping[:2,start:end].copy()
            stems=mapping[2:,start:end].copy().reshape(3,2,data.SEGMENT_SAMPLES)
        finally:mapping._mmap.close()
        hashes=record['crop_hashes'][j]
        if array_hash(mix)!=hashes['mix'] or array_hash(stems)!=hashes['stems']:raise ValueError('exact cached crop integrity failure')
        return torch.from_numpy(mix),torch.from_numpy(stems)
