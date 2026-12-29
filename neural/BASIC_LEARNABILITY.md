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
