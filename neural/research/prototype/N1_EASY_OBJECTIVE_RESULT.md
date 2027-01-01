# Actual moderate-overlap objective fork, follow-up to the direct-mixture failure

The fixed-stage preflight was source-only: eight family-disjoint DX/FX pairs,
two actual moderate ratios (0, -6 dB), full-score energy within 3 dB in both
waveform and spectral domains, 32–40 shared active blocks. Equal per-role
isolated replay (48 updates) and aligned mixed exposure (48 updates) were
matched across both 96-update arms. The mean-clean-energy objective leaves
singleton arithmetic bit-identical, removes extreme reciprocal near-zero
role-energy amplification, and preserves scale near equal-level mixtures.
The objective audit on actual earlier step128 measured a spectral target FX
energy of 5.6e-9 versus DX 308.6, raw gradient 1.83e10 versus 2.77 with
clean-mean normalization. This is numerical stabilization, not proof of
better learned performance.

## Measured outcomes

Same exact ordinary720 parent, restored Adam moments and RNG, 816 total
Adam steps in each final checkpoint; all case hashes and snapshot bytes
independently verified, no clipped gradients, no test or external audio
accessed. Both arms learned fixed mixtures, 16/16 strictly beating both
all-dialogue and all-effects trivial routes, but only 9/16 (per-role) and
8/16 (clean-mean) exceeded both by 3 dB. This is genuine fixed-set learning,
not unseen generalization or representative DnR qualification.

| Mean waveform error DX / FX | Parent720 | Per-role816 | Clean-mean816 |
|---|---:|---:|---:|
| 0 dB | .499 / .491 | .337 / .325 | .337 / .325 |
| −6 dB | .240 / .951 | .134 / .517 | .138 / .534 |

FX output energy compared with clean: 45–46% (0 dB) and 56–58% (−6 dB).
The disclosed isolated dev numerical quiet-FX residual energy moved from
.444 to .374/.380, and speech leakage increased. Neither objective
demonstrated quality superiority. Mean normalization remains the safer
hypothesis for genuinely weak stems, not a selected production model.

Actual renderer, same pinned reference profile strength .35: 16/16 clean
overlap oracle cases passed; 12/12 disclosed isolated dev oracles passed.
Only 33/640 digitally active blocks, 2 quiet-overlap blocks, and 10 onsets
in the fixed training pairs. All three models retain only 1/33 strict
digital active; 0/2 quiet. The V2 input retains 3/33. Mean clean-mean
digital output/clean energy .00125; the largest clean case has 16 active
blocks and zero model output. The new heads retain 102/151 and 103/151 on
disclosed isolated dev versus parent86/151 but each has an invalid PCM
candidate and higher nuisance positives. No production threshold changes.

Independent privileged signed-mask projection on exact same 16 train
targets (no optimizer, no external audio) gives actual waveform FX error
.01332/.02335 at 0/−6 dB with all PCM valid, 24/33 strict digital active,
2/2 quiet and 9/10 onsets. The representation is not the dominant acoustic
limit under privileged target knowledge, but even that projection fails the
90% digital gate. It is a feasible spectral projection, not a global
WOLA or digital optimum. Model mask sees 21.33ms input and total WOLA
receptive span 29.33ms including bounded lookahead; frequency RF 24 or28
bins depending on stride phase. Context or optimization limits remain
plausible. Do not simply repeat fixed examples with sparse tactile evidence.

Separate actual native stereo receipt: 7 exact real native-channel cases
(4 physical windows across 2 families, 3 speech windows one correlated
family), all 21 predictions PCM legal; actual clean oracle 7/7. Parent,
per-role and mean respectively retain 52/114, 74/114,75/114 strict active
and 30/82,47/82,48/82 strict directional; 5,4,5 reversed blocks. Absolute
isolated quiet 0/8,8/8,8/8 but overlap denominator zero. Unwanted output
remains serious. No hardware or absolute direction calibration. This is
not proof of representative or native stereo training quality.

## Decision

NO-GO for advancing to difficult overlaps, N2/cascade qualification or
production. Source-only digitally useful natural moderate mixtures, new
family-diverse supplementary material, and a fixed independent diagnostic
are the next specific corrective stage. Preserve all prior frozen panels,
actual causal architecture, clean-mean objective and Adam continuity.
Separate original representative DnR gate remains unresolved. No GPU or
laptop execution, no production training, no release.
