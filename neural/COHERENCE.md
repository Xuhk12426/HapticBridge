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
updates with identical source draws. Include both correction checkpoints in the single development selection below.
Use the matching baseline step-0200.pt for the same-budget comparison.

```sh
python neural/teacher_coherence.py WORK fit --resume WORK/step-0100.pt --steps 300 --correct
python neural/teacher_coherence.py WORK diagnose dev WORK/assignment-0200.pt
python neural/teacher_coherence.py WORK diagnose dev WORK/assignment-0300.pt
python neural/teacher_coherence.py WORK diagnose train WORK/assignment-0300.pt
python neural/teacher_coherence.py WORK select WORK/step-0100.pt WORK/step-0200.pt WORK/step-0400.pt WORK/step-0600.pt WORK/assignment-0200.pt WORK/assignment-0300.pt
```

## Measured outcome

**Reject this teacher.** The [frozen selection](evidence/coherence/selection.json.gz)
was pushed at 5d634ae before accessing the private reserve. Every development
checkpoint failed. Step 400 was the highest ranked failed candidate, evaluated
once on the reserve for diagnosis. No further selection on these families.

| Development | Strict /10 | Quiet /4 | Relaxed /10 | Suppression dB |
|---|---:|---:|---:|---:|
| V2 | 2 | 0 | 4 | 0 |
| Clean bounded | 9 | 4 | 10 | silent controls |
| Base 100 | 1 | 0 | 2 | 15.33 |
| Base 200 | 0 | 0 | 3 | 54.38 |
| Base 400 | 1 | 1 | 2 | 45.89 |
| Base 600 | 1 | 1 | 2 | 20.13 |
| Assignment 200 | 0 | 0 | 0 | 21.12 |
| Assignment 300 | 0 | 0 | 2 | 18.11 |

The correction increased median paired quiet waveform projection at the
matched update 200 from 0.106 to 0.357, but relative whole-field error
rose from 0.999 to 3.545. It still suppressed both sources. At update 300,
45/46 measurable training events failed low amplitude and none passed
strict. A [per-clip scalar fit](evidence/coherence/constant-fit.json.gz)
explains this apparent discrepancy. For each nonzero output, regress the
estimated PCM on the original PCM with one coefficient. Development median
gain was 0.325 on mixtures and 0.320 on speech controls. Median residual
norm divided by estimated waveform norm was just 0.084 and 0.055. This is
near-uniform attenuation, even with direct local assignment targets.
The failure was present during fitting, before unfamiliar source evaluation.

| Panel and method | Planned | Ordinary strict | Quiet strict | All strict | Relaxed | Suppression dB |
|---|---:|---:|---:|---:|---:|---:|
| Train V2 | 58 | 20/32 | 6/14 | 26/46 | 33 | 0 |
| Train bounded clean | 58 | 32/32 | 14/14 | 46/46 | 46 | silent controls |
| Train selected | 58 | 4/32 | 1/14 | 5/46 | 11 | 16.93 |
| Reserve V2 | 12 | 1/6 | 0/6 | 1/12 | 3 | 0 |
| Reserve bounded clean | 12 | 6/6 | 6/6 | 12/12 | 12 | silent controls |
| Reserve selected | 12 | 0/6 | 2/6 | 2/12 | 3 | 9.70 |

Of the planned quiet cases, 12/26 training and 2/6 development were
unmeasurable under the unchanged clean-reference rule. No reserve exclusion.
All 24 reserve uploaders and recording hashes were separate from the
training bank and their eligibility records checked. The project reserve
uses FSD50K dev/train speech and eval effects, not native game dialogue.

The [independent report](evidence/coherence/step-0400-reserved.json.gz)
shows two gains and one loss. All ten failures missed amplitude, seven low
and three high. Nine failed shape, nine missed onset or timing, three
exceeded off-event leakage. Observable directional accuracy fell from
0.665 to 0.367. No candidate PCM clipping. Paired median effect projection
was 0.120 ordinary and 0.306 quiet. Median rise cosine against the bounded
target fell from 0.870 to 0.466 ordinary and 0.838 to 0.642 quiet. These
measurements locate damage at the source estimate, before strict rendering.
Even a real suppression benefit cannot offset lost events. This does not
prove that acoustic inference is impossible. The modest bank and hard-pan
conditions cannot resolve general scene ambiguity. No music, production
training, student, device or Windows qualification.

## Checkpoint replay

Private HapticBridge-coherence-research.zip contains model, optimizer,
RNG and logs, without source recordings. Archive SHA-256
`949d3a6e1fa67aff2a73cedae9a5b0b232019479b575bc340ed97227be0b0a59`.
Selected step-0400.pt SHA-256
`08cb78c558917f61cfc99d38e8324094cfe1cda8dba72efe082597022dab97b6`.
HapticBridge_sixth_pass_unseen_dialogue_reserve.zip SHA-256
`17786ca494cf6addf25fb2b7de08fc87a84283e93353ad9e21c42e242ec085e8`.
For independent verification, extract training archive and run prepare
in a fresh WORK. Extract the checkpoint archive into WORK instead of
running fit and select. Only after checking selection.json, extract the
hb-sixth-untouched-panel directory into WORK. For either path run:

```sh
python neural/teacher_coherence.py WORK reserved WORK/hb-sixth-untouched-panel
python neural/teacher_coherence_report.py WORK REPORTS
```

Expected reserved candidate tactile PCM SHA-256
`0fccf26efe18598c912b65c140082bab330bcdbd016d51948d958cfa563d2939`.
The report command collects scores already run. To reproduce other
checkpoint rows without training, use diagnose with the respective panel
and checkpoint. All four focused tests passed. Rebuilds can have different
DLL hashes. This run matched every original observer and renderer slice
byte-for-byte before scoring. Keep all exposed families out of future
untouched evaluations.
