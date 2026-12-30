# Stage 1A / 1F — separation foundations and streaming constraints

Research-only checkpoint, 2026-12-30. This audit reads public author sources,
papers, configurations, code, model-card and repository/weight metadata.
No inference, weights or audio downloads, training, or performance
measurements were performed. The mandatory DnR v3 acquisition gate is a
separate prerequisite; this report does not authorize Stage 2. All costs and
accuracy numbers below are published measurements, not HapticBridge results.
The failed earlier neural models remain historical findings, not a new
optimization starting point. The master-prompt corrections require source-level eligibility; the later maintainer clarification establishes commercial-compatible CC BY/BY-SA as legally possible, not a PD-only legal requirement (see [licensing reassessment](DNR_LICENSE_REASSESSMENT.md)). Actual acquisition of protected music remains a separate execution boundary. Public dataset license or pretrained checkpoint card does not independently clear every source recording. No audio or model has been acquired by this separation-foundation research.

## 1. Evidence matrix

| Candidate | Native task and input | Parameters and compute (published or file metadata) | Temporal interface | Access and license status |
|---|---|---|---|---|
| LiteCASS K8/K16 | Joint stereo, 48 kHz, dialogue / music / SFX; synthetic stereo DnR v3 | 1.06M both; 0.72 / 0.38 G MAC/s; CPU RTF .014 / .012 | 2048 samples / 512 hop; full-clip inference benchmark; causality and persistent state unspecified | Paper accessible; no author code, checkpoint, exact stereo generator or independent software license verified |
| TIGER-DnR | DnR original 44.1 kHz mono training; three class-specific networks in shipped wrapper; not joint stereo | 4.22M checkpoint metadata, 17.1 MB FP32; paper 1.40M/4.07 G MAC/s (do not equate with full wrapper); recent DBS paper re-estimates original 10.8 G MAC/s | 2048/512 STFT; paper 6s/3s; released wrapper 12s/4s; no causal state | Public MIT source and Apache-2.0 model card; exact weight metadata available, actual loading/rights review pending |
| DBS-TIGER-DnR | DnR v2 mono, 44.1 kHz; dynamic 128 frequency-band tokens, 3 outputs | 1.01M FP32, 4.11 MB; 31.6 G MAC/s in paper | 2048/512 STFT; 6s/3s inference; dynamic boundaries depend on segment; no causal state | Public Apache-2.0 source/config and card, weight metadata available; not stereo v3 |
| BandIt v1 | Mono DnR v2 high-fidelity 44.1 kHz; common encoder / 3 decoders | ~37.02M for 64-band model; LiteCASS comparison 126.18 G MAC/s on retrained stereo model (not shipped weights) | 6s training, 1s validation hop, .5s test hop; offline GRUs | Public Apache-2.0 source; official weights CC BY-NC 4.0, **excluded from commercial-intended weight/distillation path** |
| BandIt v2 multilingual | Mono DnR v3, 48 kHz, 3 stems | Same 64-band design as v1; released .ckpt 446.7 MB, parameter count cannot be inferred from Lightning checkpoint storage | 2048/512 centered Hann; bidirectional GRUs; 8s / 1s overlap-add | Public Apache-2.0 source; official weights CC BY-SA 4.0, **share-alike review required for adaptation/distribution** |
| Band-SCNet | Causal stereo four-instrument music separator at 44.1 kHz, not CASS | 2.59M, 17.59 G FLOP/s, RTF .478 on i7-13700H single thread | 4096/1024, reported 92ms latency | Full conference paper; no author-maintained usable code/weights verified; independent implementation references only |
| HS-TasNet | Causal stereo 44.1 kHz four music stems, not CASS | 42M / Small 16M, CPU 1-core 9.1 / 4.0 ms, 4-core 4.3 / 1.8 ms | 1024-sample window / 512 hop, reported 23ms algorithmic delay | Paper and MIT independent implementation; no original qualified weights verified |
| StemgenRT Balanced | Joint stereo music stems 44.1 kHz, no dialogue/effects semantics | Published dev-set pooled SDR 6.328 dB; size/compute of exact graph not independently established | Author reports 128-sample stateful hop, 127 samples alignment delay, acquisition + alignment 5.78ms (not hardware latency) | MIT software, separately licensed NC-SA weights and commercial training audio; excluded from commercial teacher/student path |
| DeepFilterNet / GTCRN | Speech enhancement only; DeepFilterNet 48 kHz, GTCRN 16 kHz; not joint stereo CASS | GTCRN 23.67k parameters/33M MAC/s per upstream source; no new measured result | Streaming speech models, GTCRN 512/256; DeepFilterNet lookahead by configuration | DeepFilterNet source+weights dual MIT/Apache; GTCRN MIT source/streaming examples public, exact weights license not confirmed; no repeat of previously failed inverse subtraction |

No pretrained entry above has verified joint stereo DnR v3 dialogue/music/SFX,
bounded interactive execution and a cleared production weight license together.
The only directly matched published architecture is LiteCASS. A low parameter
count, low MAC/s or high offline SDR cannot replace a deployment benchmark.

## 2. LiteCASS — preferred architecture hypothesis; investigate rather than copy

Primary source: [Guo et al., full manuscript, §§2–4 and Tables 1–3](https://arxiv.org/html/2609.23453v1).
The arXiv grant is its non-exclusive publication license; it is not a verified
code/model redistribution license. Searching the exact title, acronym, author
names, GitHub, author/organization references and [HF paper index](https://huggingface.co/papers/2609.23453)
found the article but not attributable reusable code or weights. This is an
absence of verified availability, not proof code cannot exist. Do not download
an unverified third-party "LiteCASS" asset or assume a similar checkpoint
fits.

### What the paper establishes

Joint waveform input is stereo. A deterministic STFT folds the frequency axis
into channels; the two jointly trained small U-Nets predict real masks. The
first estimates dialogue and a non-dialogue branch; the second consumes the
latter to estimate music and effects separately. Its training gradients
propagate through the cascade. iSTFT reconstructs each stem using the original
complex spectral input to that stage, not a freely predicted audible waveform.

For the reported 48 kHz, 2048-point transform and 512-sample hop:
- 42.667 ms window, 10.667 ms hop; bin separation 23.4375 Hz.
- A complex input of shape `[batch,2,1025,T]` has its Nyquist bin removed
  and restored by padding after mask inference. For K8 the folded magnitude
  input is `[batch,16,128,T]`; K16 yields `[batch,32,64,T]`. Thus there
  is no broad-band frequency averaging in the folding itself. Nyquist is
  not a learned bin, and this is not proof high-frequency tactile retention.
- Five encoder blocks with two convolutions each, four 2x2 average pooling
  operations across **time and frequency**, mirrored 2x2 transposed convolutions
  and skip connections, widths [KC,32,64,64,64,64]. Depthwise-separable and
  blueprint-separable outer blocks; standard inner convolutions; sigmoid
  masks. Published text omits enough exact padding/kernel/normalization and
  streaming state details that exact temporal receptive field and bit parity
  cannot be established. The fold alone does not make the U-Net causal.
- Three-waveform mean absolute-error loss plus an intermediate non-dialogue
  target (sum of clean music and effects). Section 3.2 reports speech weight
  .3, music and SFX each 1; equation 2 is unweighted and separately does not
  spell out intermediate weighting. Reproduce documented variants and
  resolve ambiguity explicitly; do not silently invent a paper-exact recipe.

Reported training: 512 STFT frames (~5.46s by hop, excluding boundary
convention), batch 64, 200 epochs, Adam warming up for two epochs,
1e-4 to 1e-6 cosine schedule, A800 GPU. Dataset cited: 6,000 training /
600 validation / 1,200 testing roughly 60s clips spatialized from DnR v3
mono. That is not a proof the multilingual configuration or the actual
full stereo transform code is publicly downloadable.

The paper's spatial benchmark created a narrower dialogue center, wider music,
and broader-position effects using gain panning, short channel delays and
mid/side manipulation. Joint peak normalization avoids clipping and ensures
additivity of transformed references. **This category-to-position relationship
is an exploitable shortcut** for games. A centered impact, off-axis speaker or
lateral singing music must not change semantic class. The primary test must
assign all stem categories every position and delay independently and hold out
families/positions; preserve common gain and assess absolute intensity.
A stereo model should also be challenged on truly stereo assets and separately
labeled physical event movement (not implied by static panning of stems).

Reported K8 scored mean SI-SDR 9.50 dB and SFX SI-SDR 8.00 dB, with SFX
SI-SDRi 17.26 dB and mean inter-channel level/time/coherence errors
.401 dB / 139.3 microseconds / .053. K16 mean SI-SDR 9.03 dB. Same
paper's newly trained stereo BandIt mean SI-SDR 9.43 dB, not a comparison
of the public mono BandIt checkpoint. The K8 CPU RTF .014 was measured
on a 10-second stereo clip on Xeon 8358P and amounts to ~140 ms processing
for that clip if the reported factor is taken literally; K16 .012 is
~120 ms. Neither gives per-hop execution time, scheduling tails, causal
delay, startup or interactive availability.

### Technical risks and proposed discriminating tests, not an implemented model

Real masks have a structural limit: given complex mixture `X=D+M+E`,
a positive per-bin mask retains `arg(X)`, not independently `arg(E)`.
If E and nuisance cancel in a bin, the resulting estimate cannot recover
the missing signal by a scalar mask. Further, two masks in series multiply,
so attenuation by the first stage cannot generally be repaired by the second.
A clean-source oracle magnitude-mask/phase-corrected oracle comparison can
quantify this ceiling with identical physical effects, especially same-bin
same-side events and out-of-phase stereo. This is not permission to invent
silent events. Shared magnitude, real/imaginary/cross-channel phase information,
bounded complex-mask or direct residual options should be individually
ablated, with absolute amplitude and no-hallucination constraints.
A sum-consistent training mixture alone does not mathematically enforce
model-output sum consistency; explicitly measure it and test a justified
constraint or balanced uncertainty residual if helpful. Do not automatically
route mixture residual to effects -- dialogue/music leakage would bypass
suppression.

No paper-exact checkpoint transfer exists from TIGER/DBS/BandIt to this
U-Net: different representation, axes, mask heads, channels and sample rates.
Pretrained references can serve as legitimate comparative teachers/benchmarks
after rights and actual loading are verified; direct copying incompatible
tensors or treating duplicate mono processing as joint stereo is invalid.
An independently implemented small stereo cascade with explicit causality
is the strongest structural candidate to test after Stage 1 gates, not an
assertion it will learn. Compare it with a single 3-stem stereo separator of
matched parameter/compute budget and optional bounded residual/no-residual
arms so the two-stage hypothesis can fail.

## 3. TIGER-DnR — public lightweight offline reference, with release/paper drift

[Full TIGER paper Appendix D](https://arxiv.org/html/2410.01469v1),
[official MIT LICENSE](https://github.com/JusperLee/TIGER/blob/main/LICENSE),
[official inference script](https://github.com/JusperLee/TIGER/blob/main/inference_dnr.py),
[model source](https://github.com/JusperLee/TIGER/blob/main/look2hear/models/tiger_dnr.py),
[card](https://huggingface.co/JusperLee/TIGER-DnR),
[released config](https://huggingface.co/JusperLee/TIGER-DnR/blob/main/config.json),
[weight metadata](https://huggingface.co/JusperLee/TIGER-DnR/tree/main) (observed revision b7a5956). The published weight pointer SHA256 is
`dd1c696e72f6adea0085ef1af640882a8260519ad666422835e387a5b4abdd2a` ([metadata only](https://huggingface.co/JusperLee/TIGER-DnR/blob/main/model.safetensors)); not independently hashed file bytes.

The paper uses prior-designed frequency bands, multiscale context and
frequency-frame attention. Appendix D's 44.1 kHz setup has 2048/512
window/hop (46.44/11.61 ms), 132 feature channels, 8 blocks,
3-second randomly remixed VAD-selected source segments, waveform plus
complex-STFT mean absolute error, AdamW at 1e-3, halve LR after 5
unimproved validation rounds, stop after 10, max 500 epochs. Its measured
SI-SDR music/dialogue/effects 7.4/15.5/6.5 dB, 1.40M parameters and
4.07 G MAC/s are paper results. 6s chunks with half overlap are described.

The released `TIGERDNR` source actually instantiates **three complete TIGER
submodels**, then reads dialogue output index 2 from one, effects index 1 from
another, and music index 0 from the third. This explains the released model
card's 4.22M FP32 parameters (file 17.1 MB), not a tiny single 1.4M deployment.
The released `wav_chunk_inference` defaults to 12s windows/4s hops,
allocates whole-file chunk tensors before evaluation, and its forward
method calls all three independently. A 6s/3s reproduction must be labeled
paper protocol, not released default. Its direct source flattens channel
alongside batch and therefore no jointly learned L/R information.
The convenience script saves at 44.1 kHz but does not enforce input rate;
resampling and channel conventions require independent audit.
The separate selected class branches do not prove mixture sum consistency
across the final outputs. Verify source order, sampling and gain; do not take
one source's internal multi-mask normalization as a guarantee for wrapper output.

Published metrics differ in more recent DBS baseline evaluation: 5.14 music,
13.51 dialogue, 3.66 effects, mean 7.44 dB and 10.8 G MAC/s for original
TIGER on DnR v2. See DBS paper Table 1. Different protocols/checkpoints and
test sets must not be ranked from unrelated paper numbers. Exact provenance
and matched DnR v3 evaluation remain necessary.

## 4. DBS-TIGER-DnR — adaptive frequency partitioning, not adaptive real-time profile

[Full DBS manuscript](https://arxiv.org/html/2610.14993v1),
[official source](https://github.com/JusperLee/Dynamic-Band-Splitting),
[Apache-2.0 LICENSE](https://github.com/JusperLee/Dynamic-Band-Splitting/blob/main/LICENSE),
[released training config](https://github.com/JusperLee/Dynamic-Band-Splitting/blob/main/configs/dnr/dbs_tiger.yaml),
[model card](https://huggingface.co/JusperLee/DBS-TIGER-DnR),
[weight metadata](https://huggingface.co/JusperLee/DBS-TIGER-DnR/tree/main) (revision 22da7d4). The author [registry API metadata](https://huggingface.co/api/models/JusperLee/DBS-TIGER-DnR?blobs=true) was actually retrieved: full revision 22da7d4cd3ea63f9365181008bff1c0d2ab6fb2b, 1,013,702 listed F32 parameters, exact weight file 4,111,836 bytes, pointer SHA256 `3d8205743f2a6f5a6704f5d4104d7cf5bf7bf02dab2fd728da31f4c69225cadb`. No file bytes fetched.

The architecture predicts mixture-dependent band partitions under a fixed
128-token budget. Hard ranked boundary choices, content-dependent pooling,
token expansion/smoothing/refinement and complex mask decoding preserve a
different kind of acoustic structure than a fixed-band U-Net. Paper reports
1.0M parameters but **31.6 G MAC/s** for DnR (more than static 128-band
TIGER 20.4), and model card Safetensors 1.01M FP32/4.11 MB. Small storage is
not tantamount to low CPU execution cost. DnR v2 test card (973 tracks):
music 7.78, dialogue 15.90, SFX 6.70, mean SI-SDR 10.13 dB. The official
loading example explicitly averages stereo to mono; output ordering music,
effects, speech. Not usable directly on a stereo player without substantial
redesign. Independent channel application is not joint processing.

Released config: 44.1 kHz, STFT 2048/512, 132 output width, 256 input width,
8 blocks, 5 upsampling layers, 3 output sources, 4 frequency regions (32 max
bands each). Trains with 3s segments, gain range ±10dB, drop probability .1,
normalization enabled, 10k iterations/epoch, batch 1, 4 GPUs FP32,
waveform+complex-STFT MAE plus .01 boundary ratio penalty, AdamW .001,
plateau factor .5, patience 5 and early stop 10, 500 epoch maximum; exact
inference config 6s window/3s hop. It is not a causal model just because
boundaries are called dynamic: boundary scoring uses segment information,
and changing partitions between windows may alter continuity. Test time
variation and boundary transition with fixed stereo cues in any future
adaptation. Model config metadata sidecar listed but direct retrieval
temporarily unavailable; official YAML and card were readable.

## 5. BandIt / BandIt v2 — important offline benchmark, not small deployable model

V1 primary: [full manuscript](https://arxiv.org/html/2309.02539v2),
[author source](https://github.com/kwatcharasupat/bandit),
[Apache-2.0 LICENSE](https://github.com/kwatcharasupat/bandit/blob/main/LICENSE),
[official weights, DOI 10.5281/zenodo.10160698](https://zenodo.org/records/10160698)
explicit **CC BY-NC 4.0**. Source license alone does not cover weights.
Model has a shared encoder with 8 alternating time/frequency residual GRU
pairs (16 layers), 128-dimensional embedding, psychoacoustically defined
possibly overlapping bands, weighted recombination and separate complex
mask heads. 64-band versions about 37M parameters. Trained on mono 44.1kHz
DnR, 6-second chunks, 1s validation/0.5s test hops, 100 epochs with 20k
samples/epoch and Adam .001, LR factor .98 every two epochs, gradient
clipping norm 5. Loss variants include combined waveform and complex-STFT
L1 and L1SNR. Published code/weights and architecture may be studied, but
NC weights cannot enter production-intended training/distillation without
separate sufficient rights.

V2 primary: [DnR v3 paper §IV](https://arxiv.org/html/2407.07275v1),
[author repository](https://github.com/kwatcharasupat/bandit-v2),
[Apache-2.0 LICENSE](https://github.com/kwatcharasupat/bandit-v2/blob/main/LICENSE),
[exact model configuration](https://github.com/kwatcharasupat/bandit-v2/blob/d5563d9031e95fdaa3e5a73d5020b9a0df61adb6/configs/models/bandit-mus64.yaml)
(obtained metadata/code only, Git commit d5563d9031e95fdaa3e5a73d5020b9a0df61adb6, tree 5ff17eb28addb75a7ca8551e6a38f60b970b53c4),
[official inference entry](https://github.com/kwatcharasupat/bandit-v2/blob/main/inference.py).
Same general design as v1, native sample rate now 48 kHz. Exact config:
single channel; musical 64-band split, 8 bidirectional GRU recurrent modules,
128 embedding / 256 recurrent dimensions, MLP 512, complex mask, frequency
weights, centered reflective Hann 2048 window and 512 hop, normalized STFT.
These are offline temporal recurrences. The DnR paper explicitly explains
that pseudo-mono per-channel inference can affect spatial phase coherence.

Training recipe independently samples 8-second stem chunks, recomputes
mixture, 200 epochs, 16,384 batches per epoch across 8 A100 40 GB GPUs,
batch 8 per GPU, gradient checkpointing, AdamW 1e-3 decayed .99 per epoch.
Mixed-precision attempts were unstable in this published setup; no
assumption that old RTX 2080 FP16 training will be stable or feasible.
Inference 8s / 1s overlap-add. Multilingual model heldout multilingual
median track SNR dialogue 15.8, music 10.3, effects 10.0 dB. These are
not SI-SDR or haptic-retention metrics. The released example directly
loads Lightning pickle checkpoint with non-strict state dict and CUDA
hardcoding; safe production conversion requires isolated trusted-source
loading only, strict missing/unexpected tensor check, correctly handled
output rate (script resamples but writes with original `fs`), and no
untrusted checkpoint execution.

The author links [official multilingual weight record DOI 10.5281/zenodo.12701995](https://zenodo.org/records/12701995).
It lists seven language variants including `checkpoint-multi.ckpt`,
446.7 MB, MD5 `fea2868787551b0cff36cfcf7c3622a3` (metadata only).
This version's weights are **CC BY-SA 4.0** (unlike NC v1); attribution,
modification and share-alike obligations must be reviewed against intended
use before selecting distribution/fine-tuning/distillation. Clear separate
rights decisions for datasets, checkpoint, code, results. Do not assert a
commercial legal determination absent review. Public metadata is not a
successful checkpoint load. Download no unnecessary language variants.
A source-only mono baseline is useful at 48 kHz for matched semantic quality
tests; report channel-independent processing as explicitly restricted, not
a deployment solution.

## 6. Alternatives and why they are not drop-in CASS

- [Band-SCNet, full Interspeech 2025 paper](https://www.isca-archive.org/interspeech_2025/yang25d_interspeech.pdf):
  practical evidence of stereo causal design: dual complex channels input
  (4 real features), frequency-dependent sparse compression, causal convolution,
  cumulative instead of full temporal normalization, unidirectional time
  recurrence, frequency-domain cross/narrow-band modeling. The temporal
  whole-sequence transforms of SCNet are deliberately removed. At 44.1 kHz
  4096/1024 window/hop (~92.9/23.2ms), authors report 7.79 music-stem SDR,
  2.59M, 17.59 G FLOP/s (not MACs), single-core RTF .478 from i7-13700H.
  They train/evaluate 11s segments, remixing/scaling, complex spectrum RMSE,
  MUSDB18-HQ only. It is a useful causal-architecture control/alternative;
  official author repository/weights not verified (search found [unofficial
  implementation](https://github.com/olivepicker/band_scnet_pytorch)). The
  task is music instruments, not dialogue/effects. The longer window and
  delay may be inappropriate for sharp tactile events; measure rather than
  rule it in or out. No official software/weight permission inferred.
- [HS-TasNet full paper](https://arxiv.org/html/2402.17701v1) uses both
  causal recurrent spectral and waveform branches at 44.1kHz, 1024/512,
  reported 23ms delay. 4.65 SDR on MUSDB; 5.55 with extra training,
  42M parameters, small 16M. This shows low-latency real-time stereo does
  not require a 5ms transform, and hybrid waveform branch can aid high
  frequency recovery. [Independent implementation](https://github.com/lucidrains/HS-TasNet)
  has [MIT license](https://github.com/lucidrains/HS-TasNet/blob/main/LICENSE);
  [GPU Audio](https://github.com/gpuaudio/rt3s_processor) states original
  implementation not public and uses that independent model. Do not treat
  a music-pretrained source as a CASS pretrained model or download rights-
  unclear weights.
- [StemgenRT](https://github.com/sweetspotsoundsystem/StemgenRT-5.8)
  demonstrates reported 128-sample recurrent/stateful interface with short
  delay, but its [author model card](https://github.com/sweetspotsoundsystem/StemgenRT-5.8/blob/main/MODEL_CARD.md)
  acknowledges previously used development passages, regressions and
  residual-other design, not independent CASS evaluation. Its explicit
  [weight license](https://github.com/sweetspotsoundsystem/StemgenRT-5.8/blob/main/WEIGHTS-LICENSE.md)
  is CC BY-NC-SA 4.0, includes commercial-recording training provenance,
  while software MIT. No use of those weights for intended commercial
  training/teacher, and no training audio retrieved. Architecture timing
  ideas only. Claimed 5.782ms combines 128 input samples and 127 alignment
  delay at 44.1kHz; actual host/hardware delay and jitter unverified.
- [DeepFilterNet source and stated code+weight licenses](https://github.com/Rikorose/DeepFilterNet);
  [GTCRN source](https://github.com/Xiaobin-Rong/gtcrn) and model
  [code](https://github.com/Xiaobin-Rong/gtcrn/blob/main/gtcrn.py):
  speech enhancement only, latter 16 kHz cannot preserve above-8kHz content.
  Its small causal feature and grouped recurrent state design is instructive
  but task mismatch and prior destructive subtraction failures rule out
  simply subtracting its speech output as a new solution. DeepFilterNet
  supports 48kHz but has the same two-category mismatch; keep failed legacy
  inverse-estimator result, don't restart without demonstrably new hypothesis.

- [RT-STT full paper](https://arxiv.org/html/2511.13146v1) is another
  light causal stereo music architecture reference (<0.4M, 23ms delay,
  5.17dB SDR on MUSDB18-HQ); temporal-only single-path TFC-TDF bottleneck
  and joint decoder channel expansion avoid four separate source models.
  Original licensed implementation and weights were not established by the
  search. Parameters alone are misleading: [Analog Devices DSP study](https://arxiv.org/html/2609.12201v1)
  estimated 11.4 G MAC/s for RT-STT due to frequency-bin weight reuse.
  Their own gated complex FIR separator reportedly runs within an 11.6ms
  frame on an embedded SHARC-FX, but its block-trained comparison that
  scored 3.93dB in offline chunks collapsed to silence within about 2s of
  continuous streaming. Train/infer continuous carried convolution/recurrent
  state equivalently and explicitly test long streams; merely passing a
  short segment is not proof. They found a measured benefit from causal
  short complex filtering over a single multiplicative mask. This motivates
  a bounded temporal-filter investigation only if the simple cascade fails a
  diagnosed pointwise-mask limit; no implementation or licensing permission
  inferred from the article.

Other candidate model classes (large music separators, text-conditioned
SAM Audio, general offline source separators) can benchmark audio separation
but generally require music-oriented labels, source queries, more context or
more resource; not privileged oracle inference or deployable architecture.
No evidence of a public, genuinely lightweight causal joint stereo CASS
pretrained checkpoint has been established among the examined sources.

## 7. Latency, streaming equivalence, and measurement plan (Stage 1F)

A 5ms renderer block at 48kHz is 240 samples per channel. A 512-sample
separator hop is 10.667ms, and its 2048-sample transform is 42.667ms.
The ratio 512/240 is not integral, so timestamped ring buffering/accumulation
must not round or repeatedly drop samples. Example: over 16 separator hops
8192 samples correspond to 170.667ms; arbitrary renderer delivery boundaries
must preserve all samples/features and alignment. Model cadence and
renderer cadence are independent clocks. A longer analyzed past context
does not necessarily add future delay.

Distinguish:
1. **Algorithmic delay**: available input frames and deterministic future
   dependencies, reconstruction/readout/overlap; on centered 2048 STFT
   alone, the frame center nominally requires 1024 future samples
   (21.333ms). Causal left-window framing removes centered future dependence
   relative to frame ending time but reconstruction output may still wait for
   overlap-add coverage. Do not add speculative layers to a total latency.
2. **Execution**: per-hop feature extraction, inference for both stages,
   optional Network 3, reconstruction, device transfer/session overhead.
   RTF below 1 is necessary for sustained processing but alone cannot
   establish deadlines, jitter or queue growth.
3. **End-to-end**: capture/buffering, feature timestamp age, path selection,
   renderer block, transport/provider and hardware response. Measure on
   absolute input/output timestamps; separately report latency-compensated
   waveform/event error. The player's listening audio remains untouched.

[Adapting offline models to streaming context, Sechet et al. (2026)](https://arxiv.org/abs/2609.35397)
offers another useful methodological challenge: read a single output hop at
a fixed position in a rolling offline-model input. The authors show latency
depends on readout location, not merely context length, but recomputing large
context at every hop is expensive; their abstract reports only HT-Demucs
faster than real time on GPU among tested streamed models. Full PDF was independently retrieved and read. Their rolling-window method
uses a one-hop readout at `C-W-kH` with algorithmic delay `W+kH` (past
context C, STFT window W, hop H); below W some synthesis frames rely on
reflection padding. Sweeping 23.2ms to 3s, they observed ~1.5dB quality loss
from 93ms to 23ms, median RTF .89 HT-Demucs, 1.59 SCNet, 1.57 DTTNet on
RTX 5080 batch 1, with DTTNet measured only for one of four models. Fine-tuning
readout-only loss gave at most .1dB versus matched unconstrained fine-tuning
in this experiment. This suggests a controlled sliding-readout latency/quality ablation on a
reference model (if rights approved), not a shortcut to deployable model.

Proposed experiments **only after Stage 1 GO**:
- Explicit causal or declared bounded-future architecture: frequency-only
  compressions and causal temporal kernels/cache or a small unidirectional
  recurrent state. Preserve stereo real/imaginary or cross-channel phase cues
  in joint features where demonstrated useful. Group/channel normalization
  may use current frequency/channel statistics but must not aggregate future
  time; replace or scope global statistics. Time pooling/transpose-convolution
  alignment must be proved rather than assumed. Single shared analysis for
  cascade; stage-local operations use aligned intermediate spectrum. Compare
  shorter/wider transform and optional causal multiresolution envelope detail;
  42.7ms full-band window is a literature starting point, not fixed budget.
- Prefix invariance: feed identical prefix with different future suffixes,
  reset model between examples and compare every committed output sample
  or feature through declared allowed lookahead. Measure earliest affected
  sample for impulse at varied positions around frame/chunk boundaries.
  Randomize chunk sizes, run long stream versus concatenated one-shot causal
  reference, compare startup/final flush and restart state. Check actual
  interpolation and overlap normalization for gain/time shifts. Exact offline
  symmetric model cannot be expected identical to a newly causal graph.
- Benchmark fixed and variable block queues, per-hop P50/P95/P99/max,
  memory/allocations, context-state byte count, long-session CPU/RAM and
  concurrent gaming-equivalent load. Check no growing backlog, catch-up
  effects or output after discontinuity; freeze timestamp alignment and
  gate fallback to deterministic existing renderer when model unavailable,
  stops or misses deadline. Do not run inference, model loading, file or
  network operation on real-time renderer thread.
- Before selecting latency thresholds, collect deterministic fallback
  render onset/output distributions and device transport baseline; compare
  separator-added delay/false-activation trade-off on impulses, quiet sounds,
  periodic sustained sources and moving events. Record compensated and actual
  event onset, direction, envelope and recovery separately. Native hardware
  feel remains local-only. CPU inference target; optional GPU/NPU only with
  real verified execution provider. No Qwen, network or game-specific profile
  required by fallback.
- Training PyTorch FP32 reference then carefully test available CUDA FP16
  or other precision against strict finite-gradient/resume and quiet-signal
  metrics. RTX 2080 Turing is not the A800/A100 and has 8GB; no time or
  memory scale prediction from literature throughput. ONNX CPU export should
  test persistent state and output parity against actual framework: complex
  ops/STFT/ISTFT and adaptive TopK can require explicit real/imaginary or
  external analysis and tested equivalent transforms. Compare FP32,
  candidate FP16/INT8 per actual operator support, not parameter storage ratio.
  Hold streaming state/normalization, input/output scaling, absolute gain,
  no hallucinated PCM and phase-sensitive cue parity across export.
  CPU headroom, runtime provider availability and Windows/native measurements
  remain unverified; no minimum-system requirement or fixed duration inferred.

## 8. Recommended research decisions (provisional; parent records formal gate)

1. Investigate an independently specified **LiteCASS-inspired joint stereo
   causal/bounded-lookahead cascade**, comparisons with matched single
   three-stem stereo model and clearly isolated optional residual. The
   exact LiteCASS implementation/checkpoint is not available in verified
   evidence and its offline throughput does not qualify interactive use.
   Evaluate the Band-SCNet causal design as alternate if the small cascade
   fails a materially different hypothesis.
2. Reference quality only: consider DBS-TIGER (smaller weight download,
   higher compute, mono v2), TIGER release (3 networks, release/paper
   discrepancy), and if rights review supports it multilingual BandIt v2
   (correct v3 semantic benchmark, large offline model). No guaranteed
   teacher/stereo/real-time result and no assumption pretrained weights
   transfer. NC models expressly excluded from production weight path.
3. Require tests with held-out DnR v3 sources at any position and later
   movement, exact additive reference, loudness and spectrum retained,
   dialogue and music interference **and** quiet-effect recall,
   false-positive silence/music/dialogue energy, absolute gain, timing,
   stereo coherence and directional errors. Evaluate against unfiltered
   deterministic renderer and bounded clean-informed reference, and compare
   same source panels with clean-input oracle to localize renderer losses.
   Use held-out sources independently of training and no final-test tuning;
   freeze test seeds, matching thresholds, per-category failure cases and
   confidence intervals. Never promote average SI-SDR alone. The historical
   production gates of >=90% physical retention, >=90% quiet-effect recall and
   >=15 dB dialogue and music suppression remain unchanged. POC may establish
   a smaller credible gain against frozen criteria without relabeling that as
   production qualification.
4. Keep offline adaptive LLM confined to engine path, physical relevance
   enhancement separate from semantic separation and native/controller output
   independent. Don't train until DnR v3 actual required subset plus rights,
   Network 3 supervision and all Stage1 approval gates complete. No model
   downloads, purchases or experiments were started in this audit.
