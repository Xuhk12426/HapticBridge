"""Resumable, versioned latent cache storage shared by decoder/encoder probes.
No silent overwrite of an unrecorded partial or mismatched feature mode.
"""
import hashlib
import numpy as np
from local_guard import atomic,digest,read

def row_hash(a):return hashlib.sha256(a.tobytes()).hexdigest()

class LatentWriter:
    def __init__(self,folder,identity,shape,with_scales):
        self.folder=folder;self.identity=identity;self.shape=tuple(shape);self.with_scales=with_scales
        folder.mkdir(exist_ok=True,parents=True)
        self.progress=folder/'progress.json';self.final=folder/'latent.npy';self.partial=folder/'latent.partial.npy'
        self.scale_final=folder/'scales.npy';self.scale_partial=folder/'scales.partial.npy'
        self.a=self.s=None
        info=read(folder/'complete.json')
        if info is not None:
            if info['identity']!=identity or info['count']!=shape[0] or info['sha256']!=digest(self.final):
                raise ValueError('complete latent identity changed')
            if with_scales and info.get('scales_sha256')!=digest(self.scale_final):
                raise ValueError('complete scale identity changed')
            self.position=shape[0];self.done=True;return
        self.done=False
        status=read(self.progress)
        if status is not None:
            if status['identity']!=identity:raise ValueError('partial latent identity changed')
            self.hashes=status['hashes'];self.scale_hashes=status.get('scale_hashes',[])
            self.position=len(self.hashes)
            if self.position>shape[0] or (with_scales and len(self.scale_hashes)!=self.position):
                raise ValueError('invalid latent progress length')
            # Recover an interruption between final rename and completion
            # record, but never accept a final file containing unverified rows.
            if self.final.exists() and self.position!=shape[0]:raise ValueError('unverified final latent')
            self.a=np.load(self.final if self.final.exists() else self.partial,mmap_mode='r+',allow_pickle=False)
            if self.a.shape!=self.shape or self.a.dtype!=np.float16:raise ValueError('invalid partial latent layout')
            if with_scales:
                if self.scale_final.exists() and self.position!=shape[0]:raise ValueError('unverified final scales')
                self.s=np.load(self.scale_final if self.scale_final.exists() else self.scale_partial,mmap_mode='r+',allow_pickle=False)
                if self.s.shape!=(shape[0],2) or self.s.dtype!=np.float32:raise ValueError('invalid partial scales')
            for i,h in enumerate(self.hashes):
                if row_hash(self.a[i])!=h or (with_scales and row_hash(self.s[i])!=self.scale_hashes[i]):
                    raise ValueError('latent progress row changed')
        else:
            if any(p.exists() for p in (self.final,self.partial,self.scale_final,self.scale_partial)):
                raise ValueError('unrecorded latent file; refusing to overwrite')
            self.position=0;self.hashes=[];self.scale_hashes=[]
            self.a=np.lib.format.open_memmap(self.partial,mode='w+',dtype=np.float16,shape=self.shape)
            if with_scales:self.s=np.lib.format.open_memmap(self.scale_partial,mode='w+',dtype=np.float32,shape=(shape[0],2))
            self.save_progress()
        if self.position==shape[0]:self.finish()

    def save_progress(self):
        r=dict(identity=self.identity,hashes=self.hashes)
        if self.with_scales:r['scale_hashes']=self.scale_hashes
        atomic(self.progress,r)

    def append(self,start,data,scales=None):
        if self.done:raise ValueError('latent cache already complete')
        data=np.asarray(data,dtype=np.float16)
        if start!=self.position or data.shape[1:]!=self.shape[1:] or not len(data) or start+len(data)>self.shape[0] or not np.isfinite(data).all():
            raise ValueError('invalid latent append')
        if self.with_scales:
            scales=np.asarray(scales,dtype=np.float32)
            if scales.shape!=(len(data),2) or not np.isfinite(scales).all() or np.any(scales<0):
                raise ValueError('invalid mixture normalization scales')
        end=start+len(data);self.a[start:end]=data;self.a.flush()
        self.hashes.extend(row_hash(v) for v in data)
        if self.with_scales:
            self.s[start:end]=scales;self.s.flush();self.scale_hashes.extend(row_hash(v) for v in scales)
        self.position=end;self.save_progress()

    def finish(self):
        if self.done:return
        if self.position!=self.shape[0]:raise ValueError('latent cache incomplete')
        self.a.flush();self.a=None
        if self.with_scales:self.s.flush();self.s=None
        if self.partial.exists():self.partial.replace(self.final)
        if self.with_scales and self.scale_partial.exists():self.scale_partial.replace(self.scale_final)
        r=dict(identity=self.identity,sha256=digest(self.final),count=self.shape[0])
        if self.with_scales:r['scales_sha256']=digest(self.scale_final)
        atomic(self.folder/'complete.json',r);self.done=True

class ScaledView:
    """Read-only lazy scale-adjusted hidden-feature diagnostic.
    Only input-derived mixture normalization is used, never clean references.
    """
    def __init__(self,values,scales):
        self.values=values;self.scales=scales
        self.shape=values.shape
    def __len__(self):return len(self.values)
    def __getitem__(self,index):
        a=np.array(self.values[index],dtype=np.float32)
        s=np.asarray(self.scales[index],dtype=np.float32)
        a[...,:96]*=s[...,0][...,None,None,None] if s.ndim>1 else s[0]
        a[...,96:]*=s[...,1][...,None,None,None] if s.ndim>1 else s[1]
        return a
