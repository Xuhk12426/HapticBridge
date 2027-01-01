# Actual renderer observation and privileged mask objective diagnostic

Prior analytic bounded signed-mask oracle, despite mean FX WOLA error
0.02602, achieved only436/802 strict active,117/213 quiet,44/65 onsets.
Actual renderer-observed 145/220Hz flux errors were substantially larger
than their amplitude errors. Continuous temporal/spectral detail, not
just coarse route threshold, is therefore a measured issue.

Implemented differentiable exact finite sequence causal response of
actual Core Spatial Routing.cs Band.Step (18 bands; 4 broad Q1,14 fine
Q2.4); zero-padded FFT linear convolution, physical 240-sample grip RMS
sqrt480 denominator, same asymmetric Flux recurrence. No production
renderer code modified. On all32 frozen actual train cases, quantized
float64 analytical vs real NeuralLab export max3.27e-14 clean and
3.78e-14 projected; float32 max2.96e-8/3.40e-8, measured continuous
quantization difference about1.7e-6/2.0e-6 maximum. Actual finite-
difference and autograd agreed within2.75e-10, finite silence gradient.
These validate exported continuous observations, not differentiability
of route/class/tonal/actuator decisions.

Four train-pooled observation energy scales from actual clean data
(broad RMS/fine RMS/broad flux/fine flux). Global proposed initial
gradient-balance weight .256 would underweight low-level family5
(weighted/acoustic .055–.259) and dominate some strong cases (up to9.42).
Independent review selected privileged per-case initial feasible tangent
gradient ratios frozen before optimization, .0272–4.6744, not a shared
learner objective. No retuning, no changes to mask bounds or gains.
Each of32 cases ×24 projected Adam updates per arm, same exact signed
complex box and DC/Nyquist/tied edge rules, initial spectral projection;
acoustic-only versus acoustic+four group observation loss. Exact source
and plan hashes recorded. No learned network optimizer, dev/test media.

| Actual train-only renderer metrics | Initial privileged | Acoustic-only final | With observer final |
|---|---:|---:|---:|
| Strict active |436/802|489/802|489/802|
| Quiet active |117/213|131/213|138/213|
| Onsets |44/65|48/65|47/65|
| Energy / clean |.946|.953|.878|
| Family macro strict |49.31%|58.27%|59.46%|
| Family macro quiet |45.06%|56.60%|59.61%|
| Mean FX WOLA error |.02602|.01918|.01884|

All 96 initial/final outputs PCM representable, complementary reconstruction
max5.56e-16. Observation error .04278→.03330/.01629, actual broad/fine
flux proxy error .0738/.0677→.0568/.0532 vs .0203/.0235. Despite proxy
success, strict renderer fidelity didn't improve relative to acoustic
objective; quiet +7 blocks only, energy under-retained more; strict family
deltas +15,−1,+2,−3,0,−4,−11,+2. No global bounded optimum claimed after
24 Adam steps. **NO-GO**: representation/conditioning/learned fidelity
remain unresolved; no evidence to transfer per-case λ into shared model.
Independent review recommends analytical ideal-mask capacity comparison
on same train-only32 before any learned objective iteration, with exact
zero/tiny-bin/cancellation energy and actual constraints. No arbitrary
gain, no architecture restart, no representative or production claim.
