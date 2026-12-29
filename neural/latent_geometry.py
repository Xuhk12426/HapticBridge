"""Exact coordinate registration for the pinned HTDemucs decoder hooks.

This is research-only. Registration describes *nominal* convolutional
receptive-field centers, not sample-accurate semantic localization. The
frequency branch has native STFT hop 1024 and FFT 4096; interpolation cannot
manufacture 5 ms temporal information. Keep legacy outputs replayable.
"""
from dataclasses import dataclass, asdict
import math
import torch

@dataclass(frozen=True)
class DecoderGeometry:
    sample_rate:int=44100
    nfft:int=4096
    hop:int=1024
    frequency_kernel:int=8
    frequency_stride:int=4
    frequency_crop:int=2
    temporal_kernel:int=8
    temporal_stride:int=4
    temporal_crop:int=2

    @classmethod
    def from_model(cls,model):
        f,t=model.decoder[-1],model.tdecoder[-1]
        fc,tc=f.conv_tr,t.conv_tr
        result=cls(model.samplerate,model.nfft,model.hop_length,
                   fc.kernel_size[0],fc.stride[0],f.pad,
                   tc.kernel_size[0],tc.stride[0],t.pad)
        if not f.freq or t.freq or fc.kernel_size[1]!=1 or fc.stride[1]!=1:
            raise ValueError('unexpected terminal decoder geometry')
        if fc.dilation!=(1,1) or tc.dilation!=(1,) or fc.padding!=(0,0) or tc.padding!=(0,):
            raise ValueError('unsupported decoder dilation or normalization geometry')
        if result.hop*4!=result.nfft:
            raise ValueError('unexpected HTDemucs STFT geometry')
        return result

    def dictionary(self):return asdict(self)

    @property
    def frequency_offset(self):
        return (self.frequency_kernel-1)/2-self.frequency_crop

    @property
    def temporal_offset(self):
        return (self.temporal_kernel-1)/2-self.temporal_crop

    def target_centers(self,valid,source_len,center=38400,frames=160,device=None):
        # TensorChunk.padded takes floor(delta/2), not fractional padding.
        # A centered 5 ms interval in the original 48 kHz stream.
        return ((valid-source_len)//2 +
            (torch.arange(frames,device=device,dtype=torch.float64)+.5)
            *self.sample_rate*.005 + center*self.sample_rate/48000)

    def freq_hz(self,n,device=None):
        return ((torch.arange(n,device=device,dtype=torch.float64)*self.frequency_stride
                 +self.frequency_offset)*self.sample_rate/self.nfft)

    def freq_time(self,n,device=None):
        # _spec pre-pads by 3/2 hops and removes the first two STFT frames.
        # Centered STFT frame j therefore has center j*hop + hop/2.
        return (torch.arange(n,device=device,dtype=torch.float64)+.5)*self.hop

    def temporal_time(self,n,device=None):
        return (torch.arange(n,device=device,dtype=torch.float64)*self.temporal_stride
                +self.temporal_offset)

    def validate(self,f,t,valid):
        if f.ndim!=4 or t.ndim!=3 or f.shape[:2]!=t.shape[:2]:
            raise ValueError('inconsistent terminal activation shape')
        freq_bins=(f.shape[2]-1)*self.frequency_stride+self.frequency_kernel-2*self.frequency_crop
        if freq_bins!=self.nfft//2 or f.shape[-1]!=math.ceil(valid/self.hop):
            raise ValueError('frequency activation geometry does not match forward')
        temporal_len=(t.shape[-1]-1)*self.temporal_stride+self.temporal_kernel-self.temporal_crop
        if not valid<=temporal_len<valid+self.temporal_crop+self.temporal_stride:
            raise ValueError('temporal activation geometry does not match forward')


def interpolate(a,u):
    u=u.clamp(0,a.shape[-1]-1)
    left=u.floor().long()
    frac=(u-left).to(a.dtype)
    return a[...,left]*(1-frac)+a[...,(left+1).clamp_max(a.shape[-1]-1)]*frac


def temporal_pool(a,centers,geometry):
    """Aggregate native hidden samples by their true centers in half-open
    5 ms intervals. Do not interpolate an adaptive equal-length surrogate.
    """
    times=geometry.temporal_time(a.shape[-1],a.device)
    half=geometry.sample_rate*.0025
    lo=torch.searchsorted(times,centers-half)
    hi=torch.searchsorted(times,centers+half)
    if bool((hi<=lo).any()):
        raise ValueError('empty tactile temporal interval')
    count=(hi-lo).to(a.dtype)
    # Prefix sums allow exact interval pooling in O(T+frames), including
    # fractional 44.1 kHz hop sizes and the last partial native activation.
    def mean(z):
        # Only the scored range is needed. Float64 accumulation prevents
        # subtracting a long prefix of large activations in float32.
        prefix=torch.nn.functional.pad(z.cumsum(-1,dtype=torch.float64),(1,0))
        return ((prefix[...,hi]-prefix[...,lo])/count).to(a.dtype)
    return torch.cat((mean(a),mean(a.square()).clamp_min(1e-12).sqrt()),1)


def reduce_aligned(freq,temporal,valid,source_len,centers,geometry,center=38400,frames=160):
    geometry.validate(freq,temporal,valid)
    B,C,Fr,T=freq.shape
    if C!=48:raise ValueError('unexpected terminal channel count')
    hz=geometry.freq_hz(Fr,freq.device).to(freq.dtype)
    centers=centers.to(hz)
    q=torch.tensor([1.]*4+[2.4]*14,device=hz.device,dtype=hz.dtype)
    # Deliberately retain the original Gaussian pooling widths to isolate
    # registration effects from a change in the representation.
    weight=torch.exp(-.5*((hz[None,:]-centers[:,None])/(centers[:,None]/q[:,None]).clamp_min(30)).square())
    weight/=weight.sum(1,keepdim=True).clamp_min(1e-9)
    signed=torch.einsum('kf,bcft->bckt',weight,freq)
    rms=torch.einsum('kf,bcft->bckt',weight,freq.square()).clamp_min(1e-12).sqrt()
    v=torch.cat((signed,rms),1).reshape(B,96*18,T)
    at=geometry.target_centers(valid,source_len,center,frames,freq.device)
    u=at/geometry.hop-.5
    f=interpolate(v,u).reshape(B,96,18,frames).permute(0,3,2,1)
    t=temporal_pool(temporal,at,geometry).transpose(1,2).unsqueeze(2).expand(B,frames,18,96)
    return torch.cat((f,t),-1)
