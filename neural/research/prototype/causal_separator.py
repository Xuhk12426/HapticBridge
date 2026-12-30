"""Independent numerical-mechanics scaffold; NOT a trained or deployed separator.

Joint stereo, causal frame state and constant-scale PCM. No file/network/audio
output. The tiny models intentionally test arithmetic, causality and gradients,
not semantic separation quality. Do not train on synthetic diagnostic inputs.
"""
from dataclasses import dataclass

import torch
from torch import nn
from torch.nn import functional as F


RATE = 48_000
FRAME = 512
HOP = 128
FREQ = FRAME // 2 + 1
PREFIX = FRAME - HOP
# Frame j covers [j*HOP-PREFIX, j*HOP+HOP). Its newly finalized
# earliest HOP samples arrive once that frame's full input is available.
# For a sample i the latest required input index is
# (i//HOP)*HOP + FRAME - 1. This fixed upper bound includes scheduling.
MAX_LOOKAHEAD_SAMPLES = FRAME - 1


def _check_pcm(x: torch.Tensor, model: nn.Module) -> None:
    param = next(model.parameters())
    if (x.ndim != 3 or x.shape[1] != 2 or x.shape[0] < 1
            or x.dtype != param.dtype or x.device != param.device
            or x.dtype not in (torch.float32, torch.float64)):
        raise ValueError("Expected model-matched floating stereo [batch,2,samples]")
    if not bool(torch.isfinite(x).all()) or bool((x.abs() > 1).any()):
        raise ValueError("PCM must be finite and inside normalized [-1,1]")


def _features(spectrum: torch.Tensor) -> torch.Tensor:
    # Constant transform scale, deliberately not per-example normalization:
    # preserve actual input amplitude information for the trainable models.
    return torch.view_as_real(spectrum / FRAME).flatten(2)


class CausalMaskHead(nn.Module):
    def __init__(self, hidden: int, roles: int):
        super().__init__()
        self.roles = roles
        self.project = nn.Linear(4 * FREQ, hidden)
        self.rnn = nn.GRU(hidden, hidden, batch_first=True)
        self.logits = nn.Linear(hidden, roles * 2 * FREQ)

    def forward(self, spectrum, state=None):
        x = torch.tanh(self.project(_features(spectrum)))
        x, state = self.rnn(x, state)
        shape = (*x.shape[:2], self.roles, 2, FREQ)
        return self.logits(x).reshape(shape), state


class Cascade(nn.Module):
    """N1 DX vs residual; N2 music vs effects, soft complementary masks.

    Both heads receive joint stereo features and persistent causal GRU states.
    Stage2 sees the actual Stage1 residual, not clean targets. Real masks retain
    mixed phase and cannot recover arbitrary phase-cancelled same-bin sources.
    """
    def __init__(self, hidden: int = 16):
        super().__init__()
        self.dialogue = CausalMaskHead(hidden, 1)
        self.music = CausalMaskHead(hidden, 1)

    def forward(self, spectrum, states=None):
        s1, s2 = (None, None) if states is None else states
        logit1, s1 = self.dialogue(spectrum, s1)
        dx = spectrum * torch.sigmoid(logit1[:, :, 0])
        residual = spectrum - dx
        logit2, s2 = self.music(residual, s2)
        mx = residual * torch.sigmoid(logit2[:, :, 0])
        fx = residual - mx
        return torch.stack((dx, mx, fx), dim=2), (s1, s2)


class Direct(nn.Module):
    """Comparison: one joint-stereo causal head with three softmax roles."""
    def __init__(self, hidden: int = 16):
        super().__init__()
        self.head = CausalMaskHead(hidden, 3)

    def forward(self, spectrum, state=None):
        logits, state = self.head(spectrum, state)
        masks = torch.softmax(logits, dim=2)
        return spectrum.unsqueeze(2) * masks, state


def _window(x):
    return torch.hann_window(FRAME, periodic=True, device=x.device,
                             dtype=x.dtype).sqrt()


def _analyse(frames, window):
    # [B,T,2,FRAME] -> [B,T,2,FREQ]
    return torch.fft.rfft(frames * window, n=FRAME, dim=-1)


def _synthesise(spectrum, window):
    # [B,T,3,2,FREQ] -> [B,T,3,2,FRAME]
    return torch.fft.irfft(spectrum, n=FRAME, dim=-1) * window


def full_sequence(model, x):
    """Differentiable independent batched WOLA reference, no streaming object.

    Aligns to input length, not to wall-clock output availability. Padding the
    right boundary with zeros is stream flush, not future real audio access.
    Return [B,3,2,samples] in DX/MX/FX order.
    """
    _check_pcm(x, model)
    length = x.shape[-1]
    if not length:
        return x[:, None].expand(-1, 3, -1, -1)
    tail = (-length) % HOP + PREFIX
    padded = F.pad(x, (PREFIX, tail))
    frames = padded.unfold(-1, FRAME, HOP).transpose(1, 2)
    window = _window(x)
    spectrum, _ = model(_analyse(frames, window))
    weighted = _synthesise(spectrum, window)
    batch, count, roles, channels, _ = weighted.shape
    # fold reduces overlapping samples, using the exact sum of square windows
    # to compensate startup and boundary coverage rather than an assumed gain.
    span = FRAME + HOP * (count - 1)
    columns = weighted.permute(0, 2, 3, 4, 1).reshape(batch, roles * channels * FRAME, count)
    combined = F.fold(columns, (1, span), (1, FRAME), stride=(1, HOP))
    combined = combined.reshape(batch, roles, channels, span)
    den = F.fold(window.square().reshape(1, FRAME, 1).expand(1, FRAME, count),
                 (1, span), (1, FRAME), stride=(1, HOP)).reshape(span)
    out = combined[..., PREFIX:PREFIX+length] / den[PREFIX:PREFIX+length]
    return out


@dataclass(frozen=True)
class Block:
    """Aligned output, not raw playback: start is input sample index."""
    start: int
    samples: torch.Tensor  # [B,3,2,T]


class Stream:
    """Inference-only bounded persistent hop/session state.

    Output block timestamps are monotonically aligned with original audio.
    No audio output or OS I/O. Caller must buffer/route at disclosed latency.
    Process one frame at a time to mirror deterministic carried state; batched
    offline path is independently checked for numerical parity.
    """
    def __init__(self, model):
        self.model = model
        self.reset()

    def reset(self):
        self.analysis = None
        self.ola = None
        self.den = None
        self.window = None
        self.states = None
        self.frames = 0
        self.received = 0
        self.emitted = 0
        self.closed = False

    def _initialize(self, x):
        self.window = _window(x)
        self.analysis = x.new_zeros(x.shape[0], 2, PREFIX)
        self.ola = x.new_zeros(x.shape[0], 3, 2, FRAME)
        self.den = x.new_zeros(FRAME)

    def _empty(self, x):
        return Block(self.emitted, x.new_empty(x.shape[0], 3, 2, 0))

    def _accept(self, samples, limit):
        self.analysis = torch.cat((self.analysis, samples), dim=-1)
        result = []
        while self.analysis.shape[-1] >= FRAME:
            frame = self.analysis[..., :FRAME].unsqueeze(1)
            spectrum, self.states = self.model(_analyse(frame, self.window), self.states)
            weighted = _synthesise(spectrum, self.window)[:, 0]
            self.ola = self.ola + weighted
            self.den = self.den + self.window.square()
            start = self.frames * HOP - PREFIX
            end = start + HOP
            a, b = max(start, 0), min(end, limit)
            if a < b:
                if a != self.emitted:
                    raise AssertionError("Unexpected output gap or duplication")
                # Negative timeline samples are discarded before division,
                # since the very first window denominator can be zero.
                value = self.ola[..., a-start:b-start] / self.den[a-start:b-start]
                result.append(value)
                self.emitted += b-a
            self.frames += 1
            self.analysis = self.analysis[..., HOP:]
            self.ola = F.pad(self.ola[..., HOP:], (0, HOP))
            self.den = F.pad(self.den[HOP:], (0, HOP))
        # Slicing might otherwise retain the allocation for a whole input
        # chunk; compact the persistent buffer to < FRAME samples.
        self.analysis = self.analysis.clone()
        return result

    @torch.no_grad()
    def push(self, x) -> Block:
        if self.closed:
            raise ValueError("Flush is terminal; explicitly reset before reuse")
        _check_pcm(x, self.model)
        if self.analysis is None:
            self._initialize(x)
        if (x.shape[0] != self.analysis.shape[0]
                or x.device != self.analysis.device or x.dtype != self.analysis.dtype):
            raise ValueError("Batch/device/dtype identity cannot change during a stream")
        start = self.emitted
        self.received += x.shape[-1]
        parts = self._accept(x, self.received)
        return Block(start, torch.cat(parts, dim=-1)) if parts else self._empty(x)

    @torch.no_grad()
    def flush(self) -> Block:
        if self.closed or self.analysis is None:
            raise ValueError("Flush requires an initialized, open stream")
        self.closed = True
        start = self.emitted
        tail = (-self.received) % HOP + PREFIX
        parts = self._accept(self.analysis.new_zeros(self.analysis.shape[0], 2, tail), self.received)
        if self.emitted != self.received:
            raise AssertionError("Flush did not deliver exact input length")
        empty = self._empty(self.analysis).samples
        # Release all large tensor references and causal state at terminal EOF.
        self.analysis = self.ola = self.den = self.window = self.states = None
        return Block(start, torch.cat(parts, dim=-1) if parts else empty)


def pcm16_checked(stereo):
    """Numeric fixture mapping only. Reject clipping, nonfinite and out-of-range.

    A mask can cause time-domain overshoot even if spectral magnitudes are
    bounded. Do not silently clip or amplify candidate effects. In actual
    production qualification an explicit fallback policy would still be needed.
    """
    if stereo.ndim != 3 or stereo.shape[1] != 2 or not stereo.is_floating_point():
        raise ValueError("Expected floating stereo [batch,2,samples]")
    if not bool(torch.isfinite(stereo).all()):
        raise ValueError("Nonfinite candidate output")
    # Reject actual overrange rather than clipping, including +1.0 which is
    # not representable on the signed PCM16/32768 scale.
    if bool(((stereo < -1) | (stereo > 32767/32768)).any()):
        raise ValueError("Candidate PCM16 output over-range; do not route")
    return torch.round(stereo * 32768).to(torch.int16)
