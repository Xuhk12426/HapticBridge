# Corrective teacher curriculum (research, Dec 29)

Original neural/SPEC.md, production renderer, calibration, live routes and
deployment gates unchanged. No new Astra calls, no student training, no
48-hour campaign.

## Basic learnability: verified defects

The latest no-annotation teacher was evaluated on 48 actual mixed clips
from its own 72-scene cache, including 12 quiet ones. Existing rendered
retention: 12/48 strict, 23/48 relaxed; 0/12 strict quiet and 2/12 relaxed
quiet. On those mixed clips 81.37% of active clean rise targets exceeded
the mixture rise. 99.11% were supported by the mixture *level*. The old
prediction constrained all 36 fields to observed field values. The
production C# TactileEvidence.Bound instead constrains rise to the
bounded level and scales it when the level is clamped. The experiment now
uses the production-compatible bound. The exact bounded target passed
12/12 actual-renderer strict events on a balanced 12-clip training subset.

Controlled 120-update comparisons on those 12 training scenes:
- Corrected frozen pretrained decoder: 3/12 strict, 7/12 relaxed.
- Partially adapted final attention/normalization, 40,237 trainable
  original encoder parameters: exact pre-split parity within 0.0078125
  (FP16 maximum), 2/12 strict, 7/12 relaxed. An earlier different
  PCM normalization had 9/12 relaxed but was not a matched comparison.
  This ablation cannot establish that frozen features discarded information.
- Direct full-spectrum features, gain decoder and field loss: 0/12 strict,
  2/12 relaxed. Gain-logit supervision 360 updates also remained weak.
- Absolute log-amplitude regression, 480 updates: 2/12 strict, 6/12 relaxed.
  Positive-only field norms were 0.947–1.182 of clean target; quiet
  matched nuisance-only fields were 0.358–1.272 of the clean target.
  Manually zeroing controls **for diagnostic purposes only** yielded
  5/12 strict and 10/12 relaxed; not a valid model inference score.
  Therefore excessive control response and incomplete envelope/shape
  accuracy, not just failure to fit positive amplitude, are key.
- Continued those absolute weights for 300 updates using explicit
  target-normalized paired retention and nuisance penalty. Best observed
  step 240: 6/12 strict, 9/12 relaxed, 2/6 strict quiet, 3/6 relaxed quiet,
  33.51 dB nuisance-only attenuation. Last step 300 regressed to 3/12 strict
  and 8/12 relaxed. This is in-sample evidence only; best small diagnostic
  checkpoint not retained separately, all curves and per-event evidence saved.

## Larger curriculum

2,304 actual source-mixed training scenes (4,608 including paired controls),
96 independently reserved development scenes. The audited 1,329-recording
corpus includes 22 ambiguous excluded music percussion recordings; 1,307
are eligible for this experiment. Training draws 1,102 unique recordings
from the original training split outside reserved dev families; 76 unique
recordings in dev (oculus, LibriSpeech:book:19810, holizna). Original
validation families excluded entirely from fit and model selection.
Batch-cache acoustic analysis at 48 kHz, centered 2048/512 point transforms,
296 magnitude/delta features, 1.6 s context with 0.8 s scored center.
Direct estimator 413,639 parameters, offline and noncausal. No acoustic
teacher size limit imposed; this model uses full-spectrum direct features
rather than extensive expensive per-scene frozen encoding. The cache adds
many distinct source crops, gains, onset placements and bandwidth
conditions across three stages. All mixtures use genuine audited audio;
mixed signal listening audio never modified. No media or vendor weights
committed; case metadata and digest records only.

Measured 16-scene training step CPU benchmark while other tasks running:
1/2/4/6/8 threads = .602/.376/.275/.757/2.914 seconds. Four threads chosen.
Nine logical CPU, 9.7 GiB RAM. Cache ~1.2 GiB on disk, bounded 64-scene chunks.
Stage 0 emphasizes isolated/moderate effects and weak distractors. Stage 1
introduces one or two intermediate-strength distractors. Stage 2 adds quiet
effects and stronger same-side overlap, with prior-stage anchors retained.
Step 600 checkpoint preserved; continued same weights, optimizer and RNG
with progressively larger explicit target-normalized paired nuisance loss.
No production campaign. Original final test families untouched until model
selection; separate final fixture hash locked with 64 cases and two levels,
common-band and varied-spectrum overlap, on 16 new OpenTTD effect recordings
(not present in either prior context panel). The old validation corpus was
used in earlier work but not in this fitting or selection.

## Reproduction

Use the source checkout, original reviewed 1,329 corpus, verified 72-scene
feature cache and prior teacher checkpoint from TEACHER.md; use Python 3.12,
CPU Torch 2.7.1, numpy 2.5.5 and .NET 10 NeuralLab Release.
```sh
python neural/teacher_fit_audit.py OLD_DIRECT_CACHE PRIOR TIGER_WEIGHTS AUDIT --threads 3 --steps 120
python neural/teacher_fit_audit.py OLD_DIRECT_CACHE PRIOR TIGER_WEIGHTS AUDIT/fit12 --threads 2 --steps 120 --exact-source-cache OLD_TRANSFER/features.pt
python neural/teacher_overfit.py AUDIT/fit12 LOGIT --steps 360 --threads 4
python neural/teacher_overfit.py AUDIT/fit12 ABSOLUTE --steps 480 --threads 4 --absolute
python neural/teacher_overfit.py AUDIT/fit12 PAIRED --steps 300 --threads 2 --absolute --resume ABSOLUTE/decoder.pt
python neural/teacher_curriculum.py cache TEACHER_COMBINED CACHE --count 2304 --devcount 96 --threads 4
python neural/teacher_curriculum.py freeze TEACHER_COMBINED FINAL OLD_PANEL/cases.json OLD_FRESH/cases.json --count 16
python neural/teacher_curriculum.py fit CACHE EASY --steps 1800 --threads 4 --stop-at 600
# Preserve the saved step 600 optimizer/RNG; actual run stopped at this boundary.
python neural/teacher_curriculum.py fit CACHE CONTINUED --steps 1800 --threads 4 --resume EASY/decoder.pt
python neural/teacher_train_probe.py build TEACHER_COMBINED CACHE TRAIN_PROBE --count 8
python -m unittest discover -s neural -p teacher_curriculum_test.py
```
Four new unit checks pass: renderer-compatible rise, bounds/exact target,
quiet gradient/paired retention, full-spectrum and noncausal future sensitivity.
Actual renderer evaluation is separate from these unit checks. Stage 1/2
training and final evaluation remain in progress.

## First complete larger prototype

Completed 2,200 updates on the 413,639-parameter estimator (600 easy,
1,200 continuation, 400 balanced role-ranking updates). All 2,304 scene
indices were sampled within the first 1,800 updates: 28,800 scene draws,
12,643/8,989/7,168 by increasing difficulty, 1,102 unique source recordings
(433 physical, 641 dialogue, 28 music, 37 training groups). Reserved dev
96 scenes/76 unique source recordings/three disjoint groups.
Stage 0/1/2 quiet counts 9/239/684 out of 768 each. Exact re-created 24
training scenes had matching source identities and acoustic-cache parity.
At 600 updates the measurable 8 easy, 8 moderate, 3 hard probe cases gave
5/1/0 strict and 7/3/1 relaxed. At 1,200 updates, 5/2/0 strict, 7/4/1
relaxed with much higher suppression for moderate and hard cases.
The decline in active-frame mixture-vs-background feature contrast measured
0.575→0.440→0.186 by stage (reserved hard dev 0.155), versus increasing
background magnitude. These are feature-space measurements, not information
theoretic limits.

Reserved development curves (85 measurable events; 77 quiet):

| checkpoint | strict | relaxed | relaxed quiet | attenuation |
|---|---:|---:|---:|---:|
| V2 | 21 | 34 | 27 | 0 dB |
| 200 | 13 | 31 | 24 | 2.45 dB |
| 600 | 10 | 28 | 20 | 1.87 dB |
| 800 | 8 | 23 | 17 | 10.70 dB |
| 1000 | 11 | 24 | 17 | 14.08 dB |
| 1200 | 11 | 25 | 20 | 11.08 dB |
| 1400 | 7 | 19 | 15 | 19.40 dB |
| 1800 | 6 | 20 | 16 | 18.29 dB |
| 2200 | 4 | 17 | 14 | 23.53 dB |

At 1,200 updates, physical classifier recalls 31.2% of active dev frames
at .5 threshold; the same positions in matched nuisance-only controls
are 7.84% false positive. At 1,400 steps 32.8% / 9.58%.
The 400 additional updates specifically balanced positive physical
role loss and paired semantic ranking; dev result still declined.
Five fixed confidence-triggered deterministic fallback mixtures were
evaluated on dev only. None beat the chosen pure model by the recorded
balanced criterion; no arbitrary gain above observed evidence allowed.
Checkpoint selection (teacher_curriculum_select.py) uses minimum of
relative relaxed retention, relative relaxed quiet retention, and
six-dB-capped nuisance attenuation; ties use strict event counts, never
final evaluation. Selected step 1,200 before final inference.

Locked final panel: 64 pairs, 55 measurable (23 quiet). Results:

| renderer | strict | relaxed | relaxed quiet | attenuation |
|---|---:|---:|---:|---:|
| V2 | 3/55 | 8/55 | 0/23 | 0 dB |
| clean-informed | 46/55 | 53/55 | 23/23 | numerical silence |
| selected trained teacher | 1/55 | 7/55 | 0/23 | 4.66 dB |

The unchanged clean-informed bound itself misses nine strict cases on
this more difficult panel (eight amplitude violations, three onset
violations; overlap); do not weaken the production guard or claim exact
recovery. Both the standard preliminary gate and user-specific simultaneous
improvement criteria failed. The model cannot reliably infer physical
activity from noisy mixtures; the larger curriculum did not correct this.
No causal student, no production training, no deployment.
Existing regression suite: 64 tests, 63 passed, one skipped (vgmstream-cli
unavailable); initially missing local pinned psutil/ONNX dependencies,
installed exact CPU-compatible pinned versions, then reran successfully.
Four new curriculum checks included. Original SPEC unchanged.

### Next focused learning change

The tactile field alone supplies a compressed supervisory target.
Test richer full-spectrum source supervision from the same 2,304 exact
mixtures and clean references, adding physical and nuisance spectral heads
to the transferred selected teacher. No audible-phase reconstruction
objective, listening path changes or safety guard changes. Evaluation must
use solely the mixture at inference. Clean spectra are training labels only.
Reserve a separate final panel from original validation Minetest/SuperTux
families. This second panel is separate from current model fitting and
development; prior project experiments have used those families.

```sh
python neural/teacher_curriculum.py fit CACHE BALANCED --steps 2200 --threads 4 --resume CONTINUED/decoder.pt --balanced-roles
python neural/teacher_curriculum_select.py CACHE SELECTED CONTINUED BALANCED
python neural/teacher_confidence_fallback.py score CACHE SELECTED/decoder.pt FALLBACK
python neural/teacher_curriculum.py evaluate FINAL SELECTED --tag selected-teacher
python neural/teacher_learning_gate.py FINAL/v2.json FINAL/selected-teacher.json
python neural/teacher_multitask.py cache TEACHER_COMBINED CACHE RICH_CACHE --threads 4
python neural/teacher_curriculum.py freeze TEACHER_COMBINED RICH_FINAL FINAL/cases.json OLD_PANEL/cases.json OLD_FRESH/cases.json --groups minetest supertux --count 16
python neural/teacher_multitask.py fit CACHE RICH_CACHE SELECTED/decoder.pt RICH --steps 900 --threads 4
python neural/teacher_curriculum_select.py CACHE RICH_SELECTED RICH
python -m unittest discover -s neural -p teacher_multitask_test.py
```
Clean-spectrum cache regenerated every training and reserved dev mixture;
feature identity checks returned zero FP16 difference for all tested
per-chunk mixture samples. Newly introduced heads are initialized without
changing inherited tactile predictions; independent test confirms transfer
parity and nonzero finite gradients in both source heads.
