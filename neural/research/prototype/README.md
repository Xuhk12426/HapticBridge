# Causal separation research and prototype qualification

Research-only independent joint-stereo scaffolding. This cannot activate the
3.0.0 fallback, modify its renderer, download music/weights, or replace the
mandatory representative official DnR v3 acceptance panel. The initial
mechanics tests below are numerical only; they load no dataset audio and
save no model weights. The later conditional local-data trainer section
describes the separately gated loader for authorized local recordings.
No learning or separation-quality claim is supported by the mechanics tests.

## Current execution order (3.0.0 research only)

The maintainer authorized a separate **preliminary CPU curriculum** before
representative POC qualification on 2026-12-31. See
[PRELIMINARY_CURRICULUM.md](PRELIMINARY_CURRICULUM.md) for the actual optimizer,
checkpoint, causal and isolated/mixed source-learning results. Those experiments
use authorized nonmusic source recordings and original diagnostic music; the
actual learned candidates remain unqualified through the shared renderer. Test
families remain reserved; a scoped development experiment is not final qualification.
The source-aware Network 3 oracle and measured texture diagnostics are separate
supervision research, not learned enhancement acceptance.

The [official DnR partial acquisition](../DNR_FROZEN_PARTIAL_ACQUISITION.md)
currently verifies 26/630 frozen files, no complete scenes. The separate
[dialogue source supplement](PRELIMINARY_DIALOGUE_SUPPLEMENT.md) expands
preliminary train-only speech diversity, not the frozen representative gate.
The strict conditional `dnr_local_poc.py` / `train_dnr_prototype.py` entrypoint
below remains necessary for the representative POC; it is not a prerequisite
for the explicitly preliminary curriculum. Cloud representative research may
proceed only when its real data, source independence, stereo and qualification
gates pass. No laptop execution, production training, product activation or
release is authorized by these research results. Preserve exact experiment
branches for checkpoint recovery; an integrated research tree may change a
source hash pinned by an older private run.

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

## Bounded local-data trainer (prepared, not executed)

`train_dnr_prototype.py` is a **separate research-only local POC** entry
point using the exact existing Cascade, Direct and BoundedComplex causal
models. The current representative-data gate remains NO-GO: locally
supplied independently rights-reviewed, exact official DnR and a separate
qualified stereo reference panel are required. The trainer and reviewed `dnr_local_poc.py`/`dnr_subset_manifest.py`
launcher share this integrated source tree; the trainer calls their shared gate and refuses any altered/failing
receipt before importing Torch, initializing a model or decoding a stem.
No downloader, external protected audio retrieval, production model,
Network 3 training, ONNX export or automatic activation is provided.

The launcher is the preferred entry point: use `--plan-only` for a metadata
checklist, `--validate-only` for the actual local evidence gate without
training, and omit those switches only once the independent complete data,
source review and genuine stereo gates pass and the user authorizes local
prototype execution. The dedicated Windows data/output allocation is
`D:/HapticBridge-Neural-Data`; keep recording and output directories separate.
For an exact, already validated local run, the trainer command is:

```sh
python neural/research/prototype/train_dnr_prototype.py \
  --root PRIVATE_AUTHORIZED_DNR_FLAC_ROOT \
  --manifest PRIVATE_RUN/candidate.json \
  --integrity PRIVATE_RUN/integrity-EXACT.json \
  --gate PRIVATE_RUN/gate-EXACT.json \
  --review-evidence PRIVATE_REVIEW/representative-review.json \
  --netflix-metadata PRIVATE_METADATA/multi-metadata.tar.gz \
  --hf-metadata PRIVATE_METADATA/hf-pinned-file-metadata.json \
  --output PRIVATE_NEW_RUN --device auto --threads 2 \
  --renderer-dll tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll \
  --renderer-profile tests/NeuralLab/static.json
```

Build the exact existing renderer first with `dotnet build tests/NeuralLab
-c Release`. The launcher requires that actual renderer before training;
if direct invocation lacks it, the heldout PCM still stays private and
available for later actual evaluation. Exact file and source hashes,
Torch/device/config and frozen checkpoint identities are recorded. Direct
CPU or CUDA selection is supported (`--device cpu` or `cuda`); `auto`
selects CUDA only if actually available. The selected Torch environment
must already be installed; deterministic operators are requested and
unsupported device operations fail rather than silently changing the
architecture. GPU acceleration and actual optimization have not been
executed here (Torch is absent in this cloud reset).

### Finite curriculum and immutable evidence

No per-segment, per-source or L/R normalization. Exact compressed and
native PCM24 decoded hashes are verified against the official receipt
immediately before each read, decoded through local pipes only. One
scene is held at a time, no decoded disk cache. Pair mixtures use only
supplied original clean stems with a shared fixed scale; over-range sums
are rejected, never clipped. Mono DnR is duplicated identically to L/R
only for early joint-architecture fitting, not stereo supervision.

Default same seed, hidden16, 1-second scored segment with 100 ms causal
preceding context; six isolated role windows, four pair/full windows
per training scene per epoch; maximum three epochs per phase/candidate.
The stages are isolated source roles, speech+FX/music+FX pairs, then
actual official dialogue/music/effects mixtures. Advance only on fixed
development evidence: actual nuisance output reduction, FX target
accuracy/retention, quiet attributable recovery and improvement over the
candidate's initial validation; silence cannot pass. These are early
comparative software gates, not altered 90%/15 dB production targets.
No final result tuning; if no model passes development, final heldout
is untouched. Candidate architectures receive the same data order,
fixed budgets and loss. The actual pipeline does not select a production
model or change the deferred AI fallback.

Checkpoint snapshots are immutable SHA-bound files with atomic current
pointers. Resume with the exact same args plus `--resume`, including
identical run directory, gate, code/device/config and renderer pin. A
crash before pointer publication preserves the previous complete epoch.
Once heldout starts, no optimizer steps are allowed on resumption;
complete per-candidate/per-scene receipts and exact private renderer
outputs are reused by hash, interrupted scene may only be recomputed
from the same frozen checkpoint. Completed `result.json` cannot be
rerun. Do not tune against or replace these heldout measurements.

### Separate unseen objectives and actual renderer

Evaluate complete 60-second official test scenes using the actual
causal Stream with persistent state and exact terminal flush, not
isolated-window resets. Primary 30 foreground-disjoint and original
30 challenge reports remain separate (27 overlap; not independent
replications). The full 33 reviewed test scenes are evaluated once per
frozen candidate. Independent gate canonical recording/speaker/artist
families and exact event-anchored 20 ms bins/100 ms nuisance occupancy
are used for physical and nuisance diagnostics. Single annotated FG
with measured BG below the independently frozen cutoff is compared to
actual FG; concurrent/BG-rich FX remains aggregate. Separate clean
speech/music energies determine speech-only, music-only and simultaneous
quiet overlap, avoiding cancellation-based shortcuts. Report actual
per-role error and target-absent unwanted output, not merely threshold
crossings. Source family and nuisance-connected groups remain explicit;
20 ms frames and repeated nuisance conditions are not independent trials.

Heldout outputs are always private, exact aligned S16LE 48 kHz stereo
(duplicated mono) for unfiltered input, clean combined FX, clean FG
(reference only) and candidate FX. No clipping/amplification: out-of-range
input/output is explicitly unqualified and unavailable for that renderer
case. The file receipt includes exact hashes. With the local existing
NeuralLab DLL, trainer runs actual `reference` on each stream. Otherwise
run the unchanged command per receipt input, choosing a new output path:

```sh
dotnet tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll reference \
  PRIVATE_RUN/renderer-inputs/EXACT.pcm PRIVATE_NEW_OUTPUT.raw tests/NeuralLab/static.json
```

Actual tactile diagnostics compare all individually attributable FG bins,
separately including eligible quiet FG reference energy
and envelope (5 ms rendered blocks wholly within independently verified
source bins, 0.9–1.1 amplitude and <=10% envelope error criterion) plus
separate target-absent dialogue/music output attenuation. Partial event
coverage cannot prove onset, concurrent-source identity, native stereo,
real-time latency or physical output. The heldout receipt includes canonical marginal renderer groups for foreground
families and actual overlapping speaker, artist and music-recording families;
single-nuisance and joint singleton conditions are reported separately. The
same eligible 5ms block is unioned within a family/scene, but overlapping
family memberships are not additive or independent trials. Missing renderer
scenes, absent clean support and zero baseline nuisance energy remain explicit;
ratios cannot establish retention for absent support. Preserve exact provider
and stereo qualification, independent cluster review and all original
POC/production gates. The trainer deliberately returns status 2 for completed but
unqualified diagnostics; it never prints a production or full-POC GO.
Private outputs are bounded to planned scenes/candidates, with at least
25 GB free reserve before renderer materialization. Store only in an
owner-approved private data/run location; never commit audio/weights or
expose them. No new data acquisition or training occurred here.

### Software-only verification

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest -v test_train_dnr_prototype
```

The new tests exercise numerical method and rejection behavior only:
pre-model failing gate, deterministic scheduling, overflow refusal,
background-masking counterexample, opposite nuisance cancellation,
actual frozen-bin identity, no-silence success, repeated source-family
aggregation and local exact-file scope/hash checks. They do not train a
model or establish representative mixed-source learnability.

### Integrated resumption checkpoint

The earlier trainer-only branch lacked the actual shared gate. This tree
integrates the independently audited gate/launcher source
`23dcfa097289e123fc2e35097ab801c6ff3f165b` (tree
`53c665eb59cde07b6f1eddef1cda5705a2753d12`), not a synthetic substitute.
The actual launcher on the pinned metadata and empty authorized local
root selected 105 scenes / 630 files (0 verified) and exited 1; its
family-plan check passed, all five real evidence checks failed, no
prototype directory was created. The trainer was separately invoked
through its actual CLI with the resulting exact candidate/integrity/gate
receipts, same pinned metadata and empty root, absent independent
review, and CPU selection. It exited 1 at the real `require_gate`
with technical integrity, independent review, source rights/families,
quiet overlap coverage and stereo evidence blocked. No output directory,
Torch model, decoder audio or training was started. The previously
tested NumPy method tests for grouped family accounting, exact anchored
bins and renderer-family union passed; an added partial-boundary test
prevents a partial nuisance onset from qualifying as full-bin singleton.
Actual renderer, representative inference, training and stereo/provider
qualification remain unexecuted in this resumption. Do not claim POC GO.

Reproduce the owner-only launcher only after independent complete data,
review and stereo gates pass and the user authorizes local prototype
execution. Until then, add `--plan-only` or `--validate-only` as appropriate.

```sh
python neural/research/dnr_local_poc.py --workdir PRIVATE_RUN \
  --root PRIVATE_AUTHORIZED_DNR_FLAC_ROOT \
  --netflix-metadata PRIVATE_METADATA/multi-metadata.tar.gz \
  --hf-metadata PRIVATE_METADATA/hf-pinned-file-metadata.json \
  --review-evidence PRIVATE_REVIEW/representative-review.json \
  --renderer-dll tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll \
  --renderer-profile tests/NeuralLab/static.json --device auto
```

`--validate-only` checks the same real evidence without launching the
trainer. After a valid prototype actually starts, only
`--resume-run prototype-<printed-id>` plus identical original inputs
can resume its exact immutable state. Neither the metadata plan nor an
empty/failed gate starts training. No acquisition, model install or
production-scale action is performed by this launcher.

### Explicit small-cloud disk allocation

The representative gate is unchanged. The default `--storage-policy local-200gb`
still enforces the owner's 200 GB allocation and 25 GB free reserve. For a
deliberately selected small-volume **cloud research POC only**, the launcher and
direct trainer both accept `--storage-policy cloud-poc`. It measures the actual
output volume capacity, caps the allocation at the original 200 GB ceiling,
requires the supplied DnR files and outputs to share that volume, and leaves
at least 2 GB or 10% of the measured allocation free (whichever is larger).
The local default does not auto-switch. Neither policy changes source rights,
representative coverage, actual renderer, stereo, or independent evidence
requirements. Checkpoints bind the exact policy/allocation/reserve and reject a
different resumed policy or cloud allocation capacity. The estimate covers the complete
selected renderer panel plus a 1 GB checkpoint/receipt/temporary-output
allowance. Exact-sized canonical output files in the existing run are counted
as already allocated; their hash/renderer receipts are still verified before
reuse. Unrelated/partial files do not earn credits. Free space is checked again
before each checkpoint and held-out scene. No production pathway is activated.
