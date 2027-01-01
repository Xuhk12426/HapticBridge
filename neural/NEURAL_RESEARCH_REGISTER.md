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

## N2 balanced +400 decision and preregistered ordinary-control protocol

**Observed after the above continuation decision:** exact balanced +400/Adam600 a6178b3832b20c6a2db53b9171804173de2724842971a6c5aaa32e6c9843c6f5: strict23/2713, quiet11/1196, onset115/271, pooled music35.889dB / family median9.862dB, unwanted795, FX waveform .2088 / music .1954. Vs +200 the paired family macro improvements are small (strict +.00640, exploratory95% CI [.00216,.01150]; quiet+.00599 [.00114,.01210]), onset+.097 [−.009,.206], music family median−2.887dB [−9.20,+10.88]. Against original Adam200 baseline the deficits are large: physical−.5943 [−.7111,−.4748], quiet−.6791 [−.7985,−.5513], onset−.3763 [−.4913,−.2614]; music family median+9.756dB [4.26,26.23]. Only10 positive nuisance clusters, exploratory CI. Balanced shared post-gain median FX/music−36.81/−36.01dBFS; 128/129 of 200 shared draws matched, FX 301 originals/269 components incl46 quiet-tail originals, music69/20. Average training spectral .242→.201 and waveform .240→.197 from first to second 200 updates: not converged, but joint output extremely weak. This is not proof the architecture or eventual balanced run cannot work.

**Independent review decision:** at next safe archived checkpoint preserve balanced model/Adam/RNG/history and pause to obtain the planned control; do not discard active progress. The originally defined 800-update budgets remain intact. Control +200/+400 are the next matched observations; extend both only if the measured comparative trajectory warrants it. A matched control has greater information value than another unconditional 400 balanced updates at present. No stage advance or production.

### C1 — ordinary mixed-deck control for H2 (plan existed before balanced results)

1. **Question:** does the shared natural level/occupancy exposure correction improve *joint* learning compared with ordinary expanded recording/family sampling?
2. **Hypothesis:** covariate overlap reduces source-label shortcuts and excessive suppression of legitimate effects; the ordinary deck may retain better quiet coverage but worse nuisance rejection.
3. **Evidence:** actual original-bank level/occupancy imbalance, expanded QA (1,023 source intervals,8,184 windows), original gain sensitivity; balanced source exposure correction measured, but joint +200/+400 outputs remain extremely weak. The initial matched ordinary control configuration was defined and validated before balanced outcomes. This written continuation/margins decision is made after those outcomes, before control results.
4. **Competitors:** general semantic discrimination or insufficient history, flawed scale-sensitive supervision/renderer alignment, competing-objective optimization and insufficient effective exposure/convergence; these may affect both designs, not only level-matching.
5. **Prediction:** balanced arm should have better achieved natural/post-gain overlap, and show a better physical/quiet-and-music family-level joint trajectory than ordinary control; a tradeoff or pooled-only music improvement is not joint methodological benefit.
6. **Design:** fresh ordinary mixed-control from exact zero-local N2 Adam200 baseline, not from the collapsed balanced checkpoint. Same immutable restored metadata-equivalent 9.124h bank, same frozen dev, exact renderer; same training/development schedules and seed, original ordinary family/recording deck with no shared-strata selection. Compare actual +200 and +400, preserve nominal 800 budget each. Record wall compute/updates and family-cluster results separately. No new data, post-gain amplification or panel replacement.
7. **Controls:** identical architecture, original loss/Adam/LR and RNG parent, source population and split, causal geometry, gain policy, evaluation metrics and runtime; only sampler/placement-candidate choice differs. Since exposure identities necessarily differ by design, report actual distinct originals/components, crop durations, activity, native and post-gain levels, corpus/concentration, tail support, matched-stratum rates and compute. Old original-bank arm and actual Adam200 1089/688 baseline are relevant prior diagnostics/anchors, not equivalent matched controls.
8. **Criteria:** paired source-family macro physical/quiet and nuisance median, onset/direction when supported, output energy/intensity, unwanted/invalid and pooled as secondary. Require coherent simultaneous benefit relative to comparator/parent with meaningful independent cluster uncertainty (paired interval, cohort distribution); no tiny percentage threshold invented. If balanced gains nuisance but sacrifices physical/quiet, it does not support joint improvement. If both retain severe collapse, evidence against level correction as sufficient and for H4/H6/other competitors. If one arm's achieved exposure/compute advantage is confounded or uncertainty includes no benefit, unresolved; do not declare convergence or architectural inferiority. Never infer superiority from these exploratory original dev results alone; later freeze one candidate for genuinely independent confirmation.
9. **Decision:** choose a later continuation only on observed comparative joint curves and justified effective exposure; preserve both checkpoints. If both collapse, diagnose role-gradient and scale-sensitive supervision mechanism using actual renderer evidence before one distinct matched objective/replay experiment. If balanced or ordinary shows simultaneous practical recovery, extend that promising hypothesis with appropriately matched further exposure and independent confirmation; no combining specialists; no automatic stage advance.

**Review boundary:** register and exact current controls reviewed independently; actual control not yet launched here. Launch only after safe balanced checkpoint preservation and root verification of migrated immutable source/QA/renderer/parent hashes. Continue unrelated N1/N3/DnR/runtime work.

## Conditional H3 protocol — historical-tap allocation (not launched)

**New exploratory observation:** N1 mixed +600/Adam1520, exact checkpoint SHA 7ce06118068e22f3bd7915ce4e7726eeb888293889193ae1a574a42f99b1dcd4, 735/2713 physical and 204/1196 quiet, speech pooled 2.849/family median 10.006dB. Physical retention recovers further vs +400, speech falls; still a tradeoff relative to the original +200 retention parent. Existing +800 next, not automatic continuation to1440 or a justification to launch an architecture branch. Preserve all checkpoints.

**Condition before any branch:** if +800 still shows conflict, first investigate whether history beyond existing 4 taps is actually available and informative. Current real generator may place silence/padding before source onset despite its nominal context. Measure train-only source-specific history occupancy and use independent families *within training-only* for a low-cost matched short-vs-long semantic discrimination probe. No held-out labels, model selection or actual scores from this probe; it can establish plausibility, not final capability. Prefer no H3 branch if joint learning is recovering or there is no material history/information support. Negative small probe is inconclusive, not architectural disproof.

1. **Question/mechanism:** at unchanged temporal-kernel width and parameter count, can reallocating two existing past taps supply useful speech-vs-physical semantic context, improving joint tactile quality over a short-tap control?
2. **Evidence and competitors:** prior D1/D16 residual-branch 96-update trial on 8 source families found no wider-spacing benefit; recent broader data still trades retention for rejection. Historical feature opportunity vs current-level shortcuts, supervision, exposure, and conflicting gradients are plausible alternatives. This specifically tests *tap allocation*, not all long-context models, and must not simply repeat the earlier extra-branch trial.
3. **Prediction/design:** matched [0,1,2,3,4] vs [0,1,2,8,32] *past* frame offsets, same causal frequency U-Net and WOLA. Existing (5,3) temporal kernel chronological slices index0=t−4/index1=t−3/index4=current; exactly zero the two relocated slices **and their Adam first/second moments in both arms**, preserve remaining weights/bias/counters/RNG. Verify identical initial outputs/state semantics post-zero and report the unmodified strong parent output to disclose lost short-tap capability. One source/deck/geometry/seed/optimizer/loss/budget, matched broad independent family exposure and frozen renderer, paired evaluations; predeclare budget/cadence from current learning rate and convergence evidence before execution.
4. **Controls:** same sparse causal gather/convolution implementation in both arms; verify equal trainable parameter count and arithmetic, actual compute/memory not assumed equal. 32 history hops≈85.3ms vs4≈10.7ms, no added future WOLA requirement (511 samples); true persistent state, causal chunk/flush parity and actual paced deadline/allocations. Confirm gradients through relocated taps, bounded cache.
5. **Mechanism check:** real train-only exact scored/current samples, true historical prefix vs unrelated same-level/occupancy prefix, preserve recent frames and boundary handling. Short head must be invariant beyond its receptive field. Long-head sensitivity alone is not evidence: useful history should improve correct source discrimination and actual renderer outcomes with true prefix, not merely react to arbitrary historical discontinuities. Keep these diagnostic comparisons separate from frozen evaluation; no training on altered inference fixtures.
6. **Support/rejection/inconclusive:** only simultaneous practical family-cluster physical/quiet retention and nuisance benefit vs matched short control and movement toward parent capability, no material onset/spatial/false/latency regression, plus true-prefix advantage, supports tap reallocation. Neither unchanged parameter count nor reduced loss proves it. If short control matches/exceeds quality, or long arm has no specifically useful-history advantage, retain shorter model; if both fail, exposure insufficient, baseline zeroing destroys learnability, compute diverges, or confidence/coverage inadequate, mechanism unresolved rather than architecture rejected. Preserve all results, compare strong unmodified parent, independently confirm one selected candidate. No launch before +800 and independent review of actual probe/control design, and no production threshold changes.

**Execution 10:12 PT:** balanced N2 paused after exact durable local450 /
Adam650 checkpoint (400 evaluated, 450 not evaluated). Actual command exited
130 on deliberate interrupt; verified current bytes unchanged and all original
history/optimizer/RNG persisted. Ordinary C1 control launched independently from
the exact original Adam200, not from balanced. Actual validate-only PASS,
initial real-source WOLA parity 0 and legal PCM, frozen panel SHA unchanged,
configuration differs exactly design/candidate geometries/selection schema.
Control nominal800 and evaluation cadence200, compare +200/+400; do not claim
result or new updates until measured. N1 remains active through +800 before
conditional history-probe decision. No production, no gate changes.

**10:21 PT conditional H3 diagnostic frozen before +800 renderer results.**
Independent method and source review approved metadata-only plan freeze after
donor-dependence correction: identical current evidence, two distinct unrelated
donor assignments on retained dual-supported groups (descriptive, not false
independent CI), primary paired family bootstrap; raw and exact full/scored
mixture/target/generator metadata hashes. Fixed train-only conservative group
census speech85, effects719; preselected64 each, 42 fit/22 probe each, no mixed
role group. Actual plan digest 9d875e17b6a4b17648293e47c53cb6b29e8bad41e3e39126cab08a6595ba424c;
no audio decoded or classifier fitted. Source and 4 numerical/metadata tests:
[H3 train history protocol](research/prototype/H3_TRAIN_HISTORY_PROTOCOL.md).
Execution only if actual +800 evidence warrants it. A positive information
probe is not evidence of actual tactile improvement or a phase pass.

**10:24 PT H3 condition observed, independent GO for probe:** N1 actual +800 / Adam1720
cc7751be8baad7819ddafb7563bd27300c7dbd2b9b339cd474b67b025395cc5e.
Pooled strict754/2713 and quiet214/1196 vs +600735/204, but family macro
physical .218→.141 (paired Δ−.0767, exploratory95% CI−.148 to−.014),
quiet .183→.137 (−.0461, CI−.113 to+.010), onset181→159/271,
speech pooled2.849→3.130dB but family median10.006→5.434dB (only8 groups),
FX wave relative .170→.125. Parent physical macro .438, quiet .361,
family dialogue median6.247; continuing has not yielded joint benefit.
507 speech /584 effects /49 music original recording keys new vs parent.
No hard convergence/architecture verdict; sufficient to prioritize the
prospectively defined information probe over automatic further identical updates.
Exact +800 archived, deliberate command interrupt exit130, actual current SHA
unchanged. Execute only previously frozen metadata plan (digest 9d875e17…),
not a new learned architecture; fixed logistic diagnostic train-only, causal
short/long evidence and role-blind controls. Preserve N2 matched control
separately. Independent reviewer GO, no stage or production advance.

**10:25 PT H3 actual train-only information diagnostic (frozen before outcome):**
128 verified actual originals/64 families each, no generation failures. Full
real older history present on speech16,636/17,425 active frames (95.5%) and
effects13,828/14,639 (94.5%); older silence only100/98. Fit42 families each,
matched probe21 FX/22 speech, 414 frames each, all mono matched. Fixed logistic
short .7414 vs long .7750 family-balanced accuracy; +.03361, paired CI
[.00077,.06947], **below** frozen fit-only practical resolution .07507. Level
control .4821; long summaries +.0079 CI crosses0. Same-subset true vs unrelated
+14.69/+16.59pp descriptive, target/donor graph one connected component, no
incorrect independent CI. Corpus omission sensitivity not held-corpus transfer;
excluding FSD reduces FX to5 groups, no useful precision. Excluding British
speech reduces DX to12, delta+.018 CI crosses0. Source-level historical
information may exist, but formal prereg criterion inconclusive, no tap
reallocation or rerun/tuning. This is not evidence of better haptic output.
[Sanitized result](research/prototype/H3_TRAIN_HISTORY_ACTUAL_DIAGNOSTIC.json).
Independent reviewer recommends next H4/H6 question: actual existing checkpoint
output role-amplitude/projection and renderer diagnostic on unused independent
train-only groups (no training), discriminate class-neutral shrink from
correct semantic role but intensity/timing corruption; preregister before run.

**10:26 PT maintainer N3 supervision clarification:** audio-only runtime,
separated physical N2 audio → original gated multiscale causal residual TCN →
deterministic spatial renderer, independent L/R and texture/intensity/timing/
quiet/latency. X-Capture serves supplementary, relative contact-excitation/
timing objectives only; excitation is not resulting vibration, sensation or
controller target. Tactile images are static contact deformation, never
deployed inputs; optional train-only auxiliaries only if independently shown
useful. Preserve dataset-specific quantities/units/sampling/sync/calibration/
uncertainty and objectives; no target-derived input normalization, no arbitrary
gain, no conflating pressure/force/acceleration/authored/preferences. Use
independent object, mechanism, session, material/equipment/dataset partitions
where possible. Compare deterministic renderer vs X-Capture-only experimental
arm vs synchronized vibration/acceleration vs complementary supervision and
source ablations with matched architecture/compute/evaluation **only after
valid target/actual renderer reachability**. Initially clean physical input;
imperfect N1/N2 outputs/joint fine-tuning only after independent enhancement
potential. Seek vibration/acceleration, sustained texture, engine/friction,
authored/perception supervision with legitimate training/distribution rights.
X-Capture alone or lower proxy loss is insufficient. N3 remains separately
unqualified; continue legitimate scoped acquisition and actual experiments
without treating missing full supervision as a reason to stop all research.

**H4/H6 prospective mechanism diagnostic (frozen 10:38 PT):** compare the
three saved N1 heads (retention parent, mixed +200 and mixed +800) on the
same 42 TRAIN-only original recordings, 21 disjoint conservative groups
per role. H3 original/group overlap excluded before selection; no held-out
or new optimization. Fixed signed projection separates scalar gain from
orthogonal distortion, actual renderer outputs and unchanged pass/zero
anchors remain primary; scalar-resynthesized signal is explicitly an
analytical, noncausal comparator, not a candidate model. Input-only shared
level/occupancy/channel strata and family-level uncertainty report missing
support. A fresh independent reviewer verified the exact reconstructed
source after the cloud reset and the frozen plan (SHA256
e7a96b39737e183c9974556787ed9492f8e5417dbd926fbf924cf0e541d574f6);
four lightweight mechanism/selection tests passed. Model inference has
not yet run. [Protocol](research/prototype/H4H6_N1_RESIDUAL_MECHANISM_PROTOCOL.md).

**H4/H6 actual result and independent review:** 42/42 verified train-only
originals, 8,004 5ms hops; 5,025 active, 3,556 matched common-support hops
(1,778/role, 18 FX/19 DX groups). Input RMS matched .007116/.006992.
Actual matched signed FX/DX gains: parent .655/.376, mixed+200 .671/.442,
mixed+800 .718/.521; role gap narrows .278→.229→.196. This is partial
role discrimination, not pure global attenuation. Quiet FX retains roughly
.51/.48/.52 input energy. Actual renderer strict 322/497→10/497→214/497,
quiet 13/158→1/158→7/158, onset 52/64→42/64→36/64 while waveform error
.165→.147→.112. The exact scalar analytical comparator strict 320→0→101
and quiet 7→0→6; it can also overstate speech rejection (noncausal pooled
18.28/18.93/20.99dB vs real8.35/16.43/5.86dB). Both broad intensity loss
and spectral/temporal departures contribute; no classifier-only or blanket
amplification solution follows. Paired +800 vs parent strict family delta
−.166 CI[−.354,−.026], onset−.194 CI[−.359,−.066]. No held-out qualification
or causal optimizer proof. [Actual aggregate](research/prototype/H4H6_TRAIN_RESIDUAL_ACTUAL_DIAGNOSTIC.json).
Next justified H4 hypothesis: one task-specific tactile preservation
auxiliary, preserve full complex source supervision/role rejection, verify
actual renderer relevance and gradient behavior before a matched optimizer
experiment; no threshold shift, no new architecture search.

**N2 matched control +200:** exact original ordinary control local200/Adam400,
actual frozen renderer strict14/2713 quiet8/1196 onset134/271, pooled music
attenuation18.423dB, independent family median11.129dB. Balanced +200
strict4/2713 quiet0/1196, pooled15.923dB, family12.749dB. Both severe
physical collapse; matched +400 required before conclusion. Actual
paired physical family .60189→.00427 (−.5976 CI[−.714,−.478]), quiet
.68510→.00322, nuisance median +11.02dB, onset−.2943.
[Paired control](research/prototype/N2_MIXED_CONTROL_ACTUAL_EVAL200_PAIRED.json).

**10:42 maintainer LiteCASS adaptation clarification:** optimize for tactile
fidelity, not listening-quality nuisance stems; preserve fullband signed
complex stereo/source supervision, quiet/intensity/transients/timing/dynamic
spatial evidence. Smaller windows, efficient cached history independent of
lookahead, and capacity changes only by evidence. Historical matched signed
window trial 512/128,1024/256,2048/512 (171,120 params, 100 updates,
12 train/9 dev) tactile retention .867/.667/.5, acoustic error .191/.296/.245,
leakage .354/.464/.477, offline 186/225/223ms per audio-second; none passes.
256 is untested, no immediate window sweep. Tiny 21K vs171K models at400
updates did not establish a capacity limit or sufficiency; current N1+N2
164,172 and N3 10,918 are reduced scale, not the ~1M target. Keep starting
450K/500K/30K flexible; ~2M only when controlled quality and measured runtime
justify. Causal fullband signed phase and joint stereo remain; existing
history probe inconclusive for tap change, not evidence against history
in general. Separate objective quality from acoustic benchmark and from
offline throughput, future lookahead, reconstruction, streaming latency,
jitter and hardware. Prior co-loaded compiled T1/T2 parity ≤7.45e−8 but
median4.253/P95 10.105/P99 17.204ms; 188/563 >5ms, no admitted neural
selection; isolated exact trained runtime benchmark needed before optimizing
a measured bottleneck. No production/laptop/model activation.

**N3 X-Capture raw native renderer actual:** 23/24 train objects produced
digital reference output, 298/24,000 total hops, 235/6,423 native quiet
input hops with output. 3/6/9 MAD relative hammer support 1290/554/362
hops, overlap actual output 93/63/47; ambiguous first-contact-to-output
outliers up to104 hops. No normalized mic or gain shifts, mono duplicated
joint stereo, all24 including silent, no sealed dev used. Contact excitation
is not perceived vibration, no precise force/latency or grip claim.
[Actual aggregate](research/prototype/n3_cross_source/XCAPTURE_NATIVE_RENDERER_ACTUAL.json).
LARCO paired lab cycle: contact pickup, not airborne, weak 1s relative
acceleration correlations; no exact timing or calibrated controller response.

**10:58 PT H4 actual training-only preflight:** 18 isolated source draws
(eight actual fixed deck attempts, 8 FX original groups, 8 DX originals/5
conservative groups, 2 MX) plus six separately frozen diagnostics.
Original loss retains all terms; 14/14 trainable tensors receive auxiliary
gradient. Coefficient .48520151474070805 fixed before validation (scaled
role median gradient ratios .250 FX/.24036 MX/.24315 DX, scaled full-update
ratio of medians .23925, max individual case .38379, update .28185).
Actual unchanged renderer FX identity 245/245 strict,57/57 quiet,19/19
onsets; attenuation 2/245,1/57 and auxiliary .10293; quiet-only attenuation
182/245,3/57 and auxiliary .19306; delay 5ms 50/245,18/57,15/19 and
auxiliary .58871. Either grip attenuation 0/245,0/57 with changed-grip
error only. Orthogonal distortion 169/245,41/57 with small .00257 loss;
brightness 191/245 despite .000328 loss. Thus auxiliary is not a complete
renderer surrogate; preserves original full complex/wave supervision.
DX leakage 0/.25/.5/1 yields 0/195/385/555 unwanted digital blocks and
auxiliary 0/.0625/.25/1. MX remains retained by N1. Zero prediction has zero
aux gradient but positive original waveform recovery gradient for all ten
nonzero clean targets (.04183–3.7338). Mixed four diagnostics have sparse
actual support (two positive cases); two targeted attack clips one active,
one silent. Mixed gradients up to48.96 excluded Phase1 calibration, require
separate audit before mixed curriculum. No optimizer updates in preflight.
Independent reviewer GO for exact Adam920 matched control/candidate 200
interim each, fixed equal 400 only if justified after paired review.
Both actual arms launched; [preflight](research/prototype/N1_TACTILE_ENVELOPE_ACTUAL_PREFLIGHT.json).

**10:58 PT N2 final matched +400:** ordinary strict19/2713 quiet8/1196
onsets129/271 vs balanced23/2713,11/1196,115/271; baseline1089/688.
Pooled music attenuation 9.387 vs35.889dB but positive family median
10.092 vs9.862dB. Paired strict change ordinary→balanced −.001915
CI[−.00939,.00380], quiet−.002817 CI[−.01122,.00382], onset−.07023
CI[−.15099,−.00126], nuisance−.230dB CI[−4.049,+13.872]. Ordinary +200
to400 strict/quiet family changes inconclusive. Both severely degrade
physical effects; actual level distribution corrected but exposure also
changed (ordinary358 originals/326 components/103 quiet-tail draws versus
balanced301/269/51). No proof of broad level-balancing failure or
convergence. Both stopped with exact verified optimizer state. Next N2
only if H4 joint evidence supports an independently calibrated N2-specific
auxiliary; otherwise localized semantic hypothesis before repeating the
same failed experiment. [Actual matched report](research/prototype/N2_SHARED_LEVEL_MATCHED400_RESULT.md).

**10:59 PT N3 same-source restored bridge identity:** original historical
NeuralN3Lab exact hash unavailable; two same-source SDK builds produced
different bridge identity. Separately pinned rebuilt bridge plus recovered
exact historical Core, verified unique runtime dependency and byte-exact
continuous full PCM identity across all24 native X-Capture train clips
(1000×128 observations), before any perturbation. This is behavioral
parity for this panel, not historical binary equivalence. Independent
review GO for one fixed reciprocal Low/Body ±log(1.05) causal ordinary
joint-route perturbation contrast, explicitly identity-receipt-gated.
No new N3 model or tactile target claim.
[Identity result](research/prototype/n3_cross_source/XCAPTURE_REBUILT_IDENTITY_ACTUAL.json)
and [protocol](research/prototype/n3_cross_source/XCAPTURE_CAUSAL_REACHABILITY_PLAN.md).

**Sony-inspired research clarification and review:** no multi-technique
sweep. Current envelope hypothesis remains first, then one source-conditioned
localized semantic probe and auxiliary classification/SupCon only if
actual family-separated positive/negative support exists; small gradient
accumulated microbatches do not magically supply contrastive negatives.
Mixed labels not mutually exclusive, don't erase within-FX diversity.
Training-only auxiliary, original runtime unchanged. N3 unpaired audio-only
representation hypothesis conditional on legitimate paired outcome
supervision; no gain-head training on unpaired pseudo-targets, no waveform
decoder from lossy evidence, preserve native intensity and stereo. All three
Sony grants reviewed: disclosure is not validated performance, potentially
relevant granted claims flagged for attorney review before commercialization.
[Semantic and patent report](research/prototype/SONY_SEMANTIC_SUPERVISION_RESEARCH.md),
[N3 literature/rights report](research/N3_SONY_AUXILIARY_AUDIO_RESEARCH.md).

New HAVdb complementary lab measurement lead with shared-clock airborne mic
and acceleration (CC BY 4.0 official metadata). Although server advertises
range support, actual official 22-byte ZIP64 tail request returned 403
after redirect; distinct 1,564-byte README request also 403, no alternate
official smaller dataset found. No bypass or full 20GB transfer. One
conditional minimal member calibration described, not acquired or waveform
verified. [Exact access evidence](research/prototype/n3_havdb/HAVDB_SELECTIVE_ACCESS.md).
No new authored paired commercial target established.

**11:24 PT recovery-only cadence correction** (not a research hypothesis
or an accepted training step): repeated cloud resets lost unpersisted
updates. After the second restoration both matched arms had durable local
100/Adam1020 exact state; old validators passed. Independent review approved
one line changing atomic checkpoint cadence from every50 to every25
successful updates; BUDGET400, evaluation cadence200, stop200, deck, model,
objective, coefficient, optimizer, roles and RNG unchanged. Old plan,
actual preflight and exact original checkpoint bytes preserved. New
binding updates only runner source hash and derived plan/preflight digest,
not earlier inference or evidence. Both migrated checkpoint configs update
only the runner source hash and preflight digest; back-map to original and
recursive exact model/Adam/RNG/history/evaluations equality verified after
atomic serialization. Discarded actual +101 clones (three original roles)
also match loss, aux, gradients, draw and mixture/target/metadata hashes,
model/Adam/RNG after one next update exactly in each arm. No new accepted
optimizer steps or dev evaluation; both migrated remain local100. Existing
validate-only passed for both, independent reviewer accepted recovery
migration; private receipt SHA
c65d14808491ceb2d931c39d59a4542e3e5892301dc7faec3b09316522633c89.
Durable newer snapshots must be uploaded every25; local atomic save by
itself does not survive executor loss. Prior +100 checkpoints retained
as recovery baseline; no scientific change or claim of +125 boundary
behavior until actually observed.

**11:38 PT H4 matched200 verdict and failure-triggered research:** identical
200 successful updates in both arms; actual independent dev strict
153 vs 136/2713, quiet 64 vs 64/1196, onset 155 vs 162/271.
Retention parent 1602/2713, 522/1196. Paired FX strict family delta
−.00149 CI[−.01082,+.00849]; quiet −.00331 CI[−.01970,+.00982];
onset +.00526 CI[−.00691,+.01716]. Positive speech family median
15.563 vs 15.824 dB but pooled 5.164 vs 5.095; music retention also
regresses. No joint improvement or meaningful basis for +400 in either
arm. Both exact evaluated optimizer states preserved.
[Matched result](research/prototype/N1_TACTILE_MATCHED200_RESULT.md).
Two initially unanchored independent research reviews converged on
a bounded frozen local feature role-information diagnostic before any
further optimization. Independent primary-source reassessment distinguishes
isolated identity from overlap, representation from output allocation,
and scale-sensitive tactile fidelity from acoustic proxies. In particular,
Petermann et al.'s actual activity-only auxiliary had lower average
SI-SDR than ordinary supervision (7.0 vs 7.4), while conditioning was
modestly better (7.8); it does not justify blindly adding semantics to
this task. No repetition of H3 raw history, signed-mask reachability,
or rejected per-step trust-region interventions. Prospective H5
protocol/code independently reviewed; execution pending fixes to
temporal support parity, cohort receipts and corpus confounding.
[Reassessment](research/prototype/ISOLATED_ROLE_FAILURE_REASSESSMENT.md).

**11:38 PT N3 actual bounded native contrast:** both reciprocal fixed
Low/Body ±log(1.05) policies affect 14/24000 native hops (14/298 active),
10/24 objects, no new activation. Low+/Body− passes descriptive
preservation on 7/10 changed objects; reciprocal 3/10 and loses four
quiet reference hops. Independent reproduction agrees. Stop this
fixed policy; no calibrated target/hardware or broad infeasibility
claim. [Result](research/prototype/n3_cross_source/XCAPTURE_CAUSAL_REACHABILITY_RESULT.md).
Independent fresh research prioritizes relative paired vibration evidence
from Cluster Haptic Texture Dataset (official author-hosted Apache-2.0
metadata, lab sliding contact, nonspatial machine-noise reference
channel), contingent on actual access, timing, and unchanged native
renderer reachability; no unverified controller target or model update.

**11:50 PT H5 prospective confound finding and N3 actual native reachability:**
all eight exact matched training indexes have groups DX85 FX719 MX20,
zero shared constituent corpus across roles, zero mixed-role groups.
Original proposed 48 DX/48 FX linear local frozen role probe could
perfectly predict collection identity; even historically actual DnR
speech crops cover 157 scenes, FX 15 scenes, zero shared. The independent
review rejected spending real decode/fit on an ambiguous semantic
diagnosis. This is a concrete data-design limitation and hypothesis,
not proof the model actually learned source corpus instead of semantics.
Selective original FSD50K speech candidate metadata screened against
exact original licenses/pinned per-record WAV identity, all known
heldout family groups and historical quarantine. A bounded paired
same-uploader and broader same-corpus diagnostic is under review;
evaluation must remain family-disjoint and weak-label/source-mic/session
confounds acknowledged. No test access, no optimizer update.

Cluster author-hosted paired nonmusic source reachable: five actual
development trials (wood twice, HDPE, steel, nylon), 25 exact pinned
members. Native unchanged reference plus continuous-observer identity
all 15/15 PCM exact, Core runtime confirmed actual TPA. Clean 1/2442
active (single 1-LSB outside movement), 0/2144 nominal contact; raw
main113/2442,92/2144 nominal; machine reference13/2442,13/2144 nominal.
No improvement or native usable clean target on this panel. Sensor
clock and microphone separation details constrain interpretation.
Independent reviewer reproduces summary; discontinue fixed native
approach and pursue materially distinct, legitimately paired
outcome/authored targets. [Actual source and result](research/prototype/n3_cluster/CLUSTER_NATIVE_RESULT.md).

**12:14 PT H5 actual conclusion:** 23 eligible original FSD sources x16
frames (368) plus one explicit clipping-quarantine row. All 24 exact
source shards and parity recovery preserved; zero model updates.
All-corpus same-collection matched142 frames, 11/11 uploader groups,
19/19 distinct executed null assignments. Paired matched62 frames, 5/5
groups, 19/19 null scored,17 unique assigned and14 unique matched-source
patterns. Broad nuisance-only .6515 vs candidate pre-output .6548 and
actual residual .5389; paired nuisance.55 vs candidate pre-output .6073
(below null .6473) and actual residual .6039. No preregistered >.10
mechanism lead, tiny fold supports and coarse continuous-level/session
confounds. Independent check exact raw/summary and shard hashes, all
group/null macro support. Stop H5 fixed panel; no architecture or
objective decision, no training success claim. [Actual report](research/prototype/H5_FSD_SAME_CORPUS_RESULT.md).
Next intervention if actual broader common support justifies it:
rights-reviewed FSD speech bank across eligible uploader families,
including multiple original utterances where available, diverse RMS/
activity/history and native channels; exact frozen new family
development extension separate from existing holdouts and exposed H5.
Prospective matched ordinary reconstruction comparison varying speech
corpus sampling only, same exact parent/Adam, original causal model,
FX/music replay and level/occupancy gates, meaningful actual exposure
and unchanged integrated qualification metrics. No optimizer-step
monotonic guards or new semantic head. N2 independent source-support
assessment proceeds separately, no protected music acquisition.
N3 De Pra verified CC BY4 official nine named WAV publisher MD5s, live
named file/record API/DOI/cloud browser HTTP500; zero payloads
acquired. Metadata supports a potentially distinct measured-haptic
display benchmark (only three materials, prepared stimulus level and
device-response dependence), not currently available as actual
supervision. [Access report](research/prototype/n3_cluster/DE_PRA_SOURCE_ACCESS.md).

**12:20 PT independent N2 role-domain review:** historical verified active
train music69 original/20 groups/14,022.5s, FX951 original/719 groups/
7,663.0s. Music60 stereo,68 compressed versus FX18 stereo,954/954 rows
WAV. Source collections completely role-confounded; prior +400 negative
level intervention doesn't isolate channel/format role cues. Official FSD
metadata phrase screen identifies only 11 prospective original
CC0 author-created phrase recordings across seven uploaders, no shared
FX uploader, zero newly acquired. No hard arbitrary training-count
requirement or claim these satisfy source rights/generalization. Proposal:
one predeclared role-blind common channel/format conditioning matched
ordinary comparison after actual source restoration and renderer
preflight, native data/reference unchanged, no gain boost or sweep.
[N2 source-domain review](research/prototype/N2_SOURCE_DOMAIN_REASSESSMENT.md).

**Fresh supplementary development source challenge:** all 42 eligible
FSD speech candidate uploader groups have prior exposure; loosening
hypothetical unacquired DnR-general training membership does not create
an untouched group. Keep expansion TRAIN only; designated validation can
monitor progress but not substitute fresh same-corpus qualification.
BSD35k-CS recent mixed-role source collection official metadata request
HTTP429, no bytes; no supported alternate publisher metadata found.
Official original Freesound downloads require OAuth2 credentials; no
authorized token or tested selective archive route. No mixed full archive,
no bypass, no new data claim or lowered family gate.

**12:43 PT first54 actual original speech acquisition:** 54 exact
publisher WAVs 8,438,438B/95.626145s;53 numeric eligible87.916190s,
12 uploader groups,5 existing FX crossover,27 prior exact train,
32 BY3/21 CC0,3538 quiet/8767 native10ms blocks; one clipping .84468%
above prospective .5% held. Independent raw+archive hashes, header/frame,
integer squared energy/RMS/clip calculations verified. Final private
recovery proof preserved. Cap2 network26–29.8s/pair vs cap4 actual
25.722s/4 on first benchmark; immediate archive, no HTTP429, unchanged
scope/QA. Actual results not source purity or representative qualification.
Remaining297 verified-metadata train-only scope ~637s estimated, six
already represented uploader groups, two count-dominant; acquisition
and independent broader-family metadata review proceed with exact
source rights and no protected external music.
[Result and next prospective data design](research/prototype/FSD_SPEECH_EXPANSION_RESULT.md).
Matched-budget replacement (rather than append) must preserve exact
control draw geometry, common master, FX/MX exposure and optimization,
source-family/active-duration/history/RMS support. Existing generator
RNG couples geometry to source duration: consider one narrow deterministic
paired schedule adapter, not architecture/loss changes. Unsupported
candidate windows fall back identically in both arms, record all
unmatched strata. No new optimizer until actual matched support,
candidate schedule and budget independently reviewed.

**12:50 PT paired DX replacement engineering utility:** deterministic
input-only isolated Phase1 replacement adapter, actual two controlled
nonmusical waveform fixture tests pass, independent source audit
confirmed exact ordinary control/non-DX, source geometry/gains/master,
and candidate metadata; corrected exact-additive-set and frozen replay
abort safeguards. Final exact source/test hashes and protocol recorded.
[Prospective utility](research/prototype/PAIRED_DX_REPLACEMENT_PROTOCOL.md).
No active runner integration, optimizer, actual source preflight,
production or qualitative claim. Actual matched support and equal-budget
schedule/runner review are prerequisite to any fitting.

**13:09 PT actual paired-control preflight:** 200/200 original draws
succeeded, 50 paired DX160 replacements (20.85% active-duration
contrast), judged insufficient for a strong intervention. Independent
source review verified a frozen DX290 training-only snapshot (709.981 s,
22 prior-known uploader groups). All 400 original control draws
materialized, with one prospective larger-bank match under identical
criteria. Separate runner passed six focused tests and independent
engineering review; actual support, Adam updates and renderer results
remain pending. No production gate or active model changes.

**13:15 PT:** acquisition complete: all 400 approved original speech
recordings hash-verified, 399 numerically eligible (812.2347 s), 22
previously known uploader groups, 9 with FX, 53 historical exact
receipts. The two dominant groups account for 76.2% of duration;
do not count recordings as independent speakers. Independent actual
archive and PCM QA passed. Frozen DX290 remains unchanged. The final
strict matching experiment provided only 60/400 replacements (15% of
draws; 29.015/236.15 active seconds, 12.29%). Independent review rejected
this diluted intervention, not the architecture or legitimate learning.
Ordinary expanded training from Adam920 now alternates old speech
with the new deck, retains exact original FX/music schedule and loss,
and uses the same designated renderer panel at 200 updates. Actual
20 optimizer updates completed (global940; 74.83 s); no new evaluation
or learning claim yet. Continue to 400 only by prospective joint
development/exposure review. No production or representative GO.

**13:27 PT:** DX290 ordinary +200 actual training and renderer
evaluation finished; independently verified all14 tensor updates,
Adam1120, 200/200 attempts, 100 supplemental draws/87 original
recordings/22 groups. FX strict109/2713 and quiet33/1196, versus
parent1602 and522. Speech pooled attenuation improved .246→7.487dB
but retained music attenuation worsened 1.708→9.365dB. Independent
family-cluster deterioration confirmed. Stop this registered run at
+200; no evidence to justify same +400. [Actual result and independent
analysis](research/prototype/N1_DX290_ORDINARY200_RESULT.md). Fresh
research on conflicting objectives/role discrimination required while
unaffected work proceeds; POC remains incomplete.

**13:33 PT independent N2 input conditioning test:** exact 16 native
vs channel-duplicate draws on 8 stereo actual FX; seeded result
236/1041 strict,5/108 quiet,48/98 onsets,0/500 direction,443 unsupported;
other channel also 0/500 direction. Independent aggregation verified.
Reject blanket mono replacement; no model fit, no inference about
causal domain shortcut. [Actual stereo fidelity preflight](research/prototype/N2_SOURCE_DOMAIN_REASSESSMENT.md).
N1 broad train-only conditional response diagnostic running separately
on a frozen 80-pair plan and three exact checkpoints.

**13:42 PT bulk stereo and N3 source review:** official Nox CC0 bulk
archive confirmed but both normal and supported alternate browser
transfer timed out without verified bytes. FoleySet original-ID
metadata verified, native sources not acquired (distributed mono
normalization and unresolved music). MPI-10 actual DOI metadata CC0,
paired tool/finger acceleration and acoustic contact recordings across
10 surfaces/3 tools; publisher HTTP403 explicit verification, no mirror,
zero data. [MPI-10 access and method](research/prototype/n3_cross_source/MPI10_SUPERVISION_ACCESS.md).
These are supplementary source-access findings, no inference about
model capacity and no new POC gate pass. Existing broad N1 conditional
run continues without interruption.

**13:55 PT actual conditional80:** all80 TRAIN paired source
counterfactuals materialized, 62 connected clusters, three exact
checkpoints. FX signed unconditional .7826→.6629, conditional
.7825→.6320 (retention parent→expanded), extra weak-effect conditional
loss at quarter dose. Actual full FX strict1547→395/2922, quiet346→78/1084.
Broad isolated shrink plus conditional cost, despite better speech
suppression. Independent actual reaggregation confirms. No fit or
advance. [Mechanism result and prospective learning experiment](research/prototype/N1_CONDITIONAL_TRANSFER80_RESULT.md).

**14:01 PT source-transfer prefit actual:** fixed12 aligned pairs,
8 FX/4 retained MX, balanced old/new DX, all successful; original
base forward and gradient parity exact, actual gradients through both
residual branches; fixed coefficient .24373, role/domain median
gradient ratios <=.25, no optimizer step. Actual renderer 8 positive
cases/5 quiet, actual overlap coverage disclosed. Bounded corrective
matched learning now justified, not Phase2 advancement.

**14:15 PT N3 NC actual acquisition:** SENS3 tapping all50 materials,
100 participant sessions, 300 original audio/accel/force ZIP-member
files exact CRC/SHA; material-level 40 train/5 validation/5 sealed.
Native PCM48k vs published44.1, explicit MAT no timestamps and original
raw/CSV/WAV match; shared clock/offset requires actual calibration
verification, do not arbitrarily align. Sound2Hap initial24 exact
120 files and expansion32 further TRAIN originals acquired, noncommercial
lineage only; [sanitized initial cohort](research/prototype/n3_cross_source/noncommercial/SOUND2HAP_NC_INITIAL24_SANITIZED.json).
Preference disagreement and normalized algorithmic output constrain
supervision. No NC fit yet. [Unpaired descriptor plan](research/prototype/n3_cross_source/N3_UNPAIRED_DESCRIPTOR_PROTOCOL.md)
uses 250 legitimate commercially-compatible TRAIN originals, 241
groups, exact native renderer observations; extraction active, temporary
training-only head, no enhancement claim. Original N1 matched
source-transfer control continues in parallel.
