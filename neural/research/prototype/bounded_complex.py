"""Research-only signed complex comparator; no training or deployment claim."""
import math

import torch
from torch import nn
from torch.nn import functional as F

from causal_separator import Direct, FREQ


def bounded_split(spectrum, masks, real, imag, rho):
    """Synthesize DX/MX correction and exact FX residual.

    real: [...,2 roles,2 channels,FREQ]; imag: same, FREQ-2 interior bins.
    Corrections multiply observed X; zero X remains zero, no division.
    Each complex correction has modulus <= rho. Imaginary endpoints omitted.
    """
    if not math.isfinite(rho) or not 0 <= rho <= 1:
        raise ValueError("rho must be finite and in [0,1]")
    correction = torch.complex(real.tanh(), F.pad(imag.tanh(), (1, 1)))
    split = spectrum.unsqueeze(2) * (masks[:, :, :2] + (rho / math.sqrt(2)) * correction)
    dx, mx = split.unbind(dim=2)
    fx = spectrum - dx - mx
    return torch.stack((dx, mx, fx), dim=2)


class BoundedComplex(Direct):
    """Same joint stereo recurrent state as Direct, extra signed residual head."""
    def __init__(self, hidden=16, rho=0.5):
        super().__init__(hidden)
        if not math.isfinite(rho) or not 0 <= rho <= 1:
            raise ValueError("rho must be finite and in [0,1]")
        self.rho = rho
        self.real = nn.Linear(hidden, 4 * FREQ)
        self.imag = nn.Linear(hidden, 4 * (FREQ-2))

    def forward(self, spectrum, state=None):
        # Reuse exact baseline layer dimensions and common feature transform.
        from causal_separator import _features
        x = torch.tanh(self.head.project(_features(spectrum)))
        x, state = self.head.rnn(x, state)
        shape = (*x.shape[:2], 2, 2)
        masks = torch.softmax(self.head.logits(x).reshape(*x.shape[:2], 3, 2, FREQ), dim=2)
        return bounded_split(spectrum, masks,
                             self.real(x).reshape(*shape, FREQ),
                             self.imag(x).reshape(*shape, FREQ-2),
                             self.rho), state
