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

## Epoch 6: bounded diagnostic continuation completed

The maintainer explicitly approved 180 additional original-method GPU updates, 1800→1900→1980, not a blind full training run. Independent native host/compute monitoring showed no competing GPU workload or host pressure; warm cache hit counts 200/200 and160/160, total training wall92.057s and83.178s separately. Original full pinned CPU DEV ran at 1900 and1980; import independently preserved model, optimizer, RNG, history, configuration and cursor. Native validated1980 checkpoint SHA `5b79bd26bdad0ad88a817cbf2123847f7a8b625be340fd50887c5eecd33d0de0`; pending source SHA `85c2c3d115ddc2b728681f9937153cbcdfb9df6cf322035d9b16345c9f10a579`. Full original DEV receipt SHA `786a6303246ddf123130232d30eac29dc1d9f53e3c827939125471ac92717bf0`. CPU1650 and GPU1800 rollback remain preserved. No optimizer is active beyond 1980 and no canonical adoption or release.

| Update | Original DEV L1 | Speech SI-SDRi | Music SI-SDRi | FX SI-SDRi |
|---:|---:|---:|---:|---:|
| 1800 | .029122 | 3.714 | 4.050 | 3.866 |
| 1900 | .029581 | 4.069 | 3.935 | 3.625 |
| 1980 | .028700 | 4.155 | 4.237 | 3.954 |

These small acoustic improvements remain far below product requirements. The off-epoch regression recovered at 1980; no evidence of catastrophic numerical instability.

The fast read-only evaluator preserves the exact 132-window DEV panel, original model inputs and original actual renderer assembly/profile. The learned1980 and actual N1 non-speech oracle B each rendered 132 new valid windows. A and C are independent of model weights: all 132 of each recomputed full and window waveforms and PCM status exactly matched the prior actual render, so the unchanged actual results were reused; a mismatch would force fresh rendering. Original full DEV metrics are taken from the separately verified checkpoint validation, not falsely reported as rerun. Two focused tests and an independent source review passed. Actual receipt SHA `ba11bd9d5e86e2a50760299925254b5f22d6bfb9e340dba3cd5f3f5feffcbe56`; execution 227.327s, no optimizer or held test. Exact original renderer binary recovered and verified after cloud environment reset.

| Actual digital arm | Strict physical /1596 | Quiet /435 | Physical projection | Quiet projection | Rendered energy / clean |
|---|---:|---:|---:|---:|---:|
| Learned GPU1800 | 8 | 0 | .40075 | .28344 | 10.32% |
| Learned GPU1980 | 50 | 2 | .41190 | .29709 | 12.69% |
| A original mixture (exact reuse) | 908 | 179 | .95896 | .80604 | 93.61% |
| B actual N1 NS at1800 | 458 | 19 | .85284 | .55530 | 77.18% |
| B actual N1 NS at1980 | 431 | 16 | .85196 | .55995 | 76.36% |
| C clean NS (exact reuse) | 1036 | 236 | .97303 | .87593 | 93.76% |

**Actual learning now produces measurable tactile improvement, but not qualification.** Strict physical retention 0.50→3.13%, quiet 0→0.46%, direction6→36/1493, onset14→17/131; clean-silent unwanted energy19917→997, nuisance-positive22→23/729, reversal count17→26 and directional error653.7→696.9. The improvement is concentrated in the same three scenes; nine still retain no strict blocks. N1 estimated NS oracle B regressed 458→431 strict and19→16 quiet despite spectral error .08474→.08152; learned output has utilized more of existing N2 headroom, not recovered N1 lost amplitude. Controls are diagnostic spectral-L2 projections only, not theoretical renderer or waveform bounds. Original product thresholds untouched.

### Rapid seen-TRAIN vs matched DEV diagnostic

At this same validated checkpoint, prospective hash ranking selected 12 TRAIN scenes before outcome inspection; exactly two fixed segment indices (2 and 8) per scene in the original epoch5 augmentation order, 24 actual new TRAIN renders (no held test). The 24 corresponding segment indices from 12 DEV scenes use exact fast1980 actual receipt rows. Both use unchanged original renderer/window. Reconstructed train parameters/order are original and deterministic; prior cross-host preprocessing was tolerance-qualified, not proof of exact historical native input bytes. The small, differently augmented, correlated TRAIN and DEV populations are descriptive, not a causal statistical test or separate qualification. Independent source review passed and metadata-only selection check passed.

| Same checkpoint, 24 windows each | Strict physical | Quiet | Physical projection | Quiet projection | Rendered energy / clean |
|---|---:|---:|---:|---:|---:|
| Seen TRAIN epoch5 reconstruction | 11/283 | 1/88 | .43978 | .48934 | 19.43% |
| Matched DEV subset | 13/268 | 0/22 | .60690 | .25931 | 17.90% |

Actual receipt SHA `561b63c4e39a48b049102fedfac3646a7b848362ba857d4096c5f77f3c4f7a0c`; wall49.58s. All24 references/candidates valid in both. This gives no large TRAIN-only retention advantage: severe under-recovery occurs on both seen-source and DEV subsets. It weakens a generalization-only explanation and supports continued investigation of insufficient maturity/optimization while data diversity remains a longer-term limitation. It is not proof that more updates alone will meet tactile acceptance or that source scale is unimportant. Preserve all checkpoints, final gates and the published methodology.

### Next bounded decision

Independent review confirms genuine, concentrated epoch6 digital gains and severe seen-source underlearning. The maintainer's subsequent overnight instruction prioritizes rapid, actual N1/N2 iteration. Within the already approved original provisional learner scope, one further complete epoch (1980→2310, 330 updates) is justified as a bounded maturity-control experiment, not a new architecture or objective; original due DEV reviews at 2000/2100/2200/2310. Preserve validated1980 rollback and original monitoring. Stop on technical/catastrophic or meaningful persistent regression; at2310 use the same actual learned/B renderer comparison, only reuse A/C upon exact identities. Demand meaningful further strict/quiet retention, improvement beyond the existing three positive scenes, and no persistent B headroom erosion; if flat/concentrated or adverse, stop further small-panel maturation and prioritize authorized DnR data expansion or a specific evidence-justified paper-consistent correction. No further training beyond2310, no production or activation. These are prospective continuation/reassessment criteria, not weaker final acceptance criteria.

In parallel, metadata-only prospective expansion has been prepared without touching current train/DEV/test, downloading new audio or changing the learner. The previously reviewed 3,410 available metadata candidates were replayed; 3,291 intersect the exact earlier screened local SFX queue. A greedy original diversity policy selected 60 additional prospective official TRAIN scenes, category coverage 309→496, with no known frozen DEV/test source-family collision. The candidate artifact SHA `ce51ca1f4e152f9e2b899b746c3a382b9bfe87d1fb252ecd7a86c691202b1266` contains exact publisher hashes/bytes and metadata privately. Additional music stems total247,926,583 bytes; matching speech236,785,538 bytes and SFX307,814,629 bytes are in previously reported local queues (not re-read for this planning step). No new complete scenes or rights clearance are claimed, and no protected music is retrieved. If authorized exact additional music and required source-specific review are supplied, a later matched-budget 60-vs-120 comparison can directly test scale while preserving held evaluation and reporting matched optimizer-update vs epoch/LR exposure.

## Epoch 7 endpoint: stop further small-panel maturation

Completed the independently reviewed final 330 B2 updates within the original provisional GPU scope, 1980→2000→2100→2200→2310. All original full frozen DEV validations actually ran, receipts were imported without changing protected model/Adam/RNG/history/configuration/cursor, no host guard/compute contention. Training intervals 108.709/152.953/91.164/96.020 s; final warm cache 220 hits/0 misses. Actual temperatures and host safeguards remained within controls. Validated final checkpoint SHA `723a841867f7fe561b7bcaddb4c1eafa3a1d47d260a1583a1c12a3033e72043d`, final original independent DEV receipt SHA `07b8857c21fa8fda3c3db9a0e0ab01538ee46ea241f8fdd4ae17177dbfc3b9e0`. The endpoint explicitly disallows any further optimizer updates under this protocol. All rollback checkpoints, datasets and receipts preserved; after exact backup the owned regenerable temporary epoch cache was safely removed (5,529,848,555 bytes). No production model, deployment or release.

| Update | Original DEV waveform L1 | DX SI-SDRi dB | MX SI-SDRi dB | FX SI-SDRi dB |
|---:|---:|---:|---:|---:|
| 1980 | .028700 | 4.155 | 4.237 | 3.954 |
| 2000 | .028676 | 4.321 | 4.303 | 4.059 |
| 2100 | .029341 | 4.325 | 4.183 | 4.135 |
| 2200 | .027832 | 4.643 | 4.539 | 3.955 |
| 2310 | .027825 | 4.524 | 4.610 | 3.917 |

One more epoch improves aggregate loss (−3.05%) and dialogue/music, but FX SI-SDRi marginally declines. Absolute FX SDR .683→.827 dB, SFX ILD 6.011→5.963 dB, ICC .365→.355, ITD 2871→2683 µs. These do not establish meaningful tactile progress.

Actual same-panel diagnostic at final2310 retained the precise original renderer and 132 frozen DEV windows. All 132 new learned outputs and 132 B oracle outputs actually rendered and were valid; A/C original actual results each reused only after exact recomputation of all132 full/scored waveform hashes and PCM statuses. Scope-only final evaluator and two focused tests, parent test and independent review passed. Receipt SHA `6ddb7d1cbce9d0fcc98d19bcda26470a71d83b618bf0d9282143fa7379834e53`; wall223.194s, no optimizer or held test.

| Actual same-panel arm | Strict physical /1596 | Quiet /435 | Physical projection | Quiet projection | Output / clean energy |
|---|---:|---:|---:|---:|---:|
| Learned GPU1980 | 50 | 2 | .41190 | .29709 | 12.69% |
| Learned GPU2310 | 43 | 1 | .41080 | .27160 | 12.82% |
| Ideal B actual NS1980 | 431 | 16 | .85196 | .55995 | 76.36% |
| Ideal B actual NS2310 | 459 | 25 | .84119 | .55564 | 72.08% |
| Ideal A mixed (exact reuse) | 908 | 179 | .95896 | .80604 | 93.61% |
| Ideal C clean NS (exact reuse) | 1036 | 236 | .97303 | .87593 | 93.76% |

**Prospective maturity-control stop criterion met.** Strict recovery declines 3.13→2.69%, quiet .46→.23%; positive retention narrows from three to two scenes, ten of twelve zero. Clean-silent unwanted energy996.6→16465.9 (16.5× adverse), nuisance-positive23→19/729, direction36→31/1493, onset17→18/131, reversal26→23. B oracle strict/quiet improve, but projection/energy do not and learned utilization of B headroom declines. Physical and quiet retention have not broadened despite better aggregate acoustic metrics; no justification to extend the unchanged 60-scene training panel indefinitely. Preserve 1980 as stronger digital candidate and 2310 as exact final acoustic checkpoint; neither qualifies for use.

### One bounded train-only BN hypothesis diagnostic

The published batch64 vs POC batch2 is an explicit resource deviation, and the original model has 42 tracked BatchNorm2d layers. A one-shot diagnostic tests whether stale/inaccurate inference running statistics are contributing to poor tactile recovery, not whether the original paper is inadequate. Clone exact validated2310; weights, all affine parameters and all other state byte-identical. Reset only BN running buffers on ephemeral clone, cumulative momentum=None, 24 hash-preselected distinct TRAIN scenes with original last-seen epoch6 augmentation, fixed segment5, 12 B2 batches, no gradient or optimizer; then lock clone in eval and evaluate 12 fixed same-epoch original DEV segment5 windows with exact prior controls and fresh actual candidate renders. All 126 permitted buffers checked, finite; no DEV adaptation, no model save or activation. Cumulative within-batch variance is not global population variance; selected pairings differ from exact historical batches. Two focused tests and independent review passed. Actual receipt SHA `545dcee7384aa51a6117b681323a92b5012bde70811b38009ad642a8bedcb88f`, wall45.821s; all twelve candidate/reference cases valid.

| Actual fixed 12-window DEV | Strict physical /129 | Quiet /64 | Physical projection | Quiet projection | Energy / clean |
|---|---:|---:|---:|---:|---:|
| Original frozen checkpoint | 12 | 1 | .36606 | .32575 | 78.95% |
| TRAIN-only BN buffer clone | 8 | 0 | .36129 | .31764 | 72.63% |

Nuisance-positive1→0 and residual error improves, but actual physical/quiet and directional recovery regress (12→8 direction, onset1 unchanged). **Negative diagnostic for this specific correction.** Do not repeat it, silently modify model normalization, or claim batch64 and batch2 effects equivalent. Gradient accumulation alone cannot reproduce B64 batch normalization statistics. This test neither excludes all BN/batch effects nor constitutes a paper-faithful training run or deployment candidate.

### Next actionable dataset dependency

The initial +60 metadata option underwent source-specific review; two explicitly unresolved material provenance cases were identified and replaced prospectively (TRAIN005746/005230 replaced by001916/005816) using the same diversity and held-family exclusion rule, other58 preserved. Corrected private metadata option SHA `51e2e10109ea6f138ee80c659b2b1315ecab9f26b738df1953387656a48b94ad`; 1,997 identified private-study metadata candidate sources, 2,077 exact source-role uses, no currently identified material hold under the evidence methodology; incidental speech and privacy uncertainty explicitly disclosed. This is **not blanket rights clearance or actual expanded training authorization**. All 360 publisher role metadata pins, all60 exact screened SFX queue matches, and no known frozen evaluation family/alias intersection independently checked. Original val12/test33 unchanged. Additional music total248,334,515 bytes remains unsupplied; matching previously acquired speech236,280,961 and SFX308,111,228 bytes can be verified locally. The exact music-only path/hash checklist and optional local-only verifier/packer are private preparatory deliverables; no media requested from external sources. Once the user supplies exact authorized additional music and the actual source/data gate is independently satisfied, compare faithful matched-budget 60 vs120 scene training, explicitly account for batch size, original epoch-driven LR and exposure; do not mix unqualified data or alter final acceptance. Current provisional optimization ended at2310, no production use.

Final read-only native verification: all 60 exact additional speech files (236,280,961 bytes) and all 60 combined SFX files (308,111,228 bytes) match publisher SHA-256 and byte count; all 60 additional music stems are actually absent (248,334,515 bytes missing). No external media retrieval. The local-only PowerShell verifier/optional packer parsed in native PowerShell with zero errors; packaging was not executed because the source files are missing. The verified prerequisite for the proposed scale experiment is now specific: exact authorized additional music supply (not a generic cloud download failure), followed by the prospective expanded scope's actual validation and independent qualification of the new gate. No more optimizer updates are warranted on the current small bank based on the latest results.
