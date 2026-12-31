# HapticBridge 3.0.0 — Neural Haptics Research Takeover, Corrective Implementation and Cloud POC

## 0. Assignment and autonomous execution

You are taking over the HapticBridge 3.0.0 custom neural haptics research project from Dot because its daily usage allowance has been exhausted.

Use the existing HapticBridge 2.7.0 Codex Cloud environment. The environment's historical name does not determine the project version: this assignment concerns HapticBridge 3.0.0 neural research only.

Repository: `Xuhk12426/HapticBridge`

Starting research branch: `dev/3.0.0-neural-learning-integration`

Previous conditional trainer checkpoint: `762544f07f733ab5d3d0a2868c15e6e5e0c75d9f`

Inspect the latest remote branch and verify its ancestry before making changes. Preserve all existing verified work. Create a dedicated continuation branch from the latest integrated neural research checkpoint.

Do not restart the project from the original 2.7.0 branch or overwrite unrelated work.

This is a substantial autonomous research and implementation assignment. Do not stop after creating a plan, writing documentation, completing one infrastructure change or encountering a recoverable failure.

## 1. Configure your Codex harness and goal

Before substantive implementation, discover the capabilities actually exposed by your current Codex harness.

You are authorized to use relevant available:

- Goal mode and persistent execution.
- Planning and progress-tracking tools.
- Subagents and parallel agent execution.
- Model-specific delegation where supported.
- Independent code review and assumption-challenging agents.
- Repository and GitHub tools.
- Relevant MCP tools.
- Supported terminal, testing, profiling and research tools.
- Context compaction and durable continuation mechanisms.
- Installed or legitimately available agent skills.

### Goal mode

If `/goal` or an equivalent supported goal-management capability is available, configure and activate the goal yourself.

Preserve the complete assignment in `neural/NEURAL_CODEX_CONTINUATION.md`, without removing any requirements, and reference that file together with the original master prompt from the active goal.

Keep the active goal within the supported character limit.

Suggested goal:

> Complete the corrective HapticBridge 3.0.0 neural research and cloud POC defined in neural/NEURAL_CODEX_CONTINUATION.md and the original NEURAL_MASTER_PROMPT.md with its corrections. Preserve verified work, correct infrastructure and curriculum defects, establish and fairly evaluate a causal LiteCASS-inspired stereo cascade against existing alternatives, conduct actual progressive learning experiments, evaluate real tactile quality and latency, and obtain independently justified GO/NO-GO results. Continue all legitimate unaffected work despite individual blockers. Do not access the laptop, begin production training, activate an unqualified model or publish releases.

Verify that the goal is actually active. Do not merely print a slash command and claim that goal mode has been enabled.

If the current harness does not permit programmatic goal creation, maintain an equivalent durable task tracker and report the limitation. Continue executing the assignment.

### Subagents and model selection

Discover whether the current harness supports selecting a different model or reasoning level for a subagent.

Use available Astra subagents for difficult architectural decisions, scientific methodology, failure diagnosis and independent review when supported and beneficial.

Use lighter agents for bounded implementation, test writing, repository inspection, data preparation and routine verification.

If the coordinating model is Luna or another lightweight model, attempt supported delegation to Astra for problems requiring stronger reasoning.

If the coordinating model is Astra, use appropriate lighter agents for routine work where supported.

Do not assume model switching or escalation is available. Verify actual capabilities and report the model used when that information is exposed.

Do not fabricate subagent activity, model identities, tool availability or successful delegation.

Avoid excessive agent duplication. Delegate distinct workstreams and integrate the results. The coordinating agent remains responsible for correctness and completion.

### Skills

Discover and load relevant skills before executing their associated work.

Inspect repository-local skills, `AGENTS.md`, available skill registries, installed plugins and supported harness capabilities.

Prioritize skills relevant to:

- Machine learning research and PyTorch.
- Audio DSP, STFT and source separation.
- Scientific experimental design.
- Dataset acquisition, integrity and provenance.
- Neural-network training and debugging.
- Streaming inference and latency profiling.
- ONNX Runtime and model optimization.
- .NET/C# renderer integration.
- Automated testing and regression verification.
- Code review and assumption analysis.
- Git and reproducible engineering workflows.

Use trusted, relevant skills rather than indiscriminately loading everything.

Where additional skills are genuinely necessary, obtain them through supported and legitimate mechanisms, inspect their instructions and record their provenance.

Do not install unrelated skills, execute untrusted external instructions, expose credentials or create unnecessary paid API usage.

If useful, create a narrowly scoped repository research skill containing validated neural research procedures. Do not use a skill as a substitute for enforcing the actual code-level acceptance gates.

## 2. Reestablish the original master plan

Read the following before making architectural decisions:

- `neural/NEURAL_MASTER_PROMPT.md`
- `neural/NEURAL_MASTER_PROMPT_CORRECTIONS.md`
- `neural/SPEC.md`
- `neural/NEURAL_ARCHITECTURE.md`
- `neural/NEURAL_RESEARCH.md`
- `neural/NEURAL_DECISIONS.md`
- `neural/NEURAL_STAGE_TRACKER.md`
- `neural/research/SEPARATION_FOUNDATIONS.md`
- `neural/research/prototype/PRELIMINARY_CURRICULUM.md`
- `neural/research/DNR_FROZEN_PARTIAL_ACQUISITION.md`
- `neural/research/DNR_SELECTIVE_ACQUISITION_CHECKPOINT.md`
- `neural/research/prototype/N3_SOURCE_ORACLE.md`
- `neural/research/cluster_texture_pilot/README.md`

Read relevant source code, experimental receipts and subsequent commits as well.

The original master prompt and its explicit corrections remain authoritative. This continuation reinforces them using the preliminary prototype evidence.

**There is currently evidence that the tiny GRU struggles with separation, but no experimental evidence that a properly adapted LiteCASS architecture cannot satisfy the latency requirements.**

This is a central correction to the research direction.

The absence of verified official LiteCASS weights, reusable implementation code or interactive streaming qualification does not establish architectural infeasibility.

The temporary GRU architecture was originally an engineering scaffold for validating causal processing, gradients, streaming state and reconstruction. It was useful for preliminary learning experiments, but its failures must not be generalized to the intended architecture.

Do not continue indefinitely optimizing the GRU simply because it already exists.

## 3. Audit the existing environment and recover progress

Determine what is actually available in this Codex Cloud environment.

Inspect:

- Repository checkout and branch state.
- CPU, RAM, storage and any available GPU resources.
- Python, PyTorch, NumPy, FFmpeg and FFprobe.
- .NET SDK and existing renderer build dependencies.
- Network access and permitted acquisition methods.
- Previously acquired datasets and source recordings.
- Private model checkpoints and optimizer states.
- Existing training receipts and evaluation results.

Do not assume Dot's private cloud files transferred into this environment.

The existing environment configuration may be reusable while individual task files remain isolated.

Recover legitimately available verified assets. If private checkpoints or recordings are unavailable, report that explicitly and reproduce only the necessary missing prerequisites through authorized methods.

Do not claim exact training resumption when the original checkpoint is unavailable.

Preserve verified findings even if their private artifacts cannot be recovered.

## 4. Preserve the intended product architecture

The preferred design remains:

### Network 1: Dialogue separation

Joint stereo mixed audio → dialogue estimate and non-dialogue residual.

### Network 2: Music and physical-effect separation

Actual Network 1 residual → music estimate and physical-effect estimate.

### Network 3: Tactile enhancement

Physical-effect evidence → enhanced tactile relevance, intensity, timing, attack/decay, texture, transients and rich independent left/right spatial features.

### Existing rendering and output pipeline

Use the existing HapticBridge spatial renderer and hardware-specific profiles. Do not reinvent device protocols or replace verified rendering components unnecessarily.

Preserve:

- Joint stereo processing.
- Independent left/right output.
- Absolute and relative intensity.
- Relevant phase and timing information.
- Spatial coherence and movement.
- Native authored haptics priority.
- Exclusive game-engine haptics priority.
- Deterministic fallback.
- Original listening audio.
- Existing hardware profiles and supported output formats.

The neural system is an optional mixed-audio fallback. It must not interfere with the primary game-engine path or offline adaptive profiling.

## 5. Establish a proper causal LiteCASS-inspired candidate

Read the published methodology:

https://arxiv.org/html/2609.23453v1

Use the existing research findings concerning TIGER, DBS-TIGER, BandIt and other relevant architectures.

Reference sources include:

https://github.com/JusperLee/TIGER

https://huggingface.co/JusperLee/TIGER-DnR

https://github.com/JusperLee/Dynamic-Band-Splitting

https://huggingface.co/JusperLee/DBS-TIGER-DnR

Investigate and implement a reasonably scaled, genuinely causal or bounded-lookahead LiteCASS-inspired stereo U-Net cascade.

Do not blindly reproduce an offline architecture.

Investigate:

- Causal convolution.
- Frequency-axis downsampling and upsampling.
- Multiscale spectral feature extraction.
- Local frequency structure.
- Persistent temporal state.
- Feature caching.
- Bounded receptive fields.
- Efficient streaming reconstruction.
- Phase-aware source estimation.
- Appropriate residual pathways.
- Joint stereo feature processing.

Retain the small GRU as a lightweight comparison baseline.

Also preserve the original requirement to compare a simpler direct three-stem separator and suitable legally reusable pretrained alternatives.

Pretrained alternatives may be valuable quality baselines even when their original offline latency prevents direct deployment.

Do not assume weights transfer between incompatible architectures.

The three-network design is the preferred hypothesis, not an unquestionable conclusion. Material deviations require fair comparative measurements and explicit reporting.

## 6. Incorporate the existing prototype evidence

Do not repeat previous failures without a new measured hypothesis.

### Input conditioning

The original signed spectral inputs were extremely small relative to network biases.

Investigate retaining the successful aspects of:

- Fixed-scale signed asinh conditioning.
- Explicit log-magnitude features.
- Phase-sensitive representations.
- Balanced active/absent source objectives.

These transformations must preserve absolute intensity information.

Do not introduce inference-time per-source or independent channel normalization that destroys physical intensity or spatial relationships.

### Semantic recognition and amplitude shortcuts

Explicit spectral source-role supervision improved development recognition from 13/36 to 28/36.

Role-independent amplitude augmentation improved isolated physical-effect retention from 64/120 to 80/120.

Further transient training improved physical retention to 84/120 but increased unwanted speech leakage to 36.6% of speech reference RMS.

This demonstrates that physical retention alone is insufficient.

Use balanced source diversity, explicit recognition supervision and role-independent amplitude augmentation to improve semantic discrimination without retaining excessive speech or music.

The objective is simultaneous improvement in physical preservation and nuisance rejection.

### Phase reconstruction

The corrected quiet-overlap evaluation produced:

- Learned separator: 1/196 strict tactile blocks.
- Existing deterministic V2: 9/196.
- Clean-informed real-mask projection: 36/196.
- Clean-informed bounded-complex projection: 133/196.

The complex representation demonstrated substantial diagnostic potential.

These clean-informed projections use privileged reference information and are not deployable separator results.

Investigate phase-aware reconstruction as part of the new architecture rather than repeatedly attaching small correction heads to the existing struggling GRU.

Evaluate the ability of multiscale and frequency-local features to predict useful complex corrections.

Do not assume multiplicative masks can reconstruct arbitrarily cancelled or unobservable source information.

### Acoustic versus tactile objectives

The width expansion, local-frequency branch and Gram-based loss experiments demonstrated that improved acoustic reconstruction does not necessarily improve actual haptic rendering.

Use appropriate combinations of:

- Explicit source recognition.
- Scale-sensitive waveform reconstruction.
- Spectral and phase accuracy.
- Physical-effect intensity preservation.
- Temporal envelope and transient preservation.
- Nuisance leakage penalties.
- Source-relative preservation.
- Stereo and movement preservation.

Determine weighting through controlled experiments, not arbitrary assumptions.

Evaluate acoustic metrics alongside actual existing HapticBridge renderer output.

The renderer is nonlinear. Do not claim an acoustic proxy is an exact tactile objective or pretend the existing renderer is differentiable when it is not.

## 7. Establish real pipeline latency feasibility

Low latency is a fundamental requirement.

However, distinguish:

- FFT window duration.
- Hop interval.
- Algorithmic lookahead and buffering.
- Model execution time.
- Sustained throughput.
- Scheduling delay and jitter.
- Renderer update cadence.
- Transport and controller output delay.

The existing 5 ms rendering cadence is not automatically a 5 ms total neural latency requirement.

Published LiteCASS offline throughput is promising but does not establish interactive latency.

Compare appropriate analysis-window sizes, including 512, 1024 and 2048 samples where justified. Investigate multiresolution analysis and streaming adaptations rather than blindly choosing one window size.

Measure actual:

- Required future samples and algorithmic delay.
- First usable output latency.
- N1, N2 and N3 execution time.
- Median, P95, P99 and maximum processing times.
- Sustained real-time factor.
- Scheduling jitter and deadline misses.
- CPU and memory utilization.
- Queue occupancy and backlog.
- Actual renderer integration.
- Combined end-to-end digital latency.

Derive the justified latency budget from the existing pipeline and interactive requirements.

Do not invent an arbitrary threshold to eliminate the original architecture.

Verify:

- Persistent streaming state.
- Full-sequence versus streaming equivalence.
- Irregular chunk boundaries.
- Long-running continuous sessions.
- Discontinuities and state resets.
- Bounded queues and backpressure.
- Ownership transitions.
- Deadline-miss behavior.
- Correctly aligned deterministic fallback.
- No stale or duplicate haptic output.

Do not block existing capture or rendering threads with neural computation.

CPU inference remains an important compatibility target. GPU and NPU acceleration are optional paths only when supported and verified.

Keep cloud CPU performance, future laptop performance and actual physical controller latency clearly distinguished.

## 8. Fix the infrastructure and curriculum controller first

Before substantive new training, correct the actual infrastructure deficiencies.

The preliminary trainer currently selects curriculum stages through:

`stage = STAGES[cursor // args.steps_per_stage]`

This advances according to optimizer update count rather than demonstrated learning.

Implement an explicit acceptance-based curriculum controller.

Every stage must have:

- Defined learning objectives.
- Predeclared development metrics.
- Appropriate independent development data.
- Actual measured acceptance thresholds.
- Regression requirements for earlier capabilities.
- Failure diagnosis.
- Checkpoint and rollback support.
- Reproducible progression decisions.

Unit tests must prove that failing a stage prevents inappropriate advancement.

Verify actual optimizer updates, gradients, data loading, on-demand generation, deterministic scheduling, checkpoint recovery, training/inference equivalence and actual renderer evaluation through a miniature end-to-end run.

Fix infrastructure before substantive training, but do not use infrastructure work as another indefinite substitute for actual learning.

## 9. Restore the original curriculum

Follow the original curriculum and acceptance methodology.

### Phase 0 — Engineering and learnability

Verify implementation correctness, gradients, actual optimization, small-set fitting, checkpoint recovery and causal inference.

### Phase 1 — Isolated recognition

Learn to recognize isolated dialogue, music and physical effects.

Physical effects must retain meaningful intensity, duration, envelope, timing and transient structure.

Dialogue and music must not create excessive false physical output.

Do not advance simply because the training loss decreases.

### Phase 2 — Simple simultaneous sources

Start with comparable-volume combinations.

Learn dialogue/effects and music/effects separation before severe masking becomes the primary training problem.

Retain isolated replay and verify that earlier recognition remains intact.

### Phase 3 — Representative DnR mixtures

Establish meaningful separation performance on independent real recordings and official representative DnR scenes.

### Phase 4 — Static stereo

Train and verify preservation of independent directions, relative intensities, phase relationships and spatial coherence.

### Phase 5 — Difficult static mixtures

Introduce quiet physical effects, dominant dialogue/music, overlapping frequencies, ambiguous sources, varying source counts and complex stationary scenes.

### Phase 6 — Dynamic spatial sources

Introduce moving sources, continuous trajectories, changing positions, distance, listener movement and dynamic overlap as the final major acoustic difficulty.

### Phase 7 — Consolidation

Preserve previous capabilities, address measured weaknesses and verify robust integrated performance.

Use explicit development-based progression gates.

If a phase fails, diagnose whether the cause is data diversity, representational limitations, insufficient model capacity, defective supervision, optimization, loss imbalance, implementation defects or evaluation errors.

Later-stage exploratory diagnostics are permitted when necessary to investigate a specific hypothesis. They do not constitute successful curriculum advancement.

Do not repeatedly tune the same tiny development panel without acquiring additional evidence.

Do not arbitrarily terminate a genuinely improving prototype because it reaches an unsupported fixed optimizer-step count.

Guide continuation through convergence, validation, computational feasibility and actual measured progress.

Compare curriculum learning against matched ordinary training with equivalent data and computational resources as originally requested.

## 10. Restore the dataset strategy

DnR v3 remains the mandatory primary representative dataset.

Official sources:

https://github.com/kwatcharasupat/divide-and-remaster-v3

https://github.com/kwatcharasupat/divide-and-remaster-v3/wiki/Getting-the-Dataset

https://github.com/kwatcharasupat/divide-and-remaster-v3/wiki/Licenses

https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual

Preserve the pinned official dataset revision, exact source manifests, attribution strategy, validated hashes and source-family checks.

The latest integrated checkpoint reported 26/630 verified files in the frozen 105-scene representative panel, with no complete scenes. Verify actual availability rather than assuming these files remain present in the new environment.

The earlier curriculum used approximately three minutes of underlying training recordings, including procedural music. On-demand mixtures do not eliminate the need for diverse original recordings.

Continue legitimate acquisition of DnR constituent recordings and authorized supplementary datasets identified by the original prompt.

Relevant sources include:

- FSD50K.
- Free Music Archive.
- LibriSpeech.
- MUSAN.
- Meta Open Sound.
- BigSoundBank.
- Other independently authorized suitable recordings.

Prioritize diverse real dialogue, languages, speakers, music genres, physical effects, quiet effects, difficult nuisance sources and genuine stereo material.

Integrate the additional dialogue and transient recordings already acquired by Dot where legitimately recoverable and appropriate. Do not merely document potentially useful data without subsequently using it in authorized experiments.

Restore reproducible on-demand generation with:

- Variable scene lengths.
- Multiple simultaneous sources.
- Independent timing and overlap.
- Shared consistent mastering.
- Diverse source levels.
- Independent static positions.
- Later continuous trajectories.
- Distance attenuation.
- Appropriate environmental transformations.
- Exact aligned reference stems.
- Source identity and event metadata.

Prevent shortcuts based on source category, amplitude, channel distribution, recording format, spatial position or synthetic versus real domain.

Maintain source-family independence and the frozen final evaluation panel.

The representative DnR gate is mandatory for representative POC qualification. It must not unnecessarily prevent legitimate earlier learning experiments.

Do not substitute another primary dataset without authorization.

Do not bypass genuine environment restrictions, fabricate rights evidence or download prohibited recordings.

If complete representative acquisition is blocked, document the exact blocker and continue independent architecture, infrastructure and legitimate preliminary learning work.

## 11. Restore Network 3 research

Network 3 must learn useful tactile enhancement, not merely coarse acceleration-energy prediction.

The previous 250 ms texture experiment demonstrated optimization but did not establish robust unseen-material improvement, accurate transients, meaningful controller output or spatial preservation.

Treat that work as supplementary research only.

Investigate suitable supervision from:

https://doc.wyvrn.com/docs/interhaptics-sdk/haptic-composer/

https://github.com/WyvrnOfficial/HapticComposer

https://github.com/Iris1215/Sound2Hap

https://huggingface.co/datasets/yinanli1215/Sound2Hap

Verify actual training and distribution rights.

Sound2Hap's noncommercial license and proprietary WYVRN material must not be assumed eligible for commercial-intended model training.

Investigate independent tactile targets, suitable paired recordings and human preference supervision where legitimately available.

Train Network 3 independently on correctly separated physical effects first.

Establish whether learned enhancement improves on the existing deterministic renderer before introducing upstream separation errors.

Preserve the previous spatial research findings:

- Per-band direction preservation does not guarantee correct aggregate direction.
- Fixed global pan may prevent legitimate independent source changes.
- Correct direction is insufficient if quiet physical effects disappear.
- The nonlinear renderer's marginal output is not necessarily an independently recovered source.

Investigate source-aware and time-aware objectives, intensity calibration, transient preservation, attack/decay, spectral texture and rich independent left/right outputs.

Do not introduce arbitrary amplification, excessive conservative attenuation or unsupported spatial information.

Preserve the existing renderer and hardware-specific output translation.

After independently demonstrating enhancement potential, train with actual separator outputs. Only perform joint fine-tuning when evidence supports it, retaining appropriate intermediate supervision.

## 12. Independent verification and division of work

Where supported, delegate distinct workstreams to appropriate agents:

### Architecture agent

Investigate the causal LiteCASS adaptation, multiscale representation, phase-sensitive reconstruction, model capacity and latency-quality trade-offs.

### Infrastructure agent

Correct curriculum enforcement, data loading, training, checkpointing, reproducibility and evaluation.

### Dataset agent

Investigate legitimate acquisition, source diversity, provenance, family independence and representative coverage.

### Network 3 agent

Investigate tactile supervision, spatial preservation, enhancement architecture and actual renderer comparisons.

### Independent reviewer

Challenge assumptions, instruction compliance, architectural decisions, dataset shortcuts, experimental validity, latency claims and acceptance verdicts.

The independent reviewer must not merely summarize the implementation agents' claims.

Ask reviewers to actively find counterexamples and reproduce important results where possible.

For major milestones, perform:

1. Implementation and actual execution.
2. Independent adversarial review.
3. Corrections and repeated verification.

Coordinate repository writes and avoid conflicting changes.

Use stronger available models for unresolved difficult decisions when genuinely beneficial.

Do not use delegation overhead as an excuse to make no implementation progress.

## 13. Acceptance and experimental discipline

Preserve the original final production requirements, including at least:

- 90% physical-effect retention.
- 90% quiet-effect recall.
- 15 dB dialogue suppression.
- 15 dB music suppression.
- Applicable spatial, timing, latency and reliability requirements.

Use appropriately scoped preliminary POC criteria established before evaluation.

Do not weaken thresholds after observing disappointing results.

Compare against:

- Existing deterministic V2.
- Clean-informed reference.
- Existing lightweight GRU.
- Causal LiteCASS-inspired cascade.
- Simpler direct separator.
- Suitable pretrained separation alternatives.
- Separator plus deterministic renderer.
- Integrated separator and learned enhancement.

Distinguish real learning from memorization, synthetic-fixture success, engineering verification and privileged oracle results.

The representative POC requires meaningful independent performance improvements, actual streaming feasibility and credible renderer integration.

Do not report physical perceptual qualification without actual later hardware and preference testing.

Do not declare GO if critical evidence is absent.

## 14. Required execution sequence

Proceed in the following order:

1. Configure the available Codex harness, goal and useful skills.
2. Audit the original requirements and current environment.
3. Recover and preserve existing verified research.
4. Fix the actual training infrastructure and curriculum controller.
5. Implement the causal LiteCASS-inspired candidate and appropriate comparisons.
6. Verify engineering correctness and credible low-latency feasibility.
7. Conduct actual matched preliminary learning experiments.
8. Progress through the original acceptance-based curriculum.
9. Continue legitimate representative data acquisition independently.
10. Conduct Network 3 research independently where prerequisites permit.
11. Complete representative POC and integrated evaluation when supported by actual evidence.
12. Obtain independent review and correct substantive findings.
13. Prepare the production workflow only after representative POC GO.
14. Commit and push verified progress and produce a self-contained continuation handoff.

Do not restart completed research unnecessarily.

Do not stop after completing a single stage when additional authorized work remains feasible.

## 15. Reporting, persistence and handoff

Maintain and update:

- Original requirements tracker.
- `NEURAL_DECISIONS.md`.
- `NEURAL_STAGE_TRACKER.md`.
- Architecture documentation.
- Dataset and source-rights manifests.
- Experimental configurations and receipts.
- Training and evaluation results.
- Exact reproducibility commands.
- `NEURAL_CODEX_CONTINUATION.md`.
- POC verdict and unresolved blockers.

Every major decision must identify:

- Original requirement.
- Proposed implementation or deviation.
- Alternatives.
- Measured justification.
- Assumptions.
- Uncertainties.
- Quality and latency implications.
- Reviewer findings.
- Acceptance or rejection verdict.

Report material deviations explicitly. Do not silently change the research objective.

Commit and push recoverable milestones to the dedicated research branch when supported by available permissions. Do not merge into production branches or overwrite unrelated work.

Keep original audio, private model weights, credentials and sensitive data out of Git.

Preserve resumable checkpoints and record their actual storage locations and availability.

If usage limits or environment restrictions interrupt execution, leave a precise continuation record containing the latest commit, completed work, actual evidence, outstanding tasks and next executable commands.

Do not assume future agents can access private environment artifacts.

## 16. Boundaries

All work remains in the Codex Cloud environment.

Do not access my laptop.

Do not initiate production-scale training.

Do not publish releases.

Do not activate unqualified models.

Do not modify HapticBridge 2.x maintenance work, game-engine integration or offline profiler functionality.

Do not create unauthorized API expenses or bypass platform restrictions.

Continue all legitimate unaffected tasks when an individual component is blocked.

The objective is not to produce another engineering scaffold, conditional launcher or documentation-only checkpoint.

**The objective is to demonstrate a competent, low-latency neural haptics pipeline following the original research direction, using the existing prototype's failures and discoveries to improve that direction—not replacing it with whichever temporary architecture was easiest to implement.**

Begin execution now. Configure the goal and available research capabilities, inspect the actual environment and repository, then proceed directly into the required corrective implementation and experiments.