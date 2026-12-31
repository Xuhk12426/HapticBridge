"""Research-only causal frequency U-Net. Input [batch, frames, stereo, bins]."""
import torch
from torch import nn
from torch.nn import functional as F


class Head(nn.Module):
    def __init__(self, width, roles, phase, recurrent=False, signed=False):
        super().__init__()
        self.summary = nn.GRU(2*32, width, batch_first=True) if recurrent else None
        self.bias = nn.Linear(width, 1) if recurrent else None
        self.roles = roles
        self.phase = phase
        self.signed = signed
        self.entry = nn.Sequential(nn.Conv2d(24, width, (1, 3), padding=(0, 1)), nn.SiLU())
        self.down = nn.ModuleList(nn.Conv2d(width, width, (1, 4), (1, 2), (0, 1))
                                  for _ in range(2))
        self.temporal = nn.Conv2d(width, width, (5, 3), padding=(0, 1))
        self.up = nn.ModuleList(nn.Conv2d(width*2, width, (1, 3), padding=(0, 1))
                                for _ in range(2))
        # Six input feature planes are packed into 24 channels, reducing the
        # working frequency axis by four. The head expands fourfold here.
        self.out = nn.Conv2d(width, 8*roles*(1 + int(phase) + int(signed)), 1)

    def forward(self, z, state):
        b, t, _, bins = z.shape
        scaled = z[..., :-1] * (128 / (bins-1))
        if self.summary is not None:
            state, memory = state if state is not None else (None, None)
            pooled = scaled.abs().reshape(b,t,64,-1).mean(-1).log1p()
            features, memory = self.summary(pooled, memory)
        x = torch.cat([scaled.real.asinh(), scaled.imag.asinh(),
                       scaled.abs().log1p()], 2)
        x = self.entry(x.reshape(b, t, 24, -1).transpose(1, 2))
        skips = []
        for layer in self.down:
            skips.append(x)
            x = F.silu(layer(x))
        if state is None:
            state = x.new_zeros(b, x.size(1), 4, x.size(3))
        context = torch.cat([state, x], 2)
        x = x + F.silu(self.temporal(context))
        for layer, skip in zip(self.up, reversed(skips)):
            x = F.interpolate(x, scale_factor=(1, 2), mode='nearest')
            x = F.silu(layer(torch.cat([x, skip], 1)))
        channels = 1 + int(self.phase) + int(self.signed)
        raw = self.out(x).transpose(1, 2).reshape(b, t, channels, self.roles, 2, bins-1)
        real = raw[:,:,0]
        if self.summary is not None:
            real = real + self.bias(features)[..., None, None]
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
        cache = context[:,:,-4:].clone()
        return z.unsqueeze(2)*mask, ((cache, memory) if self.summary is not None else cache)


class Separator(nn.Module):
    def __init__(self, width=16, direct=False, phase=True, recurrent=False, signed=False):
        super().__init__()
        self.dialogue = Head(width, 3 if direct else 1, phase, recurrent, signed)
        self.music = None if direct else Head(width, 1, phase, recurrent, signed)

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
