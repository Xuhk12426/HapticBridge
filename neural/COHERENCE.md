# Mixture-only phase coherence experiment

Research only. No changes to SPEC, listening audio, production guard or
scoring. The privileged dialogue bank in ECHO_DIALOGUE.md is excluded.
This experiment has no dependency on game assets at inference.

The fifth-pass trace showed corrected rise cosine 0.710, 0.829, 0.925
and 0.927 for the four quiet development cases, yet amplitude ratios
1.58, 1.34, 0.68 and 0.73 and zero strict passes. Earlier subtraction
also pulled effects into speech. Active-region similarity alone leaves
uncontrolled speech, off-event excitation and onset errors. The native
MVSEP spectral hop was 23.22 ms; interpolation cannot resolve within-hop
phase progression. These observations warrant testing acoustic assignment
directly. They do not prove the latent contains no useful information.

One hypothesis is that stable harmonic phase progression distinguishes
speech from an overlapping event when the network sees the phase change
caused by adding that event. At 48 kHz a 960-point Hann STFT advances 240
samples. De-rotate adjacent complex cross-products by the nominal bin
phase advance and pool in 96 groups covering DC through Nyquist. A 2D
encoder-decoder learns joint temporal and local frequency patterns from
mixture only. Unlike whole-spectrum additive synthesis it produces a
source partition. Each group estimates a complex coefficient within
a disk of radius 0.5 centered at 0.5. Both complementary sources have
magnitude at most the observed magnitude per bin and sum to the input.
No invented bins or unbounded source gain. Independent waveform estimates
are analyzed afresh in NeuralLab, including the level-history flux
recurrence, rise bounded by its own level and unchanged per-band guard.
There is no learned downstream rise or gain head in this experiment.

During training only, an intervention adds an effect to the same speech.
The network sees each input independently. Compressed complex supervision
covers the effect, the speech-only residual and the signed change when
adding the effect. Independently resample source pairings on 75% of draws,
vary offsets, polarity and levels. Silent controls remain in the data.
No clean fields, partner, reference, source metadata or side ID enter the
model. The 0.8 s window is offline and noncausal.

Use the private HapticBridge_corrected_training_only_panel.zip
(SHA-256 2f371adcbd990b7abf63eb403365315baa138949adb1d63c64687ac257d0ab11).
Unpack into WORK outside Git. Deterministic training subset and family
holdout use only this bank. Choose 6 ordinary and 6 quiet difficulty-2
development cases by source metadata, retaining as many training pairs
as possible in a seeded search (12,000 draws, seed 17077, at least 14
groups combined and 7 physical groups). Fixed indices are in the code.
58 train, 12 dev, 26 removed for overlap. Re-render on local build and
require byte parity against all corresponding original output slices.
10 dev events measurable, four quiet. Clean-informed least-squares
projection to this same disk retained 7/10 and 2/4 quiet, V2 2/10 and
0/4. This is a feasibility diagnostic with privileged targets, not a
prediction or a strict-score upper bound.

Use Python 3.12.14, Torch 2.7.1 CPU, SciPy 1.18.1, NumPy 2.5.5, .NET
10.0.405. Set HB_DOTNET if needed. From repository root:

```sh
export OPENBLAS_NUM_THREADS=1
dotnet build tests/NeuralLab -c Release -m:1
python neural/teacher_coherence.py WORK prepare
python neural/teacher_coherence.py WORK availability
python neural/teacher_coherence.py WORK fit --steps 600
# If interrupted, append --resume WORK/step-0100.pt or the latest saved step.
python neural/teacher_coherence.py WORK diagnose train WORK/step-0100.pt
python neural/teacher_coherence.py WORK select WORK/step-0100.pt WORK/step-0200.pt WORK/step-0400.pt WORK/step-0600.pt
python -m unittest discover -s neural -p 'teacher_coherence_test.py' -v
```

Selection ranks the unchanged gate first, then strict plus quiet strict,
relaxed plus quiet relaxed, attenuation capped at 12 dB, then earlier step.
If all candidates fail, selection is diagnostic only. Inspect development
before freezing any motivated correction. No study of the separate reserve
before checkpoint freeze.

## Assignment correction

At update 100, strict was 11/46 (quiet 3/14) in training and 1/10
(quiet 0/4) in development. Only two of the eleven training passes
involved dialogue. Training median paired waveform projection onto the
true physical waveform was 0.922 isolated vs 0.138 normal under speech.
Quiet mixed dev projection was 0.116. Relative error of the positive
bounded field against its clean target was 2.88 for quiet dev despite
15.33 dB overall nuisance suppression. Medians in these traces cover
all planned waveforms, separate from the measurable strict denominator.

The correction tests supervision of source assignment directly at the
earliest failed stage. At each time/frequency group, project the clean
complex least-squares solution onto the feasible disk. Train on the
projected in-phase share and quadrature term, with one normalized cell
distribution per source derived from its RMS spectrum. Train the control
toward the empty physical partition. Keep signed complex intervention
error. This changes the acoustic targets, without adding a second model,
changing input features or consulting controls during inference.

Branch from update 100 including optimizer and RNG, run the next 200
updates with identical source draws. Include assignment-0200.pt and
assignment-0300.pt in the single development selection command above.
Use the matching baseline step-0200.pt for the same-budget comparison.

```sh
python neural/teacher_coherence.py WORK fit --resume WORK/step-0100.pt --steps 300 --correct
python neural/teacher_coherence.py WORK diagnose dev WORK/assignment-0200.pt
python neural/teacher_coherence.py WORK diagnose dev WORK/assignment-0300.pt
```
