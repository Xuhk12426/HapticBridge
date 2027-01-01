# Actual moderate family-exposure experiment and independent N2 result

The sparse former fixed set only had 33 digitally active blocks in 640
scored blocks; repeating it was not warranted. Independent review of 40
real supplementary sources verified exact raw and prior decoded hashes,
source-family metadata, recording and uploader aliases.31 were eligible
for training, eight reserved for fixed fresh development, and one additional
speaker excluded owing to the same audiobook project as prior evaluation.
This is the first use of those selected train families, not a representative
official DnR set. No protected external music was acquired.

A source-only matched preflight verified 32 real aligned mixtures
(8 family pairs, 2 disjoint scored windows, 0/-6 dB) with 802 actual clean
digital active and 213 quiet blocks; all had >=5 actual active per case,
36–40 real shared acoustic blocks, attenuation-only gains. Half of mixed
updates reused identical old cases; the other half exposed either four
nested families (six visits each) or all eight (three visits each), with
48 identical isolated updates. Nested distributions are similar, not
identical, so this is a scoped diversity/exposure comparison. Fresh
development identities were frozen before training; actual source-only
window realization persisted before any candidate score. No replacement,
16 cases from 4 independent pair clusters, no test audio.

Both 96-update arms finished from the exact mean816 checkpoint, Adam global
912, independently verified. Fixed 59.5s, diverse62.0s CPU training; 4 vs 2
clipped gradients at5, no isolated clipping. New pooled mean acoustic FX
error .737/.672 vs mean816 1.945 across both ratios; 0dB .461/.426 vs.821,
−6dB 1.013/.919 vs3.068. Both only12/32 cases beat both trivial routes by3dB.
The nested four pairs benefited from repeated exposure; the other four
benefited from actual training. They were known source candidates and
scored during training—not independent unseen families.

## Actual digital renderer

All 60/60 exact clean oracles passed; all fresh and new train candidates
PCM representable. The original isolated parent had one excluded invalid
candidate; both descendants fixed PCM validity, but physical output
regressed. The table reports strict retained/denominator, without
rescaling or threshold changes.

| Panel | V2 input | Mean816 parent | Fixed912 | Diverse912 |
|---|---:|---:|---:|---:|
| New train active |55/802|54/802|92/802|85/802|
| New train quiet |5/213|3/213|12/213|19/213|
| Fresh dev active |32/320|41/320|26/320|15/320|
| Fresh dev quiet |4/87|5/87|4/87|2/87|
| Fresh dev onset |9/28|13/28|9/28|11/28|
| Disclosed isolated active |151/151|102/151|48/151|40/151|

Fresh dev mean waveform error improved from 1.884 to .801/.627, while
digital fidelity worsened. Isolated nuisance output reduced, but that is
not success if useful effects are also removed. Fresh dev has no meaningful
nuisance-only denominator; one loud family supplies 99.27% of clean digital
energy, so pooled output energy is not independent fidelity. Report family
macro strict parent17.93%→10.83%/5.41%. Four families, not 16 independent
trials. Native mono means no stereo/direction claim.

**NO-GO**. Neither branch is a qualified model; preserve both. Context
mechanism investigation is justified by very short baseline receptive
field and confounded former multiscale reset training; no production gate
change. The next bounded matched causal tap-spacing diagnostic keeps width,
shared Adam state, identical real 220ms context and 200ms scored support.
Parent diverse912 chosen before fresh development scoring using training
family diversity and quiet-physical retention, solely as research ancestry,
not a quality winner.

## Independent historical N2 diagnosis

Restored exact authorized original Luna POC4 baseline/multiscale checkpoints,
25 archive member hashes verified, isolated historical runtime source hash
dbfc306a… . Two restored official train scenes 002919/004453 are correlated,
not independent validation. Frozen 32 native windows, each music-only,
FX-only, clean music+FX and original full cascade. All128 clean WOLA/actual
renderer oracles passed. All candidates PCM valid. Actual clean-input N2
is neither the actual N1 residual nor a theoretical upper bound.

| Modes | V2 input | Original baseline | Original multiscale |
|---|---:|---:|---:|
| FX-only strict |243/243|222/243|218/243|
| Clean MX+FX strict |179/243|170/243|179/243|
| Clean MX+FX quiet |9/24|6/24|8/24|
| Actual full cascade strict |104/243|101/243|89/243|
| Music-only unwanted blocks |not a retention metric|240/664|220/664|

Music-only residual acoustic leakage powers were .906 and .690 of true input
music; actual music-only digital attenuation only0.60 and1.68 dB. N2
therefore has an independent clean-input failure even without N1. Further
isolated N2 learning  on the small rights-cleared source subset is a
separate diagnostic, not advancement of the failed full cascade. Combined
nuisance metrics use summed waveform, potentially subject to cancellation.
No production train/activation, no hardware qualification, no release.
