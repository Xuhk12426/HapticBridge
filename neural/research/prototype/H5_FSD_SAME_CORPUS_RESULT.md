# H5 same-corpus frozen N1 role-information diagnostic: inconclusive

**Status: exploratory diagnostic completed, no actionable mechanism or training
intervention selected. No separator training/weight update, no representative
DnR, production, tactile renderer or physical-device qualification.**

The original H5 plan was not executed after independent metadata review found
complete constituent-corpus/role confounding across all currently indexed
training groups (85 speech, 719 physical effect, 20 music; zero shared corpus).
The narrower source-level FSD50K panel was selected before decoding using
official training labels, source-specific CC0/BY3 licenses, exact publisher
WAV pins, conservative current/historical project uploader and recording
embargo and official DnR held-out exclusions. The independent reviewer
approved selective acquisition only. All 12 original speech WAVs were verified
(1,764,888 B, 19.99946 s); 11 passed numeric eligibility, one quarantined for
0.516647% clipped samples exceeding the predeclared 0.5% threshold. No
replacement. Twelve exact existing original FSD physical-effect training WAVs
were already verified. Source metadata/PCM QA are not independent acoustic
purity annotations.

Three exact frozen N1 checkpoints (parent, ordinary matched 200-update control,
and tactile-envelope 200-update candidate) were used. Fixed five-frame causal
input/entry/encoder features, current bottleneck/pre-output features and
actual residual spectral-energy ratios at aligned score windows; fixed
24-dimensional linear diagnostic and group crossfit as preregistered.
Recovery-only wrapper preserved exact source draw order, verified nonzero
draw ordinary-versus-staged parity and float64 checkpoint roundtrip exactly,
and saved all immutable source traces. No extra source forwards after
completion; scoring ran once on the 24 stored shards. Each of 23 eligible
sources supplied 16 selected frames, 368 total; unavailable source recorded
zero. No model updates.

### Actual matched support and negative controls

| Cohort | Matched frames (DX/FX) | Uploader groups (DX/FX) | Fold groups (DX/FX) | Executed/scored nulls | Unique executed label assignments | Unique scored matched-source assignments |
|---|---:|---:|---|---:|---:|---:|
| All same-corpus | 71/71 | 11/11 | 5/5, 4/3, 2/3 | 19/19 | 19 | 19 |
| Within paired uploader | 31/31 | 5/5 | 3/3, 1/1, 1/1 | 19/19 | 17 | 14 |

Paired null duplicates 2; no executed assignment was identical to actual
labels. All uploader macro estimates are reported separately. Shared fitted
crossfold probes and tiny paired support preclude formal inference.
Same collection and mono PCM format do not prove matched production pipeline,
room, or microphone. Prior model training may have observed sources/relatives.

### Group-macro balanced role accuracy (%)

| Frozen readout | All same-corpus | Within paired uploader |
|---|---:|---:|
| Input | 54.61 | 41.00 |
| Nuisance-only | **65.15** | 55.00 |
| Parent entry | 60.97 | 40.00 |
| Control entry | 60.97 | 40.00 |
| Candidate entry | 60.97 | 40.00 |
| Parent encoder | 45.41 | 34.18 |
| Control encoder | 49.62 | 32.09 |
| Candidate encoder | 49.62 | 31.18 |
| Parent bottleneck | 39.05 | 37.06 |
| Control bottleneck | 43.90 | 32.42 |
| Candidate bottleneck | 42.20 | 32.42 |
| Parent pre-output | 61.57 | 49.15 |
| Control pre-output | 64.57 | 57.64 |
| Candidate pre-output | 65.48 | 60.73 |
| Parent actual residual decision | 47.03 | 59.70 |
| Control actual residual decision | 53.14 | 58.58 |
| Candidate actual residual decision | 53.89 | 60.39 |

Actual decision uses the preregistered descriptive residual-energy fraction
threshold 0.5 (speech suppression vs FX retention), not a tactile gate.
Candidate and control all-corpus pre-output readouts are essentially the same
as nuisance-only accuracy, and paired pre-output estimates do not exceed
their executed null maxima (control 68.73%, candidate 64.73%). Bottleneck
below chance is not evidence of absent role information: the fixed feature
projection/readout itself may be inadequate, and held-group effects vary.
Example all-corpus nuisance fold scores 55.3%, 80.8%, 58.3%; candidate decision
36.2%, 52.4%, 83.1%. Paired fold 2 contains only one matched group per role.

Actual FX role correctness is low: all-corpus control/candidate 39.39/40.91%,
speech 66.88% each; paired control/candidate FX 35.15/38.79%, speech 82.00%
each. Mean matched family residual-energy fraction (FX / DX):
all-corpus parent 0.3896/0.3901, control 0.4239/0.3430, candidate 0.4285/0.3497;
paired parent 0.3902/0.2359, control 0.3679/0.2584, candidate 0.3715/0.2584.
No claim about tactile output can be inferred from these spectral ratios.

### Scientific disposition

This panel does not establish a semantic representation bottleneck or
unexploited hidden role information. The nuisance control is strong on the
broad cohort, paired evidence is small/unstable and false physical-effect
suppression persists. Do not select another weight, objective, capacity or
architecture change solely from this result. The current production NO-GO,
representative dataset gate and actual renderer acceptance thresholds remain
unchanged. Any next intervention requires fresh independent evidence and
prospective tests; do not rerun or tune on this exposed panel merely to
improve a diagnostic score.

Exact hashes for traceability (all private evidence, no raw audio or uploader
identity in this repo report):
- Frozen source plan 2f631c0fb0e1f7f24fccb4c5a9de5be3ba3d3edee73a1bf27bacfe3c55809132
- Run plan 5e6e989e52705cb3934ab356527af37d6c2703085dc7a48752f402243813b679
- Complete staged features archive b4cc2d71353df122d7e5f593ad72bfeffafd0d2247447f8e8bdbfb50cf046ea5
- Raw diagnostic result f3b2436cd89be05a64f168ca95ebbb27b23338ac0f8f2cc8f9f58871fd70ce30
- Read-only postprocessed receipt 0f3ad616d1a41cb2b9ebdb95c2a8bc924ef7760cbdecc3cfb6a7a1a997800db3

### Exact matched role and fold macro summaries

Group-macro accuracy per role and fold-balanced accuracy, percentages
(source-family outcomes themselves retained privately without exposing
uploader identities). DX/FX is the role macro pair; fold values use the 0/1/2
preassigned uploader folds, not frame-weighted pooled metrics.

| Readout | All DX/FX | All fold 0/1/2 | Paired DX/FX | Paired fold 0/1/2 |
|---|---:|---:|---:|---:|
| Input | 24.37 / 84.85 | 54.2 / 60.5 / 43.3 | 66.00 / 16.00 | 38.3 / 50.0 / 40.0 |
| Nuisance-only | 63.64 / 66.67 | 55.3 / 80.8 / 58.3 | 68.00 / 42.00 | 45.0 / 50.0 / 90.0 |
| Parent pre-output | 57.10 / 66.04 | 61.7 / 74.9 / 37.0 | 64.00 / 34.30 | 45.6 / 59.1 / 50.0 |
| Control pre-output | 53.39 / 75.76 | 61.3 / 72.4 / 51.6 | 60.00 / 55.27 | 56.7 / 68.2 / 50.0 |
| Candidate pre-output | 55.20 / 75.76 | 63.3 / 72.4 / 51.6 | 60.00 / 61.45 | 63.3 / 63.6 / 50.0 |
| Parent residual decision | 59.97 / 34.09 | 32.8 / 36.1 / 87.0 | 84.00 / 35.39 | 42.2 / 81.8 / 90.0 |
| Control residual decision | 66.88 / 39.39 | 36.2 / 49.7 / 83.1 | 82.00 / 35.15 | 47.8 / 54.5 / 95.0 |
| Candidate residual decision | 66.88 / 40.91 | 36.2 / 52.4 / 83.1 | 82.00 / 38.79 | 47.8 / 63.6 / 95.0 |

Independent actual reviewer matched both raw/summary SHA, all 24 source
shard SHA values, source/frame uniqueness, cohort and fold role counts,
group-macro scores and null distributions. No actionable localization
evidence was identified. The candidate broad pre-output score is only
0.33 percentage points above nuisance-only and paired only 5.73 points
above nuisance-only (below its null maximum), neither the prospective
greater-than-10-point mechanism lead. This is an inconclusive result, not
an architecture failure verdict.

Additional exact hashes:
- Complete selective acquisition archive cf217252f6c95b1d2dff6cb442144053dd432c5bb8c1952572aadb3f49a701ca
- Numeric acquisition receipt 29901b0410dad5c65a7d55f0475a9a0850eb42296f8a54cd9a6d0fb9a9ab651a
- Supplementary source index 4e00721f0ce238da7249d544a08b4345a5d1c1ed453dad0435497f72e8c9b0a8
- Exact 12 existing FX raw source archive 9bfb05d7ac8afa8a236a08d2a18dfa1d2984be3c896624d62bae692801d06c3b
- Parent checkpoint d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9
- Control checkpoint eb61292f5514161845c2fc8b0d725b3cb3415555074ae292c5c243dbc09d536d
- Candidate checkpoint 40bb1980cb62390e32af12b85467b12a770df318f601f35e999ab2372bebd3e6
- Exact probe a702317d95210c7a87aef66e8d452fe49b580043856f9c4bc1cc1d4e2d59c446
- Exact recovery wrapper 43dd60b9e3384896a18870db6a4611e0598370a1caa7fab703f4f9e68e151018
- Actual nonzero-draw parity receipt 3004770fd023ceb99854e6a830f3f9960b9df2c4533234ef293dec14296db50e
- Read-only summary program 618fcc1ab3113b76c7eca60fea0b657d49e48a9fa73a908684ef129dac05af70
- Complete raw/result archive d9034518e7b379f5dbfa0c3fa06161fd1bb2a138768da6ab9e4c09a468c459eb

### Next concrete data-driven action (proposed, not executed)

Resolve the observed role/level/occupancy imbalance at the corpus rather
than tune on the small H5 score. The prior exact metadata eligibility screen
identified 42 prospective FSD speech uploader groups, including 16 sharing
uploader with verified original FSD FX (source-specific review/audio QA
required; not all qualified recordings). Select the remaining independently
attributable original speech recordings prospectively from those already
screened groups, prioritizing uploader-family diversity rather than large
same-speaker clip counts, and preserve prior/heldout embargo and exact
source hashes. Match eligible physical-effect groups from the large existing
FSD training bank. Do not use the exposed H5 sources as validation. Before
adding a training arm, quantify the actual source-level support across
role × input RMS × occupancy/history × channel/recording geometry,
including naturally quiet events and nuisance coverage; balance strata
without boosting quiet clips or changing heldout composition. Source role
and nuisance controls should be cross-corpus and source-family separated
where feasible, and new test assets remain sealed. This is data
methodology correction, not a lowered gate. No new retrieval/training
is authorized by this report. Official representative DnR remains mandatory
for qualifying the full POC.
