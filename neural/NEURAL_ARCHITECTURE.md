# Neural research architecture: verified boundary and proposed tests

Status: Stage 1 research, not a qualified candidate. Base source `5368aa63ce2009fb3eae07ba75feee9518e14c54`, remote equivalent `9b64ee65226cefb9f2d7c27acdf6eec7df2169f3`. Stage 0 actual cleanup evidence is in [NEURAL_STAGE0_VERIFICATION.md](NEURAL_STAGE0_VERIFICATION.md). [Original master prompt](NEURAL_MASTER_PROMPT.md), [correction addendum](NEURAL_MASTER_PROMPT_CORRECTIONS.md), [historical SPEC](SPEC.md). No product deployment now. No data/model bytes or training authorized by this source audit.

## Actual production execution path (source audit)

| Boundary | Actual implementation | Consequence for research |
|---|---|---|
| Local audio | `src/HapticBridge.Audio/Wasapi/SpatialOutput.cs` `LocalSpatialAsync` uses `WasapiPacketContinuity`, endpoint or process loopback, 240 stereo frames (480 signed shorts) at 48 kHz, `EventClock.Submit`, `SpatialSessionRenderer.Render`, `PcmFrameQueue`, rear-channel writer. `NativeSessions.Occupied` suppresses synthesized output. | Future separator sees only a private copy of mixed PCM; never modify listening endpoint or native PCM. Capture cannot block on model. Local native priority uses `NativeSessions.Occupied`, not the wireless sample latch. |
| Wireless audio | `src/HapticBridge.Audio/Wasapi/WirelessHapticServer.cs` local functions `CaptureListeningAsync` / `Copy` forward listening packet independently and submit PCM to `EventClock`; renderer output is packed into haptic queue only if native priority and diagnostics do not own output. | Keep original packet bytes, packet ordering and source timestamps separate from any new haptic-side preprocessing. In particular the submitted span is an alias of the same listening packet subsequently forwarded; copy it before asynchronous processing and never mutate it in place. No new controller protocol. |
| Ownership | `src/HapticBridge.Core/Spatial/Live.cs` `NativePriority.Observe` signed sample magnitude strictly >8, 300 ms latch. `EventClock` uses one ownership result per 5 ms block; its 8-slot bounded queue is used only with a non-null feed. No-feed Submit calls rendering synchronously. `OwnedBlock` does not expose original/synthetic/continuity-repair source kind or capture sample indices. `RouteProfiles.cs` `SpatialSessionRenderer` switches/reset separate instances only when configured with a separate fallback; legacy hybrid can still receive events. Exclusive engine receives zero mixed PCM, qualified mixed-only fallback receives no events. Existing age bound is not permission to delay AI; the future worker handoff must be explicit. | Native authored > exclusive/approved engine > future qualified AI-assisted mixed fallback > deterministic mixed fallback. On all ownership transitions (acquire and release: native local occupied, wireless native latch, diagnostics, exclusive engine), invalidate pending epochs, flush delayed output, reset temporal state; native and exact per-effect events bypass separation. Wireless renderer may still advance while suppressed today; any new AI state needs explicit reset. Restrict AI to verified mixed-only blocks, never legacy hybrid or any event-owned block. Preserve diagnostic arbitration and existing latch. |
| Adaptive offline profiler | `RouteProfiles.Load` returns null for `MixedStereo`; `Store` rejects a mixed route; `ObservationConsent.Select` distinguishes opt-in engine learning vs independent mixed diagnostics. `MainWindow.Games.cs` loads exact game adapter profile and manages worker. | No LLM or game-specific model prerequisite for fallback. Previously unknown game uses universal fallback. No gameplay Qwen. No fallback observation enters engine profile. |
| Deterministic full-spectrum renderer | `SpatialEngine.Render` accepts 480 signed PCM values, `Router.Analyze` then `Synthesize`; V1 still selectable. Four broad and 14 fine bands; actual `Router.FineCenters` and `EventSpectrum` keep per-side energy, rise, covariance, direction and bounded carrier/envelope routes. | Do not downmap twice or feed low-band/single-vibration values. Use same strengths, same synthesis, and represent ambiguity. Stereo estimates lateral evidence only, no invented elevation or distance. |
| Existing research interface | `TactileEvidence.cs`: `Bands=18`, `Fields=7`, `Length=128`; per band left/right RMS, left/right flux, pan, correlation, aggregate flux, then signed interchannel delay samples (-32..32 integer) and confidence [0,1]. `SpatialEngine.ObserveTactile` exports analyzed evidence; `RenderTactile` imports it and calls same `Synthesize` without re-analysis. Separate instances required: ObserveTactile analyzes but does not advance the render frame, while imported evidence does not advance waveform filters. Do not interleave Render/RenderTactile on the same state without demonstrated synchronization or explicit resets. Only fine V2 with stereo fallback. `TactileEvidence.Valid` requires bounded finite ranges, guard variants never exceed bounded observed per-side/bank energies; adjacent redistribution cannot cross grips/banks. | Candidate optional N3 can consume from the same analyzed separated effects once and return validated device-independent evidence; avoid waveform reconstruction and second filtering. Research-only until parity, added value and independent guard analysis. The 18 overlapping analysis bands are not independent physical motor bands. Evidence bounds can lose cancelled quiet effects; the earlier clean-informed feasibility did not establish learned recovery. Valid checks range/finiteness, not cross-field consistency; the guard retains predicted pan/correlation except certain symmetric or absent side cases, so even bounded RMS may steer incorrectly. Broad/fine banks overlap and independently bounded squared RMS is not actuator or physical input power. Guard against arbitrary opposite-direction predictions and inconsistent coarse/fine texture. Concrete source-level falsifier to reproduce in a Stage 2 test: observed band L=.1/R=.02, pan=-.9, corr=0; prediction retains equal bounded levels but pan=+.9, corr=0. Both sides nonzero and not symmetric; BoundCore leaves predicted pan, ImportEvidence may steer wrong. Stage 0 preserved guard behavior, not safety of free predicted directions. Do not silently cap actual physical source strength at the contaminated mixture when that destroys information; compare per-band vs adjacent guard and quantify false output. |
| Provider boundary | Windows writes signed 48 kHz rear-channel PCM or wireless frame. Existing Android `NativeStereoStream`/`FirmwareNativePreview` Profile E, `SensaHdPlayback`/`SensaHdCapabilities` Profile F and G, `SensaUniversalProvider` and route-specific `SensaHdOutput`/`HyperSenseOutput` handle mapping, envelope/transients, wire encoding, capability negotiation, calibration and safety. `tools/test-spatial-providers.sh` existing digital provider path. | One device-independent stereo representation; no model per controller, no made-up actuator responses, no new provider. Stage0 measured quiet E digital peaks 53/36 while tested F/G reports were zero; software output is not physical feel. Provider tests must separately characterize real low-strength limits; no arbitrary boost to make benchmarks pass. |

## Preferred hypothesis and alternatives

1. N1 joint stereo physical-audio representation: input signed stereo normalized with invertible absolute scale, shared analysis, estimate two stereo audio groups (dialogue, non-dialogue) at aligned sample time. N2 splits non-dialogue into stereo music and effects, retaining N1 intermediate supervision. Use exact published architecture/weights only when independently verified lawful and shape-compatible; evaluate direct three-stem alternative, positive/negative/hybrid extraction, simpler separator+deterministic renderer. Do not assume published offline throughput is streaming. Mono duplications are tests/early training only, not a stereo qualification.
2. Candidate N3 separate device-independent enhancement: analyze separated effects once with existing `ObserveTactile` (or independently equivalent analysis proven to preserve scale/timing); prefer bounded per-side intensity, texture and envelope corrections to the aligned separated-effects observation; preserve or consistently derive dependent pan/correlation/timing, not unconstrained regression of all 128 values. Derive coherent broad/fine fields and test asymmetric pan/correlation sign, antiphase ambiguity, random/inconsistent/NaN/zero inputs, clean weak cues cancelled by mixed content and simultaneous transients; actual renderer output/strength/direction must be checked, not merely Valid/Bound. If evidence requires a richer representation, document and prove an import contract. Validate clean-input added value over same clean-separated deterministic renderer before integrated tuning, not teacher imitation alone. N3 is not an audio separator, device-specific motor model, or runtime Qwen. Separate training/ablation against no N3; reject if no justified added value or supervision eligibility. No new haptic code before Stage 1 gate.
3. If a waveform-only separator outperforms the cascade, select only with measured reason and record decision. Keep private listening copy unchanged, reconstruct separated audio only for separation/evaluation, no audible fidelity requirement on N3. Native game haptics/engine metadata never pass through N1–N3. Ambiguous fields should not hallucinate events.

## Proposed real-time handoff (not implemented)

A later qualified model would operate on bounded copied capture buffers on its own worker. Each result must carry exact source-kind (genuine capture, continuity-repair inserted sample, or synthetic tick), monotone sample interval, algorithm delay, continuity and generation/ownership epoch; receipt TickCount64 is not sufficient because multiple blocks share a receipt. Existing callback lacks this explicit contract, so provide a tested nonblocking handoff only after Stage 1. Do not submit synthetic EventClock silence to model as if game PCM existed. For AI-enabled mixed sessions evaluate a fixed bounded delay shared by AI and an aligned original-V2 fallback sample ring; every sample interval consumed once, on deadline miss use same-index preserved PCM and invalidate stale result/reset model as required. Never emit real-time current V2 then replay an older result. If immediate fallback is necessary, explicitly discard pending intervals and reset (measure the monotonic gap); never catch up or replay. Ordinary fallback-only session retains original latency. Native priority remains immediate, not delayed for AI. On format/discontinuity/ownership transitions, model corruption or unavailable model, clear queues and stale state; reset any separate observer/render instances. Account for lookahead/FFT window, hop, framing, overlap-add/filter delay, scheduling, queue age, inference, renderer, transport/provider and physical delay separately. Native priority path retains existing signed threshold and latch. Measure CPU-only common setup and peak/p95/p99/worst/allocations/drops under multiple sources and sustained load; optional GPU/NPU only if independently validated. Target 48 kHz stereo, test supported resampling and preservation of 20–20k range; no invented hardware capabilities. Initial historical direct-neural P99/5 ms targets stay recorded in SPEC; updated separator latency must be measured and reviewed, not inferred from the 5 ms renderer cadence.

## POC design constraints (preregistered procedure, not measures)

- Stage 1 cannot pass until actual eligible official DnR v3 train and held-out subset decoding/aligned stems verified, with no protected music fetch and original family/variant duplicates excluded. No regenerated/toy/earlier-DnR substitutions. Official DnR is mono; separate spatialized derived tests and true stereo independent sources. Freeze independent DnR/game recording families and transform recipes before model selection. Report content rights, split, sample/clip/event counts, confidence intervals. Stage 2 training prohibited if prerequisite gate NO-GO.
- Baselines first: actual same build unfiltered V2, clean-source deterministic oracle, candidate pretrained foundations, N1-only/direct simple separator, N1+N2; matched strength and same source/transform/mix/seed. Raw acoustic metrics before tactile: include pass-through effects, zero output and oracle baselines; actual all three D/M/E stems and N1 non-dialogue target; signed stereo alignment, absolute amplitude/envelope error, per-stem SI-SDR with silent handling, residual interference, mixture reconstruction under identical mastering and quantization, stereo level/phase/coherence, SNR-stratified event recovery. Lock common sample alignment/scale beforehand, never posthoc per-example lag/gain adjustment. No gain-normalized score alone, no privileged inputs, no clipping/mastering mismatch. Separate dialogue/music-only negatives and same-side/same-band quiet effects, moving/diffuse/ambiguous cases; no waveforms fetched before rights gate.
- Actual tactile eval: use same `NeuralLab` reference and rich replay bridge; paired nuisance vs mixture through same renderer and exact per-effect clean targets, do not assume subtraction of nonlinear rendered PCM perfectly isolates effects. Freeze exact event tolerances and meaningful quiet threshold against measured digital baselines before final evaluation; report reference-silent separately, direction and excess gain, onset/duration and wave/envelope error, effect precision/recall and false activation energy. Report physical-only, mixed, quiet, nuisance, direction, temporal, individual strata and confidence, no selective subset after test. Original production goals >=15 dB isolated dialogue/music, >=10 dB resolvable nuisance mixtures, >=90% useful isolated amplitude/quiet recall, >=95% resolvable lateral direction, relative intensity ≤10% distortion absent justified deliberate transformation, zero invalid/silence/listening modification/native interference unchanged. Historical timing targets retained separately; no POC gate invented as production evidence.
- For representative POC choose predeclared paired meaningful improvement vs unfiltered V2 in mixed physical retention, quiet effect recall and suppression simultaneously, with confidence/variance and controlled false activation plus no unjustified intensity/direction regressions; derive concrete target and tolerance from development baseline (not final heldout) and lock prior to any learning/final evaluation. Require adequate nonempty strata and separate clean-informed feasibility, controlled training-set overfit then unseen recording-family generalization. A reduced POC need not hit all production targets but must show heldout improvement and learnability, not merely lower loss. N3 clean-input and integrated added value vs separator+deterministic renderer required independently, including supervision sources/ablation and no hallucinations. If no legitimate labels or gate fails, STOP; physical preference/actuator verification local later. User’s 175 GB working limit and >=25 GB free plus no local training now retained.
- Recheck every requirement independently, checkpoint scope/commit/test command and stop at verified handoff or genuine NO-GO. Current Stage 1 source audit only; actual separation availability, rights, data decode, architecture and POC acceptance remain OPEN. This is a preregistration procedure, not calibrated numeric POC thresholds; if DnR rights/decode fails, baseline calibration and threshold locking cannot take place and Stage 1 stays NO-GO. If gate succeeds, before Stage 2 final evaluation lock exact paired event/projection/timing/window and false-activation metrics, development-derived quiet measurability cutoff, nonempty per-stratum counts and source-family-clustered confidence intervals; require simultaneous improvement in mixed physical retention, quiet recovery and unwanted attenuation against the same independently frozen baseline. Record all failed strata. N3 requires independent meaningful timing/envelope/texture/intensity benefit and no regressions on clean and actual separator outputs, legally usable separate supervision and later blinded physical preference.

## Causal subband experiment

[Implementation](research/prototype/subband.py) adapts the
[LiteCASS hierarchy and subband layout](https://arxiv.org/html/2609.23453v1).
The engineering candidate uses four folded bands, two frequency reductions,
skip-connected nearest upsampling and four cached bottleneck frames in
each head. Its 20,960 parameters at width 16 make this a small pilot.
It cannot settle the capacity or performance of the published million-parameter
system. Joint signed asinh and log magnitude use fixed scale. DC and Nyquist
remain real. N2 receives the predicted complex residual, with gradient flow
through N1. The complementary estimates sum to the mixture. A bounded imaginary
correction can rotate phase but cannot recover missing evidence at exact
cancellation. The direct arm uses three joint masks with zero-sum imaginary
parts. The context arm adds a unidirectional full-spectrum GRU logit bias.

The existing sqrt-Hann 512/128 WOLA carries state between frames. At 48 kHz,
the worst future dependency is 511 samples. A full 240-sample output block
can require input through sample 639 at startup. Waiting three 5 ms ticks
after the first chunk provides space for that dependency plus processing.
[Playout](research/prototype/deadline_replay.py) simulates this delayed choice
with an epoch and sequence index. Its cloned tensors and Python checks belong
only in replay. No live capture, device ownership or renderer thread changed.

## Maintainer-selected final architecture direction (2027-01-01)

The current maintainer decision selects the production architecture below.
This direction is no longer an open-ended hypothesis; numerical capacities
remain starting targets that require measured quality and performance.

| Component | Selected architecture | POC target | Initial production target |
|---|---|---:|---:|
| N1 | Independent causal joint-stereo frequency U-Net, dialogue/non-dialogue outputs | ~100K | ~450K |
| N2 | Independent causal joint-stereo frequency U-Net on N1's non-dialogue residual, music/effects outputs | ~100K | ~500K |
| N3 | Gated multiscale causal residual TCN, six width-32 blocks, kernel 3, dilations 1/2/4/8/16/32, cached state and multiscale fusion | ~10K | ~30K |

N1/N2 preserve stereo phase, relative level and transients through aligned
intermediate supervision. N1 must retain quiet physical effects beneath
dialogue. N2 must retain quiet effects and overlapping transients beneath
music. Both stages must pass isolated recognition before curriculum
advancement. Train each head against explicit source masks and source stems
before cascade fine-tuning where useful. Do not infer architecture failure
from a loss curve or an unlearned undersized experiment.

N3 enhances existing physical-effect information and feeds the existing
deterministic spatial renderer. At the specified 5 ms feature interval, six
kernel-3 blocks add 126 past intervals (630 ms) with no future neural
lookahead. Keep independent left/right evidence and enough spectral/tactile
detail to preserve timing, attack, sustain, decay, texture and moving or
simultaneous effects. Use bounded residual changes; the renderer continues to
own synthesis, calibration, capability adaptation and hardware output. The
Cluster material experiment remains exploratory: its mono audio and
accelerometer windows are not aligned stereo controller-drive ground truth.

The current N1/N2 POC in [`subband.py`](research/prototype/subband.py) uses
ordered-frequency input and the same stateful causal mask mechanism for the
baseline and longer-context comparison. The baseline's five-frame temporal
kernel has four cached past frames. The multiscale arm adds six dilation
blocks. Its per-head support is 130 feature-frame intervals plus analysis
window, about 357.3 ms; N2's residual cascade can compose to about 704 ms of
past input support. Both have zero future feature-frame dependency. The
shared WOLA path still has up to 511 samples (10.65 ms at 48 kHz) of analysis
lookahead; this is separate from neural lookahead and total latency.

Ordered frequency layout keeps all 256 non-Nyquist bins contiguous through
the local frequency convolutions. The older packed layout maps each 64-bin
chunk into separate channels, so its local filters cannot cross chunk seams.
Current parameter counts are 82,086 per baseline head (width 48) and 84,126
per multiscale head (width 40); they are near the 100K per-stage POC starting
budget and are not evidence for the 450–500K production models. The current
U-Net keeps channel width constant across two frequency reductions; exact
published LiteCASS reproduction and production scaling are unverified.

The signed real-mask parameterization can represent isolated 0/1 masks with
zero imaginary phase correction. The initial direct binary run nonetheless
failed recognition: N1 collapsed to all-negative under an unweighted
one-positive/two-negative source mix; N2 did not recognize its positive music
class on the one-family validation set. A same-budget class-balanced baseline
also failed: N1 validation balanced accuracy was 0.546 and N2 was 0.508. This
is a supervision/optimization investigation, not a representation rejection
and not a representative DnR gate pass.

All original acceptance thresholds, frozen-heldout rules, licensing and
provenance constraints, actual renderer scoring, native priority and hardware
boundaries stay unchanged. Full DnR v3 representative qualification remains
mandatory. The limited Cloud source panel and current POC experiments do not
satisfy that qualification, authorize production training, or activate a
learned fallback.

### Implemented N3 TCN POC

[`n3_causal_tcn.py`](research/prototype/n3_causal_tcn.py) implements the
selected six-block causal depthwise-separable gated TCN over the existing
128-field stereo-aware tactile-evidence sequence. It uses dilations
1/2/4/8/16/32, early/intermediate/deep gated fusion and an explicit per-band
bounded log-gain residual. It applies the same band gain to left/right RMS,
left/right rise and aggregate rise; pan, correlation, interchannel lag and
confidence pass through unchanged. The gain cap is an explicit development
parameter, and output gains are limited to the existing evidence field bounds.

At width 20 the POC has 10,918 trainable parameters; at width 34 it has
27,116. The six blocks cache 126 past feature frames (630 ms at 5 ms per
frame). Zero-initialized output weights make the untrained model exactly
identity. Five targeted tests pass for both budgets, cache/chunk parity,
future-prefix invariance, bounded fields, unchanged spatial fields and
invalid timing rejection. No valid aligned training target is yet established
for this 128-field interface; the existing Cluster mono contact/accelerometer
records remain exploratory and do not train or qualify this TCN. No weights,
renderer integration or physical-output claim exists.

### N1/N2 POC4 and measured CPU execution

The binary-mask POC4 used the signed-complex output constraint with a
class-balanced, per-example energy-normalized complex reconstruction loss.
Both heads fit the small training panel; neither has shown reliable
source-family generalization. The matched 200-update comparison is recorded in
[N-020](NEURAL_DECISIONS.md). The multiscale arm is a research comparison, not
a change to the maintainer-selected architecture. It improves the validation
FX subgroup for N1 while worsening N1 dialogue/music and both N2 groups.

| Variant | Head / isolated target | Train family-macro error | Validation family-macro error | Validation weighted bin accuracy |
|---|---|---:|---:|---:|
| Baseline | N1 dialogue | 0.1252 | 0.3235 | 0.4362 |
| Baseline | N1 effects | 0.0697 | 0.2104 | 0.7187 |
| Baseline | N1 music | 0.0166 | 0.2053 | 0.7601 |
| Baseline | N2 effects | 0.0028 | 0.1104 | 0.8622 |
| Baseline | N2 music | 0.0070 | 0.1920 | 0.7596 |
| Multiscale | N1 dialogue | 0.1162 | 0.3918 | 0.4317 |
| Multiscale | N1 effects | 0.0372 | 0.1322 | 0.8712 |
| Multiscale | N1 music | 0.0067 | 0.2073 | 0.7643 |
| Multiscale | N2 effects | 0.0005 | 0.2262 | 0.7667 |
| Multiscale | N2 music | 0.0029 | 0.2711 | 0.6591 |

There are 12 distinct train DX families and 12 FX families, six validation
families for each, and one music family per split. The 41 panel rows were
checked with a separate standard-library parser: file hashes match, and
family labels and source hashes are disjoint across its train, validation and
exploratory test partitions. Its test partition is not the official DnR v3
test set. No mixed-source cascade score, renderer metric or tactile
retention/false-positive gate was measured in POC4.

The two completed training runs used the same private data panel and 200
updates. Their run timers include periodic evaluation and checkpoint writes
but exclude source decoding and feature construction. The Cloud guest has
three visible CPU slots and a two-CPU cgroup quota. A small sequential
training-step benchmark found the fastest case at one intra-op thread and
class-balanced microbatch-2 gradient accumulation for both variants; full
results and run-specific provenance remain in the private handoff artifact.
This benchmark does not establish final streaming, compiled or renderer
latency.

Original DnR v3 representative qualification, frozen held-out evaluation,
source-specific rights review, all existing production gates and the
separation-plus-renderer acceptance criteria are unchanged. These isolated
mask results do not pass Stage 2 or authorize production training.

Dot continuation added fixed-shape traced-hop support for the current
baseline48 and multiscale40 ordered-frequency cascades without changing their
trained layers. The nested multiscale cache was previously incompatible with
the flat-state trace wrapper. Initialized-model numerical trace/eager parity,
reset, flush and independent stream-state tests now pass for both variants;
TorchScript deprecation and fixed-shape tracing limitations remain. Actual
trained-checkpoint latency, allocation behavior, mixed-source quality and
renderer integration are still unqualified.
