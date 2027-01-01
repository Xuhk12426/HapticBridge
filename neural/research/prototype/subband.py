"""Research-only causal frequency U-Net. Input [batch, frames, stereo, bins]."""
import torch
from torch import nn
from torch.nn import functional as F


class CausalDilatedResidual(nn.Module):
    """Depthwise-separable gated residual block with explicit past cache."""

    def __init__(self, width, dilation):
        super().__init__()
        self.dilation = dilation
        self.depthwise = nn.Conv2d(
            width, width, (3, 3), dilation=(dilation, 1),
            padding=(0, 1), groups=width)
        self.gate = nn.Conv2d(width, 2 * width, 1)

    def forward(self, x, cache=None):
        history = 2 * self.dilation
        if cache is None:
            cache = x.new_zeros(x.shape[0], x.shape[1], history, x.shape[3])
        if cache.shape != (x.shape[0], x.shape[1], history, x.shape[3]):
            raise ValueError('Invalid causal dilated cache shape')
        joined = torch.cat((cache, x), dim=2)
        value, gate = self.gate(self.depthwise(joined)).chunk(2, dim=1)
        y = x + torch.tanh(value) * torch.sigmoid(gate)
        return y, joined[:, :, -history:].clone()


def pack_frequency_features(features, layout):
    """Convert [B,T,6,F] stereo complex planes to Conv2d layout."""
    if features.ndim != 4 or features.shape[2] != 6:
        raise ValueError('Expected six stereo real/imaginary/magnitude planes')
    b, t, _, bins = features.shape
    if layout == 'ordered':
        return features.transpose(1, 2)
    if layout == 'packed':
        if bins % 4:
            raise ValueError('Packed frequency layout requires four equal chunks')
        return features.reshape(b, t, 24, bins // 4).transpose(1, 2)
    raise ValueError('Unknown frequency layout')


class Head(nn.Module):
    def __init__(self, width, roles, phase, recurrent=False, signed=False,
                 multiscale=False, frequency_layout='packed'):
        super().__init__()
        if recurrent and multiscale:
            raise ValueError('Recurrent summary and dilated temporal stack are separate comparisons')
        self.summary = nn.GRU(2*32, width, batch_first=True) if recurrent else None
        self.bias = nn.Linear(width, 1) if recurrent else None
        self.roles = roles
        self.phase = phase
        self.signed = signed
        self.multiscale = multiscale
        self.frequency_layout = frequency_layout
        self.frequency_chunks = 4 if frequency_layout == 'packed' else 1
        if frequency_layout not in ('packed', 'ordered'):
            raise ValueError('Unknown frequency layout')
        self.entry = nn.Sequential(
            nn.Conv2d(6 * self.frequency_chunks, width, (1, 3), padding=(0, 1)), nn.SiLU())
        self.down = nn.ModuleList(nn.Conv2d(width, width, (1, 4), (1, 2), (0, 1))
                                  for _ in range(2))
        self.temporal = nn.Conv2d(width, width, (5, 3), padding=(0, 1))
        self.dilated = nn.ModuleList(
            CausalDilatedResidual(width, dilation)
            for dilation in (1, 2, 4, 8, 16, 32)) if multiscale else None
        self.multiscale_fuse = nn.Conv2d(3 * width, width, 1) if multiscale else None
        self.up = nn.ModuleList(nn.Conv2d(width*2, width, (1, 3), padding=(0, 1))
                                for _ in range(2))
        # Six input feature planes are packed into 24 channels, reducing the
        # working frequency axis by four. The head expands fourfold here.
        self.out = nn.Conv2d(
            width, 2 * self.frequency_chunks * roles * (1 + int(phase) + int(signed)), 1)

    def forward(self, z, state=None, return_mask=False):
        b, t, _, bins = z.shape
        scaled = z[..., :-1] * (128 / (bins-1))
        memory = None
        if self.summary is not None:
            state, memory = state if state is not None else (None, None)
            pooled = scaled.abs().reshape(b,t,64,-1).mean(-1).log1p()
            summary_features, memory = self.summary(pooled, memory)
        planes = torch.cat([scaled.real.asinh(), scaled.imag.asinh(),
                            scaled.abs().log1p()], 2)
        x = self.entry(pack_frequency_features(planes, self.frequency_layout))
        skips = []
        for layer in self.down:
            skips.append(x)
            x = F.silu(layer(x))
        if self.multiscale:
            if state is None:
                short_state, dilated_state = None, (None,) * len(self.dilated)
            else:
                short_state, dilated_state = state
            if short_state is None:
                short_state = x.new_zeros(b, x.size(1), 4, x.size(3))
            short_context = torch.cat([short_state, x], 2)
            x = x + F.silu(self.temporal(short_context))
            short_cache = short_context[:, :, -4:].clone()
            scale_features = []
            next_dilated_state = []
            for i, block in enumerate(self.dilated):
                x, cache = block(x, dilated_state[i])
                next_dilated_state.append(cache)
                if i in (1, 3, 5):
                    scale_features.append(x)
            x = x + F.silu(self.multiscale_fuse(torch.cat(scale_features, dim=1)))
            next_state = (short_cache, tuple(next_dilated_state))
        else:
            cache_state = state
            if cache_state is None:
                cache_state = x.new_zeros(b, x.size(1), 4, x.size(3))
            context = torch.cat([cache_state, x], 2)
            x = x + F.silu(self.temporal(context))
            cache = context[:, :, -4:].clone()
            next_state = (cache, memory) if self.summary is not None else cache
        for layer, skip in zip(self.up, reversed(skips)):
            x = F.interpolate(x, scale_factor=(1, 2), mode='nearest')
            x = F.silu(layer(torch.cat([x, skip], 1)))
        channels = 1 + int(self.phase) + int(self.signed)
        raw = self.out(x).transpose(1, 2).reshape(b, t, channels, self.roles, 2, bins-1)
        real = raw[:,:,0]
        if self.summary is not None:
            real = real + self.bias(summary_features)[..., None, None]
        mask = real.sigmoid() if self.roles == 1 else real.softmax(2)
        pos = 1
        if self.signed:
            correction = raw[:,:,pos].tanh() * (.5 / (2 ** .5))
            if self.roles > 1:
                correction = correction - correction.mean(2, keepdim=True)
            mask = mask + correction
            pos += 1
        if self.phase:
            imag = (.5 / (2 ** .5) if self.signed else .5) * raw[:,:,pos].tanh()
            if self.roles > 1:
                imag = imag - imag.mean(2, keepdim=True)
            edge = torch.ones(bins-1, device=z.device, dtype=z.real.dtype)
            edge[0] = 0
            mask = torch.complex(mask, imag*edge)
        # Nyquist is real. Use the adjacent real weight without phase rotation.
        mask = torch.cat([mask, mask[..., -1:].real], -1)
        output = z.unsqueeze(2) * mask
        if return_mask:
            return output, next_state, mask
        return output, next_state


class Separator(nn.Module):
    def __init__(self, width=16, direct=False, phase=True, recurrent=False,
                 signed=False, multiscale=False, frequency_layout='packed'):
        super().__init__()
        self.dialogue = Head(width, 3 if direct else 1, phase, recurrent, signed,
                             multiscale, frequency_layout)
        self.music = None if direct else Head(width, 1, phase, recurrent, signed,
                                              multiscale, frequency_layout)

    def forward(self, z, states=None):
        a, b = states if states is not None else (None, None)
        first, a = self.dialogue(z, a)
        if self.music is None:
            return first, (a, None)
        dx = first[:,:,0]
        residual = z-dx
        second, b = self.music(residual, b)
        mx = second[:,:,0]
        return torch.stack([dx, mx, residual-mx], 2), (a, b)
