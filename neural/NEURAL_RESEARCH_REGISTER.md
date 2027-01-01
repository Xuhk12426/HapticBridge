# Neural POC living research register — 2027-01-01

**Question:** can the intended causal stereo separation/enhancement training method jointly preserve physical/quiet effects and reject dialogue/music on independent families, and plausibly scale into production? See [prospective methodology gate](NEURAL_POC_METHODOLOGY_GATE.md), [master prompt](NEURAL_MASTER_PROMPT.md), [architecture](NEURAL_ARCHITECTURE.md), and [actual research record](NEURAL_POC.md). Final 90% physical/quiet, 15 dB dialogue/music, spatial, timing, latency and reliability requirements remain unchanged. No retrospective graduation, production training, activation or laptop use. Official representative DnR remains mandatory.

## Present evidence and comparator anchors

Existing exploratory/development results, not untouched confirmation. Actual frozen renderer panel: 2,713 physical blocks, 1,196 quiet blocks, 271 onsets; blocks are correlated rather than independent observations. Compare **one checkpoint jointly**; never combine separate retention/suppression specialists.

| Exact arm/checkpoint | Physical / quiet | Onsets | Relevant nuisance pooled / family median dB | Unwanted blocks / FX waveform error |
|---|---:|---:|---:|---:|
| N1 original +200 (Adam920, retention specialist; d24c0d78…) | 1602 / 522 | 204 | 0.246 / 6.247 | 1880 / .1251 |
| N1 mixed +200 (Adam1120; c0731413…) | 153 / 64 | 155 | 5.164 / 15.563 | 1626 / .1350 |
| N1 mixed +400 (Adam1320; 99f5577c…) | 450 / 184 | 187 | 7.017 / 14.262 | 1663 / .1118 |
| N2 original Adam200 (zero-local ancestor; ea85edd9…) | 1089 / 688 | 218 | 24.250 / 0.106 | 1301 / .1136 |
| N2 original +200 (Adam400; original bank) | 57 / 53 | 127 | 39.272 / 10.132 | 887 / .2014 |
| N2 original +400 (Adam600; 6029bc85…) | 77 / 58 | 151 | 21.008 / 9.924 | 882 / .2100 |
| N2 balanced +200 (Adam400; b36996ba…) | 4 / 0 | 80 | 15.923 / 12.749 | 667 / .2391 |

N1 mixed +400 partially recovers vs mixed +200 and improves pooled dialogue suppression and waveform error, but has not recovered its parent’s physical/quiet capability; family-median speech attenuation and unwanted output modestly regress vs +200. N2's balanced sampling genuinely changed source-level exposure (shared median native FX/MX −24.19/−22.57 dBFS, post-gain −38.21/−36.22; 59/68 of 100 requested shared strata achieved; 27 original quiet-tail FX in unconditional arm), yet rendered FX worsened. Full matched ordinary mixed-deck control from exact Adam200, same expanded bank, **not yet executed**. Older smaller-data run is not that control. Current N1/N2 use frozen 9.124h; optional expanded 11.894h bank not yet actual exposure.

Use strongest exact appropriate baselines above, raw deterministic mixed renderer, clean-informed aligned reference, include-all/suppress-all controls. Prior failures stand. [Paired family diagnostics](research/prototype/paired_family_learning.py) describe cluster uncertainty, not automatic advancement.

## Prioritized hypotheses

Priority is expected discriminatory value, not an arbitrary gate; mechanisms can coexist. Add primary literature and its actual task applicability before proposing a new branch. No speculative adaptation treated as established.

| ID / hypothesis | Supporting AND contrary evidence | Confidence, priority, discriminating next evidence |
|---|---|---|
| H1 Useful exposure / convergence | Original N1 400 speech draws used only 22/1,236 Libri utterance opportunities; mixed deck first200 used 85 and improved speech suppression. Original +200→+400→+600 physical retention deteriorated despite lower loss/full family deck. Mixed +400 partially recovers; neither curve proves plateau. | High deficiency, uncertain sufficiency. **P1** finish current intervals; track unique recordings/families/duration, loss, macro/pooled joint metrics and repeated exposure. Compare more updates on same bank vs greater useful bank at matched compute; no arbitrary tiny-budget conclusion. |
| H2 Diversity / distribution shortcuts | N2 actual 1,023 source intervals/8,184 windows show native FX/MX median ≈10dB gap, different quiet/occupancy and repeated music families. Earlier N1 gain sweep demonstrates level shortcut; broader data helps speech. Balanced N2 +200 still collapses FX despite reduced gap; level imbalance alone insufficient. Historical LOC music is correlated capture domain. | High measured confound, medium causal relevance. **P1** finish balanced curve and actual matched ordinary mixed control from Adam200; retain tails and same gain. Compare native/post-gain distributions, family/recording/corpus exposure and actual joint quality. If both fail similarly, prioritize supervision/learning conflict rather than further level tweaking. |
| H3 Semantic discrimination / historical context | Isolated learned masks and fixed-set learning establish task capacity; gain/corpus shifts indicate shortcuts. D1/D16 context trial used genuine 220ms prefix/equal96 updates, no wider tap-spacing advantage; both worsen reserve quiet. Current 0.4–0.64s history and 0.5–1.5s scored variable geometry do not prove learned use of history. | Medium semantic deficit, low evidence more taps alone solve it. **P3** after H1/H2, assess train-only context support/ablation and within-level confusion; branch only for measured distinct history deficit, identical scored samples, no added lookahead. Do not repeat dilation sweep. |
| H4 Supervision / loss / renderer alignment | N1 mixed+200 loses FX in every RMS stratum; N2 loses every gain stratum. Acoustic error improves while actual tactile fidelity collapses. Earlier absent-role denominator grossly over-weighted nuisance vs quiet gradients; symmetric correction helped but conflict remains. Privileged generic exact observer loss improved proxy yet strict489/802 unchanged, quiet+7, energy worsened. Actual route hinge: thump .64 energy with zero loss, speech23 unwanted blocks with zero loss. Local envelope has zero gradient at exact silence and floor weakens some genuinely quiet effects. | High mismatch, unknown best objective. **P1/P2** use current curves and role-conditioned losses, actual scale/quiet/transient cohorts. One materially distinct literature-backed per-grip scale-sensitive waveform/envelope/transient and replay hypothesis only if mechanism is evidenced and discriminable vs prior failed losses. Fixed parent/bank/architecture/deck/seed/budget, actual renderer comparison, no arbitrary boosts/thresholds/weight searches. |
| H5 Representation / capacity | Privileged signed q99 achieved194/198 physical,33/37 quiet vs learned37/198,3/37: nontrivial capacity. Learned widened mask never exercised extra range; wider range did not improve quiet. Comparable baseline vs multiscale 200-update trial favored simpler overall. Restricted oracle panels cannot establish sufficiency for real mixed DnR. | High that deficit is not proven range/capacity alone. **P3** retain selected LiteCASS-inspired causal stereo U-Net. Only test justified capacity/context increment after H1/H2/H4 learning curves, matched data/compute, actual renderer and latency cost; no automatic width branch. |
| H6 Optimization / competing objectives | Strict per-case monotonic Adam rejected56/56; projection/branch-only probes no robust joint benefit. Ordinary Adam verified gradients and state, but role-specific nonmonotonic performance. No universal gradient ratio or optimizer proven. | High prior strict optimizer strategy failed; medium conflict hypothesis. **P2** record gradients, loss/exposure and joint checkpoint vectors, distinguish overfit/underfit and replay stability. New optimizer/replay needs distinct diagnosis and matched Adam control. No per-update monotonic gate. |
| H7 Curriculum vs ordinary | Preferred isolated→comparable overlap→official DnR→static stereo→quiet overlap→moving→consolidation; earlier narrow overlap failed. Existing isolated experiments do not isolate curriculum order from data/exposure. | Unresolved, **P2 once isolated joint learning demonstrated**. Match parent/architecture/population/cumulative exposure/compute, progressive vs ordinary order; compare learning efficiency, independent joint quality, quiet and retained earlier capabilities. Keep acceptance-based progression and production readouts. |
| H8 Evaluation / statistical validity | Frozen actual renderer and independent family closure audited; historical cascade evaluator corrected. First dev only8 speech/10 positive music conservative clusters, mainly FSD physical; repeated panel tuning risks strategy overfit. VCTK34/35 and music33/36 positive reference clusters plus independent FX extensions frozen but no candidate score. Official DnR26/630 files, zero complete frozen scenes. | High known limitation. **P1 parallel** exact panel/invalid/unavailable/false outputs, paired family-cluster uncertainty, source/corpus distributions. Select ONE candidate before fresh confirmation; no best-per-cohort or modifying inconvenient examples. Keep final sealed. Legitimate official acquisition/import still required; not a reason to block early legitimate learning. |

N3/runtime are distinct hypotheses. N3 96 proxy updates improved relative texture but produced byte-identical actual PCM; limited safe reachable controls, need diverse independently supported tactile target and renderer benefit, not arbitrary proxy fitting. Actual causal N1/N2 parity established; co-loaded 5ms service unreliable (available median 4.25ms, P95 10.1ms, .911x). Dedicated-paced measurement and justified deployment optimization before architecture feasibility conclusions.

## Active continuation decision recorded after +400/+200, before next evaluations

This is continuation of already-running 1440-update N1 mixed and 800-update N2 balanced experiments, **not** retrospective preregistration of observed checkpoints. No restart or mid-run manipulation.

- **N1:** mixed +600 (Adam1520) next unchanged actual frozen renderer. H1 predicts further useful exposure improves joint vector, H4/H6 predict conflict despite loss decrease. Preserve exact +200/+400 and retention parent; inspect physical/quiet/onset/direction, nuisance, false/invalid, actual exposure/loss and cohort uncertainty. Simultaneous practical gains vs +400 and narrowing gap to retention parent support continuing; persistent physical regression means no POC advancement, diagnose measured mechanism and compare control before branching. A single noisy plateau is not convergence.
- **N2:** balanced +400 (Adam600) next unchanged actual renderer. H2 predicts achieved common-support exposure should improve joint performance without sacrificing quiet tails; +200 contradicts level correction as sufficient. If collapsed, no decisive H2 rejection until actual matched ordinary mixed control (same Adam200, bank, architecture, seed, loss, budget, dev) runs. Balanced vs ordinary distinguishes sampling effect; original smaller bank comparisons descriptive only. If both fail, H4/H6 rises. If balanced improves joint vector vs control, quantify benefit and uncertainty on independent confirmation, not immediate graduation.

## Required concise prospective record for every new major branch

Before observing outcomes record: (1) question/H-ID; (2) falsifiable mechanism; (3) supporting evidence and actual relevant primary literature; (4) competing hypotheses; (5) measurable prediction; (6) experimental design/fixed panels; (7) controlled variables, exposure/compute/seeds and strongest comparator; (8) support/contradiction/inconclusive criteria with practical metric resolution and independent family-cluster support/uncertainty preregistered; (9) subsequent action for each outcome. Independent reviewer challenges distinct mechanism, discriminability, independence, adequate budget/controls and duplication of prior negatives. Append reviewer findings and actual results after execution. Exploratory diagnostics generate hypotheses; confirm important effects with preselected single checkpoint, fresh panel and seed variation where feasible. Keep production checks unchanged; no selective metrics or retroactive passes. Recordkeeping must not replace actual training.

### H2 prospective matched N2 control (registered design, not launched)
The ordinary mixed-control arm was designed and validate-only checked before
balanced results. The following decision protocol is recorded after balanced
+200 but before the new control outcome; it does not revise the balanced score.

1. **Question:** did measured common-support sampling improve N2 joint learning
   relative to ordinary exposure, or did both converge to compromised suppression?
2. **Hypothesis:** source-level native intensity/activity imbalance contributes
   to a shortcut; half common-support/half unconditional with retained tails
   should improve joint effect/quiet retention and music rejection vs ordinary.
3. **Evidence:** actual QA common support and measured sampling gap; the first
   balanced interval failed despite that correction. [Primary literature and
   applicability limits](NEURAL_RESEARCH_LITERATURE.md).
4. **Competing:** insufficient convergence/exposure, local temporal semantics,
   stereo/corpus confounds, scale-sensitive supervision/renderer nonlinearity.
5. **Prediction:** ordinary vs balanced show a measurable difference in paired
   family retention, quiet and nuisance outcomes if sampler is influential.
   If neither learns jointly, a narrower level-only explanation is inadequate.
6. **Design:** await existing balanced +400 without interrupting; original
   verified zero-local Adam200 baseline, same eight source indices (documented
   metadata-only recovery), frozen actual renderer and panel, two-sampling-arm
   balance versus ordinary mixed recording/family deck. Compare matched +200
   and +400, keep current nominal800 design and continue further only along
   a justified learning curve. No isolated-stage production threshold change.
7. **Controls:** same model/optimizer state, seed, loss, gain/mastering policy,
   cadence, bank, roles and renderer. The schedule/source exposure is the
   investigated variable; report actual original IDs/components, duration,
   corpus/encoded-stereo and native/post-gain/occupancy exposure, actual elapsed
   compute. Nominal steps alone are not equivalent recording exposure.
8. **Support/contradiction/inconclusive:** joint family-level physical and quiet
   plus nuisance improvement with no material earlier/false/timing regression,
   paired cluster uncertainty and pooled cross-check; require more than
   one best metric, no 5ms pseudoreplication. In this exploratory reused
   panel, insufficient nuisance clusters or confidence intervals spanning
   no benefit do not establish superiority, even if a pooled measure improves.
   Preselect one candidate before fresh independent larger confirmation.
9. **Decision:** joint balanced advantage justifies extending and confirming
   sampling; similar joint failure challenges H2 as sufficient and prioritizes
   H3/H4 evidence, not new level or optimizer sweeps. One arm's signal of
   incomplete convergence may justify a further matched interval. No final POC
   advancement without independent confirmation and representative DnR.

Reviewer explicitly warned that N2 waveform errors near the neutral .25
baseline are consistent with broad attenuation but do not establish a uniform
mask, and stereo/corpus confounds are observed distributions, not causal proof.
