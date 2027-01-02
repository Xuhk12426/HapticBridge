"""Paper-derived offline LiteCASS-K8 baseline; not author code or a causal adaptation.

Reference: Guo et al., arXiv:2609.23453v1, Fig. 2 and sections 2/3.2.
Unspecified implementation choices are explicit in README.md. No learned haptics.
"""
from __future__ import annotations
from dataclasses import dataclass
import torch
from torch import Tensor, nn
from torch.nn import functional as F

RATE = 48_000
FFT = 2_048
HOP = 512
BINS = FFT // 2 + 1
K = 8
CHANNELS = 2
SUB_BINS = (BINS - 1) // K
FOLDED_CHANNELS = CHANNELS * K
SEGMENT_FRAMES = 512
# Centered STFT gives exactly 512 frames; paper gives frames, not waveform endpoints.
SEGMENT_SAMPLES = (SEGMENT_FRAMES - 1) * HOP


def fold_subbands(magnitude: Tensor) -> Tensor:
    """[B,2,1025,T] -> [B,16,128,T], contiguous bands (channel-major)."""
    if magnitude.ndim != 4 or magnitude.shape[1:3] != (CHANNELS, BINS):
        raise ValueError("expected B x 2 x 1025 x T magnitude")
    b, _, _, t = magnitude.shape
    return magnitude[:, :, :-1, :].reshape(b, FOLDED_CHANNELS, SUB_BINS, t)


def unfold_masks(folded: Tensor) -> Tensor:
    """[B,2 stems,16,128,T] -> [B,2 stems,2,1025,T].

    Nyquist padding is zero (paper specifies padding but not mode/value).
    """
    if folded.ndim != 5 or folded.shape[1:4] != (2, FOLDED_CHANNELS, SUB_BINS):
        raise ValueError("expected B x 2 stems x 16 x 128 x T masks")
    b, _, _, _, t = folded.shape
    original = folded.reshape(b, 2, CHANNELS, BINS - 1, t)
    return F.pad(original, (0, 0, 0, 1), mode="constant", value=0.)


class DW(nn.Sequential):
    """Figure 2(d): depthwise -> BN -> ReLU -> pointwise -> BN -> ReLU."""
    def __init__(self, c: int, out: int):
        super().__init__(nn.Conv2d(c, c, 3, padding=1, groups=c), nn.BatchNorm2d(c),
                         nn.ReLU(), nn.Conv2d(c, out, 1), nn.BatchNorm2d(out), nn.ReLU())


class BP(nn.Sequential):
    """Figure 2(c): pointwise -> BN -> ReLU -> depthwise -> BN -> ReLU."""
    def __init__(self, c: int, out: int):
        super().__init__(nn.Conv2d(c, out, 1), nn.BatchNorm2d(out), nn.ReLU(),
                         nn.Conv2d(out, out, 3, padding=1, groups=out),
                         nn.BatchNorm2d(out), nn.ReLU())


def separable(c: int, out: int) -> nn.Module:
    return DW(c, out) if out > c else BP(c, out)


class OuterBlock(nn.Sequential):
    """Two separable convolution units; Enc0/1 and high-resolution Dec2/3."""
    def __init__(self, c: int, out: int):
        super().__init__(separable(c, out), separable(out, out))


class StandardBlock(nn.Sequential):
    """Figure 2(e): six operations including final BN after both ReLUs."""
    def __init__(self, c: int, out: int):
        super().__init__(nn.Conv2d(c, out, 3, padding=1), nn.ReLU(),
                         nn.Conv2d(out, out, 3, padding=1), nn.ReLU(),
                         nn.BatchNorm2d(out))


class SubbandUNet(nn.Module):
    """Identical architecture for each of the two independently parameterized U-Nets."""
    def __init__(self):
        super().__init__()
        ch = [32, 64, 64, 64, 64]
        self.enc = nn.ModuleList(
            [(OuterBlock if i < 2 else StandardBlock)(prev, out)
             for i, (prev, out) in enumerate(zip([FOLDED_CHANNELS] + ch[:-1], ch))]
        )
        self.pool = nn.AvgPool2d(2, 2)
        self.up = nn.ModuleList([nn.ConvTranspose2d(ch[i + 1], ch[i], 2, 2)
                                 for i in reversed(range(4))])
        self.dec = nn.ModuleList(
            [(OuterBlock if i < 2 else StandardBlock)(2 * ch[i], ch[i])
             for i in reversed(range(4))]
        )
        # Two independent real sigmoid masks, one for each output stem, each stereo K8.
        self.head = nn.Conv2d(ch[0], 2 * FOLDED_CHANNELS, 1)

    def forward(self, magnitude: Tensor) -> Tensor:
        z = fold_subbands(magnitude)
        if z.shape[-1] % 16:
            raise ValueError("time frame count must be divisible by 16 for four pool/upsample levels")
        skips = []
        for i, block in enumerate(self.enc):
            z = block(z)
            if i < 4:
                skips.append(z)
                z = self.pool(z)
        for up, block, skip in zip(self.up, self.dec, reversed(skips)):
            z = block(torch.cat((up(z), skip), dim=1))
        b, _, f, t = z.shape
        return unfold_masks(torch.sigmoid(self.head(z)).reshape(b, 2, FOLDED_CHANNELS, f, t))


@dataclass
class Estimates:
    speech: Tensor
    music: Tensor
    sfx: Tensor
    non_speech: Tensor

    @property
    def stems(self) -> Tensor:
        return torch.stack((self.speech, self.music, self.sfx), dim=1)


class LiteCASSK8(nn.Module):
    """Offline two-stage stereo cascade with exact complex residual input to stage 2."""
    def __init__(self):
        super().__init__()
        self.stage1 = SubbandUNet()
        self.stage2 = SubbandUNet()
        self.register_buffer("window", torch.hann_window(FFT), persistent=False)

    def stft(self, x: Tensor) -> Tensor:
        if x.ndim != 3 or x.shape[1] != CHANNELS or not x.is_floating_point():
            raise ValueError("expected real floating B x 2 x samples")
        b, c, n = x.shape
        spec = torch.stft(x.reshape(b * c, n), n_fft=FFT, hop_length=HOP,
                          win_length=FFT, window=self.window.to(x), center=True,
                          pad_mode="reflect", normalized=False, onesided=True,
                          return_complex=True)
        return spec.reshape(b, c, BINS, -1)

    def istft(self, spec: Tensor, length: int) -> Tensor:
        if spec.ndim != 4 or spec.shape[1:3] != (CHANNELS, BINS) or not spec.is_complex():
            raise ValueError("expected complex B x 2 x 1025 x frames")
        b, c, f, t = spec.shape
        return torch.istft(spec.reshape(b * c, f, t), n_fft=FFT, hop_length=HOP,
                           win_length=FFT, window=self.window.to(spec.real), center=True,
                           normalized=False, onesided=True, length=length).reshape(b, c, length)

    def spectra(self, x: Tensor) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        spec = self.stft(x)
        stage1_masks = self.stage1(spec.abs())
        speech = spec * stage1_masks[:, 0]
        non_speech = spec * stage1_masks[:, 1]
        # Deliberately *not* x - speech, and not clean target residual: Figure 2's
        # predicted non-speech mask is the actual complex input to the second U-Net.
        stage2_masks = self.stage2(non_speech.abs())
        music = non_speech * stage2_masks[:, 0]
        sfx = non_speech * stage2_masks[:, 1]
        return speech, music, sfx, non_speech

    def forward(self, x: Tensor) -> Estimates:
        n = x.shape[-1]
        return Estimates(*(self.istft(spec, n) for spec in self.spectra(x)))


def waveform_loss(est: Estimates, stems: Tensor) -> tuple[Tensor, dict[str, Tensor]]:
    """Eq. (2) + Sec. 3.2: weighted mean waveform L1 over B,C,T; NS weight 1 assumed."""
    if stems.ndim != 4 or stems.shape[1:3] != (3, CHANNELS):
        raise ValueError("expected targets B x 3 (speech/music/sfx) x 2 x samples")
    sp, mu, sx = stems.unbind(dim=1)
    terms = {"speech": F.l1_loss(est.speech, sp), "music": F.l1_loss(est.music, mu),
             "sfx": F.l1_loss(est.sfx, sx), "non_speech": F.l1_loss(est.non_speech, mu + sx)}
    total = 0.3 * terms["speech"] + terms["music"] + terms["sfx"] + terms["non_speech"]
    return total, terms


def convolution_macs_per_second(model: LiteCASSK8) -> dict[str, float]:
    """Shape-derived convolution MACs; excludes STFT/ISTFT/elementwise/BN/pooling.

    A transposed convolution is counted once per input-location kernel tap. This
    assumes full ideal dense MACs before border effects. Use eval-mode one-second
    normalized frame count, short shape to avoid full-segment memory pressure.
    """
    count = [0]
    handles = []

    def hook(m: nn.Module, inp: tuple[Tensor], out: Tensor) -> None:
        k = m.kernel_size[0] * m.kernel_size[1]
        if isinstance(m, nn.ConvTranspose2d):
            count[0] += inp[0].numel() * (m.out_channels // m.groups) * k
        else:
            count[0] += out.numel() * (m.in_channels // m.groups) * k

    was_training = model.training
    model.eval()
    for m in model.modules():
        if isinstance(m, (nn.Conv2d, nn.ConvTranspose2d)):
            handles.append(m.register_forward_hook(hook))
    try:
        device = model.stage1.head.weight.device
        dtype = model.stage1.head.weight.dtype
        frames = 16
        spec = torch.zeros((1, CHANNELS, BINS, frames), dtype=dtype, device=device)
        with torch.no_grad():
            model.stage1(spec)
            model.stage2(spec)
        return {"macs_per_frame": count[0] / frames,
                "macs_per_second": count[0] / frames * RATE / HOP}
    finally:
        for h in handles:
            h.remove()
        model.train(was_training)
