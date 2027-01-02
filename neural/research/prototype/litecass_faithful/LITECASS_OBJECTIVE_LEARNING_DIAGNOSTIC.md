# Same-panel learning diagnosis: acoustic learning vs tactile retention

**Product NO-GO; independent provisional GPU learner held at validated update 1800 pending diagnosis.** The maintainer requested actual productive learning evidence rather than blind 200-epoch completion. The published K8 architecture, original waveform objective, data, Adam, batch and schedule remain unchanged. No test decode, production activation, gain boost, renderer threshold change, or new training objective.

Six checkpoint arms evaluated the same 132 frozen DEV segments from 12 scenes, one predeclared 200ms center per segment, actual estimated SFX vs aligned clean SFX and original mixed signal through the same unchanged digital renderer. All input, clean and baseline identities matched; existing actual candidate-renderer scalar receipts were reused only on exact waveform hashes; where previous candidate block detail was not stored, marked unobserved. This samples 26.4 seconds; all 12 declared scenes form one connected family component, not independent blocks. This is sampled development evidence, not hardware/streaming/full-grid qualification.

| Checkpoint | Original DEV L1 | SFX SI-SDRi dB | Physical projected amplitude | Quiet projected amplitude | Strict physical retained /1596 | Quiet retained /435 | Digital energy / clean |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reconstructed initialization | .046879 | -.069 | .25893 | .25616 | 0 | 0 | 3.30% |
| CPU660, warmup | .041994 | 1.203 | .24341 | .24191 | 0 | 0 | 1.25% |
| CPU1320, source | .031109 | 3.043 | .35094 | .24945 | 6 | 0 | 5.71% |
| CPU1650, matched | .029781 | 3.537 | .33632 | .25855 | 11 | 0 | 7.94% |
| GPU1650 | .029900 | 3.568 | .34363 | .25591 | 8 | 0 | 8.28% |
| GPU1800, current | .029122 | 3.866 | .40075 | .28344 | 8 | 0 | 10.32% |

Initialization is reconstructed from the exact original CPU seed and code; full original initial acoustic metric/support and PESQ/STOI values reproduce exactly, but no historical initialization model hash was saved. All six original acoustic/support metrics matched; five speech score sets matched exactly, CPU1320 STOI matched but PESQ reevaluation was 1.3889241 vs original 1.3999017 (known repeatability concern, no substitution). All data and evidence are private.

## Independent interpretation

Acoustic learning is genuine: initialization to GPU1800 L1 drops 37.9%, SFX SI-SDRi improves from -.069 to +3.866 dB, aligned physical projection grows ~55%, physical within-window orthogonal residual falls from .12940 to .07470. Warmup reduced residual/nuisance before aligned amplitude improved. Quiet projection grows only .25616→.28344 (still ~28% of clean), while quiet residual ratio falls 3.10582→.53325, mainly removing contamination. At1800 physical projection improves in only7/12 scenes relative to initialization, quiet in6/12. SFX ILD and ICC errors improve long trend, ITD remains poor; attenuation is not the sole deficiency and projection is not direct source-leakage proof.

Tactile recovery is inadequate: strict and quiet retention nearly stagnant, direction0/0/6/11/8/6 out of1493 across arms; onsets11/10/12/13/12/14 out of131. Matched CPU1650/GPU1650 both severely under-retain with comparable projection (.33632/.34363 physical, .25855/.25591 quiet), so the issue is not shown to be GPU-specific. GPU1650→1800 output energy grows 24.6%, but strict retention stays8 and quiet0; unwanted clean-silent energy increases727→19917. Reduced unwanted output elsewhere is not substitute for physical recovery.

**Clean ground-truth SFX digital renderer control**: out of4507 acoustically physical blocks,1596 activate the original clean renderer,2911 never reach its activation criterion and2333 are exactly digital zero. For2385 acoustically quiet overlap blocks,435 clean-active,1950 never activate and1706 exactly digital zero. This separate renderer-support limitation does not explain the candidate missing1588 clean-active physical and435 clean-active quiet blocks. The clean identity mathematically retains all its own active digital output, not measured human/controller response. These are not new acceptance thresholds. Mixed baseline421/1596 strict,2/435 quiet and enormous nuisance is not qualified either.

All six arms preserve source and renderer identity; the exact confidential receipts are identified by SHA-256:
- Initialization a87945811db4c79fe3cad1f3cddbc2a6a7f118a1bf0bd4f35dd39662cdd34642
- CPU660 ac7fb491327eb2807e4a18818dae3e2323296a576370eefc1b906491c706c465
- CPU1320 73f31b4a00039c06fc56f0cfd3cfd0a6e1591d945e8ce3d7ffa03cbd22164268
- CPU1650 39d5a0be9e03f514de183ac72c68a000200a5311542baaec82ebb6f5060a4341
- GPU1650 798d23c3ea03802ea92ad25a2d71934a97a89751fd4a1b35024cdd6a64e54fdf
- GPU1800 79643508d5988a652a7ed9834d5a8fe5162e81889bd49a0227d995308e201b63

## Decision

Do not resume GPU optimization blindly. Preserve canonical CPU1650 rollback and exact validated GPU1800. One bounded privileged analytic nonnegative real-mask spectral-L2 oracle experiment is justified to distinguish learning shortfall vs mixture-phase/actual non-speech intermediate limitation: exact original STFT/ISTFT applied to actual mixed input, actual predicted non-speech complex and clean aligned non-speech separately with clean SFX coefficients. No amplification, clipping, new model objective or optimizer, no held test; unchanged actual renderer. This is not an upper bound for waveform L1 or tactile output and does not prove the paper architecture impossible. Evaluate actual evidence and decide whether further original learning, greater representative exposure, or a separately justified integration change is warranted; no product acceptance until original requirements pass.

## Actual privileged mask diagnosis at validated GPU1800

Executed all three predeclared read-only analytic arms through the unchanged original STFT/ISTFT and actual deterministic renderer on the same 132 valid DEV windows. Actual learned model output and original candidate-only metric arithmetic reproduced exactly, clean/mixed controls reused by verified identity. Receipt SHA-256 `a23add005ca10f0396fd79075e30727da0e1aa00aa6a993aa1b6cdb6eef1b405`; wall264.75 s. No optimizer or held test. All oracle candidate and reference windows valid, no gain above1 in any modeled spectral bin and no clipping. Privileged clean SFX per-bin complex spectral L2 projection, not global waveform/tactile optimum.

| Input to analytical real mask | Strict physical /1596 | Quiet /435 | Physical projection | Quiet projection | Actual rendered energy / clean |
| --- | ---: | ---: | ---: | ---: | ---: |
| Learned GPU1800 (reference) | 8 | 0 | .40075 | .28344 | 10.32% |
| A: original mixed phase | 908 | 179 | .95896 | .80604 | 93.61% |
| B: actual N1 estimated non-speech phase | 458 | 19 | .85284 | .55530 | 77.18% |
| C: clean aligned non-speech phase | 1036 | 236 | .97303 | .87593 | 93.76% |

All three oracle arms had zero nuisance-positive blocks among the 729 clean-silent nuisance supports; direction retained799/374/933 of1493 and onset103/80/111 of131. Full-segment complex spectral squared-error/target-energy ratio .027709/.084736/.015099 (A/B/C). Clamped-one eligible fraction A21.03%, B48.48%, C32.54%; floor and Nyquist loss negligible relative to target energy.

**Independent interpretation:** substantial representational headroom exists even with nonnegative real masks. The actual first-stage non-speech output degrades that headroom (A→B loses450 strict blocks and160 quiet), with nearly twice as many eligible bins constrained to the maximum mask; this is evidence of lost amplitude/information that subsequent attenuation cannot restore, not precise proof of every source-classification error. The learned N2 output leaves major headroom unused even on the existing estimated NS (B→learned loses450 strict and19 quiet). Ideal clean NS improves further, showing impact of speech interference. Even the best analytic control retains only64.9% strict and54.3% quiet, below final requirements; this specific spectral-L2 oracle is not a theoretical bound on optimized waveform loss or tactile retention, and the separate clean-reference renderer support limitation remains. No evidence of GPU-specific numerical failure.

**Next decision:** do not automatically resume the paused GPU run or extend it to200 epochs. A single prospectively bounded unchanged-method continuation to next natural whole epoch1980 (180 additional updates) can test whether N1 estimated non-speech headroom and N2 actual utilization improve with more exposure, with same-panel actual physical/quiet and no meaningful nuisance regression. Stop if meaningful tactile recovery remains stagnant. A stronger longer-term investment is substantially more authorized representative official DnR training scenes while keeping frozen DEV/source-family independence; the current 60-scene training bank is approximately 1% of the published training set. User choice and GPU lease coordination with the independent N3 workstream required before more GPU optimization. Existing product gates remain unchanged.
