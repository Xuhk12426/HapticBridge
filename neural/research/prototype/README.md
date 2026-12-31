# Causal separation mechanics, not a trained prototype

Research-only independent joint-stereo scaffolding. This cannot activate the
3.0.0 fallback, modify its renderer, download music/weights, or replace the
mandatory representative official DnR v3 acceptance panel. No audio file or
dataset loader is present. No model weights are saved. No learning or
separation-quality claim is supported by these numerical tests.

## Hypothesis and boundaries

The two-stage candidate implements N1 dialogue / non-dialogue and N2 music /
physical effects on N1's residual. Compare a direct three-head softmax model
with exactly the same transform, input, parameter reporting and numerical
tests. This is **not** a LiteCASS implementation or evidence that the reported
LiteCASS architecture is causal. The research report
[SEPARATION_FOUNDATIONS.md](../SEPARATION_FOUNDATIONS.md) documents its different
window/hop, temporally pooled U-Net and unavailable verified original weights.
A tiny recurrent head is deliberately only a causal-state/gradient proof. No
absolute model-size or performance claim; hidden width is a diagnostic setting.

Stereo lanes jointly enter each head as real and imaginary bins with one
fixed transform-size scale. We never do per-clip or per-channel normalization.
Sigmoid complements at N1/N2, or softmax across three roles, preserve the
complex mixture per bin. The waveform synthesis uses signed samples without
gain, clipping or rescaling. These *real* masks are a simple baseline:
cannot recover arbitrary overlapping phases within a bin. In particular
zero observed input resulting from exact opposite-polarity sources does not
justify a fabricated signal. A future bounded complex residual/projection
comparison is necessary before claiming the architecture viable on mixed
signals. It must permit signed complex corrections with mixture consistency,
measure incorrect residuals on unseen quiet/overlap cases, and not promote
perfect additive arithmetic to separation success. Channel-swap equivariance
and individual-stem stereo coherence are not guaranteed by joint processing.

## Explicit state and latency

48 kHz normalized stereo input `[batch,2,N]`; output `[batch,3,2,N]`
(DX/MX/FX). 512-point FFT, 128-sample hop, no centered STFT. Analysis and
synthesis use identical square-root periodic Hann windows; overlap-add
divides by the actual sum of window squares. Before first input, pad exactly
384 zeros. Frame j covers indexes [128j−384,128j+128); only its *oldest*
finalized 128 samples are emitted after this entire causal frame is present.
For aligned output sample i, last possible input index is
`(i//128)*128+511`, not `i` and never a future sample beyond that bound.
Minimum hop-level availability lookahead 384 samples (8.0 ms), maximum
511 samples (10.646 ms); the frame spans 10.667 ms. With actual 240-frame input
packets and output assembly, the first full 240-frame output packet becomes
available only after the third input packet (720 samples = **15 ms** from
stream start, before compute); later boundaries vary. Host scheduling/capture and actual compute add
latency. The renderer's existing 5 ms cadence is unrelated. No physical
latency is measured here.

The streaming object retains <512 analysis samples, overlap numerator,
denominator and per-head GRU states. Arbitrary chunk lengths are accepted;
persistent state is compacted after a chunk. Chunk allocations and work are
proportional to caller block size; this is not a production RT thread API.
A terminal flush pads the last hop and required 384 zeros, emits exactly the
input length and clears state. A second flush errors; explicit reset starts
a new stream. Invalid nonfinite/out-of-scale/input-shape/device/dtype changes
are rejected rather than silently clipped. Stream push/flush are inference-only
and no-grad; the separate vectorized unfold/fold whole-sequence reference
supports gradients and tests actual incremental parity.

## Reproduction

With independently installed, pinned CPU PyTorch (version to be recorded
when tests run), from repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s neural/research/prototype -p 'test_*.py' -v
```

The tests use deterministic numeric impulses, constant signed values,
opposite-polarity cancellation and random noise only to check sample,
stereo, state, causality and optimization mechanics. They include one bounded
optimizer update per architecture, not a fitting campaign; no semantic labels
or data are used. Gradients from N1 intermediate and N2 final losses are tested
separately. Numerical tolerances compare independent batched and framewise
execution, not approximate learning quality. The same-bin cancellation
falsifier remains a known limitation. A subsequent representative official
DnR held-out evaluation (and stereo test beyond mono DnR) is required before
any learning investment decision. Do not proceed to production training,
Network 3 or product integration from this scaffold.

## Observed CPU-only results (2026-12-30)

Python 3.12.16, PyTorch 2.14.1+cpu (CUDA unavailable, MKL, AVX512),
Linux x86_64, reported AMD EPYC 9V74, 9 available logical CPUs. Explicitly
cap intra-op threads to 1 or 2, inter-op to 1; batch=1, float32, hidden=16.
The focused regression command above passed **9/9**, exit 0 (1.886 s initially; 2.133 s after stream dtype-change rejection; final 1.754 s after packet-availability assertion).
The benchmark consumes exactly 2 s of deterministic numeric PCM per run,
32-hop warmup excluded, one continuous carried state per run. Actual 128-hop
and 240-frame input-call wall times measured, plus five independent batched
whole-sequence executions. Flush reported separately. No actual game/driver
scheduling, audio capture, physical actuator, long soak or sustained
host-load qualification. Wall times include Python framework and allocations;
process CPU time divided by equivalent input duration estimates one-core-equivalent
CPU utilization at real-time pacing, not system-wide usage.

Run from repository root with the pinned CPU PyTorch environment:

```sh
PYTHONDONTWRITEBYTECODE=1 python neural/research/prototype/benchmark_mechanics.py --threads 1 --diagnostic-steps
PYTHONDONTWRITEBYTECODE=1 python neural/research/prototype/benchmark_mechanics.py --threads 2
```

Both final benchmarks exit 0. Exact raw numerical receipts
[1 thread](mechanics-cpu-1thread.json), [2 threads](mechanics-cpu-2threads.json).
An earlier identical architecture run before adding process-CPU/deadline
counters is preserved [1 thread](mechanics-cpu-first-1thread.json),
[2 threads](mechanics-cpu-first-2threads.json) to expose scheduling variation.

| Candidate | Trainable parameters | FP32 parameter bytes | Approx matrix MAC/s | Explicit maximum persistent tensors |
|---|---:|---:|---:|---:|
| Cascade | 53,668 | 214,672 | 19,656,000 | 20,480 B |
| Direct | 44,310 | 177,240 | 15,996,000 | 20,416 B |

MAC estimate covers linear/GRU matrix arithmetic only; excludes FFT/iFFT,
activations, elementwise masks, allocation, and overhead. Tensor state bytes
include model runtime hidden states/analysis/OLA/window, not allocator,
framework, parameters or temporary activation memory. Whole-process RSS
baseline ~301–302 MB; peak ~376 MB in two-thread run (including batched
whole-sequence reference); one-thread run also executed optional gradient
diagnostic, reached ~449 MB peak including training/autograd runtime.
Do not extrapolate these measurements to a minimum machine specification.

### Final real-time-sized (240 PCM frames = 5 ms) streamed inference calls

| Candidate / threads | P50 ms | P95 ms | P99 ms | Worst ms | Calls >5 ms /382 | RTF | One-core CPU equiv. |
|---|---:|---:|---:|---:|---:|---:|---:|
| Cascade /1 | .752 |1.534 |3.902 |7.214 |3 |.179 |.180 |
| Direct /1 | .512 |.975 |1.185 |1.709 |0 |.115 |.115 |
| Cascade /2 | .745 |.850 |1.106 |65.283 |2 |.183 |.342 |
| Direct /2 | .845 |4.686 |12.541 |24.051 |16 |.302 |.605 |

These are unpaced offline CPU wall measurements of 382 calls after warmup.
Mean throughput exceeds real-time input arrival, but several actual calls
exceeded the 5 ms budget. Two threads did not reliably improve latency or
CPU cost. The first run was less variable; final data are not replaced by
better-looking earlier results. Total algorithm buffering 384–511 samples
in addition to measured execution and host scheduling. Full-sequence vectorized
inference median 149.2/62.9 ms per 2 s input at 1 thread (cascade/direct),
77.0/71.0 ms at 2 threads, **not** live latency. The raw receipts include
128-sample hop timings and excluded flush times. No production RT, native,
or GPU performance claim.

### Tiny optimization diagnostic (explicitly authorized, not POC/training)

The optional benchmark flag makes exactly eight Adam steps per model on a
single deterministic nonmusical numeric tensor, using artificial independent
L/R algebraic fractions. No real source labels, no dataset, no weights written.
The separate unit test makes one SGD mechanics update per candidate and checks
N1/N2 stage gradients independently. Cascade same-input MSE
.0010145066 → .0007853946; Direct .0009065547 → .0005448010.
Every trainable gradient is finite. This only establishes that the architecture
can update on arbitrary target arithmetic; not proof of physical-effect
learning, unseen source recognition, quiet-effect retention, or architecture
selection. No training campaign was started.

### Actual existing renderer compatibility input

`renderer_fixture.py` writes only to an explicitly new private directory.
Reproduce using the Python environment above; do not commit generated PCM arrays:

```sh
PYTHONDONTWRITEBYTECODE=1 python neural/research/prototype/renderer_fixture.py PRIVATE_NEW_DIRECTORY
```

The exact [numerical receipt](renderer-fixture-receipt.json) contains hashes,
event placement, signed gains, length and conversion timings. Source is four
nonmusical signed-noise bursts (left, right, quiet left, signed bilateral).
The identity oracle exercises actual causal WOLA/flush/240-frame assembly
and yields a byte-identical baseline. Untrained N1/N2 and direct-head
outputs use the same frame length, timeline and unchecked-model scale
but **strict checked PCM16/32768 quantization**. Any nonfinite or over-range
candidate fails rather than silently clipping; real masks do not ensure
time-domain headroom. The 240-block numerical conversion test checks signed
representation, exact alignment and ≤1 PCM16 LSB batch/stream quantization
difference. Oracle/cascade/direct private fixture 1.2 s conversion totals
107.33/245.34/173.29 ms (includes local streaming and flush plus assembly and
conversion; excludes actual renderer). Existing NeuralLab accepts raw
interleaved S16LE, 48 kHz, 240-frame block multiples. Actual downstream
renderer and provider results are a separate root verification, not inferred
from these mechanics. The original listening audio, normal controller input,
engine/native precedence and hardware qualification are unaffected; no runtime
route is integrated.

### Bounded complex comparator (research-only)
`bounded_complex.py` reuses the Direct joint stereo causal state and WOLA.
The two direct signed complex residual heads predict bounded corrections
to DX/MX, with FX the exact mixture residual. For a nonnegative softmax
partition m, and diagnostic rho in [0,1], each direct correction has modulus
at most rho, so |D| <= (mD+rho)|X|, |M| <= (mM+rho)|X| and
|E| <= (mE+2rho)|X|. The DC/Nyquist imaginary degrees of freedom are
omitted structurally. At rho=0 this reduces numerically to Direct.
True cancellation (X=0) or targets beyond the bound remain impossible;
joint stereo features do not establish per-source spatial fidelity.
Conservation in the spectrum does not guarantee signed PCM16 range after
WOLA; retain the existing checked conversion and reject overshoot rather
than routing the output. Do not mistake this controlled representability
comparison for actual acoustic inference, a production gain parameter,
or a trained separator qualification.

Reproduction (single-thread, existing CPU PyTorch environment):
`python -m unittest -v test_bounded_complex`. The test fixtures are
numerical probes only, not a substitute for held-out DnR data.
