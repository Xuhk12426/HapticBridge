> **Preserved historical research specification — suspended.** The maintainer suspended custom direct neural-haptics research/training on Dec 29, 2026. Do not treat the original instructions below as authorization to train, deploy or activate those models. The current authoritative shipping architecture is [3.0.0 architecture](../docs/3.0.0_ARCHITECTURE.md): primary authorized game events, offline engine-only adaptive profiles, and an eventual qualified separation-only AI fallback feeding the shared deterministic renderer. The maintainer further deferred the separation-only research milestone on Dec 30. The historical direct-neural latency targets below remain intact as historical requirements, not an assumed end-to-end separator latency cap; the 5 ms renderer block interval does not fix future separator delay. Reevaluate separator alignment and latency on a separate authorized milestone. All original text below is retained unchanged for future authorized research continuation. No expensive training is authorized by this archive.

HapticBridge — Production Neural Haptics Engineering and Training Preparation

Treat this entire instruction as the authoritative project specification.

Before beginning implementation, read the complete instruction, inspect the current repository, formulate your own concise goal within the goal command’s 4,000-character limit, and invoke the slash goal command yourself.

The concise goal must reference and remain subordinate to this complete specification. Do not discard requirements simply because they cannot fit inside the goal command.

Persist the complete requirements, execution plan, acceptance criteria, technical decisions and progress tracker in the development repository so context compaction, session interruption, usage limits or agent handoff cannot cause requirements to disappear.

Use Astra High for difficult architectural decisions, engineering implementation and complex verification. Delegate routine acquisition, testing, research and documentation to less expensive reasoning configurations when available and appropriate.

Use relevant skills, tools, subagents and supported slash commands independently. Acquire additional relevant skills when necessary. Do not unnecessarily request my input for ordinary engineering decisions.

1. Primary objective

Prepare and implement the complete production-level neural haptics training infrastructure for HapticBridge, including:

* Independent technical research.
* Cloud dataset acquisition and preparation.
* Automatic local Steam game audio acquisition.
* Neural architecture selection.
* Production training infrastructure.
* Actual HapticBridge renderer integration.
* Automated evaluation and optimization.
* Persistent autonomous local execution.
* Independent verification.
* A single-prompt handoff for local Codex.

The ultimate objective is to produce the best possible AI-assisted haptic feedback within reasonable consumer hardware constraints.

This is production engineering, not another disposable prototype.

Do not stop at documentation, theoretical recommendations, mock implementations, incomplete scaffolding or unverified claims of functionality.

The expensive production training campaign will run on my laptop after cloud preparation and independent review are complete.

2. Fundamental design principle: haptic quality, not audio quality

This is NOT conventional audible source separation.

The processed signal is exclusively for haptic generation. The player’s original listening audio must remain completely untouched.

Audible reconstruction quality is irrelevant.

The AI may aggressively:

* Distort the private haptics signal.
* Remove entire frequency regions when justified.
* Suppress or eliminate unwanted audio components.
* Transform waveform structure.
* Remap frequencies into tactilely meaningful representations.
* Compress the full acoustic spectrum into the available actuator spectrum.
* Reconstruct meaningful attack, sustain and release envelopes.
* Modify spectral and temporal representations.
* Separate spatially distinguishable components.
* Generate tactile-specific feature representations.
* Reconstruct physically meaningful textures and modulation patterns.
* Discard information that does not contribute to tactile feedback.
* Use nonlinear transformations when they demonstrably improve tactile representation.
* Produce signals that would sound completely unnatural or unpleasant if played through speakers.

There is no requirement for the intermediate signal to sound good, resemble the original audio waveform, preserve musical fidelity or maintain speech intelligibility.

The output can be fundamentally different from the original acoustic signal.

Optimize exclusively for the quality, accuracy, detail, responsiveness and physical meaningfulness of the resulting haptics.

However, aggressive transformation must not become arbitrary amplification, fabricated physical events, misleading spatial information, continuous unnecessary vibration or exaggerated intensity.

Preserve the underlying physical meaning and relative importance of the original events wherever reasonably inferable.

3. Required haptic behavior

The resulting system should:

* Aggressively suppress dialogue-driven vibration.
* Aggressively suppress background music-driven vibration.
* Preserve meaningful physical effects occurring simultaneously with dialogue and music.
* Preserve quiet footsteps, subtle mechanical effects and weak environmental events.
* Preserve impacts, explosions, engines, movement, machinery and other meaningful events.
* Preserve short transients and sustained physical activity.
* Extract meaningful information from the entire available audio spectrum, including high-frequency effects.
* Translate frequencies outside actuator capabilities into meaningful tactile representations.
* Preserve relative intensity, temporal detail and lateral direction.
* Preserve useful textures and modulation patterns where supported.
* Avoid excessive masking of uncertain but potentially useful physical effects.
* Avoid constant vibration caused by background music or dialogue.
* Respect native game-authored haptics.
* Respect user strength settings, controller-specific calibration and actuator limitations.

Do not merely extract traditional bass frequencies.

Do not treat loudness as equivalent to physical importance.

Do not assume that high-frequency audio is irrelevant to haptic feedback.

Do not claim physically faithful reproduction of information that the available audio or actuator hardware cannot represent.

4. Inspect the existing HapticBridge implementation

Repository:

https://github.com/Xuhk12426/HapticBridge

Inspect the current development branch, relevant implementation history, requirements, trackers, verification reports and existing production signal paths.

The known development branch is dev/2.7.0-prototype. Verify its current status rather than assuming historical branch names and commits remain authoritative.

Understand the actual implementation of:

* V1 legacy haptics.
* V2 spatial haptics.
* Full-spectrum spectral analysis.
* Fine-band steering.
* High-frequency tactile mapping.
* Temporal and transient processing.
* Native authored haptic arbitration.
* Static game-specific profiles.
* Offline Qwen profiling.
* Adaptive setup.
* Incremental profile optimization.
* Game library and game launching.
* Local and wireless rendering.
* Profiles E, F and G.
* Android provider translation.
* Existing custom intensity curves.
* Controller-specific output limits.
* Apollo and Artemis integration.
* Existing diagnostics and verification infrastructure.

Preserve working functionality and existing engineering decisions unless independently verified evidence establishes that a correction is necessary.

Do not replace existing infrastructure simply because implementing something new appears easier.

Reconcile actual local 2.6.5 development changes when they become available on the laptop. Do not invent or assume their contents.

Do not modify the stable branch, signing keys or production update infrastructure unnecessarily.

5. Distinguish the two AI systems

HapticBridge must retain two independent AI systems with clearly differentiated responsibilities.

A. Real-time neural haptics model

A lightweight model operating during gameplay.

Responsibilities:

* Analyze game audio.
* Recognize unwanted dialogue and music.
* Protect physically meaningful events.
* Transform useful spectral and temporal information.
* Improve tactile output.
* Operate within strict real-time processing constraints.

This model must be practical on ordinary supported consumer CPUs.

B. Existing offline AI profiler

The existing local Qwen-based profiling and adaptive setup infrastructure.

Responsibilities:

* Game-specific investigation.
* Profile generation.
* Static routing adjustments.
* Evidence-based game optimization.
* Incremental profile refinement.

The offline profiler must remain separate from the lightweight real-time model.

Do not require the large Qwen model to run continuously during gameplay.

Do not accidentally replace the existing profiler with the new real-time model.

Ensure that the offline profiler and static game profiles can coexist with, and where appropriate account for, the new neural processing.

Test their independent and combined contributions.

6. Independent architecture research

Research relevant modern and established techniques for:

* Causal audio processing.
* Dialogue, music and sound-effect discrimination.
* Real-time source separation.
* Lightweight temporal neural networks.
* Tactile-specific feature extraction.
* Perceptual and actuator-aware signal transformation.
* Spectral remapping.
* Spatially constrained source discrimination.
* Efficient CPU inference.
* ONNX deployment.
* INT8 optimization.

Do not blindly adopt an existing conventional audio-separation architecture.

Research systems such as DeepFilterNet, speech/music/effects separation research and comparable efficient neural processing architectures as technical references.

Use research findings to inform original engineering decisions.

Do not copy proprietary algorithms or assume an implementation is suitable merely because it performs well in conventional audio benchmarks.

7. Architecture candidate selection

Implement a common evaluation interface for several viable lightweight architectures.

Investigate:

* Causal GRU networks.
* Depthwise temporal convolutional networks.
* Hybrid TCN-GRU architectures.
* Frequency-band split networks.
* Compact direct tactile feature extraction.
* Hybrid neural and deterministic DSP.
* Conventional audio separation only where it provides a meaningful advantage.
* Improved deterministic DSP as a mandatory non-neural baseline.

Start with approximately 50,000–500,000 parameters as an exploratory range.

Do not treat this range as an arbitrary restriction. Smaller or larger candidates may be selected if evidence demonstrates a superior quality, efficiency and deployment trade-off.

Initial design targets:

* 48 kHz stereo input or equivalent extracted features.
* Entire available frequency spectrum.
* Approximately 5 ms processing intervals.
* Causal operation.
* Zero future lookahead.
* Approximately 100–500 ms of past context as an initial exploration range.
* CPU-based real-time inference.
* ONNX-compatible deployment.
* FP32 reference implementation.
* INT8 optimization when beneficial.
* No mandatory GPU, NPU or cloud dependency during gameplay.

Select architecture based on actual haptic quality, suppression, retention, temporal accuracy, spatial accuracy and deployment performance.

Do not select solely by training loss, model size, conventional separation accuracy or audible reconstruction quality.

8. Do not unnecessarily reconstruct audio

Explicitly compare:

1. Conventional separated audio.
2. Frequency-dependent attenuation masks.
3. Direct tactile-relevant spectral features.
4. Direct temporal and tactile feature representations.
5. Hybrid neural features combined with existing deterministic rendering.

The model does not necessarily need to generate a conventional filtered audio waveform.

It may provide directly usable spectral information, attenuation values, confidence estimates, temporal envelopes or other tactile-specific representations.

If direct feature extraction improves output quality or efficiency, prefer it over unnecessary waveform reconstruction.

Reuse existing V2 signal analysis where advantageous.

Avoid duplicating spectral analysis, unnecessary FFT operations, excessive buffering or expensive reconstruction that does not benefit the controller output.

9. Spatial preservation and theoretical feasibility

Investigate the limitations of:

* Linked-stereo attenuation.
* Constrained independent-channel attenuation.
* Mid/side-aware processing.
* Spatially conditioned feature extraction.
* Other efficient approaches supported by evidence.

Use isolated source stems to calculate theoretical best-case results for proposed representations before expensive training.

Explicitly test:

* Dialogue on the left with physical effects on the right.
* Music and physical effects occupying the same frequency.
* Simultaneous opposite-direction effects.
* Centered effects beneath lateral dialogue.
* Moving sources.
* Reverberant sources.
* Diffuse stereo fields.
* Anti-phase signals.
* Ambiguous directional evidence.

If an ideal version of the proposed representation cannot satisfy reasonable haptic requirements, do not waste the production training campaign attempting to overcome a fundamentally insufficient architecture.

Improve the representation before committing to full training.

Do not fabricate direction, elevation, front/back position or distance from insufficient stereo evidence.

Preserve uncertainty where spatial information is genuinely ambiguous.

10. Cloud dataset acquisition

Acquire and prepare as much useful eligible audio as possible in the cloud.

Research and verify suitable sources including:

* FSD50K.
* DnR and its appropriate mirrors or source collections.
* LibriSpeech.
* MUSAN.
* Meta Open Sound.
* BigSoundBank.
* Openly licensed game audio.
* Free downloadable games.
* Freeware games.
* Open-source games.
* Independently downloadable game-development audio assets.
* Additional relevant datasets discovered through research.

Do not restrict acquisition to this list.

Prioritize realistic game audio where suitable.

Download eligible games in the cloud when their accessible audio assets provide substantial training value.

Avoid downloading complete games when the relevant assets can be acquired independently.

Verify current availability, archive integrity, licensing and actual audio contents.

Free-to-play does not automatically establish unrestricted asset usage rights. Maintain appropriate source eligibility and distribution checks.

Do not bypass DRM, acquire pirated material or publicly distribute proprietary extracted assets.

11. Automatic local Steam game acquisition

Implement an automatic Steam scanner that operates on my laptop during local preparation.

It must:

* Discover all Steam library folders.
* Identify installed games.
* Inspect accessible game audio assets.
* Detect supported audio formats and middleware.
* Extract or directly read eligible audio.
* Support common audio formats and applicable Wwise, FMOD and other game audio containers.
* Preserve original sample rates, channels, bandwidth and dynamic range.
* Classify assets using metadata, filenames, directory structure and appropriate offline analysis.
* Identify uncertain classifications.
* Record unsupported formats instead of silently ignoring them.
* Avoid unnecessary duplication of game files.
* Operate without modifying game installations.
* Avoid game process injection and unauthorized DRM circumvention.

No manual selection of every game should be necessary.

Use read-only acquisition wherever possible.

The training system must still operate if particular games are unsupported or unavailable.

Maintain asset provenance and applicable usage eligibility separately from discovery.

Do not upload proprietary extracted game audio to GitHub or public dataset storage.

12. Dataset coverage

Initial unique source audio objectives:

* Dialogue: 50–100 hours.
* Music: 50–100 hours.
* Physical effects: 20–50 hours.
* Environmental sounds: 20–40 hours.

These are acquisition objectives, not rigid quotas or arbitrary upper limits.

The final dataset should prioritize quality, diversity, domain relevance and storage efficiency rather than merely maximizing hours.

Include:

* Multilingual dialogue.
* Shouting and whispering.
* Emotional voices.
* Singing.
* Radio and distorted communications.
* Breathing.
* Different speaker characteristics.
* Orchestral and electronic music.
* Bass-heavy music.
* Percussion resembling impacts.
* Combat soundtracks.
* Footsteps.
* Machinery.
* Engines.
* Mechanical interactions.
* Impacts and explosions.
* Environmental events.
* Weather.
* Movement.
* Ambient sounds.
* UI effects.
* Quiet and subtle physical effects.
* Sustained physical effects.
* Short high-frequency transients.
* Ambiguous sounds.

Do not treat every sound belonging to a particular category as universally useful or unwanted.

Where meaningful distinctions exist, investigate examples such as diegetic music, physical instruments, breathing, character movement and UI events.

Use contextual labeling and appropriate configurable policies rather than introducing unnecessarily rigid assumptions.

13. Dataset quality control

Maintain a machine-readable dataset manifest.

Record:

* Original source.
* Game or library identity.
* Version or build when available.
* Asset origin.
* Applicable license and eligibility.
* File checksum.
* Audio fingerprint.
* Original sample rate.
* Channel count.
* Actual bandwidth.
* Duration.
* Semantic labels.
* Classification confidence.
* Dataset partition.
* Processing history.

Implement:

* Exact deduplication.
* Near-duplicate detection.
* Cross-dataset deduplication.
* Reused sound-pack detection where practical.
* Corrupt-file rejection.
* Silence detection.
* Clipping analysis.
* Audio quality checks.
* Classification quality auditing.
* Source and class balancing.
* Genuine bandwidth verification.

Do not classify upsampled 16 kHz audio as genuine full-spectrum source material.

Do not treat synthetic stereo as equivalent to independently recorded native stereo.

Audit automatically inferred labels using stratified samples and independent checks.

Quarantine uncertain or low-quality material when necessary.

Do not allow a single game, franchise, sound library or synthetic source to dominate training.

14. Independent dataset partitioning

Use approximately:

* 80% training.
* 10% validation.
* 10% locked final testing.

Partition by independent source groups rather than randomly splitting individual clips.

Keep related recordings, speakers, tracks, sound packs, games and closely related assets together.

Prevent leakage across training, validation and testing.

Maintain an additional external evaluation corpus containing previously unseen games, genres, engines and mixing styles where practical.

Lock the final test corpus before production training.

Do not optimize repeatedly against the locked final test results.

If final-test failures influence subsequent model development, establish a fresh independent holdout before claiming final qualification.

15. Hard storage constraint

My laptop will have approximately 200 GB of newly available storage on the D drive.

The entire local training system must operate within a maximum working allocation of 175 GB while preserving at least 25 GB of free D-drive space.

Use a dedicated working directory such as:

D:\HapticBridge-Training

Initial working allocation:

* Compressed datasets: approximately 110 GB.
* Temporary downloads and extraction: approximately 30 GB.
* Preprocessing and feature caches: approximately 20 GB.
* Checkpoints and recovery: approximately 10 GB.
* Environment, models and reports: approximately 5 GB.

These individual categories may be adjusted within the fixed overall limit.

The 175 GB working ceiling and 25 GB free-space requirement take priority.

Implement:

* Sequential dataset acquisition.
* Independently downloadable shards.
* Resumable downloads.
* Integrity verification.
* Lossless audio compression where appropriate.
* Direct reads from installed games.
* Bounded preprocessing caches.
* Checkpoint rotation.
* Safe cleanup of redundant managed temporary files.
* On-demand mixture generation.
* Dataset shard rotation if the complete corpus exceeds available space.

Do not require hundreds of gigabytes of simultaneous uncompressed audio.

Do not permanently store every generated mixture.

Do not download redundant complete archives unnecessarily.

Preserve representative sampling when rotating shards. Avoid catastrophic forgetting and uncontrolled changes to the training distribution.

Never delete existing game installations, personal files or unrelated directories.

Account for dependency installers and caches that would otherwise default to the C drive.

Verify disk capacity before large downloads or extraction.

16. Realistic automatic mixture generation

Generate training mixtures dynamically.

Progress through:

* Isolated sources.
* Two overlapping sources.
* Three overlapping sources.
* Four overlapping sources.
* Up to eight overlapping sources.
* Additional stress cases when justified.

Retain representative earlier examples throughout the curriculum.

Randomize:

* Source timing.
* Duration.
* Relative strength.
* Stereo direction.
* Movement.
* Reverberation.
* Background conditions.
* Equalization.
* Compression.
* Limiting.
* Radio distortion.
* Bandwidth.
* Source overlap.
* Attack timing.
* Sustained modulation.
* Game-like mastering effects.

Include quiet physical effects beneath loud dialogue or music.

Include bass-heavy music and percussion that resembles physical impacts.

Include high-frequency effects with little meaningful conventional bass.

Preserve exact isolated references and labels where mathematically valid.

Account for nonlinear mixing operations that prevent independently processed stems from adding up exactly.

Use synthetic audio as supplementary material, not as a replacement for realistic recordings.

17. Haptic-specific training objectives

Design losses and validation metrics that optimize actual tactile output.

Investigate appropriate objectives for:

* Physical-effect retention.
* Dialogue suppression.
* Music suppression.
* Quiet-effect recall.
* Temporal fidelity.
* Attack and release accuracy.
* Sustained effect fidelity.
* Relative intensity.
* Spatial consistency.
* Texture and modulation preservation.
* Uncertainty calibration.
* Stability.
* Clean-effect identity preservation.
* Unwanted vibration reduction.
* Controller-aware tactile representation.

Conventional audible reconstruction metrics must not dominate model selection.

The model should be permitted to transform the signal aggressively when this improves actual haptic feedback.

Do not introduce a loss that unnecessarily forces the processed waveform to resemble the audible original.

Use differentiable approximations of the real tactile renderer where practical.

Final acceptance must use HapticBridge’s actual renderer and relevant provider paths, not only a simplified mathematical surrogate.

Select loss weights through documented development experiments.

18. Hardware configuration

My laptop has:

* Intel Core Ultra 5 125H.
* 24 GB system RAM.
* NVIDIA RTX 2080 with 8 GB VRAM through Thunderbolt.
* Intel Arc integrated graphics.
* Intel NPU.
* YMTC PC300 NVMe storage.

Use the RTX 2080 as the primary neural training device.

Use CUDA and FP16 Tensor Cores where appropriate.

Verify compatibility with the chosen PyTorch, CUDA and acceleration libraries.

Use the CPU for:

* Audio decoding.
* Data acquisition.
* Preprocessing.
* Dynamic mixing.
* Augmentation.
* Prefetching.
* Dataset management.
* CPU inference benchmarks.

Do not use the Intel iGPU or NPU for production training unless independently demonstrated to provide a substantial benefit and explicitly approved.

Leave the iGPU available for normal desktop operation and browser acceleration.

Optimize useful training progress per hour rather than maximizing utilization as an end in itself.

19. Fixed resource limits

Keep resource management simple.

I need sufficient resources for ordinary casual web browsing while training runs, but generous headroom is unnecessary.

Use the following fixed initial limits:

* Maximum training-related system RAM: 12 GB.
* Minimum available system RAM: 4 GB.
* Maximum training-related CPU utilization: approximately 75%.
* Training CPU priority: below normal.
* RTX 2080 VRAM target ceiling: 7 GB.
* RTX 2080 compute utilization: unrestricted within safety limits.
* GPU temperature target ceiling: 80°C.
* Intel Arc iGPU: reserved for ordinary desktop use.
* Intel NPU: unused.
* Maximum training storage: 175 GB.
* Minimum free D-drive space: 25 GB.

Enforce practical limits through bounded workers, cache sizes, appropriate process controls and simple monitoring.

Where exact hardware enforcement is unavailable, document the implementation limitation and use reliable monitoring with checkpoint-and-pause behavior.

Do not implement an elaborate adaptive resource scheduling system.

If a safety threshold is exceeded, throttle or safely pause and resume when conditions permit.

Do not disable hardware thermal protections or modify unrelated system settings.

Pause safely if AC power or the eGPU becomes unavailable.

20. Local hardware preflight

Before the expensive production campaign, perform a short measured preflight.

Measure:

* CUDA compatibility.
* Mixed-precision functionality.
* GPU memory consumption.
* GPU throughput.
* CPU utilization.
* RAM consumption.
* Data-loading stalls.
* Disk throughput.
* Thunderbolt transfer overhead.
* Thermal behavior.
* Training stability.
* ONNX export compatibility.
* Preliminary CPU inference latency.

Automatically select suitable:

* Batch size.
* Gradient accumulation.
* Worker count.
* Prefetch depth.
* Sequence length.
* Cache sizes.
* Compatible acceleration kernels.
* Mixed-precision configuration.

Avoid unnecessary CPU/GPU synchronization and small transfers.

Verify that the training process respects the fixed resource constraints.

Do not begin the full campaign if preflight reveals unresolved fundamental failures.

21. One adaptive production training campaign

Implement a single autonomous training campaign that includes:

1. Environment verification.
2. Dataset acquisition and auditing.
3. Architecture qualification.
4. Initial learning.
5. Progressive mixture complexity.
6. Main production training.
7. Validation-driven refinement.
8. Checkpoint selection.
9. Quantization and deployment optimization.
10. Independent final evaluation.
11. Production candidate packaging.

The campaign may contain internal stages, controlled refinement and quantization-aware fine-tuning.

The objective is to avoid unnecessary complete retraining, not to prohibit evidence-based improvement within the same campaign.

Do not simply restart training from scratch whenever a metric fails.

Retain earlier capabilities during refinement.

Automatically identify weak classes and difficult mixtures through validation.

Select promising checkpoints based on the trade-off between suppression, useful-effect retention, spatial accuracy, tactile quality and runtime performance.

Do not select solely by lowest average validation loss.

22. Training compute budget

Use an initial maximum of approximately 48 hours of GPU training and optimization.

The actual expected duration must be established through measured local throughput and convergence.

An illustrative allocation is:

* Architecture qualification: 10%.
* Main training: 55%.
* Validation-driven refinement: 15%.
* Quantization and optimization: 10%.
* Recovery reserve: 10%.

These allocations are not mandatory.

Use the compute budget efficiently.

Stop earlier when the candidate satisfies qualified acceptance criteria.

Do not continue simply to consume the allocated time.

Do not indefinitely train an unsuccessful architecture.

If the campaign cannot meet its requirements within the budget, preserve all useful checkpoints and report the exact failure.

Do not claim production success merely because the training process completed.

23. Automatic checkpointing and recovery

Implement reliable checkpoint recovery.

Save:

* Model weights.
* Optimizer state.
* Learning-rate scheduler.
* Gradient scaler.
* Random-number states.
* Curriculum stage.
* Dataset manifest identity.
* Dataset position.
* Current training configuration.
* Best validation metrics.
* Relevant recovery metadata.

Use atomic checkpoint creation and integrity verification.

Retain multiple valid recovery generations.

Handle:

* GPU out-of-memory errors.
* Invalid numerical values.
* Interrupted downloads.
* Corrupted dataset shards.
* Corrupted checkpoints.
* Computer restarts.
* Process termination.
* Temporary internet loss.
* eGPU disconnection.
* AC power disconnection.
* Excessive temperature.
* Insufficient memory.
* Insufficient disk space.
* Stalled training.
* Quantization failures.

Use bounded retries.

Do not repeatedly enter the same failed recovery loop.

Produce clear diagnostic reports when automatic recovery is exhausted.

24. Fully autonomous local operation

After I return to my laptop, I should only need to provide Codex one comprehensive execution prompt.

Codex must automatically:

* Fetch and verify the prepared development implementation.
* Reconcile applicable local development changes.
* Configure dependencies.
* Acquire remaining datasets.
* Scan installed Steam games.
* Prepare and audit local audio.
* Merge and deduplicate the dataset.
* Perform hardware and architecture preflight.
* Configure persistent autonomous training.
* Launch the campaign.

Once training starts, it must operate independently of the Codex session.

Training must not depend on:

* Codex remaining open.
* An active ChatGPT conversation.
* Continuous AI usage availability.
* An SSH connection remaining active.
* Continuous manual supervision.

Use a lightweight persistent local supervisor and appropriate Windows Task Scheduler integration where necessary.

Ensure ordinary computer restarts can resume training.

Provide clear local controls for viewing progress, pausing, resuming and safely stopping the campaign.

Keep all routine execution automatic.

Do not force computer restarts.

25. Dot and periodic Codex inspections

After local training begins, Dot should arrange independent Codex inspections approximately every three hours, provided the available integration supports it.

Verify the scheduling mechanism during setup.

If direct Dot-to-Codex scheduling is unavailable, prepare an equivalent local scheduled inspection mechanism, subject to the available permissions and execution capabilities.

Each inspection should examine:

* Training progress.
* Convergence.
* Validation metrics.
* Emerging regressions.
* GPU utilization.
* Temperature.
* Resource-limit compliance.
* Remaining disk space.
* Checkpoint integrity.
* Data-loading performance.
* Unexpected stalls.
* Repeated failures.
* Estimated remaining duration.
* Whether intervention is necessary.

Healthy training must not be interrupted unnecessarily.

The local supervisor should handle routine issues.

Codex should investigate exceptional problems rather than arbitrarily modifying hyperparameters every three hours.

The trainer must remain functional even if periodic AI inspection is unavailable or AI usage limits are exhausted.

26. Model export and optimization

Export a verified FP32 ONNX model.

Investigate:

* Static INT8 quantization.
* Dynamic INT8 quantization.
* Selective quantization.
* Quantization-aware fine-tuning.
* Alternative efficient operators.
* ONNX Runtime threading configuration.
* CPU-specific acceleration.

Do not assume INT8 is always faster.

Measure actual inference performance and tactile quality.

Integrate quantization qualification into the production campaign rather than discovering deployment incompatibilities only after training completes.

If INT8 causes unacceptable quality loss or performance regression, retain FP32 or another independently qualified configuration.

Keep the reference FP32 model available for comparison and recovery.

Do not require GPU or NPU acceleration during ordinary gameplay.

27. Acceptance criteria

Use the following as initial engineering acceptance targets:

* Dialogue-only unwanted haptic attenuation: at least 15 dB.
* Music-only unwanted haptic attenuation: at least 15 dB.
* Unwanted output attenuation in resolvable mixtures: at least 10 dB.
* Isolated useful physical-effect amplitude retention: at least 90%.
* Quiet physical-effect event recall: at least 90%.
* Correct lateral direction for resolvable cues: at least 95%.
* Additional transient latency: no more than 5 ms.
* Clean-effect relative intensity distortion: no more than 10%, unless a deliberate tactile transformation demonstrably improves fidelity.
* Neural inference P99: approximately 2 ms or better on the reference CPU.
* Total per-block processing P99: below 5 ms.
* Native authored haptic interference: no regression.
* Original listening audio modification: zero.
* Invalid or nonfinite output: zero.
* False vibration from digital silence: zero.

These are provisional engineering targets, not established model capabilities.

Define each measurement precisely.

Evaluate feasibility during preflight.

Do not silently weaken requirements to make a poor model pass.

If a target is fundamentally infeasible, provide measured evidence, explain why, investigate alternatives and explicitly document the resulting limitation.

The objective is the best achievable tactile feedback, not arbitrary optimization against one imperfect numerical metric.

28. Independent comparative evaluation

Compare:

* V1 legacy rendering.
* Existing unfiltered V2 rendering.
* V2 with improved deterministic suppression.
* V2 with neural processing.
* V2 with static game profiling.
* V2 with neural processing and static game profiling.
* Clean physical-effect references.

Use identical input, controller settings and comparable test conditions.

Evaluate the actual production rendering path.

Test:

* Individual sound classes.
* Quiet effects.
* Strong effects.
* Complex overlapping mixtures.
* High-frequency effects.
* Sustained activity.
* Spatial movement.
* Opposite-direction sources.
* Ambiguous scenes.
* Previously unseen games.
* Different genres and audio engines.
* Silence.
* Clipping.
* Dropped input.
* Discontinuities.
* Device transitions.
* Native haptic priority.

Report class-specific results, worst-performing groups, percentile distributions and uncertainty where appropriate.

Do not allow excellent average performance to conceal severe failures in individual classes.

Account for nonlinear rendering when defining mixed-source evaluation metrics.

Do not assume that subtracting two rendered signals perfectly isolates the unwanted contribution.

29. Real-time deployment

The production model must operate efficiently on consumer CPUs.

Initial 5 ms processing budget:

* Signal analysis: approximately 0.8 ms.
* Neural inference: approximately 2.0 ms.
* Tactile rendering: approximately 0.7 ms.
* Scheduling and handoff: approximately 0.5 ms.
* Safety margin: approximately 1.0 ms.

These are engineering budget targets, not measured results.

Measure and optimize actual processing costs.

Implement:

* Bounded nonblocking inference.
* Buffer reuse.
* Bounded allocations.
* Stale-result rejection.
* State resets after discontinuities.
* Safe initialization and shutdown.
* Deterministic fallback.
* Model corruption handling.
* Compatibility verification.
* Safe model installation and removal.

The deterministic renderer must continue operating when inference misses its deadline.

Never block time-sensitive haptic processing while waiting for AI.

Never apply stale inference results in a way that produces delayed or unrelated vibration.

Measure analysis-window effects, scheduling overhead, provider buffering and physical actuator delay separately.

A 5 ms processing interval does not establish 5 ms end-to-end latency.

30. Preserve existing HapticBridge functionality

Run comprehensive regression testing for:

* V1 and V2 rendering.
* Native authored haptics.
* Profiles E, F and G.
* Custom intensity curves.
* Full-spectrum detail.
* Spatial steering.
* Existing static game profiles.
* Offline AI profiling.
* Adaptive setup.
* Incremental optimization.
* Game discovery.
* Game launching.
* Local rendering.
* Wireless rendering.
* Controller-only operation.
* Apollo and Artemis integration.
* Hotspot connection behavior.
* Audio capture.
* Connection recovery.
* Session teardown.
* Controller safety limits.
* Model fallback and rollback.

Do not modify Profile E’s established device-specific processing unnecessarily.

Preserve the intended differences between E, F and G.

Do not bypass existing controller calibration or provider limits to artificially improve benchmark results.

The application must remain functional without the neural model installed.

31. User interface requirements

Integrate the new functionality into the existing HapticBridge interface without unnecessary complexity.

Clearly distinguish:

* Real-time neural haptic processing.
* Offline AI profiling.
* Adaptive setup.
* Static game profiles.
* Training and development operations.

Provide appropriate diagnostics and understandable status indicators.

Include loading and progress screens for local profiling and adaptive setup that clearly communicate what the system is doing.

While profiling or adaptive setup is active, prevent HapticBridge-controlled game launching and clearly communicate that the user must wait for the operation to finish.

Apply the appropriate launch restrictions on the Android companion interface as well as Windows.

Preserve existing cancellation and recovery behavior.

Do not falsely claim to block externally launched games when the application can only detect or respond to them.

Do not expose unnecessary technical configuration to ordinary users.

Normal functionality should be easily reachable within three interactions where practical. No feature should require more than five interactions without a documented compelling reason.

Preserve the existing visual design and platform conventions.

32. Cloud preparation requirements

Complete as much as technically possible in the cloud before local execution.

Required cloud deliverables:

* Current repository inspection.
* Technical research.
* Architecture candidate implementation.
* Dataset acquisition infrastructure.
* Eligible cloud game audio acquisition.
* Local Steam extraction tools.
* Dataset processing and auditing.
* Dynamic mixture generation.
* Training implementation.
* Checkpoint recovery.
* ONNX export.
* Quantization infrastructure.
* Actual-renderer evaluation.
* Runtime integration.
* Regression testing.
* Local execution automation.
* Storage-limit enforcement.
* Resource-limit enforcement.
* Persistent supervision.
* Documentation.
* Independent verification preparation.

Execute small-scale end-to-end qualification with actual eligible audio where cloud resources permit.

Demonstrate that:

* Audio acquisition works.
* Dataset processing works.
* Model training learns meaningful distinctions.
* Checkpoint restoration works.
* ONNX export works.
* Runtime inference works in the available environment.
* The actual renderer can consume the selected representation.
* Automated evaluation detects genuine failures.

Do not confuse small-scale training-pipeline qualification with executing the existing offline Qwen profiler.

Preserve the existing boundary deferring real Qwen profiler qualification to local Windows where required.

Do not run the expensive production training campaign in the cloud unless explicitly authorized.

33. Cloud storage and laptop transfer

Do not upload hundreds of gigabytes of audio to ordinary GitHub history.

Use suitable available persistent storage for eligible prepared dataset shards.

Verify actual persistence and transfer capabilities.

Prepare:

* Indexed dataset shards.
* Integrity hashes.
* Source manifests.
* Acquisition priorities.
* Resumable download support.
* Reproducible acquisition instructions.

If cloud storage cannot persist prepared audio, provide verified acquisition scripts that reproduce the dataset on the laptop within the storage constraints.

Do not claim dataset transfer is ready without verifying the mechanism.

Do not upload proprietary locally extracted audio.

34. Evidence-first engineering

For every major engineering decision:

1. Identify the actual problem.
2. Inspect current implementation and evidence.
3. Research relevant technical approaches.
4. Identify assumptions and limitations.
5. Compare viable alternatives.
6. Implement the selected approach.
7. Measure actual behavior.
8. Attempt to falsify the result.
9. Correct discovered deficiencies.
10. Document evidence and remaining limitations.

Do not treat your own previous conclusions as authoritative evidence.

Do not rely exclusively on tests written to confirm your implementation.

Create adversarial cases designed to expose failures.

Inspect actual production code paths.

Distinguish mock tests, deterministic simulations, real inference, native Windows measurements and physical hardware tests.

Do not claim that passing simulated tests establishes real-world haptic quality.

35. Independent verification and Dot handoff

After implementation, prepare the project for an independent Dot review.

Provide:

* Exact development branch.
* Exact commit hashes.
* Complete authoritative specification.
* Requirements tracker.
* Architecture decision records.
* Dataset manifest and eligibility report.
* Test commands.
* Reproduction instructions.
* Raw benchmark results.
* Known failures.
* Deferred verification.
* Open questions.
* Identified risks.
* Explicit qualification boundaries.

Dot should independently challenge the architecture, implementation and evidence.

Do not conceal incomplete work.

Do not label unresolved implementation requirements as future improvements merely to claim completion.

The cloud implementation must remain reviewable and correctable before the expensive local campaign begins.

36. Local Codex handoff

Prepare a separate comprehensive local execution prompt.

It must allow me to return to my laptop, provide one instruction, and have Codex automatically perform all remaining preparation and launch the autonomous campaign.

The local agent should formulate and invoke its own concise goal through the slash goal command, respecting the 4,000-character limit and retaining the full persisted specification.

Include:

* Exact repository and branch.
* Verified preparation commit.
* Environment setup.
* Dataset acquisition.
* Steam scanning.
* Storage limits.
* Resource limits.
* Hardware preflight.
* Training launch.
* Persistent execution.
* Automatic recovery.
* Periodic inspection setup.
* Evaluation.
* Packaging.
* Final reporting.

The local prompt must not rely on undocumented cloud conversation history.

Everything necessary must exist in the repository and verified associated storage.

37. Production candidate deliverables

The completed campaign should ultimately produce:

* A qualified production neural haptics model.
* Verified FP32 ONNX weights.
* Optimized weights where justified.
* Complete training source.
* Automatic dataset acquisition tools.
* Automatic Steam asset scanning.
* Reproducible configuration.
* Dataset provenance and eligibility documentation.
* Checkpoint recovery infrastructure.
* Independent evaluation results.
* Actual-renderer benchmarks.
* CPU, RAM and latency measurements.
* Measured minimum and recommended system requirements.
* Model version and compatibility manifests.
* Runtime integrity verification.
* Safe fallback and rollback.
* Complete integration documentation.
* Known limitations.
* Physical controller qualification procedures.

Do not automatically publish the model as a stable production release.

Physical controller qualification and applicable model distribution checks must occur before making production-quality claims.

No signing keys are required during training preparation.

38. Final completeness and adversarial audit

Before declaring cloud preparation complete, perform a comprehensive completeness audit.

Compare the actual implementation against every requirement in this instruction.

Identify every requirement that is:

* Missing.
* Partially implemented.
* Weakened.
* Misinterpreted.
* Unverified.
* Silently omitted.
* In conflict with existing functionality.

Correct all reasonably fixable deficiencies.

Repeat the audit until no unresolved omission remains without explicit justification.

Then perform an adversarial feasibility audit.

Assume the local production training campaign failed.

Investigate every plausible cause, including:

* Incorrect architecture.
* Insufficient representation capacity.
* Poor data quality.
* Incorrect asset classification.
* Dataset leakage.
* Domain mismatch.
* Insufficient diversity.
* Storage exhaustion.
* RAM exhaustion.
* GPU incompatibility.
* Thermal problems.
* Data-loading bottlenecks.
* Numerical instability.
* Failure recovery defects.
* Poor generalization.
* Weak physical-effect retention.
* Excessive suppression.
* Insufficient suppression.
* Spatial distortion.
* Incorrect intensity.
* Quantization degradation.
* Runtime latency.
* Renderer integration failures.
* Unavailable cloud artifacts.
* Incomplete local handoff.

Establish prevention, detection, acceptance and recovery procedures for each significant failure mode.

Do not invent successful measurements.

Do not describe an untested assumption as a verified result.

Do not claim 100% certainty or guarantee model convergence.

39. Completion standard

Cloud preparation is complete only when the infrastructure is implemented, independently reproducible, appropriately tested, documented, committed to the development branch and ready for independent Dot review followed by local execution.

The production training campaign is complete only when it produces either:

A. A model that satisfies the qualified acceptance criteria and is ready for physical controller validation and eventual release approval.

Or:

B. A precise failure report, preserved checkpoints and evidence-based recommendations explaining why qualification could not be achieved.

A completed script, successful process exit or declining training loss is not sufficient.

My ultimate objective is the highest-quality achievable haptic feedback, not the best-sounding intermediate audio and not merely a functioning AI model.

Be aggressive where justified, conservative where uncertainty affects physical fidelity, and uncompromising about evidence.

Begin by inspecting the repository, preserving this full specification, formulating your own concise goal, invoking the slash goal command yourself, and proceeding independently through the cloud preparation campaign.

## Subsequent instruction

Continue the existing goal. Delegate routine research, verification, and implementation to Dot only if a supported communication mechanism is available. Otherwise, leave focused assignments in a persistent handoff document and continue independently. Dot must independently audit the completed cloud implementation before local training begins. Preserve commit 0556e17, which already implements the profiling progress and launch restrictions, and reuse the dataset pilot at ab30ddc. The real-time neural stage must run before static game profiling, with no double frequency conversion, no changes to listening audio, and native authored haptics bypassed. Train only on verified eligible material; do not fetch protected music from external sources or assume free games confer training rights. Keep the 175 GB storage and hardware limits unchanged. Do not begin full production training in the cloud.
