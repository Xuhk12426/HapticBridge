# Third independent audit — acoustic registration, guard and research integrity

Baseline `4185db0f77c96c47d017c27a3588c99a3b1c2875`. SPEC remains unchanged.
This is offline research, not a qualified teacher, causal student, production
model, or release. No local training, no Astra call during the audit.

## 1. Pretrained feature coordinates, normalization and loss of information

The pinned MVSEP 26.9M HTDemucs weights are author release **v.1.0.0**,
`97d170e1-dbb4db15.th`, SHA-256
`dbb4db154df7e45a5cb72d1659c48937e757f6d6b0eef8ca4199e6e38f8d8f37`
([author release](https://github.com/ZFTurbo/MVSEP-CDX23-Cinematic-Sound-Demixing/releases/tag/v.1.0.0)).
Demucs 4.1.0 CPU, actual hooks inspected; model segment 382,788 samples at
44,100 Hz, 105,840-sample input centered with floor padding. Frequency
terminal input 48 × 512 × 374, time terminal input 48 × 95,697.
The package `HTDemucs._spec` reflect-pads 1.5 hops and trims two STFT frames;
actual frequency frame centers are (j+0.5) × 1024. Terminal conv-transpose
kernel 8, stride 4, crop 2 -> receptive-footprint center 4j+1.5 bins/samples.
Old `linspace(0,22050,Fr)` falsely included endpoint Nyquist and ignored
stride/crop, and `at/valid*T-.5` spread frequency frames over the entire
valid sample length, shifting nominal centers. On the actual model and
scored interval:
* Frequency registration error **+1.936 to +2.327 ms**, frequency bin center
  error −16.150 to +26.917 Hz.
* Old temporal adaptive-pooling center error −0.051 to +0.028 ms. Native time
  branch samples are four input samples apart; the new interval pool uses
  actual centers and exact 5 ms half-open windows, not an adaptive surrogate.
* Native frequency hop **23.22 ms**, window **92.88 ms**. Correct interpolation
  does not create true 5 ms acoustic temporal information. Learned receptive
  fields also have nonlocal context.

Implemented exact nominal geometry with shape validation, versioned cache
identity, unchanged legacy reproduction, and a mixture-only branch
normalization scale sidecar. Actual paired perturbations on the four
previously exposed fresh FSD speech cases and eight native dialogue cases
found median old/new pooled-feature relative change 10.7% and 12.8%.
No retraining claim follows from that difference.

**Important correction to earlier feature-loss interpretation:** the model
performs independent per-clip spectral and waveform standardization. Raw
hidden feature difference between mixture-conditioned and isolated effects
is therefore not an absolute energy/retention metric. Compare both raw and
mixture-scale-adjusted feature contrast to exact isolated controls, only for
diagnosis. Scaling is not an inverse of a nonlinear network. On the four
quiet native cases, median feature-delta ratio and cosine:

| Branch/representation | Raw ratio | Scale-adjusted ratio | Scale-adjusted cosine |
|---|---:|---:|---:|
| Early frequency encoder | .206 | .956 | .733 |
| Aligned terminal frequency | .239 | 1.004 | .389 |
| Early temporal encoder | .165 | .698 | .829 |
| Aligned terminal temporal | .262 | 1.089 | .561 |

This suggests that early native acoustic features preserve a more similar
physical perturbation pattern than the terminal cinematic decoder. It does
not prove separability or inference recall. On the two quiet FSD cases the
early versus terminal scale-adjusted frequency cosines were .561 vs .555,
temporal .661 vs .727; the early advantage is not universal. The learned
model must infer from mixture alone, not the paired nuisance or clean
controls. All four metrics are in the saved per-case evidence.

Independently replayed the exact eight native dialogue pairs through the
original author model with original native stereo input. Maximum relative
stem discrepancy against original frozen cache was 3.29e-7. Quiet native
median nuisance projection remains .574 (combined speech+music projection
**per pair**, not the sum of two separately aggregated medians). This
independently supports prior native source contamination; geometry correction
alone did not resolve it. The nominal correction plus early/terminal
comparison reduce the scope of the unresolved question.

Channel policy also matters: the previous hard-pan latent cache duplicated
a silent grip, whereas true native stereo preserves it. On the four already
exposed hard-panned FSD pairs, true-stereo positive extraction had 0/4 strict,
0/4 relaxed, median amplitude .070; duplicated-active positive still 0/4
strict, 3/4 relaxed, median .728, attenuation only 1.44 dB. Hybrid/negative
also retain no strict events. Neither is a viable teacher; the policy is now
explicitly stored in new cache identities rather than silently interchangeable.
Do not extrapolate hard-pan duplication into genuine stereo direction.

## 2. Renderer guard

Confirmed aliasing hazard: writing output into the observed input span after
copying the prediction overwrote its evidence before per-band checks. Reject
input/output overlap. Existing callers use separate buffers. Default
per-band and previous bank redistribution arithmetic are unchanged.

Added diagnostic adjacent-band surplus redistribution. Per grip and broad/
fine bank, first reserve local observed energy against predicted demand.
Only unused immediate-neighbor squared-feature energy may satisfy a
supported recipient deficit; donors divide supply proportionally and
recipients cap at demand. No cross-grip, cross-bank or distant-band transfer.
The cap describes **overlapping filter feature energy**, not a calibrated
physical motor power guarantee.

With 10,000 randomized/adversarial frames, all three modes respected
per-grip/bank budgets, no unsupported channel, silence, symmetric and
anti-phase constraints, level/rise and timing invariants. Whole-bank mode
could nevertheless boost a tiny distant observed level 0.000001 to 0.4
using unrelated frequency energy. Adjacent mode keeps that distant case at
0.000001, permits the adjacent donor case at 0.4, and prevents opposite-grip
funding. Even local transfer can be unjustified for ambiguous sounds; no
variant is activated or approved for production.

Actual clean-informed replay through identical 160-hop renderer resets:

| Historical panel | Per-band strict | Whole-bank strict | Adjacent strict |
|---|---:|---:|---:|
| Fresh FSD (4) | 3 | 4 | 3 |
| Native mixed diagnostic (28) | 27 | 28 | 28 |
| Older FSD speech (22) | 18 | 20 | 19 |
| Total (54) | 48 | 52 | 50 |

Quiet 23/24, 24/24, 24/24 respectively. The conservative alternative improves
two older cases but does not recover the extra fresh case recovered by the
whole-bank guard. This is a safety/feasibility trade-off, not evidence
supporting a production change.

Training target derivation now uses the actual C# **per-band** guard with
the SAME mixture pan/correlation/timing and direct level/rise construction
as rendering. Previously Python target clipping ignored the actual
ambiguity guards. A synthetic equal/coherent mixture and unilateral target
reproduces the mismatch; exact target zeros the unsupported unilateral
cue. On the three historical real panels the maximum correction was
<1e-7, with zero cells changed by >1e-6. This rules out a material target
guard mismatch as the cause of these failures. It remains important for
future native stereo datasets. No relaxed thresholds or boosted actuator
gains.

## 3. Corpus and reproducibility

256 selectively downloaded rights-screened recordings from untouched
historical source groups; 249 accepted, 7 quarantined (six historical
identity/fingerprint collisions, one overloaded recording).
* CREMA-D: 144 acted dialogue clips, 24 actors across all six emotions,
  16 kHz, 340.37 s. Read exact original LFS pointers and verify Git blob,
  SHA-256 and length before accepting each audio. Database ODbL and
  individual DbCL license from pinned [publisher](https://github.com/CheyneyComputerScience/CREMA-D),
  research-only pending distribution/legal review, not a claim of blanket
  model commercial clearance. Not actual game dialogue.
* VCTK 0.92: 24 distinct speakers, 74.02 s, 48 kHz mono. Source
  [Edinburgh CC BY 4.0](https://datashare.ed.ac.uk/items/30e7453c-9ea8-48b4-8e18-f96d0dc62928);
  pinned Opus mirror decoded by dataset-server to WAV, not original
  untouched FLAC. Actual median measured bandwidth 16.617 kHz. The mirror's
  mic1 split label actually contained mic2 filename IDs; verify actual
  microphone tokens instead of assuming labels. Only mic2 selected.
* FSD50K: 81 new physical recordings, 72 families, 688.45 s, 44.1 kHz,
  median measured bandwidth 19.035 kHz. Individual CC0/CC BY; new project
  reserve from upstream dev/train, separate from all historical families,
  not an official eval or foundation-pretraining-independent claim.

Supplemental train has 85 groups, reserve 35. Train physical 10 limited/
49 wide; dialogue 96 limited/16 wide. Reserve physical 2 limited/20 wide,
dialogue 49 limited/7 wide. This improves emotion, speaker and bandwidth
coverage, but does not eliminate class/domain imbalance; never train on
raw source labels with bandwidth shortcuts unchallenged. No music acquired.
Metadata and hashes only in Git; private raw data checkpoint separate.

Fixed FSD future category selection to prefer specific speech/physical
labels, rather than categorizing almost all child/conversation/speaking
files as generic Speech. Generic Human_voice alone is not dialogue.
Repeated FSD expansions now exclude already downloaded IDs and enforce
uploader cap across expansions. New globally unique panel selection
backtracks across roles to prevent one uploader appearing in multiple pairs
under different roles, with explicit historical per-role option. Finite
zero-padded centering avoids circular audio wrap. Old fixtures are retained:
to reproduce old sampling use --family-policy legacy-per-role and
--legacy-center along with original seed and manifest.

## 4. Evaluation, cache and persistence defects

* Consolidated nine duplicated standard clean/V2/observer/oracle render
  sequences into one shareable freeze routine. New sidecar binds exact
  reference/baseline PCM and observer fields, profile and renderer DLLs;
  scoring fails on post-freeze tampering and comparison fails if render
  identity differs. Historical unbound fixtures remain diagnostic; no
  retroactive claimed verification. A legacy subset that carried its
  parent's context hash without subsetting context is corrected.
* Exact shape and finite checks prevent accidental broadcast of a single
  candidate clip across all cases; direct candidate PCM clipping counts
  reported; exploratory gate rejects clipped candidate input. Muted
  direction on resolvable frames counts as wrong, no resolvable frames
  reports unmeasurable, never fabricated zero accuracy.
* Same exploratory strict total/quiet, relaxed, attenuation and direction
  criteria now drive checkpoint selection AND independently row-validated
  replay. Previously selection could use a weaker gate. Production remains
  fail-closed.
* Latent cache binds geometry/stage/channel policy, mixture context and
  observer hash; verifies chunk shape/type/finiteness and per-row hashes;
  records input-derived branch std in separate hashed scale cache. Refuses
  mixing early/terminal/legacy or scale modes. Recovery handles interruption
  between final rename and completion record. New probe checkpoints bind
  the full train/development case/source-family identities, exact caches,
  observer inputs, target version and optimizer/torch/NumPy RNG. Synthetic
  real-renderer three-step interruption and recovery reproduces every
  model and optimizer tensor bit-for-bit. Cross-role and cross-game source
  family leakage is rejected even when case digests differ. No review
  requirement loosened.

## 5. Current bounded hypothesis probe (not production training)

A single predeclared 2×2 comparison is justified by the early-encoder
perturbation evidence rather than a repetition of unchanged heads:
early vs terminal features; normalized vs mixture-scale-adjusted on the
same new family-disjoint small training/development pairs. Correct nominal
geometry, identical head/loss/120 optimizer steps and exact renderer target,
same channel policy; no new model size or expensive campaign. Train 48
pairs, development eight, reserve eight. Four arms, checkpoint selection
on development only; if step zero wins, test final changed checkpoint as
a labeled failed-selection diagnostic. Do not tune on the new held-out set.
If no arm significantly improves all three metrics, report the failure and
do NOT escalate an unchanged retry. The predeclared case and weight hashes
are in evidence/third-pass/probe-plan.json. Completed subsequently: see [FOURTH_PASS_AUDIT.md](FOURTH_PASS_AUDIT.md); all four arms failed the held-out gate. No production claim.

## Reproduction and verification

Linux SDK 10.0.405, CPU PyTorch 2.7.1, Demucs 4.1.0. Build
`dotnet build tests/NeuralLab -m:1 -c Release` (0 errors/warnings);
full Python suite 134 tests, 133 pass, one hardware/platform skip.
Intentionally invalid evidence emits a C# exception under its negative
test. SPEC SHA-256 `045a098a6703ef8276cbcfde3686b3d9daf0b05986a565b441978afb56d4b023`.

```sh
python neural/latent_alignment_audit.py SAVED_PANEL DNR_TH AUDIT.json --threads 4
python neural/teacher_native_replay_audit.py NATIVE_PANEL ORIGINAL_CACHE DNR_TH REPLAY.json
python neural/teacher_channel_audit.py HARD_PAN_PANEL DNR_TH OUT
python neural/guard_audit.py random OUT
python neural/guard_audit.py panel SAVED_PANEL OUT
python neural/speech_diversity_acquire.py SUPPLEMENT PRIOR_MANIFEST.jsonl
python neural/latent_probe_split.py SUPPLEMENT SPLITS
python neural/teacher_source_conditioned.py panel SPLITS/train-and-development TRAIN --count 48 --split train --seed 202612291 --diverse --expanded --matched-bandwidth --nuisance-role dialogue
python neural/teacher_source_conditioned.py panel SPLITS/train-and-development DEV --count 8 --split validation --seed 202612292 --matched-bandwidth --unique-families --nuisance-role dialogue
python neural/teacher_source_conditioned.py panel SPLITS/reserved-evaluation TEST --count 8 --split validation --seed 202612293 --matched-bandwidth --unique-families --nuisance-role dialogue
python neural/teacher_mvsep_latent.py cache TRAIN DNR_TH TRAIN_CACHE --stage both --geometry aligned-v1 --channel-policy duplicate-silent --threads 4 --batch 4
python neural/teacher_mvsep_latent.py cache DEV DNR_TH DEV_CACHE --stage both --geometry aligned-v1 --channel-policy duplicate-silent --threads 4 --batch 4
python neural/latent_probe_run.py TRAIN TRAIN_CACHE DEV DEV_CACHE TEST TEST_CACHE DNR_TH OUT --steps 120 --threads 4 --rise-policy observed-rise-legacy
(cd neural && python -m unittest discover -p '*test*.py')
```

No new Astra call; actual reset still approximately 16:32 Pacific. Preserve
production gates, native/physical tests, all 39 SPEC sections. Escalation
should focus on the measurable stage-specific information/semantic bottleneck
remaining after this bounded controlled probe, not another broad audit.
