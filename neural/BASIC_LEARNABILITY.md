# Controlled mixed-source learnability correction (Dec 29)

Research only. All original SPEC.md targets, the direct tactile representation,
the C# bound, strict scorer, native haptic safeguards and production code remain
unchanged. No student distillation, production training or published model.

## What was established on fixed cases

Cloud workspace restarted; restored the same remote commit (fa409da) and
reinstalled .NET 10.0.405 and CPU PyTorch 2.7.1. Restored 814 direct individually
pinned recordings first, then all 1,307 eligible originals (22 ambiguous music
percussion excluded as before, no protected music, zero hash/acquisition
failures). Exact original audio stays private. All source roles and families are
defined in the previously audited corpus, not inferred from filenames here.
Frozen controlled panel uses 16 genuine physical effects, 8 quiet, balanced
common/varied bands, same-side mixtures; each physical crop is identical between
isolated, weak dialogue, and strong simultaneous dialogue/music stages.

The kernel estimator interpolates training-frame target evidence using only
mixture-derived inputs and observer state. No clip IDs, timestamps, clean wave
or labels at inference. Unregularized in the sense of no generalization
penalty; a tiny 1e-7 diagonal ridge provides numerical stability. This is a
learner used as a diagnostic, **not** a realistic deployment architecture.

| Stage | Clean-informed bounded oracle strict | Learned magnitude strict |
|---|---:|---:|
| Isolated | 16/16 | 16/16 |
| Weak dialogue | 14/16 | 14/16 |
| Hard speech + music | 14/16 | 13/16 |

Hard-stage exact same-case input representation comparison: magnitude 13/16
strict (7/8 quiet), complex 12/16 (7/8 quiet), waveform 14/16 (8/8 quiet).
Each 16/16 relaxed. Relative field errors respectively 8.47e-6, 5.56e-6,
4.72e-6. All three become 14/16 strict and 8/8 quiet with a training-only
numerical-residue diagnostic that rounds values below 1e-9 to zero. Such
values are over 30,000 times below a single normalized PCM16 count; do not
confuse this with tuning the user-facing weak-effect threshold. The C#
renderer and strict evaluation remain exactly unchanged. The zero-label
ablation is explicitly oracle-informed and never inference evidence.

Two easy and two hard strict failures remain even when *exact* clean evidence
is supplied to the conservative guard. Diagnostic unbounded clean replay
(never an eligible prediction) renders 16/16 for all three panels; exact
36-field bounded reconstruction matches the bounded reference at 14/16.
The distinction matters: exact field reproduction and 100% recovery under
a mixture-energy cap are not equivalent. Do not loosen the cap or claim a
universal impossibility from this finite test.

Without paired nuisance controls: hard magnitude kernel 10/16 strict,
4/8 strict quiet, 67.49 dB background-only attenuation. Paired controls improve
to 13/16 and 7/8 quiet (numerical silence); this disproves the idea that
suppression must inherently erase physical effects during *memorization*.
On 24 reserved source-family hard dev mixtures, however, all three kernels
score zero strict/relaxed, versus V2 3/24 strict, 11/24 relaxed and clean
reference 23/24 strict. No production claim; the generalization problem
remains. Phase information changes the input representation but all three
fit the finite diagnostic; no evidence yet that magnitude loss is the
principal source of unseen-scene failure.

## New phase-sensitive neural teacher

Rather than another magnitude-gating variation, a 2.33M-parameter temporal
complex-spectral teacher predicts a private source waveform, with amplitude
and phase residuals. No audible reconstruction constraint in the deployed
path; source waveform is a research intermediary passed into the **actual**
production tactile observer and bound. It learns on paired exact source
targets, not acoustic class labels. The trainable observer loss is a
differentiable causal convolution of the same 18 C# constant-Q biquads, with
RMS denominator 480 and the same asymmetric flux recursion. Independent
recurrence test and exact C# parity checks on every training panel. This
matches observer mathematics, not the downstream non-differentiable renderer.
Each acceptance measurement invokes compiled NeuralLab in the actual renderer
and unchanged strict assessor.

- Initialized identity on isolated effects: 16/16 strict, 8/8 quiet.
- Positive-only weak dialogue: 14/16 strict, 7/8 quiet at update 100 (3.77 dB
  background suppression), not retained automatically by the prior positive-
  only diagnostic selection. At step 200, 13/16 strict and 6/8 quiet,
  suppression 6.17 dB, waveform relative RMSE 4.60%, observer band error 3.51%.
- Explicit paired nuisance training from step 200: 300 updates, 13/16 strict,
  6/8 quiet, 8.66 dB suppression, waveform error 2.52%, band error 1.97%.
  Inspecting the actual misses showed quiet-event amplitude below .90, rather
  than inaccurate onset; even the artificially silent control diagnostic
  retained 13/16. So simply penalizing nuisance more was not sufficient.
- Corrective loss reduces auxiliary waveform-fidelity weight and explicitly
  prioritizes underestimation of active *true* tactile fields, envelope
  accuracy and renderer-measured recoverable misses using training only.
  At 150 updates the easy gate passed: 14/16 strict, 7/8 quiet, 15/16 relaxed,
  matching the exact bounded oracle and with 9.27 dB nuisance-only
  attenuation. Positive-only recovery diagnostic also 14/16. No energy
  target, guard or strict threshold was altered.
- Early held-out transfer diagnostic of the paired step 300 checkpoint:
  weak dialogue dev V2 20/24 strict, teacher 12/24 strict (quiet 8/12 vs
  4/12; attenuation 1.86 dB). Hard dev V2 3/24 strict, 11/24 relaxed,
  teacher 2/24 strict, 6/24 relaxed, quiet zero, 3.11 dB attenuation.
  This checkpoint does not generalize. Hard controlled neural fitting is
  the next gate; no broad training is justified by easier training fit alone.

## Reproduce

Use Python 3.12, CPU Torch 2.7.1, numpy 2.6.0, scipy 1.18.1 and soundfile
0.14.0. Build actual `tests/NeuralLab` Release under .NET 10.0.405, set
HB_DOTNET to the executable. The corpus downloader can recover the exact
original reviewed assets with `python neural/teacher_restore_corpus.py DATA
--direct-only`; the full 1,307 eligible records use no flag. Original paths are
local; selected source IDs and PCM hashes are recorded in the evidence.

```sh
for stage in 0 1 2; do
  python neural/teacher_basic_fit.py panel DATA STAGE$stage --stage $stage --count 16
  python neural/teacher_basic_fit.py fit STAGE$stage MODEL$stage --mode magnitude
done
for mode in complex waveform; do
  python neural/teacher_basic_fit.py fit STAGE2 MODEL2 --mode $mode
done
python neural/teacher_basic_fit.py fit STAGE2 MODEL2 --mode magnitude --positive-only
python neural/teacher_basic_fit.py audit STAGE2 MODEL2
python neural/teacher_basic_fit.py panel DATA DEV2 --stage 2 --count 24 --seed 772067 --split dev
for mode in magnitude complex waveform; do
  python neural/teacher_basic_fit.py evaluate DEV2 MODEL2/$mode-paired.pt --tag $mode-kernel
done
python neural/teacher_phase_source.py STAGE0 PHASE0 --stage 0 --steps 50
python neural/teacher_phase_source.py STAGE1 PHASE1 --stage 1 --steps 400 --resume PHASE0/best.pt
# Use the saved step-0200.pt exactly, not a later or randomly chosen checkpoint.
python neural/teacher_phase_source.py STAGE1 PAIRED1 --stage 1 --steps 300 --paired --lr .00025 --resume PHASE1/step-0200.pt
python neural/teacher_phase_source.py STAGE1 CORRECTED1 --stage 1 --steps 200 --paired --corrective --lr .00018 --resume PAIRED1/best.pt
```

Python suite: 70 tests, 69 passed and one original vgmstream tool skip.
Production SPEC SHA256 unchanged:
045a098a6703ef8276cbcfde3686b3d9daf0b05986a565b441978afb56d4b023.

## Completed hard controlled and broad transfer diagnostics

The easy physical-recovery gate passed at corrective update 150; the hard
stage was then explicitly allowed to begin. On the fixed hard panel, 700
positive-only, phase-sensitive training updates lowered mean raw band-space
error from 2.40 to about 0.4. Best positive-only diagnostic was 10/16 strict,
5/8 quiet, at step 400; actual paired score 6/16, 3/8 quiet, 20.94 dB
nuisance-only attenuation. No further unchanged phase training.

A direct tactile residual head and full-batch L-BFGS tested whether waveform
reconstruction was the limitation. Transform-space optimization improved
field error while degrading actual tactile retention: it never improved the
initial 10/16 positive diagnostic, and its final actual score was 1/16.
A justified linear-amplitude correction removed the compressive target and
guard saturation from the training loss. It reached 11/16 positive-only,
6/8 quiet, but still did not meet the bounded oracle in actual paired
inference. This is one more explicit contradiction of lower field loss
being sufficient for correct tactile playback.

A supervised finite-dimensional nonlinear feature readout solved in closed
form (no gradient optimizer, direct linear physical targets, no imposed
waveform quality, actual observer and renderer) reproduced the hard training
targets with relative field error 0.000129. It retained **13/16 strict,
8/8 quiet, 16/16 relaxed**, matched measured nuisance-only digital silence,
and was within one strict event of the 14/16 oracle. The earlier positive-only
readout before nuisance targets had relative field error 1.54e-7 and 13/16
positive-only after the independently identified numerical-residue cleanup.
This establishes near-exact finite training fit even under strong overlap.
It does NOT establish identification of unseen overlapping sources.

The same trained readout on the 24 reserved-family dev clips retained 0/24
strict, 0/24 relaxed, 0/12 quiet, 11.53 dB nuisance attenuation. A matched
normalized-kernel ablation addressed the narrow RBF's out-of-family
near-zero scores, but still scored 0/24 strict and 0/24 relaxed, 20.60 dB.
The core problem cannot be explained by kernel novelty underflow alone.

### Broadened learning without another long gradient campaign

Generated 192 new diverse exact source mixtures from the full restored
1,307-eligible-recording corpus: 126 distinct physical assets, 116 speech
assets, 27 music assets, 31 distinct recording families. 39 isolated,
39 easy, 114 hard. Source amplitudes vary, both common and varied band
conditions are balanced; reserved dev and original validation families
excluded. Each mixture has matched nuisance-only input and an exact clean
tactile target. 163 measurable cases, 67 quiet, bounded oracle 152/163.
Original V2 61/163 strict, 18/67 quiet. All actual outputs use the unchanged
renderer/scorer.

The phase teacher stays frozen. Closed-form 2,048-feature readout trained on
all 192 pairs initially suppressed both physical and nuisance content. The
per-case normalized energy loss was still dominated by inactive frames and
nuisance-only controls. A distinct active-frame weighted **positive-only**
objective explicitly prioritizes physical recovery; nested 64/192 training
sizes share the same source corpus, feature seed and readout ridge.

| Model | Own strict/total | Own quiet strict | Dev strict/24 | Dev relaxed/24 | Dev quiet relaxed/12 | Dev nuisance attenuation |
|---|---:|---:|---:|---:|---:|---:|
| V2 (192-panel reference) | 61/163 | 18/67 | 3 | 11 | 3 | 0 dB |
| Paired readout 192 | 0/163 | 0/67 | 0 | 0 | 0 | 22.54 dB |
| Active positive-only 64 | 6/54 | 0/22 | 0 | 2 | 0 | 15.40 dB |
| Active positive-only 192 | 8/163 | 1/67 | 0 | 1 | 0 | 17.74 dB |
| Active positive-only 192 + pretrained PANNs | 8/163 | 1/67 | 0 | 3 | 0 | 17.22 dB |

Although the active objective recovers more than the suppression-heavy fit,
increasing 64→192 does NOT improve dev recovery. The previous unfiltered V2
retains more. No additional nuisance training was justified.

### Independent pretrained semantic conditioning

Downloaded the official 327,428,481-byte Cnn14_DecisionLevelMax AudioSet
event detector (Kong, Cao, Iqbal, Wang, Wang and Plumbley, PANNs 2020).
[Official checkpoint and CC BY 4.0 license](https://zenodo.org/records/3987831);
[upstream model architecture](https://github.com/qiuqiangkong/audioset_tagging_cnn/blob/d2f4b8c18eab44737fcc0de1248ae21eb43f6aa4/pytorch/models.py).
MD5 70539c43c18b6a289b3199c503a82c5a matches the official publication;
download SHA-256 dd3b4043a87d4ec13df8082c0fcfee3fb5084151808e47e060987a95eabdd142.
Weights-only loading; no model weights or audio added to Git. Use the original
saved STFT/mel kernels, BN, six convolutional blocks and decision-level
classifier; 527 semantic features, zero polarity difference in actual
two-clip test, finite output. Semantic cue resolution is about 320 ms,
not an invented precise 5 ms ground-truth onset. Feature cache for all 384
paired clips took 8.17 seconds on the available CPU. Direct raw audio
features/phase teacher and renderer remain unchanged.

Matched 192-scene active regression with additional genuine pretrained
semantic logits did not establish meaningful mixed-source learning: 0/24
strict and 0/12 quiet, 3/24 relaxed and 17.22 dB control attenuation.
Tags alone do not resolve fine source separation.

## Astra High targeted engineering escalation and independent verification

The internal Astra invocation was rejected by the account execution route.
A single authorized Codex Astra High task was then started on the saved 2.7.0
environment. It implemented a distinct square-root physical target loss,
sine residual head and staged frozen physical estimator/whole-clip
suppression gate in [015b469](https://github.com/Xuhk12426/HapticBridge/commit/015b469d00bb854ff3112e077c1fbb1694eb8935);
its parent is Dot's 77f6b87. See TEACHER_FIT_ASTRA.md for its original evidence.
No other model tasks or production training.

Dot retrieved the exact private archive, verified SHA256
1d9b7d28421dacabb9ae638ab108d2004d1b0a4e7216f147bb3f10db77240792,
reconstructed the pinned original 12-pair panel with hash-identical inputs/
observations. Ten events are measurable under the unchanged scorer; V2 0/10,
oracle 9/10. The actual independently reproduced model scored **9/10
strict, 3/4 quiet, 10/10 relaxed**, identical reported event counts and
numerical-silence controls. Cross-host raw PCM hash differs
(archived baaa6094..., Dot 28ad30fc...), so byte-identical cross-host replay
is not claimed. The original replay deliberately fails on this mismatch;
the separate independent check retained exact fixture validation and
compares actual values without weakening the original verification.

Independently toggling PCM polarity produced identical C# observations,
but the frozen model dropped 9/10→0/10 strict. The two-pass symmetric
orientation selection restored 9/10 and 3/4 quiet under either sign.
Both local corrected outputs have identical SHA256
b83a885769901cbec4b309dc510c191ba8a1a6c56674cb0a516b8458d5d45975;
control attenuation 35.56 dB (not numerical silence). This corrects polarity
sensitivity on the training cases; two passes are not a real-time student.

A fresh locked original-validation panel checks source groups against all
training source groups, ignoring quarantined duplicate records. All 32
pairs were generated before inference; 31 measurable, 15 quiet. Frozen
single-pass, inverted and symmetric arms all retain **0/31 strict, 0/31
relaxed, 0/15 quiet**, versus V2 1/31 strict, 6/31 relaxed, 1/15 relaxed
quiet; clean-informed 26/31 strict, 14/15 quiet. Symmetric attenuation
30.00 dB but median paired amplitude ~0.00077. A *post hoc diagnostic*, not
a qualification or selection run, removes the trained suppression gate:
still zero strict/relaxed, 28.81 dB attenuation, median amplitude ~0.00093.
The gate's median positive/control activations were 0.00889/0.00395.
Thus the gate's memorization is not the only failure; the acoustic physical
estimator itself does not identify unseen overlapping sources. Do not call
the sign-invariance patch a generalization solution.

## Final acceptance

Basic controlled learnability **established** via near-exact trained
readouts and Astra's actual neural fit. No demonstrated transferable
mixed-source strategy. Neither bounded teacher passes independent
mixed-source recovery; quiet-event retention is especially deficient even
after broad data, separate positive-first supervision, contextual phase and
pretrained semantic features. Exact clean-informed results and same-case
fit do not imply meaningful mixed inference. Increasing the same broad
training campaign is not justified by these learning curves.

The next fundamentally different reference worth investigating is an actual
source-conditioned separation teacher, not another arbitrary attenuation
loss or isolated classifier. For example [AudioSep](https://github.com/Audio-AGI/AudioSep)
has official language-conditioned source separation (not just tags).
The official weights/CLAP pair total about 3.62 GB; not downloaded or run in
this milestone. Such a teacher would need genuinely held-out mixed-scene
renderer tests and exact source supervision before any causal transfer.
This is a direction, not a demonstrated solution or promise of accuracy.

No production deployment, student distillation, expensive local campaign,
stable merge, tags, release or signing actions. Integrated Python regression
suite: **80 tests, 79 passed, 1 external vgmstream executable skip**.
SPEC hash unchanged. Dot's checkpoint archive and the separate Astra
checkpoint archive are private in the user's Library. Reproducible numeric
evidence in evidence/basic-fit.

Additional reproduction (fixed control panels from above, for actual
benchmark runs the initial report was committed at 77f6b87; the final
script adds metadata fields without changing fixed-panel PCM):

```sh
python neural/teacher_phase_source.py STAGE2 PHASE2 --stage 2 --steps 700 --corrective --lr .00045 --resume CORRECTED1/best.pt
python neural/teacher_direct_residual.py STAGE2 PHASE2/step-0400.pt DIRECT --steps 60
python neural/teacher_direct_residual.py STAGE2 PHASE2/step-0400.pt LINEAR --steps 60 --linear
python neural/teacher_random_readout.py STAGE2 PHASE2/step-0400.pt POS --positive-only
python neural/teacher_random_readout.py STAGE2 PHASE2/step-0400.pt PAIRED
python neural/teacher_random_readout.py DEV2 PHASE2/step-0400.pt readout-dev --evaluate PAIRED/readout.pt
python neural/teacher_basic_fit.py panel FULL_DATA BROAD192 --stage 2 --count 192 --seed 892016 --diverse
# BROAD64 is the first 64 pairs of BROAD192 (fresh renderer per clip).
python neural/teacher_random_readout.py BROAD192 PHASE2/step-0400.pt BROAD --width 1024 --ridge .05 --primal
python neural/teacher_random_readout.py BROAD192 PHASE2/step-0400.pt ACTIVE --width 1024 --ridge .05 --primal --positive-only --active-balanced
python neural/teacher_panns_semantic.py BROAD192 PANN_CHECKPOINT BROAD_SEM.pt
python neural/teacher_panns_semantic.py DEV2 PANN_CHECKPOINT DEV_SEM.pt
python neural/teacher_random_readout.py BROAD192 PHASE2/step-0400.pt PANN --width 1024 --ridge .05 --primal --positive-only --active-balanced --semantic-cache BROAD_SEM.pt
python neural/teacher_random_readout.py DEV2 PHASE2/step-0400.pt panns-dev --evaluate PANN/readout.pt --semantic-cache DEV_SEM.pt
python neural/teacher_fit_astra.py freeze DATA ASTRA_TRAIN
python neural/teacher_astra_transfer_eval.py ASTRA_TRAIN ASTRA_TRAIN ARCHIVE/complex/paired.pt ASTRA_CHECK
python neural/teacher_basic_fit.py panel FULL_DATA ASTRA_UNSEEN --stage 2 --count 32 --seed 772904 --split validation
python neural/teacher_astra_transfer_eval.py ASTRA_TRAIN ASTRA_UNSEEN ARCHIVE/complex/paired.pt ASTRA_TEST --transfer --ungated-ablation
python -m unittest discover -s neural -p '*test.py' -v
```
