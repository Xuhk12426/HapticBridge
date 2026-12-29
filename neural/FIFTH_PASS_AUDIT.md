# Independent fifth-pass audit — 2026-12-29

No deployment, distillation, production campaign or SPEC change. This pass
audits the experiments rather than treating a new architecture as proof of
learning. The local rendering measurements are actual NeuralLab digital PCM,
not native Windows or physical-controller evidence.

## 1. Complementary latent fusion: hypothesis rejected for now

The predeclared fourth-pass experiment used the same 96 paired training
scenes (87 measurable), eight development scenes, model capacity, 200 cloud
CPU updates and independent same-side dialogue-only reserved panel. The
dual-stage arm combines aligned early and terminal mixture-only features
with observed level/rise, mixture-derived scale and local context; the
duplicate-early control matches capacity. The frozen held-out panel contains
18 intended cases (nine quiet); two quiet clean references were below the
one-PCM-count reference threshold. The remaining 16 (seven quiet) are shown
below, not silently reported as 18 measurable.

| Candidate | Strict /16 | Quiet /7 | Relaxed /16 | Nuisance dB |
|---|---:|---:|---:|---:|
| V2 | 3 | 0 | 5 | 0 |
| Dual-stage, step 200 | 3 | 0 | 8 | 11.14 |
| Duplicate-early, step 100 | 3 | 0 | 8 | 6.98 |
| Clean-informed per-band | 14 | 6 | 16 | numerical silence |

Development selection preferred random initialization in the dual-stage arm.
The changed step-200 model was frozen **as a failed-selection diagnostic**
before reserved inference. Both arms fail the original exploratory gate.
There is no successful learned model. The dual-stage gained one distinct
strict event but lost one; the control retained precisely the same strict
events as V2. All 16 measurable pairs had separate recorded source families;
paired empirical 95% difference interval for dual-stage was
[-0.1875, +0.1875]. This is descriptive, not a test of equivalence or proof
of generalization. Both arms improve amplitude-qualified directional
accuracy relative to the re-scored baseline (0.747 vs 0.577), but both fail
quiet recovery. The duplicate-early quiet median amplitude is 3.61 times
clean, illustrating why more vibration cannot count as recovery. Dual-stage
median is 0.45. Individual suppression ranges from 4.05 dB to considerably
more; the aggregate does not guarantee each scene qualifies.

The prior four-arm probe also concealed case turnover: early-normalized
gained two new quiet events and lost both existing strict quiet events.
New paired statistics expose strict gains, losses, overlap, source-family
clusters across roles, exact marginal intervals for independent cases,
cluster bootstrap descriptions, per-case nuisance attenuation and intended
versus measurable denominators. Zero observed differences are not evidence
of equivalence. No production thresholds changed.

## 2. Confirmed unreachable transient supervision

Both latent heads used sigmoid(logit) * observed, including the **observed
rise** dimension. Under steady speech, a new weak impact can have a clean
rise even when the mixed band's rise is zero. The actual C# guard permits
predicted rise up to the bounded predicted level; it does not cap against
mixture rise. The training target therefore contained mathematically
unreachable values. This contradicts the intended direct tactile
representation; it is not a shortage of model capacity.

Replayed exact clean-informed target and a target additionally clipped
only to the legacy observed-rise ceiling through the same renderer.
Active cells defined as >1e-6 and at least 3.5% of each event's maximum
target rise; relative rise residual is L2 norm of the clipped excess
divided by the target rise norm.

| Panel | Unreachable active rises | Relative rise loss | Legacy ceiling strict | Correct target strict |
|---|---:|---:|---:|---:|
| Extension training | 2,811/4,633 (60.7%) | 0.220 | 37/45 | 44/45 |
| Reserved dialogue | 1,599/2,073 (77.1%) | 0.291 | 11/16 | 14/16 |
| Duration-diverse training | 433/859 (50.4%) | 0.242 | 8/9 | 8/9 |

The reserved quiet count improves 5/7 -> 6/7 in this privileged diagnostic.
These gains are a representational feasibility correction, not learned
separation. New gain heads predict level = sigmoid(level_logit)*observed
level and rise = sigmoid(rise_logit)*predicted level. Silence stays zero,
level cannot exceed the observed field, and rise cannot exceed level;
a gradient is now available even if observed rise is zero.

Old checkpoint loading explicitly chooses observed-rise-legacy and the
prior per-grip aggregate policy if metadata is absent. Both old fusion
checkpoints replayed **identical complete score reports and PCM hashes**.
New experiment metadata binds the policy and version. No old results were
retroactively rewritten.

A matched 200-step dual-stage diagnostic changed **only the rise head**.
It intentionally kept the legacy aggregate method so a second correction
did not confound the result, and did not re-use the reserved panel for
checkpoint selection or scoring:

| Step | Legacy train strict /87 | Corrected train strict /87 | Legacy dev strict /8 | Corrected dev strict /8 | Legacy dev dB | Corrected dev dB |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 1 | 0 | 0 | 13.38 | 3.49 |
| 100 | 39 | 20 | 0 | 0 | 4.63 | -0.55 |
| 200 | 34 | 20 | 0 | 1 | 6.52 | 4.18 |

At step 200 both arms retained 10 quiet training events and zero quiet
development events. Although the corrected head is mathematically capable
of recovering more transients and produced one strict dev event rather than
zero, the measured training/suppression regression is real. Do not claim
this alone solves learning or try repeated minor variations. Checkpoints
saved. The correction remains appropriate as a feasibility fix; the acoustic
inference/supervision tradeoff needs targeted independent investigation.

## 3. Confirmed stereo aggregate flux error

The private evidence constructor used sqrt(leftRise^2 + rightRise^2) as the
aggregate flux. But the production observer computes an independent EMA of
sqrt(leftLevel^2 + rightLevel^2). A changing direction can have rising
per-grip energy without rising aggregate energy, causing false global impact
classification. In three original procedural 145-Hz constant-power moving,
abrupt-side-switch and centered clips, legacy aggregate produced 16,65,0
extra impact band-frames (greater than .012 with real aggregate <= .012).
Legacy replay differed by 23.58% relative digital PCM L2 and 1,268 PCM
counts maximum. The exact causal level-history recurrence recovers exported
aggregate values to 2.78e-17 and reproduced original replay **byte-identically**
(zero PCM difference).

Implement level-history-v1 for new gain-head investigations; old checkpoints
retain per-grip-legacy. This is a deterministic derived field, no added model
or future samples. Reset per independent fixture. A future continuous
deployment must carry aggregate EMA across blocks and reconcile any guard
modifications; this is a research-path correction, not physical stereo
qualification. Existing live V2 and native haptics remain unchanged. The
matched rise-only learning probe above deliberately used legacy aggregate,
not this later improvement.

## 4. Further independent energy-guard validation

Same frozen clean-informed evidence rendered through three guard variants.
On the new reserved panel per-band 14/16, quiet 6/7; bank and adjacent
16/16, quiet 7/7. On the duration-diverse training panel all three 8/9,
quiet 3/4. All tested frame invariants hold for both panels; maximum observed
per-grip bank budget ratio 1.0000000000000007 (roundoff). Adjacent remains
research-only: earlier adversarial evidence rejects the whole-bank distant
donor behavior, and adjacent local transfer still cannot prove semantic
source identity. Even perfect clean-informed guard does not establish
learnability. Three new duration fixtures and two reserved quiet fixtures
have an input nonzero but clean tactile reference below one PCM count. They
are reported as excluded, not counted as true negatives or successful
suppression. The clean reference gate itself is a potential product
limitation to investigate, independent of model training.

## 5. Data shortcuts and coverage

Audit both newly acquired manifests, including actual decoded source bytes.
249 + 165 accepted non-musical sources = 414; 11 quarantined for historical
source identity/quality excluded (rights eligibility alone is not training
eligibility). The accepted sources comprise 240 CREMA-D acted speech (16 kHz),
33 VCTK speech (48 kHz), 141 FSD50K physical recordings (44.1 kHz). All exact
digests verified. No protected music was fetched. The raw nominal rate
perfectly separates role within these three subsets, though the actual
mixture is uniformly resampled; empirical bandwidth is a more relevant
shortcut check. Support >8 kHz: 119/141 physical vs 32/273 dialogue.
But 95%-energy >8k: 47/141 vs 1/273. A single source support cutoff gives
physical-vs-dialogue descriptive AUC 0.811; p95 AUC 0.666, duration 0.716.
This is not a trained mixture classifier, and it does **not** establish bias
elimination. The earlier support-matched/common-band tests remain necessary;
future data should include genuine full-band speech, narrow physical
recordings and other recording conditions without treating format as role.

Another systematic shortcut: the source-conditioned panel placed every
physical effect in a fixed 187–375 ms interval, including long engines,
while dialogue occupied the whole context. Added an explicit balanced-v1
panel option: source-aware short, medium and sustained durations, allowed
pre-existing long activity and real shortened overlapping speech, no
looping or circular wrapping. Normalize by **actual scored active extent**
instead of whole-window RMS (which mechanically boosts brief effects);
record actual center/active digital RMS, target and common safety scale.
Legacy policy preserves exact RNG ordering and original historical freezes.
The twelve training-only fixtures generated four short, four medium and
four sustained effects (57 ms to 1.33 s); nine include dialogue, four of which use shorter overlapping speech (two other planned fragments are inactive in isolated controls). Exact
integer PCM source closure <=1 count. For ten non-clipped fixtures active
RMS matched target within quantization; two shared safety scales reduced
both physical/nuisance consistently. Actual V2 5/9 (quiet 2/4), per-band
clean-informed 8/9 (quiet 3/4). No candidate training on this panel; no
qualification. A further inspection found 14/48 original extension cuts
had a boundary sample jump exceeding five times the interior difference RMS
(maximum 91.93x); these artificial clicks can teach a false association
between a crop boundary and physical impact. On the same 12 duration-varied
cases, three exceeded 5x (maximum 27.21x). A role-independent, conditional
raised-cosine taper of at most 1 ms per detected splice reduced this to
0/12 (maximum 2.07x); samples outside the detected taper are untouched
before fixture normalization. Fifteen boundaries required tapering. Actual
V2 and clean-informed strict scores stayed 5/9 and 8/9, respectively.
The default for new duration-diverse panels is bounded-fade-v1; use
`--splice-policy legacy-none` to reproduce the untapered diagnostic.
No model results establish benefit from this data correction yet.
Progressively improve genuine gameplay and stereo coverage,
not merely count synthetic variants.

## 6. Reproduction and next escalation

Existing fourth-pass and third-pass historical commands must explicitly use
`--rise-policy observed-rise-legacy` (aggregate defaults to legacy for
that policy). New gain-head defaults record predicted-level-v1 and
level-history-v1; see the signed paired-contrast follow-up below. To reproduce the isolated matched rise-only experiment,
call `fit_group` with rise_policy='predicted-level-v1' and
aggregate_policy='per-grip-legacy', contrast_policy='legacy-clamped', exact frozen training/development pairs,
seed, 200 steps, four threads and same dual-stage capacity. Do not evaluate
newly selected checkpoints on exposed held-out panels. Use untouched
recording families or independently captured games for the next acceptance.

```sh
python neural/teacher_statistics.py V2_JSON CANDIDATE_JSON PAIRED_JSON
python neural/teacher_statistics.py BANDWIDTH_JSON --manifests MANIFEST1 MANIFEST2
python neural/guard_audit.py panel RESERVED OUT
python neural/guard_audit.py rise-ceiling RESERVED OUT_RISE
python neural/guard_audit.py stereo-flux OUT_STEREO
python neural/teacher_source_conditioned.py panel TRAIN_ROOT OUT_DURATION --count 12 --split train --seed 202612296 --diverse --expanded --matched-bandwidth --nuisance-role dialogue --duration-policy balanced-v1
(cd neural && python -m unittest fifth_pass_test fusion_probe_test teacher_source_test third_pass_test)
```

All summarized evidence and individual scores under `evidence/fifth-pass/`.
Private source/audio/cache and model checkpoints preserved separately;
no dataset audio or pretrained proprietary weights in Git. SPEC SHA-256
`045a098a6703ef8276cbcfde3686b3d9daf0b05986a565b441978afb56d4b023`
unchanged.

Remaining hard problem: after correcting exact latent geometry, scale,
rise feasibility and aggregate flux, learned mixture-to-tactile inference
still fails strict quiet event recovery. Need independent acoustic/learning
strategy and controlled unseen dialogue-only experiment. Do not repeat
unchanged fixed-mask/latent fusion/negative subtraction, assume arbitrary
stereo uniquely identifies a source, or interpret clean-informed and
synthetic evidence as learned physical fidelity. Escalation must focus on
the first measurable semantic/acoustic information loss, quantify it on
source-disjoint data, and test one genuinely different corrective hypothesis
using current code and complete renderer. Student, Windows physical
qualification and production training remain blocked by original gates.

Final local regression run: `(cd neural && python -m unittest discover -p '*test*.py')`,
153 tests, 152 passed, one existing platform-dependent skip, exit 0.
The expected invalid-evidence negative test emitted its C# exception;
ONNX runtime telemetry warning was nonfatal. Current actual NeuralLab
renderer is unchanged from its successful build; Python changes do not
modify deployed V2, providers or native haptic arbitration.


### Follow-up: paired training gradient dead region

The clamped positive-minus-control field contrast used for training made its
recovery gradient exactly zero when a predicted nuisance-only control was
larger than the corresponding mixed prediction. That is precisely a missed
physical cue. The separate direct recovery and nuisance loss still carry
gradients; therefore this is a *partial* optimization defect, not evidence
that the loss caused all prior acoustic failures.

On the two saved step-200 checkpoints, measured target-active cells with
negative contrast in the actual model outputs (no reserved test inference):

| Model/panel | All active dead region | Quiet active dead region |
|---|---:|---:|
| Legacy dual-stage training 1 | 812/31067 (2.61%) | 739/16035 (4.61%) |
| Legacy dual-stage extension | 554/28782 (1.92%) | 465/13844 (3.36%) |
| Legacy dual-stage dev | 221/5015 (4.41%) | 173/2503 (6.91%) |
| Corrected rise training 1 | 783/31067 (2.52%) | 732/16035 (4.57%) |
| Corrected rise extension | 545/28782 (1.89%) | 474/13844 (3.42%) |
| Corrected rise dev | 202/5015 (4.03%) | 165/2503 (6.59%) |

New versioned signed-v1 training-only contrast uses signed difference for
field recovery, giving useful gradient to both mixture and control when
the predicted control is too large. Retain nonnegative clamped contrast
for energy/envelope terms; do **not** count negative differences as physical
recovery or change actual renderer scoring. Older checkpoints and legacy
training use legacy-clamped. Unit regression explicitly verifies gradient
sign and equality for positive contrast. No learning/qualification claim
until a separate properly controlled experiment. Avoid spending allowance
on another unchanged repeat.

Reproduce saved model diagnostics:
```sh
python neural/guard_audit.py contrast-gradient CHECKPOINT OUT_JSON --pair TRAIN1 CACHE1 --pair TRAIN2 CACHE2 --pair DEV DEV_CACHE
```

Nonexclusive strict criterion failures on the exposed 16-case fusion panel:
V2 5 under/5 over amplitude, 11 shape failure, 6 timing failure, 8 off-event
leakage; dual-stage 9 under/4 over, 8 shape, 6 timing, 6 off-event;
duplicate-early 8 under/5 over, 9 shape, one missing onset + five wrong-time,
7 off-event. Quiet cases in the dual-stage arm: 4 under/3 over, all seven
shape failures, five timing failures, six off-event leakage. This is not
merely a gain or onset threshold issue. All reasons are nonexclusive and
descriptive; do not use the exposed panel to select thresholds.

### New untouched reserve for the targeted escalation

The original official FSD50K evaluation speech pool was exhausted after
earlier family-disjoint acquisitions. Select the remaining previously
unseen, individually rights-screened FSD50K **dev/train** dialogue uploaders
as a project reserve (not claim official evaluation or foundation-pretraining
disjointness) and select separately official FSD50K eval physical families.
The new branch of the existing acquisition script selects scarce dialogue
families first, excluding all their source IDs/uploaders from physical
selection and all historical manifests from both.

Downloaded 54 requested non-musical audio files with 0 failures, 51 accepted:
22 dialogue, 29 physical, 44 distinct uploader families; three physical
quarantines. All accepted groups and exact source hashes are disjoint from
the concatenated historical manifest. Existing rights and audio audit
remains in force. The 12-pair new dialogue-only reserve is frozen before
any candidate training/selection and contains 24 globally unique source
families and the corrected balanced-duration/conditional-splice policy.
No teacher inference or reserved performance inspection was made.
Baseline/clean-reference calculation completed privately; use only after
development checkpoint selection. Manifest SHA
`219831452cb9bfa5ee9d31c1326b9a75da45fc0bfa6db38fbe5a0e73cca782b4`;
case SHA `ccc18c973facc1a30e209c6b14f53e45c4b66b5b9908d71d2da1145fa525861f`.
This reserve is small and not actual game qualification; never include it
in fitting/normalization or tune on it. The other reserved recordings can
serve as additional future independent data only subject to whole-family
holdout. No more duplicate routine external data acquisition required
before the narrowly scoped acoustic escalation.

```sh
python neural/established_acquire.py HISTORICAL_MANIFEST_ROOT NEW_RESERVE --reserved-eval --dialogue-partition dev --fsd 32
python neural/teacher_source_conditioned.py panel NEW_RESERVE UNTOUCHED_PANEL --count 12 --split validation --seed 202612297 --matched-bandwidth --unique-families --nuisance-role dialogue --duration-policy balanced-v1
```

Evidence: `contrast-gradient-and-failure-reasons.json.gz` and
`sixth-reserve-{manifest.jsonl,acquisition.json,cases.json}.gz`;
actual raw audio and complete frozen renderer privately checkpointed.

Follow-up final regression: 156 tests, 155 passed, one existing
platform-dependent skip, exit 0. No changes to SPEC or deployed renderer.

### Last-stage trace: field fidelity improved, strict renderer still fails

Trace saved step-200 models through target-active direct evidence on
training extension and original dev only. No new reserve inference.
Here the scored field contrast is a diagnostic difference between real
independent mixed/control model runs, not a privileged model input. For
four measurable quiet-overlap dev examples, median rise contrast
amplitude ratio/cosine/under-half-active-cell fraction:

* Raw observer: 0.657 / 0.756 / 0.737.
* Legacy learned: 0.649 / 0.671 / 0.751.
* Corrected-rise learned: 1.036 / 0.877 / 0.333.

For 19 quiet-overlap training-extension examples, same values are
0.722/0.726/0.720, 0.726/0.718/0.720, 0.865/0.834/0.290.
Corrected-rise head materially improves actual field-level recovery on
these development/training observations, but strict renderer evaluation
still shows zero quiet retention. Active-only metrics omit off-event
nuisance, envelope-state propagation and classification errors; they are
not evidence of qualification. This locates useful information still
present before rendering, not necessarily lost at the encoder. The
acoustic bottleneck remains and the downstream interference/state penalty
deserves investigation, not another automatic input feature expansion.

Replayed the exact corrected-rise step-200 predictions with only the
aggregate policy changed, no training or reserved evaluation.
On dev: legacy 1/8 strict,0/4 quiet,1/8 relaxed,4.18 dB; derived 0/8,
0/4,2/8,7.91 dB. Extension: legacy 9/45 strict,4/21 quiet,
16/45 relaxed,12.28 dB; derived 17/45,5/21,24/45,13.54 dB.
The deterministic stereo math correction does not guarantee learned
quality; actual dev strict regressed while suppression and relaxed count
improved. This is another reason not to qualify. All exact diagnostics
and raw row-level field measurements in
`field-stage-and-aggregate-replay.json.gz`.

The existing guard-audit command now shares one checkpoint replay path
for gradient/field-stage diagnostics, with extractor identity checks.
Reproduce as:
```sh
python neural/guard_audit.py field-stage CHECKPOINT OUT --pair DEV DEV_CACHE --pair TRAIN_EXT EXT_CACHE --replay-aggregate
```
The scoped escalation package is [ASTRA_ACOUSTIC_ESCALATION.md](ASTRA_ACOUSTIC_ESCALATION.md).

### Prepared corrected training-only mixture bank

Before finishing direct work, generated a new training-only bank of 96
paired cases with the corrected duration, active-level normalization and
conditional splice policy, independently checked against all original
development and reserve source groups/hashes. 57 source families, 88
recordings, 32 short/36 medium/28 sustained effects; 76 dialogue-present
(38 short dialogue fragments) plus 20 isolated controls, 115 corrected
physical splice boundaries. This is directly reusable by a new teacher
without rerunning acquisition or preprocessing. Not a learned candidate.

Actual renderer V2 40/79 strict, quiet 11/31; clean-informed per-band
78/79, quiet 31/31. Seventeen of 96 intended events are below the
measurable clean-reference threshold (all nominal quiet); keep denominator
visible and don't treat them as negative labels or acceptance successes.
New training-bank case SHA
`0a80aa8c96ff6670202e72129151cf882aca00851e30c3c1c351fd7a6e6e18d8`.
Summary and exact cases: `corrected-training-panel.json.gz`.
Full non-musical context/clean/mix and renderer evidence privately saved.
No inference/training executed on the new bank; no reserved score read.

```sh
python neural/teacher_source_conditioned.py panel TRAIN_ROOT TRAIN_NEW --count 96 --split train --seed 202612298 --diverse --expanded --matched-bandwidth --nuisance-role dialogue --duration-policy balanced-v1
```
