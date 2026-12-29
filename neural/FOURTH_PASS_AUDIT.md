# Fourth corrective checkpoint — actual probe results and next falsification

Baseline 99bfc9ea24f2c5ccfed1c8502fa8c487fbdae243. No SPEC changes,
production/student run, hardware claim or release. All previous failed
approaches remain recorded. This checkpoint records results and fixes while
the next narrowly justified offline comparison runs.

## 1. Completed the predeclared early/terminal 2x2

Identical 48 dialogue-only training mixtures, 8 independent development cases
and original untouched 8-case source-family reserve. Exact aligned features,
mixture-only normalization, same Head/loss/120 updates; no test selection.
Real C# renderer. Training clean and nuisance controls only used as targets.
All four selected step 120 from development; **zero strict or quiet retained
on all eight development cases in each arm**. On the separate reserve:

| Arm | Strict /8 | Quiet /4 | Relaxed /8 | Suppression dB | Direction (old metric) |
|---|---:|---:|---:|---:|---:|
| V2 | 3 | 2 | 5 | 0.00 | .761 |
| Early normalized | 2 | 2 | 6 | 10.87 | .872 |
| Early adjusted by input std | 1 | 1 | 3 | 10.18 | .890 |
| Terminal normalized | 2 | 1 | 4 | 32.13 | .771 |
| Terminal adjusted by input std | 2 | 1 | 4 | 28.71 | .771 |

All gates **failed**. Stronger suppression is not better physical recovery.
Early normalized exposes a trade-off (equal baseline quiet recovery while
removing nuisance, but one fewer strict total and not enough relaxed
improvement). Scaling alone did not help transfer. The terminal stage can
suppress more nuisance but loses quiet effects. Training at step 120:
early normalized 17/42 strict, 5/18 quiet; scale-adjusted early 19/42,
6/18; terminal normalized 19/42, 5/18; terminal adjusted 21/42, 7/18;
unfiltered training V2 19/42, 5/18. Neither memorization nor controllable
loss establishes independent learnability. The eight-case reserve is
small and exposed now; do not tune to it or call it a final test again.

The earlier paired perturbation analysis showed native early features
retained better clean-pattern cosine than the terminal decoder, and this
comparison confirmed complementary practical behavior. This justifies one
different hypothesis, **fusion before tactile prediction**, not another
identical head, suppression threshold or arbitrary length increase.

## 2. More reliable event and spatial diagnostics

An isolated correctly panned one-PCM-count artifact could score a correct
direction in the older paired direction-only metric even when the reference
was hundreds of counts. Overall strict amplitude already rejected such a
case but the separate directional metric was too permissive. New observable
direction report requires predicted magnitude >= max(1, 20% of the clean
active frame amplitude), dominance and correct grip. Clean active frame
resolvability remains fixed; muted or tied outputs count as incorrect.
When observable direction is measured, exploratory gate rejects regression
against baseline observable direction. Old direction fields and historical
results remain intact. Also track opposite-grip errors per resolved frame,
not only the globally dominant channel (important for movement). Tests
defend against artifact gaming and baseline mismatch.

A controlled amplitude/onset sweep on two previously exposed physical
recordings holds the nuisance **identical** while varying physical gain
(0/.25/.5/1/1.5) and translating onset 0/+50 ms, using one common PCM
gain and finite zero-padding. This is diagnostic, not new held-out data
or teacher inference. All four identical null pairs gave byte/envelope
equality with the appropriate per-clip resets. Actual V2 had **two
nonmonotonic paired response cases** where the clean reference increased
but paired output decreased, confirming that subtraction through a nonlinear
renderer is not guaranteed to isolate sources. Older direction score gave
72/77 vs amplitude-observable 66/77 for V2. All three clean-informed guard
diagnostics gave zero monotonicity violations and 77/77 observable direction.
No claim that real model inference can produce these oracle results.

## 3. Gameplay-capture integrity corrections

Verified shooter source at exact previous author commit; all six file hashes
match the independently committed earlier capture pin. Previously capture
accepted modified local files merely by recomputing a new source hash, and
permitted any local HTTP path. Require the verified fetch manifest and
archived pin where available, compare content before/after capture and
allow only listed pinned source/generated overlay assets (no external site
or unreviewed media role). Added explicit dialogue-only overlay mode for
known games without native soundtracks; generic role routing is not a
universal semantic separator. The pinned shooter wave/power/over cue
functions generate UI/ambiguous feedback rather than unambiguous physical
effects. New in-memory source transformation records their actual sample-
clock intervals only, without changing synthesis, gain, simulation or
controls; exclude intersecting windows from physical-target qualification.
No retroactive relabeling of earlier captures. For non-48 kHz capture,
conservatively exclude anti-aliasing FIR support around input-clock gaps;
verify consistent sample rate. Four targeted integrity tests passed.

Actual fresh browser playback **not verified** in this workspace. Original
/usr/bin/chromium wrapper points to missing executable; Playwright official
download blocked 403. A separately downloaded Debian Chromium 156.0.8078.159
binary extracted to scratch successfully reported version, but isolated
game browser launch failed on OS sandbox socket permission (EPERM). No
further retries/bypass. Do not claim these code/fixture tests establish
working actual capture. Old authorized gameplay snapshots remain usable
for diagnostics as documented; real native game/phone/controller testing
still deferred.

## 4. A strictly separate reserve and one motivated offline fusion test

Additional rights-screened **165 accepted of 169** files, 84 groups with no known source-family identity overlap in earlier train/development/evaluation:
96 acted CREMA-D speech files (16 new actors), nine VCTK official-test
speakers (actual mic2, 48 kHz decoded Opus mirror, one speaker shortfall),
60 individually licensed FSD physical files (50 wide, 10 limited).
Four physical quarantined. Raw stays private; no copyrighted music fetched.
All assigned **project reserved validation only**, never fitted.
This supplements 249 prior accepted files; not a production-sized corpus,
nor a claim of pretraining independence. Original source taxonomies and
rights limitations are retained.

Predeclared new comparison: reuse the original 48 **training** pairs
plus 48 additional training-only crossed scenes (no original holdout
or development training leakage), use the same development panel only
for selection, and a new 18-pair global-family-disjoint matching-bandwidth
reserve. Both model arms share equal architecture/capacity, exact
per-band C# target and 200 bounded research updates. Dual-stage fusion
combines early/terminal acoustic features, with explicit observed-input
branch std and local cross-band/±2-hop context; duplicate-early control
feeds its early feature twice to the same architecture. No future-lookahead
claim for student; this is explicitly offline. No inference clean labels,
paired nuisance, source IDs or arbitrary level boosts. Different
architecture hypothesis supported by early vs terminal data; not a repeat
of the disproven single-stage MLP or an expensive production campaign.
Exact plan and frozen source cases in evidence/fourth-pass. Train/development
extractor signature, source families and held-out checkpoint identity checked.
New reserve measured only after both development checkpoints frozen.
Results completed in [FIFTH_PASS_AUDIT.md](FIFTH_PASS_AUDIT.md); neither arm passed. New head defaults differ from the historical command below, which explicitly selects legacy rise behavior.

Reproduce:
```sh
python neural/paired_response_audit.py PREVIOUS_FSD_PANEL OUT
python neural/speech_diversity_acquire.py SECOND_RESERVE PRIOR_WITH_ALL_MANIFESTS --reserved-only
python neural/teacher_source_conditioned.py panel SPLITS/train-and-development EXT --count 48 --split train --seed 202612294 --diverse --expanded --matched-bandwidth --nuisance-role dialogue
python neural/teacher_source_conditioned.py panel SECOND_RESERVE NEW_TEST --count 18 --split validation --seed 202612295 --matched-bandwidth --unique-families --nuisance-role dialogue
python neural/teacher_mvsep_latent.py cache EXT DNR_TH EXT_CACHE --stage both --geometry aligned-v1 --channel-policy duplicate-silent --threads 4 --batch 4
python neural/teacher_fusion_probe.py TRAIN TRAIN_CACHE EXT EXT_CACHE DEV DEV_CACHE NEW_TEST NEW_TEST_CACHE DNR_TH OUT --steps 200 --threads 4 --rise-policy observed-rise-legacy
(cd neural && python -m unittest fusion_probe_test gameplay_integrity_test)
```

Full Python neural suite at this checkpoint: **141 tests, 140 passed, one
hardware/platform skip**, exit code 0. Earlier actual NeuralLab build remains
0 errors/warnings; no C# changes in this checkpoint. The known invalid
evidence negative test emits its expected C# exception. SPEC unchanged.
