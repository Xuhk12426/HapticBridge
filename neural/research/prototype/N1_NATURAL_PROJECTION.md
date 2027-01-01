# Matched N1 natural peak exposure and class projection — executed NO-GO

Exact corrected560 parent `cabf300034b9a5ad8a4b0ecf0835e7d8c23b2213618c81e76f8ed3763c0cffe1`.
Two fixed 160-update arms, global561–720, identical native plan and optimizer
state/RNG. Regenerate 720 plan and verify exact 400 prefix and old 160
continuation; only first occurrence of each 34 legitimate train FX families
with natural near-rail crop replaced by original authorized source at frozen
native crop start and existing cap (29 highcrest, 5 other); remaining 266 FX
and all 320DX/20MX draws unchanged. No boost, forced peak equalization, model
outcome selection or held-out selection. Exact verified plan SHA256
`995a78711d1de58fc106a6974f2d61b627373466763bd5fa1321128eb56123b9`;
source-only telemetry plan receipt SHA256
`20c165b219405dc00931610a67adf3498ad3932bffefa96a01c4a9b184207a0f`.

Both arms use unchanged binary class-balanced spectral + waveform + rail
weights (1, 20), microbatch2 batch4, norm clip5, exact Adam settings. Ordinary
is the original corrected parent update. Projected computes simultaneous
symmetric class gradient projection for opposing gradients using float64
global dots/norms, before the same Adam. No projection if no conflict; zero
and antiparallel cancellation handled explicitly. Two exact class gradients
(DX and negatives incl MX) preserve original losses. No guarantee about
actual Adam direction; record actual per-class gradient dot parameter delta.
Ordinary read-only telemetry at first2, every20 and natural override steps
(39 exact matched telemetry steps) preserves original model/optimizer/RNG
update bit-identically; projected records every step. Four final scoped
tests pass, independent plan and actual run verification; previous broader
18 tests also passed before telemetry hardening.

Actual run loop elapsed ordinary 140.798s (40.361s extra read-only telemetry,
6.480s interim/final evaluation) vs projected 165.979s (6.829s evaluation;
projection instrumentation intertwined). Both exact local160/global720 and
all finite Adam moment steps 720; immutable local80/160 snapshots. Final
checkpoint ordinary `71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8`,
projected `0429c377a793d6cb6492c3844343a77ac1197c5513bd2b988b5dbf949c1af832`.
Private checkpoint/plan/renderer archive SHA256
`90333cbb2c4338e52cc1a42f45da13c345f599ca6ed2d27b702fc7dc5e9f2993`.

| Metric, same original disclosed dev, actual renderer | Corrected560 | Ordinary720 | Projected720 |
| --- | ---: | ---: | ---: |
| FX strict retention, all reference blocks | 43/151 | 86/151 | 73/151 |
| Invalid PCM FX cases | 2/6 | 0/6 | 0/6 |
| FX residual power native | .88038 | .62153 | .59284 |
| FX residual power at train-q10 | .57012 | .44408 | .42783 |
| Native DX leakage | .10665 | .08521 | .08625 |
| Pure DX digital nuisance attenuation | 31.58dB | 29.28dB | 24.31dB |
| Digital onset within 5ms | 3/5 | 3/5 | 3/5 |

Valid-case pooled FX energy ordinary88.54%, projected87.27% of corresponding
clean reference. Parent energy not directly comparable (invalid cases).
Same actual rebuilt NeuralLab identity, reference strength and all clean/V2
metrics, six mono FX and six DX. V2 isolated FX151/151. No qualifying digital
quiet reference denominator, no stereo/direction or physical qualification.

Natural peak exposure activated the safety loss 4/160 ordinary and 6/160
projected (all in natural override steps); parent1/160. Both eliminate
previous disclosed-development PCM violations without clipping. However,
extra updates and altered schedule are confounded relative to prior parent;
no exposure-only attribution. Among 39 matched telemetry steps both had
35 conflicts; positive raw derivative for either class 18 ordinary / 0
projected; actual Adam local dot positive for either class 26/39 ordinary vs
21/39 projected. Projection does its intended raw-gradient job, but
produces worse acoustic FX and digital output than ordinary. It cannot be
credited with actual haptic benefit. Native FX energy and acoustic quiet
retention are worse than prior corrected560. Speech still fails acoustic
15dB criterion and emits unwanted digital output in 5/6 cases. No 90% strict
retention (ordinary 56.95%, projected48.34%), timing gate or POC advance.

**Decision:** preserve both exact checkpoints, scoped best actual digital
ordinary720, reject both for advancement. Natural peak exposure addresses
observed safety on this development panel, not representative safety.
Independent pass3 verified exact parent/Adam, both plan/cases/overrides,
immutable snapshots, all metrics and identical renderer references. Do not
continue arbitrary loss or gradient surgery; seek an independent fresh
architecture/representation/semantic interpretation before another
substantial change. Broader independent authorized mixed/quiet data and
mandatory representative DnR remain unresolved. No N2 progression,
production training, laptop, or release. See `N1_NATURAL_PROJECTION_RECEIPT.json`.
