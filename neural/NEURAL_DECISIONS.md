# Neural research major decisions

This log applies to branch dev/3.0.0-neural-research independently of ongoing Alpha 1 stock-game work. Append dated decisions and evidence; never amend earlier experimental verdict silently.

## N-000 — 2026-12-30: preserve and retire obsolete active implementation
- Issue: historical direct tactile/mask learners, teacher experiments, local launcher and ONNX runtime are unqualified and obsolete.
- Alternatives: leave active old scripts; destructive deletion; exact immutable source recovery plus active-tree retirement. Chose the last.
- Evidence: [legacy findings](NEURAL_LEGACY_FINDINGS.md), [path-level hashes](NEURAL_LEGACY_INVENTORY.json), historical local checkpoint de5f505 and parent-verified remote equivalent 87e253f. Build/product source grep found no production project reference to retired HapticBridge.Neural; its only consumer was NeuralLab. Exact raw/reference bridge and Fake mask regression preserve independent validation and shared code remains untouched.
- Assumptions/uncertainties: external prior cloud checkpoints may be unavailable after resets; no claim of retention beyond verified tracked evidence and untouched existing files. Actual changed replay build/parity pending parent resource window.
- Tradeoff/impact: remove unsupported active training and model installation entry points, preserve deterministic behavior by leaving Core and providers intact; old results remain reproducible from archive if authorized original data available. Retain legacy evidence and raw audit utilities even though they are not proof of efficacy.
- Tests/rollback: inventory before removal, blob + SHA verification, static dependency checks; actual Core-only replay and deterministic product regressions before Stage 0 gate; revert isolated changes or restore only inventoried archive source. Independent review required. **Status: partial — cleanup prepared, not qualified.**

## N-001 — 2026-12-30: ordered new research scope and hard data gate
- Issue: original prompt requires DnR v3 with a three-network preferred hypothesis; official DnR is mono and not inherently per-scene music-rights-cleared; network 3 reference supervision may be NC/proprietary; old latency/storage constraints and shipping route differ from research.
- Alternatives: silently substitute previous homemade corpus or DnR variant, assume label/license is sufficient, adopt architecture as predetermined, or research exact eligibility and compare hypotheses in strict order. Chose strict original gate and explicit correction.
- Evidence: original user attachment [NEURAL_MASTER_PROMPT.md](NEURAL_MASTER_PROMPT.md), independent root-led review [corrections](NEURAL_MASTER_PROMPT_CORRECTIONS.md). Original source references: https://github.com/kwatcharasupat/divide-and-remaster-v3 and https://arxiv.org/abs/2407.07275 ; https://huggingface.co/datasets/yinanli1215/Sound2Hap ; https://doc.wyvrn.com/docs/interhaptics-sdk/ . These are reference links, not verified acquisition or training rights.
- Uncertainty: actual eligible official dataset bytes, split/family manifest, legal per-source eligibility, exact source/weights, viable Network 3 independent supervision, stereo/causal feasibility are all unresolved.
- Expected tradeoff: may trigger hard NO-GO before POC; avoids tainted data, hidden assumptions or unsupported architecture. No costly training, product activation, model acquisitions or changes to acceptance.
- Tests/rollback: Stage 1 full research with independent audit, explicit music-source legality/eligibility before any scene bytes, actual authorized aligned train+heldout decoding, independent stereo/quality comparison, >=90/90/15 dB historical targets, 175 GB and 25 GB free bounds. STOP if DnR gate fails. **Status: scope verified by independent review; data/technical feasibility unverified.**

## N-002 — 2026-12-30: independent cleanup challenge, detach dormant mask
- Issue: separate independent static reviewer verified 652 original archive entries and exact prompt, preserved bridge and shipping isolation, then identified stale historic Celeste invocation and unused failed opt-in ITactileMask/Router.Pipeline/ApplyPrediction in Core.
- Alternatives: retain unreachable failed model interface, rewrite renderer, or surgically collapse existing deterministic null-mask branch. The last is chosen, preserving the exact ResetEvidence method, Analyze/Synthesize logic, independent ObserveTactile/RenderTactile and profile/device/render semantics.
- Evidence: isolated initial commit 4922dfa, src/HapticBridge.Core/Spatial/TactileMask.cs, Routing.cs, SpatialEngine.cs, TactileEvidence.cs; static source grep establishes zero real callers of old optional constructor except Fake test, no external production reference to old model project. Original TactileMask.cs and affected Core/docs are now included in exact archive inventory. Celeste qualification document accurately labels historical suspension-check; no new game qualification claims.
- Risks and tests: Even surgical changes to Core need actual regression and byte parity on same generated fixtures. No broad build during ongoing game-model qualification. New pure-Core renderer-check covers direct/replay, reset, native-priority threshold and event ownership; verify_renderer_parity.py compares distinct pre/post real binaries, reference/clip/semantic and rich evidence/replay bytes. Build before from isolated checkpoint 4922dfa and after from this correction, run both with HB_DOTNET and same profile. Run current SpatialLab regression/ownership and portable tests under parent coordination. No activation or model acquisition. If parity fails, diagnose or restore narrow change; do not mark Stage 0 complete otherwise.
- Status: **partial — corrective source/test implementation, runtime parity and final independent review pending**.

## N-003 — 2026-12-30: independently challenged build provenance
- Issue: distinct NeuralLab CLI assemblies alone could load identical adjacent Core DLLs, yielding a false-positive parity result.
- Correction: parity script now takes two separate clean worktree roots and exact full source commit SHAs, validates exact Git HEAD/tree before and after independent Release rebuilds, rejects identical checked-out trees/commits or equal Core DLLs, requires actual adjacent Core DLLs, and prints both source commit/tree and CLI/Core SHA-256s. Also compares actual deterministic guard bytes for per-band, whole-bank and adjacent guard with nontrivial over-budget evidence, across both ordinary and semantic replay modes.
- Evidence and rollback: baseline local source 4922dfab936696d8d2d8d163029e7b5e7e89bdb2; candidate Core source 2633b144d5205bd190337591553ee314191bd384. Parent push may map these to equivalent tree SHAs; use exact local source commits above or independently verified matching remote commits, not current dirty product worktree. Lightweight test_renderer_parity_provenance.py confirms missing Core, identical Core despite different CLI, symlinked Core, invalid exact commit, wrong source head, modified and untracked source rejection. Its dummy assembly hashes demonstrate only self-test behavior, NOT actual renderer qualification. No product change. Actual rebuild/parity and independent qualification pending parent CPU window; Stage 0 remains OPEN.
- Status: **static and lightweight fixture pass; actual parity unverified**.

## N-004 — 2026-12-30: actual before/after cleanup parity and targeted regression
- Evidence: NEURAL_STAGE0_VERIFICATION.md and evidence/stage0-cleanup/summary.json record 16 commands, all exit0, independently built exact distinct baseline/candidate source tree and Core hashes, actual 14 standard and three distinct adversarial guard byte parity cases, candidate renderer check, actual SpatialLab/Java provider tests. Initial all-deficit guard fixture did not differentiate adjacent and per-band; supplemented with adjacent vs far donor control and confirmed distinct expected outputs.
- Limitation: existing quiet right presence/air encoding fixtures yielded digital E output but no active F/G reports. This is not changed or hidden by cleanup, and no physical feel is inferred. No real separator/learned behavior or DnR data verification. No native Windows full regression or physical device.
- Decision: targeted actual deterministic cleanup evidence supports parity; stage 0 remains open until final independent review and parent verdict. No Stage 1 acquisition or training yet.

## N-005 — 2026-12-30: Stage 0 independent GO (cleanup only)
- Alternatives: prematurely declare new neural behavior verified; repeat all native/hardware work before any research; or accept only the scoped deterministic cleanup verified by independent real binaries and targeted regression. Chose the last.
- Independent review: all 16 command receipts exit0, exact raw/stored log SHA-256 and available sizes, different adjacent Core assemblies, 14 parity modes and 3 distinct guard counterexamples, renderer reset/native/event and Java provider regressions. Verified immutable remote evidence commit `34d0e65e0ac6b40ba096373a0f1d518f98a5aaf1`, tree matches the local tested evidence checkpoint. Neither dummy provenance fixtures nor F/G quiet zeros were misrepresented.
- Limitation: no Windows/native or physical actuator acceptance; no model/data acquisition or learning. Existing F/G quiet digital threshold/encoding limitation retained, not solved. All production thresholds and original SPEC archived unchanged; main product branch not merged.
- Decision and rollback: Stage 0 accepted for isolated research cleanup. Stage 1 may investigate mandatory official DnR v3 acquisition/eligibility first; no protected music downloads, substitution or training if gate not established. Any downstream product change requires separate qualification. **Status: verified cleanup only; Stage 1 open.**

## N-006 — 2026-12-30: commercial-compatible licensing, actual selective acquisition and source validation
- User challenged PD-only legal interpretation and accepted revised working strategy. Official DnR authors/CC legal text confirm BY and BY-SA permit commercial use subject to rights and conditions; no automatic SA application relicensing or universal model-adaptation claim. Independent separate legal reviewer and second manifest parser reproduced counts: all 7800 scene music label metadata, 7688 PD-family/BY/SA, 88 additional FAL scenes subject to rights, 24 OAL version/grant unresolved, exact FSD IDs matched and declared licenses audited. Read [reassessment and sources](research/DNR_LICENSE_REASSESSMENT.md).
- Actual official selective nonmusic decoding passed 12/12 (3 scenes/4 stems, 48k mono 24-bit 60s, hashes match, repeat decode identical, FG+BG within1 PCM24 LSB). No protected music or mixture bytes fetched; all-stem alignment/representative full-mix access not established. This is execution/verification boundary not categorical legal unsuitability.
- Independent discovery: upstream FMA organizer early return before license filter, exact pinned source and local metadata correction prerequisite requested; does not invalidate historical released dataset. Preserve source sampling order and independent per-layer rights/provenance. Store artifact licenses separately; no restricted Sound2Hap or WYVRN learned supervision without permission.
- Storage actual HF listing four FLAC stems146.023GB/all six209.779GB, preserve 175GB working cap and25GB free, selective caching required. No actual full dataset or workflow qualified. Stage 1 remains OPEN; no POC training.

## N-007 — 2026-12-30: stop Stage 1 before training, after focused technical acquisition/transform
- Maintainer requested proportionate licensing and no unnecessary infrastructure expansion. Official original-creative-work CC0 contest source FMA115127 and exact historical track data support narrow one-scene train002919 technical verification rather than requiring absolute certainty. All six official bytes, decode parity, MIX−DX−MX−FX ≤2 PCM24 LSB independently verified; actual local hash-bound deterministic 5s transform exact linear additivity at unity, bounded common gain without relative level distortion and official reference quantization. Independent four regression tests pass; signed/seed/gain and original timing evidence reproduced. No saved/playable media or other music/mixture fetched. This is not representative training or heldout proof.
- Metadata guard final independent pass: 14 tests; shared FSD original source can belong to FG and BG without duplicating rights or changing seeded selection; invalid host, conflicting rights, prohibited labels rejected; official 31,200 manifests nonempty. Separate code/dataset/source/weight provenance ledger and repo-local research skill added. Exact local source patch fixes metadata selection and keeps generation-disabled outside separately scoped local smoke; original generator multimedia pipeline not executed.
- Independent architecture and rights review: DnR commercial-compatible strategy accepted; old PD-only legal assumption corrected. No full representative eligible official mixed-source data established within current execution capabilities; only one complete train scene, no complete independent val/test scenes. Independent licensed N3 targets and actual model comparison also unresolved. This is a hard acquisition/evaluation gate, not a generic legal ban, and evidence cannot justify POC or Stage3 production workflow. No further general licensing detours or repeated probes on already resolved issues. No training started; preserve DnR as primary.
- Status: **Stage 1 NO-GO for current cloud experiment; exact recovery conditions recorded in NEURAL_RESEARCH.md and research/DNR_V3_GATE.md.** Pause research progression until eligible official data available; main game integration continues independently.

## N-011 — 2026-12-30: bounded causal stereo engineering while acquisition gate remains unmet
- User explicitly reopened independent engineering at 10:55 and 10:57 Pacific, not representative training; the original DnR acceptance gate and no production training remain unchanged.
- Compared cascade of dialogue/non-dialogue followed by music/effects against direct three-output mask baseline in the same stateful signed complex-STFT architecture. Mechanical verification covers gradients, cross-channel dependency, prefix invariance, batch/chunk consistency, finite state, strict PCM16 ranges and actual buffering. A real-mask representation has a proven near-cancellation limitation; an untrained result cannot select the final architecture.
- Measured CPU timing on actual PyTorch CPU, including deadline misses, not assumed performance. No assumption that 5 ms block duration equals end-to-end separator latency. First full 240-frame packet at 15 ms input accumulation before compute.
- Independent actual Core reference and Java packet encoding exercised five synthetic nonmusical diagnostic streams, exact identity and silent controls; no physical output or actual separation quality claim. F/G encoded silence for this weak diagnostic fixture: do not conceal or arbitrarily raise strength.
- Evidence: [scaffold](research/prototype/README.md), [renderer and provider receipt](research/prototype/RENDERER_VERIFICATION.md). **Status: bounded engineering pass; representative DnR and independent N3 quality remain unqualified.**

## N-012 — 2026-12-30: source-aware directional reference diagnostics, no universal pan constraint
- User explicitly prohibited a global pan lock or flattened band gains. New independent actual renderer diagnostics in tests/NeuralN3Lab/SourceDirectionAudit.cs compose aligned source PCM targets before V2, compare fresh stateful runs including opposing and overlapping sources, cross-band, quiet, movement, transient and dominance. Source identities/target changes are evaluation-only, not privileged runtime input.
- Same observed scene can have target aggregate digital pan -0.991285 when both effects retained and +0.739298 when source-specific attenuation is independently specified. Deliberately adverse selective Low gain loses quiet marginal response and movement; zero-power/weak direction is N/A, not centered. Existing per-band guard baseline retained; identity preserves digital metrics. Privileged target evidence still produces -0.987712 pan and 378.001871 times **target** output power in that controlled nonlinear example, not proof of gain over original mixture. The evidence falsifies unconditional pan locks and any claim that the guard alone guarantees a justified target; no new production architecture without qualified paired targets.
- Final remote e10edc3ac025d1b3e545b5eec649ba13562c1513, independently reproduced clean Release stdout byte-identically SHA256 724e467a806b6188ac8be4361cbfff92f7febe09a2cd1ae3f9db0d69d3305589. Controlled digital reference only; no physical or learned model qualification.

## N-013 — 2026-12-30: bounded causal complex residual expression
- Real masks cannot represent some nonzero partially cancelling constituents. A minimal direct three-output comparator uses bounded signed complex corrections with exact residual, same joint stereo causal state/framing, no division by tiny input, no invented output on exact-zero observed bins, no imaginary DC/Nyquist, no arbitrary production gain. The bound cannot recover arbitrary cancellation; complex per-side corrections can alter stereo coherence and require real independent validation.
- Actual pinned CPU PyTorch 2.14.1 and NumPy 2.3.5 run: 4/4 controlled tests, target errors 0.333333333 (rho0), 0.0928414179 (.25), 0 (.5/1); gradient, causal stream, spectral constraints passed. Time-domain overshoot 2.1727922 intentionally rejected by strict PCM16 check. No learner, actual representative DnR or production qualification. See research/prototype/BOUNDED_COMPLEX_RECEIPT.md. Comparator checkpoint ba7a05c645569705f5c5fb937c874913d7df776e, verified combined remote b4dcc29494363957b63b4a3aa6c2a7d63d0a4c1c.

## N-014 — 2026-12-30: enforce cloud-before-local stage gate
- User confirmed no DnR installed locally and directed full successful cloud POC before collecting or preparing anything on laptop. Only explicitly requested empty D:\HapticBridge-Neural-Data folder created and verified; D: observed free 256,695,377,920 bytes; no local datasets or training. No further local work until representative cloud POC accepted.
- Current actual official DnR acquisition remains one complete permitted nonprotected train scene plus 12 verified nonmusic stems. Nominal entire PD-family music-labelled subset 4/6/1 is insufficient/not independently rights-clear and cannot establish representative mixed-source learning. Official DnR exists and selective acquisition technically works; CC-BY/SA strategy is legally compatible in principle, not the reason for execution constraint on protected music retrieval. User has not authorized another primary dataset; no substitute or toy POC. Independent model/architecture diagnostics may continue without changing this gate. Preserve all stages and stop before expensive training or local pipeline preparation unless the representative independent POC genuinely passes.

## N-015 — 2026-12-30: resumed selective official DnR acquisition
- HF pinned selective downloads and Netflix metadata access verified. Four full scenes now actually decoded and aligned, including newly reviewed train004453. Exact 24 file receipts, known heldout creator alias overlap, 102 metadata candidates and minimal offline validation workflow: [checkpoint](research/DNR_SELECTIVE_ACQUISITION_CHECKPOINT.md). Protected musical content retrieval remains an execution restriction, not an assertion of incompatible CC BY/SA commercial licensing. No representative training, local collection or publication; independent paired N3 research continues.

## N-016 — 2026-12-30: independent measured texture supervision
- 18 complete author-hosted Apache-2.0 Cluster texture trials (12 development/6 held-out by material), 92 files/12,729,937 bytes independently hash-verified and decoded. Actual varying serial row cadence (8618.96–8713.74 Hz), low-rate force and audio/accel endpoint mismatch invalidate uniform exact 5ms assumptions. Longer-window physical texture candidate only, no true stereo or controller perceptual targets. [Scripts, receipt and limitations](research/cluster_texture_pilot/README.md). No training; DnR remains primary.

## N-017 — Reopen causal hierarchy and gate preliminary progression

The earlier GRU result does not test LiteCASS. Compare an independently
implemented compact frequency U-Net with real masks, complex masks, a direct
head and a conditioned GRU on identical inputs. Keep the estimated N1 residual
and downstream supervision. The first complex run classified 0/12 dialogue
crops correctly and retained 0/120 FX bins, motivating a separate recurrent
full-spectrum bias experiment. Shared music synthesis and very few known
validation families remain confounds. No distribution approval follows from
publisher metadata. See the continuation receipt for measured limitations.

Progression now requires both nuisance classes and effect fidelity, plus
retesting isolation at pairs. Scores are acoustic development screens. Never
use these to unlock scene qualification, the final panel, or deployment.
A failed gate ends that trial and preserves its weights and diagnostics.
The user ruled out delegation. No independent reviewer signoff is available.

## N-018 — Reject advancement after matched trials

Recurrent context improved FX error but leaked .524 speech RMS. Even the
best trained strict renderer result was 5/72. The published offline TIGER
effect core failed on short crops. Four ticks remove an unavoidable
hop-alignment miss in the three-tick simulation, yet scheduling still
fails. Keep all experimental paths inactive. [Evidence and limitations](research/prototype/CAUSAL_PILOT.md).

## N-019 — 2027-01-01: implement the maintainer-selected final architecture

- Decision: the maintainer's final plan selects independent causal, joint-stereo frequency U-Nets for N1 dialogue and N2 music/effects, followed by a gated multiscale causal residual TCN for N3. Initial production targets are about 450K, 500K and 30K parameters; the corresponding POC targets are about 100K, 100K and 10K. Keep the existing deterministic spatial renderer and hardware adaptation responsible for tactile synthesis and device output. This is the working architecture direction; the original master prompt, production gates, rights constraints and no-production-training rule remain in force.
- POC implementation evidence: `research/prototype/subband.py` now includes an ordered-frequency U-Net path and a causal dilation stack. `n1_n2_poc.py` exposes independent N1/N2 heads and the actual N1 residual to N2. The ordered layout preserves adjacent bins at former packed-chunk seams. A bounded signed real correction plus bounded imaginary phase correction represents exact 0/1 real masks with zero phase; targeted test and width-8 stateful parity/future-prefix checks pass. These tests establish mechanics only.
- Measured sizes: the ordered-frequency baseline is 82,086 parameters per head at width 48; the longer-context arm is 84,126 per head at width 40. The baseline sees four cached frames plus the current frame and 512-sample analysis support (about 21.3 ms). The six causal temporal blocks add 126 frame intervals, giving one multiscale head about 357.3 ms of past support at 48 kHz/128-sample hop. In the two-head cascade, the composed past dependency can reach about 704 ms. Neural convolutions add no future feature frames; shared WOLA still requires up to 511 future samples to finalize aligned output. These are code-derived context figures, not latency or quality qualification.
- The 200-update direct binary baseline (`/tmp/dnr-training/n1n2-binary-baseline`, active-manifest SHA `d1903947…ca6cc50`) trained N1 on 36 isolated examples and N2 on 24; validation used 18 and 12 examples. N1 ended at 0.667 bin accuracy with all dialogue bins below threshold (train mask MSE 0.2221, validation 0.2104). N2 validation ended at 0.451 bin accuracy and did not recognize the positive music class. The independent reviewer verified the tensor targets and found N1's unweighted one-positive/two-negative role mix makes an all-zero mask a low-loss shortcut. The signed complex representation is therefore not implicated. Validation music is one recording family, so no N2 generalization claim is available.
- Correction result: the class-balanced same-budget 200-update baseline still failed: N1 validation balanced bin accuracy 0.546, with 0.857 positive DX recognition but 0.235 negative accuracy; N2 validation balanced bin accuracy 0.508, with only 0.037 positive MX recognition. Input magnitudes varied by role and initial gradients were finite/nonzero; encoder/temporal gradients were materially smaller than output gradients. The direct mask loss equally penalized silent TF bins even though they do not affect separated audio. A same-capacity, same-budget energy-weighted class-balanced run is now active. The derived panel selects 12 distinct train DX/FX families and six validation DX/FX families; it still contains one music family per split. A failed isolated recognition gate blocks curriculum progression.
- N3 implementation: `research/prototype/n3_causal_tcn.py` implements the selected six-block 128-field gated causal TCN with explicit log-gain bounds, unchanged pan/correlation/timing evidence and exact identity initialization. POC width20 has 10,918 parameters and width34 has 27,116; five targeted tests pass for cache parity, causality, bounds, untouched spatial fields and invalid timing. It has no trained weights or renderer integration because representative aligned N3 supervision has not been established.
- Independent read-only reviewers checked exact mask representability, frequency packing, receptive field, cache cost, direct-binary target/split logic and the observed collapse. Their limitations are recorded alongside each measurement: width-8 N1/N2 parity does not establish width-40 runtime, long-session parity, compiled inference, deadline success or renderer integration. Production-scale N1/N2 remain unimplemented.
- Status: **architecture direction selected; reduced N1/N2 mechanisms and N3 TCN POC implemented; N1/N2 isolated recognition still fails; energy-weighted baseline is active. No representative DnR qualification, POC GO, production training or activation.**

## N-020 — 2027-01-01: verify complex-mask fixed-set fit and compare matched context

- Decision: use class-balanced, per-example energy-normalized complex STFT reconstruction error. The signed complex head represents the isolated binary-source targets; evaluation measures actual complex output error and reports per-role/per-family metrics.
- Matched evidence: both variants used the same private panel (25 train, 13 validation, 3 exploratory test rows), 200 updates, batch 4, learning rate, seed and optimizer. Baseline width 48 has 82,086 parameters/head; multiscale width 40 has 84,126 parameters/head. Baseline completed in 675.4 seconds and multiscale in 1,273.9 seconds, including periodic full-panel evaluation and checkpoint writes but excluding data preparation.
- Final family-macro complex output errors (train → validation), with validation energy-weighted bin accuracy:

  | Variant | Head / source | Complex error | Validation weighted bin accuracy |
  |---|---|---:|---:|
  | Baseline | N1 / DX | 0.1252 → 0.3235 | 0.4362 |
  | Baseline | N1 / FX | 0.0697 → 0.2104 | 0.7187 |
  | Baseline | N1 / MX | 0.0166 → 0.2053 | 0.7601 |
  | Baseline | N2 / FX | 0.0028 → 0.1104 | 0.8622 |
  | Baseline | N2 / MX | 0.0070 → 0.1920 | 0.7596 |
  | Multiscale | N1 / DX | 0.1162 → 0.3918 | 0.4317 |
  | Multiscale | N1 / FX | 0.0372 → 0.1322 | 0.8712 |
  | Multiscale | N1 / MX | 0.0067 → 0.2073 | 0.7643 |
  | Multiscale | N2 / FX | 0.0005 → 0.2262 | 0.7667 |
  | Multiscale | N2 / MX | 0.0029 → 0.2711 | 0.6591 |

- Interpretation: both models fit this small fixed training set, while validation remains uneven and substantially worse. Multiscale improves the N1 FX subgroup but worsens N1 DX and MX and both N2 groups. Its lower pooled N1 validation error does not override role/family results. There is only one music family in each split, so this cannot establish music generalization or justify a production architecture change.
- Split and artifact scope: an independent standard-library parser verified all 41 panel file hashes, zero exact-family overlap and zero source-hash overlap across the private train/validation/exploratory-test partitions. The exploratory test rows are not official DnR v3 test data. Exact manifests, seeds, run commands, checkpoints and optimizer/RNG states remain in a private handoff artifact outside Git.
- Review limitation: the split parser is an independent integrity check, not an independent reviewer. No reviewer has yet challenged the final POC4 comparison; reviewer challenge remains required before any gate advancement.
- Status: **meaningful fixed-set fit demonstrated; generalization gate not passed; no mixed-scene renderer or tactile acceptance scoring; official DnR qualification remains mandatory.**

## N-021 — 2027-01-01: measure the Cloud CPU limit and select a diagnostic execution mode

- Environment: the guest exposes three CPU slots on a KVM Xeon Platinum 8573C, affinity 0–2, but the cgroup quota is two CPUs per 100 ms. The cgroup memory limit is 8 GiB and showed no OOM or high-pressure events. The trainer configured two intra-op and one inter-op PyTorch thread.
- The completed-run rates were 0.296 paired N1/N2 updates/s for baseline and 0.157/s for multiscale. These wall rates include scheduled validation and checkpoint I/O. Process snapshots during the runs ranged from 67.7% of one core early in baseline setup to 128–155% during multiscale work; these are samples, not run averages.
- A sequential, five-update-per-case benchmark compared one vectorized batch of four with two gradient-accumulated class-balanced pairs, at one through four intra-op threads. Baseline was fastest with accumulated microbatch 2 at one thread (0.3387 paired updates/s), versus 0.2880/s for batch 4 at one thread. Multiscale was fastest in the same mode at 0.2832/s versus 0.2212/s. More than one thread was slower in every measured mode and showed cgroup throttling; three threads were worst. Batch-4 versus accumulated-microbatch-2 gradients differed by relative L2 1.8e-5–2.8e-5 in the checked heads.
- Source decoding/hash validation took 17.2 seconds for 38 train/validation sources; mixture and STFT construction took 0.26 seconds. Those stages occur before the trainer starts its elapsed-time timer. The preloaded update loop is CPU-compute-bound on this small workload; memory was not the limiting resource. This is not a renderer or final streaming-latency result.
- Decision: use one intra-op thread, one inter-op thread and class-balanced microbatch-2 gradient accumulation as the next small-diagnostic benchmark starting point. Preserve deterministic source sampling, checkpoint and optimizer state, and verify the selected implementation before any training. No additional training run was launched here.
- Status: **measured CPU recommendation only; no architecture, acceptance threshold or production-training change.**

## N-022 — 2027-01-01: actual waveform regression and safety supervision

- The exact-parent matched continuation tests a specific missing waveform
  target with actual causal differentiable WOLA and explicit PCM rails;
  neither a frequency-domain average nor a synthetic safety fixture is
  sufficient. Preflight and independent actual results are recorded in
  `research/prototype/N1_WAVEFORM_FORK.md`.
- Corrected actual strict digital retention 43/151 versus 36/151 matched
  control; both fail two real effects on PCM range, with safety active in
  only one corrected update and worse speech leakage. Retain all states as
  research checkpoints; reject advancement. No arbitrary gain/clamp or
  threshold change.
- Next investigate exact model-mask contribution and train-only naturally
  near-rail input exposure. Additional training is contingent on actual
  evidence of a sufficient high-risk natural source panel and a single
  preregistered matched exposure correction, not repeated coefficient
  sweeps. No disclosed-development data in training. Official DnR v3
  remains the mandatory independent representative benchmark.

## N-023 — 2027-01-01: separate peak exposure from semantic objective conflict

- Actual natural training census and frozen mask attribution identify
  underexposure of high-crest near-rail FX and signed-real residual
  excursions. Removing mask correction also destroys useful FX. Train-only
  actual gradient probe shows the spectral and waveform directions are
  nearly collinear, while quiet DX/FX gradients strongly oppose one another.
- Both failures require measured corrections; do not artificially boost
  quiet or loud data, clamp inference, or disable complex mask capability.
  Preserve ordinary family-balanced replay and exact frozen checkpoints.
  Only choose a bounded matched corrective experiment after review;
  no held-out tuning, change to production thresholds, or N2 advancement.
  Evidence: `research/prototype/N1_MASK_GRADIENT_DIAGNOSTIC.md`.

## N-024 — 2027-01-01: natural high-risk exposure and gradient projection result

- Matched exposure improved actual scoped digital retention versus
  corrected560 and removed all observed PCM violations on the disclosed
  six-FX panel. Ordinary720 strict86/151 and projected720 strict73/151,
  both fail. Projection improves raw and partially actual Adam directional
  metrics but degrades actual tactile fidelity and nuisance attenuation.
- Retain ordinary720 as best scoped digital research checkpoint only.
  Reject production and N2 progression; no deployment or acceptance
  threshold relaxation. The next substantial technical change requires a
  fresh interpretation of semantic/context/data limitations rather than
  extending the same loss/gradient experiment. Mandatory independent DnR
  representative panel remains unqualified. See
  `research/prototype/N1_NATURAL_PROJECTION.md`.

## N-025 — 2027-01-01: test actual mixture-conditioned learning

- Fresh ChatGPT consultation and independent internal review challenged
  the isolated-only curriculum assumption. Keep architecture/signed complex
  mask; use true aligned dialogue/FX stem targets on controlled actual
  overlap, no extra consistency term or gradient surgery yet. User wants
  full POC, production approval separate.
- Exact corrected preflight and clean actual renderer oracles confirm
  geometry/operator fidelity and scoped digital reference denominator.
  Original thresholds remain; no -30 dB digital quiet eligibility on this
  panel. One matched bounded learning comparison is justified, not proof.
- Independently acquired official nonmusic DnR speech stems and new ESC-10
  effects, LibriSpeech speech, with source-family and exact hash provenance.
  Keep separate new datasets from fixed current trial; freeze external dev
  before scoring. DnR official representative gate not replaced by them.

## N-026 — 2027-01-01: correct observed weak-role instability, not architecture by assumption

- Actual matched direct overlap fork failed, with mixed quiet effect
  suppression, zero historical quiet retention, one of107 external quiet
  blocks, and 0/56 official DnR clean-music counterfactual quiet. Near-zero
  nuisance output conceals physical loss. Real speech-absent official scene
  input assigned72–98% estimated speech. Both descendants rejected.
- Extreme apparent weak-role energy normalization and spectral/waveform
  support difference need measured train-only audit; a gradual moderate
  overlap fixed-set learnability stage is justified before hard ratios.
  Do not restart failed model, tune external panel, clip output, or declare
  architecture infeasible from this one treatment. Preserve original gates.
- Acquired and independently measured actual native stereo nonmusic sources,
  two physical families and one binaural speech family with rail contamination
  limitation. Source acquisition is not model stereo/physical qualification.

## N-027 — 2027-01-01: measured representation and quiet threshold, not blind optimizer changes

- Actual source-dependent q99 signed correction improves analytical renderer capacity;
  N1 764/802 strict,202/213 quiet, N2 321/328,96/99, not learned performance.
  Learned wider branches failed independent quiet/physical retention. A source-derived
  direct complex teacher learned some wider correction but failed quiet.
- Matched privileged N1 quiet observation optimization reached identical 194/198
  strict,33/37 quiet with and without additional renderer objective. Not converged,
  no digital objective advantage established. Do not extrapolate into another blind
  loss sweep.
- Actual N2 route threshold identified and two bounded corrective mechanisms
  executed with independent reviewer: joint cloned Adam trust region 0/56 retained,
  then two actual branch-only frozen shared proposals both fail full physical/nuisance
  guards despite preserving native quiet anchor. Same-panel continuation is no-go,
  not fundamental model infeasibility. Preserve exact optimizer states. See
  `research/prototype/NATIVE_QUIET_MECHANISM_RESULT.md`.
- Fresh DnR source-family/public-domain archive cross-check found no new eligible
  complete official scene. Legal commercial compatibility and cloud retrieval
  restrictions remain separate; 105 scene gate provisional and no production GO.

## N-028 — 2027-01-01: synchronized paired N3 impact data

- Actual official CC BY4 PMA pressure and vertical acceleration acquisition,
  two independently retrieved identical ZIP bytes, exact synchronized 22s decoded
  stream. Use only predeclared whole-stream voltage references, never per-impact
  normalization or physical controller calibration claims.
- Actual continuous renderer is now active on a subset of measured impact windows,
  unlike previous silent raw contact panel. The relative shape target is measured
  acceleration, not an authored controller waveform; measure missing output and
  physical response delay rather than pretending 5ms ground truth.
- Independent reviewer GO for minimum actual renderer reachability before further
  learning. Six chronological repeat events train, four not individually optimized;
  single mechanism is a limitation. Bounded attenuation only with strict baseline
  timing/intensity/activity preservation and no nuisance growth. Broad routes
  matter; prior fine-only observation loss did not change delivered output.
- Complementary UOttawa bearing data file listing verified, but authorized specific
  raw file retrieval failed; no training on unavailable material. See
  `research/N3_SYNCHRONIZED_PMA_SOURCE.md`.

## N-029 — 2027-01-01 07:35 Pacific: data-driven continuation

The maintainer explicitly authorized preliminary Phase 1/2 learning using
substantially expanded eligible isolated/constituent sources while the
official representative DnR gate is still blocked. This supersedes the
previous overnight stop for preliminary work only; original representative
Phase3, Stage2F, production thresholds and release restrictions remain.
The verified previous checkpoint is eacb1e504bbab3da727d00781b8d7a2a62dc8310.
No new narrow fixed-panel optimizer, range, capacity or PMA policy sweep.

Independent assumption review found the old eager decoder, fixed 200ms
score and tiny source exposure are insufficient to answer generalization.
Use lazy indexed decoding, actual original recordings, family-balanced
source decks with separate raw-asset leakage closure, frozen development
identities, variable valid score/context and on-demand aligned stems.
Prior 210 train sources/families, 1321.804s original audio were exact-hash
recovered; all 13 historical development rows remain reserve, not fresh
held-out. Prior sealed test stays untouched. Full LibriSpeech eligible
utterances rather than one utterance per speaker; correct previously
exposed 4 speaker identities to reserve. Official DnR nonmusic stems
selective only, plus individually verified FSD and Meta nonmusic, genuinely
public-domain music, independent aligned tactile supervision. ESC50's
full noncommercial license is not treated as commercially eligible.

## N-030 — 2027-01-01: variable-duration real-source ordinary Phase1

Retain exact previous signed ordered-frequency N1 Head (ordinary720,
SHA71f26da8aebdb044f33377169c723db3a3619c70afa9197a91a6fc16f57926f8)
and Adam720 state (same LR .001) rather than initializing another
correction branch. The verified numerical signed complex representation
is retained; earlier q99 correction capacity findings preserved, not
treated as learned advantage or widened further. N2 separately preserves
original Adam200 (SHA5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e).
Different N1 vs N2 roles supervised correctly; N1 music is preserved
non-dialogue, N2 rejects music. No N2 training on N1 residual until its
clean-residual diagnostic is independently evaluated.

Predeclared objective: existing scale-sensitive clean relative complex
spectral and true WOLA waveform terms plus PCM20 and gradient clip5,
computed at real variable-length score intervals; overlapping spectral
windows weighted by score support, true context and bounded 511-sample
lookahead. Ordinary Adam no per-example monotonic veto. Speech/effects
balanced per update; music replay every fourth update for N1; source
family decks rotate recordings, stage evaluation by fixed independent
family and conservative leakage component, not individual update.
Report actual duration/exposure, losses, model and optimizer lineage,
retention, quiet support, nuisance attenuation, timing, direction,
digital false positives and invalid PCM. Predeclare independent Phase1
component gate: 90% strict physical and quiet block and family macro,
15dB isolated nuisance attenuation, >=90% observed onset retention,
directional preservation when supported, no invalid/missing cases;
at least30 independent supported physical and nuisance families, including
20 quiet-support physical families. These support requirements do not
replace production or Phase3 official evaluation. If inadequate support,
report scoped results and no phase promotion. Prior whole official
frozen set remains 26/630 files, zero complete; no replacement of DnR.

Actual initial implementation diagnostic used new LibriSpeech utterance and
Meta Oculus forest recording, two variable score spans 0.83s/0.945s,
exact prior WOLA parity0 difference, finite loss terms and nonzero
gradient norm .425922. One actual discarded Adam721 update verified
exact lineage, 3.09s two examples at two threads. This establishes
pipeline execution, not learned generalization. Independent reviewer
identified and corrected score-edge, leakage grouping and resume
evaluation concerns. Subsequent actual expanded-bank learning, independent
development and checkpoint curves determine continuation.

### Expanded training data and independent loss/renderer checkpoints (2027-01-01)
The actual first frozen bank contains 1,651 speech index entries across
310 sampling groups (87 conservative leakage components), 564 effect
entries across 368 groups, and 61 music entries across 12 connected
groups, entirely actual 7.605h of indexed original audio. Distinguish
derived intervals and original recording identities from independent
recording environments. New additional effect snapshot has 743 physical
media records / 736 original identities / 86.59 min, including 301
independent FSD train uploader groups after deduplicating the DnR overlap;
117 independent development recordings from 54 uploaders are complete.
This is not a representative official DnR mixture gate.

Ordinary original signed N1 Adam and independent N2 Adam training are
active with exact frozen development inputs and loss. First 50 successful
N1 updates actually used 50 speech and effect sampling components each
(12 conservative speech leakage groups; scored crop unions 49.59s and
41.82s respectively). N2 baseline archive has no new optimizer updates.
An independent audit identified that exclusively family-balanced draws
could underutilize the large multi-utterance Libri bank. A separate
alternating recording/family deck preserves source independence while
broadening actual original-recording exposure, with unseen-first
priority on continuation. The module is tested separately, not active
in the current run. No valid job or optimizer is restarted. Report
actual source exposure and renderer learning curves at evaluated
checkpoints before deciding continuation or advancing curriculum.

The T1/T2 already-available-hop causal execution is independently
reviewed: parity on actual input, median service improvement 17.24%
but worse mean and 202.575ms outlier under concurrent load. No full
cascade deadline claim or runtime adoption. See
[available-hop receipt](research/prototype/AVAILABLE_HOPS_RESULT.md).

N3: 96 gated TCN updates on new printer and OFFIS sources improved
relative texture prediction but all 17 measured rendered PCM comparisons
were unchanged. Actual independent six-case route Jacobian confirms
mostly Low/Body controllability; only ceramic exhibited modest safe
shape improvement (~2%). Printer probes changed active support, leather
added 18 active hops and denim was silent. No calibrated tactile
enhancement established. Do not repeat proxy optimization; acquire
independently authored device-relevant paired audio/tactile evidence,
test actual target reachability and per-hop preservation first.

### N1 actual +200 diagnosis: data exposure before objective changes

On the frozen first development panel, 200 additional ordinary Adam
updates materially improved physical and quiet output, but dialogue
suppression regressed. Independent receipt analysis attributes ~98%
of N1's remaining rendered nuisance energy to four high-level
LibriSpeech clips, one alone ~78%; only 12/200 actual speech train
draws came from LibriSpeech. Regression also spans gain strata and
other families, so not simply an outlier or pooled-metric artifact.
Train-only median post-gain scored RMS: speech -47.43 dBFS, effects
-49.30, music -29.73. Unique native speech recording QA value
distribution differs across corpora (Libri median -24.31 versus
DnR -30.37 dBFS). No comparable per-record QA RMS in music/effect
indexes; do not assume a balanced all-role level distribution based
on incomplete metadata. Nominal mixed recording/family deck,
unchanged -24..0 role-independent gains, materially increases actual
opportunity for diverse Libri utterances and natural levels; no new
architecture, artificial amplification, lower renderer thresholds,
or new level-specific loss yet. First 800 nominal attempts do not
cover all 719 expanded FX groups; ~1440 nominal attempts permit
a full 720-family arm if feasible, but actual exposure and held-out
learning curves govern continuation. Actual validation completed on
evaluated N1+200 and exact original Adam920; no new training was
launched by that validation. Keep ongoing original matched runs.

Predeclare new VCTK and independently sourced Commons support panels
before any model scores. VCTK ordinary baseline 34 independent
positive groups; Commons current 23 complete files, 20 active and
17 quiet-supported groups, additional 7 blocked by explicit rate
limit. These are distinct out-of-corpus development challenges, not
representative DnR. Select one checkpoint before each fresh panel
score, do not select based on that panel then call the result held-out.
Continuation wrappers bind exact parent/renderer/gate receipts and
train-only data closure.

N3 authored Lofelt research-only pairs (six, five physical mechanisms)
establish limited route control, not deployment clearance for derived
assets. Initial privileged route proof improved quiet target activation
1734/2214 to1773/2214, only two rain clips drove improvement; timing
and spatial errors remain. Source/time-aware gain guard on these two
clips eliminated source-confirmed reversal in rain-car (one to zero)
and reduced strong-transient relative error 12.51%→0.974%, while
umbrella lost four positive reference hops. This is materially
different from an unconditional pan constraint or flattened bands:
frequency-specific controls remain, strong source-specific direction
and transient intervals constrain only where supported. No safe
cross-mechanism result, no new N3 optimizer, no weakening of existing
renderer or production thresholds.

### Additional +400 checkpoint independent comparison

Only ten more native LibriSpeech draws in +201–400, so cumulative
22/1,236 available Libri utterances after 400 updates, despite all
310 original speech sampling families visited. 335 speech index
records and 375 effect records, 100 music draws but25 records.
Training mean acoustic losses modestly improved, while retention
and the median speech component metric regressed. Actual native
LibriSpeech pooled output improved mainly because of one loud case;
other speech energy worsened despite lower waveform error. Physical
losses span every measured scored RMS stratum, largest near -45 to
-35dBFS, not one isolated threshold crossing.

Before +600 results, predeclare the comparison of exact checkpoint
vectors: pooled and macro strict/quiet, onset and direction where
supported, speech pooled and component median, unsupported/silent
output, invalid/missing and nuisance-positive blocks. No scalar loss
ranking as overall quality. If +600 meets all gates or actually
Pareto-improves, preserve and prefer it. If neither is overall
qualified or dominates, retain each exact state, designating +200
the physical-retention specialist for the predeclared mixed-deck
follow-up rather than asserting a qualified winner; +400/+600
diagnostic alternatives and rollback. Only the preselected
checkpoint is scored against the independent supplemental panels;
do not use those results to select another checkpoint.

N2 paired clean-input diagnosis shows music benefit dominates the
equal-role acoustic mean despite strict retention collapse across
every level/gain bin. Median actual digital energy ratio of 82
supported examples .9797→.1778; five became silent. At +400,
compare exact stored original baseline/+200/+400 on all existing
gates. If severe physical collapse persists, a research branch
can restore the exact evaluated original N2 ancestor/Adam baseline
with its actual verified receipt rather than pretend the latest
state is a good parent. Retain rejected diagnostic states; do not
fabricate a positive evaluated-parent receipt. Broader mixed-deck
recording exposure is useful but cannot establish correction to
the observed ~17dB role-level gap by itself. Actual train-only
source level/occupancy census supports a symmetric strata schedule
if representative common support is present; no role-specific
gain or arbitrary boosts, no new per-example veto.

### Measured N2 source balance correction and matched design

The full actual train-only census 1,023 records / 8,184 windows had
zero failures. Natural score-level imbalance persists across
expanded actual data (FX median -34.66 vs music -25.22dBFS, both
same original gain policy). Plan frozen from actual native
recording-level median, conservative connected identity, occupancy,
and exact source hashes before training. Three shared native strata
have sufficient independent support: -35..-25dBFS (FX290 original/
228 components; music34/5); -25..-15 with occupancy.25..75
(FX118/103; music20/12); and -25..-15 occupancy>=.75
(FX42/41; music11/7). Low stratum music32/34 historical LOC;
this corpus concentration can remain a shortcut, not a declaration
of matched all-domain data. Quiet <-45dBFS (FX242/221; music0)
and sparse<.25 occupancy (FX117/61; music0) cannot be forced equal.

Actual ordinary N2 research rollback uses exact original Adam200,
actual preserved zero-added failed baseline, no fake positive
checkpoint. Half shared natural-level/occupancy draws and half
unrestricted mixed recording/family draws. No gain-policy changes,
no artificial amplification or level hard veto, one bounded
additional same-source natural placement if needed. Report target
and achieved strata, role/corpus/component coverage, quiet/sparse
tails, native/post-gain level and actual renderer results. Eight
sampled windows are estimates, not immutable source acoustics.
Matched-control mode uses identical parent/data/seed/optimizer/
loss/budget/cadence and original dev panel, only ordinary mixed
recording/family sampling. Balanced 800 nominal actual updates,
every200 evaluated; matched control planned sequentially as CPU
permits. Cannot attribute improvements to balancing without that
matching. This does not advance the curriculum or modify any
acceptance threshold.

Independent validation of both design contracts passed with exact
QA/plan/index/renderer/ancestor and original baseline. Six
zero-baseline and ten planner/sampler/runner metadata tests passed.
Balanced actual training launched at 08:58: initial real train-source
WOLA parity0 and legal PCM, exact stored baseline and global Adam200
before additional optimizer updates. Actual learning and measured
renderer at subsequent checkpoints, not this initial pass, determine
the result. No original trainer code or checkpoint modified.

### Mixed N1 +200 actual diagnosis and next objective criterion

The independent frozen-row audit confirms broad physical regression in
every scored RMS stratum, not merely a single quiet activation
crossing: <-45 strict91→12/297, -45..-35 589→92/1204,
-35..-25 552→33/741, >-25 370→16/471. Speech suppression
genuinely improves in both native Libri and other corpora, actual
recording exposure is much broader, and pooled physical digital
energy roughly halves. Lowest physical score bin waveform error
improves despite severe strict retention losses. Thus data correction
addresses nuisance recognition but not the acoustic-to-rendered
tactile objective tradeoff.

Do not repeat the prior generic four-group differentiable RMS/flux
proxy unchanged (prior train-only privilege study showed no strict
retention advantage). Independently investigate exact causal filter,
smoothed covariance/directness and route-specific activation-margin
supervision near Core thresholds, per-grip intensity/flux with
symmetric missed/false penalties and original acoustic supervision;
validate against actual unchanged train-only digital renderer,
including branch exceptions, gain/level and transient support.
No global pan, arbitrary amplification, threshold relaxation or
unvalidated claim of differentiable renderer parity. If the new
observation does not predict actual renderer behavior robustly,
do not train on it. Let current mixed run reach next measured
checkpoint and choose any materially different follow-up from
actual joint curves, not another isolated loss-weight sweep.

### Bounded actual renderer-linked objective challenge

Independent inspection initially flagged custom profile Body threshold
.004, but actual acceptance mode is Universal: NeuralLab
reference-pipe/reference-clips/tactile-observe reconstruct
SpatialProfile.Universal and copy only Strength/Device from the
specified profile; default .008 applies to both broad Low and Body
routes. Custom .004/.006 thresholds are only for a distinct custom
mode. The objection was withdrawn following exact source review;
do not change correct Universal thresholds or mistake parsed custom
route settings for the actual renderer path.

New differentiable exact causal smoothed energy/covariance
pre-observation shows tiny numerical error. Original material
panel: all578 masked ordinary-positive hops produced actual output,
but137 additional actual active hops belonged to omitted branches/
release/detail. Thus it is scoped ordinary-broad observation, not
actual renderer emulation or complete output supervision. On a
separate bounded actual five-FSD-family/two-Libri-speaker train
panel (19 renders, native or downward attenuation/delay), margin
detects some lost water/footstep effects but misses important
counterexamples: thump retains support with energy ratio.640 and
zero crossing loss, isolated dialogue has23 actual unwanted hops
despite zero broad false loss. Exact-zero candidate vs clean
positive has no first-order envelope/margin gradient. General
broad margin objective **not adopted**. No training on the proxy.

Alternative audit reuses exact rendered perturbations with a
simple scale-sensitive per-grip per-hop waveform, RMS envelope
and signed temporal change, bounded by the existing -35dBFS quiet
evaluation ceiling as clean-energy normalization floor, not as a
renderer threshold. This detects above-threshold intensity losses
missed by crossing hinge and some timing errors; exact waveform
has nonzero correction gradient where zero envelope does not.
The floor tempers near-zero pathological gradients but can also
underweight legitimate very quiet water effects relative to existing
clean-mean waveform. It is not universally superior or sufficient
to suppress dialogue by itself. Retain original full-scale waveform/
complex and nuisance replay; consider local auxiliary with actual
held-fixed matched experiment only if the valid mixed run's next
checkpoint supports a distinct objective correction. No preset
weight sweeps, global pan constraints, gain boost or threshold
changes. Actual probes, adverse examples and code stored with
[objective audit](research/prototype/BROAD_ROUTE_MARGIN_RESEARCH.md).

## 2027-01-01 09:40 Pacific — distinguish methodology POC and production
Maintainer clarification: successful POC must validate the scalable training
methodology, with actual meaningful independent joint effect/nuisance benefit,
curriculum and scaling evidence, tactile relevance and deployment feasibility.
Do not require a reduced-scale POC to produce final production model accuracy,
and do not retroactively pass any prior failure. Final thresholds, original
architecture/curriculum and official DnR requirement remain unchanged.
See [prospective protocol](NEURAL_POC_METHODOLOGY_GATE.md). No production
training or activation until validated handoff and maintainer authorization.
