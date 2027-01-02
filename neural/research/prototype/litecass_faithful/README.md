# Offline LiteCASS-K8 paper-derived numerical baseline

Primary reference: Guo et al., *LiteCASS: A Lightweight End-to-End Network for Real-Time Stereo Cinematic Audio Source Separation*, [arXiv:2609.23453v1](https://arxiv.org/html/2609.23453v1), especially Fig. 2 and §§2–3.2. Official v1 PDF SHA-256 `065ce828f5f3fc8982a424128ffee4ca169faf9ab87b75a920df39d1907cee23` (not redistributed in this archive).

This is a fresh independent paper reconstruction, **not author code**, not a trained separator, not the low-lookahead/causal adaptation, and not an activated HapticBridge model. The only optimizer step here is on an artificial impulse/noise numerical fixture. It is not evidence of semantic source separation and cannot count toward 200 epochs. Actual learning requires representative aligned DnR v3 and the independently reviewed training/data pipeline. No previous checkpoint, auxiliary tactile target, alternative dataset, or custom loss is used.

## Implementation-to-paper ledger

| Item | Disclosure | Local implementation |
|---|---|---|
| Input | Stereo, resampled 48 kHz; 2048 DFT, 42.7 ms analysis, 10.7 ms hop; magnitude features | Stereo `[B,2,N]`; 2048/512 exact sample STFT; no extra feature scaling, phase discarded only for mask estimation |
| Subband | Remove Nyquist, split 1024 bins into eight contiguous 128-bin groups and fold to `KC=16` | Channel-major band order (unspecified): `[B,C,K,F',T]` reshaped to `[B,C*K,F',T]`; exact inverse except Nyquist padding |
| Encoder | Five blocks 32,64,64,64,64; two convolution layers/block; 2x2 average pool after first four | Enc0/1 DW expanding then BP preserving; Enc2/3/bottleneck standard two conv layers. Fig. 2 shows DW/PW each followed by BN/ReLU, standard Conv/ReLU/Conv/ReLU/BN |
| Decoder | Mirrored 2x2 transpose conv and skip connections | Four transposed convs stride2 and concatenated skips; Dec0/1 (lower resolution) standard, Dec2/3 BP reducing then BP preserving, matching Fig. 2 ordering |
| Masks | Sigmoid real masks then inverse subband layout, Nyquist padded; Fig. 2 shows speech+non-speech and music+SFX masks | Independent two masks per stage, each stereo; explicit 1x1 mask projection 32 output channels. No complementary constraint/softmax. Multiply complex mixture by speech and non-speech masks; multiply actual predicted non-speech by music and SFX masks |
| Objective | Eq. (2) waveform mean absolute error over all three stems + intermediate non-speech; §3.2 speech=.3, music=1, SFX=1 | `.3*L1(sp,sp_target)+L1(mu,mu_target)+L1(sx,sx_target)+L1(ns,mu_target+sx_target)`. Mean over batch, channels and samples. Non-speech coefficient not specified separately, explicit unit weight based on Eq. (2); no other objective |
| Frames/segment | 512 frames | Centered STFT with exactly 261632 samples (511 hops) gives 512 frames. No padding into future beyond ordinary centered STFT convention; training intentionally offline |
| Complexity | K8 rounded 1.06 M parameters, 0.72 G MAC/s | Measured from module structure: 1,060,992 trainable parameters (530,496 each). Conv weights 1,053,600; conv MAC count excludes STFT/iSTFT, BN, activations, pooling/elementwise; 715,968,000 conv MAC/s, consistent with reported rounding. Not proof exact undisclosed choices |

**Unspecified author choices**: 3x3 spatial kernel, same zero-padding, 1x1 mask projection, decoder channel widths/up-conv channel projection and concat skips, convolution biases and standard BN defaults, channel-major folding, Hann periodic window, centered reflective padding, unnormalized STFT convention, zero Nyquist mask pad, exact waveform-segment endpoints, batch/frame reduction details, intermediate non-speech coefficient. These are conventional documented choices consistent with the disclosed shape and complexity. No claim exact author code. No explicit RTF claim: a concurrent cloud fixture wall time is not a benchmark, and low-lookahead adaptations remain future comparisons against this baseline. The paper's STFT window alone exceeds HapticBridge's intended host-delay budget; high throughput is not equivalent to bounded latency.

## Numerical checks

Run from workspace root:

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  hb-dot-venv/bin/python litecass-faithful/test_model.py --full-segment
```

The tests check exact subband fold/layout inversion, Nyquist padding, allowed mask range, raw full-bin STFT/iSTFT round trip, direct reference stage2 input equality, positive-real phase multiplication, independently assembled objective arithmetic, stage2-only backward gradients through actual stage1 residual mask, and one joint synthetic Adam step changing both stages. Full 512-frame fixture forward verifies exact width and finite loss. This uses CPU-only deterministic artificial impulse/PRNG noise, no audio files, no real training, no weights retained. The two stage2-only terms reach stage1 non-speech output weights while leaving stage1 speech output weights untouched (expected independent heads); full joint objective then updates both stage parameter groups.
