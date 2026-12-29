# Dot handoff • cloud preparation resumed • no campaign authorization

**Bounded continuation stopped for independent review.** No production or laptop authorization. Use Xuhk12426/HapticBridge dev/2.7.0-prototype. The independently supplied ed698d446dd1b932622da717b8f5a979e914dfba matched GitHub and the checkout. Two unfinished local diagnostics survived the interruption. They were reconciled and committed at fbb9ff3bd87f2590d0d2b74d9e9e528e2b605b69. The code and evidence through ca381edcdcac67bec573be727cebe52df8da7666 are ready for the specific challenges in [REVIEW.md](REVIEW.md). Verify the branch tip before acting.

[All 39 sections and the clarification](SPEC.md) remain binding. Use the [tracker](TRACKER.md), [balanced replay](MEASUREMENT.md), [two-band and reset evidence](GRIP.md) and [independent recording comparison](ATTAINABLE.md). The original quiet-denominator defect is fixed. Dot reports independent confirmation of 4/55 balanced detections, 20/40 exclusions, 17.8567 dB dialogue attenuation on three clips, 4.4983 dB resolvable off-window attenuation on one and 66.8853% mean effect retention with a 1.7649% minimum. Dot reported 29 passing tests and one decoder skip on its prior review. This does not approve the new work.

All three lines of investigation failed qualification. On independent bandwidth-limited recordings, the strongest clean-informed same-side target recovered only 23/29 quiet crossings. A hybrid correction worsened centered direction and offered no net recall gain. No further optimizer updates in the continuation from ed698d4. Do not rerun prior sweeps or train a larger backbone on the same targets. Next authorized work should assess direct tactile features before static routing and test ambiguous cases without bypassing the production renderer. Keep the locked test closed.

## Historical pause at 4a4e488

Fetch https://github.com/Xuhk12426/HapticBridge branch dev/2.7.0-prototype. Identify this checkpoint with `git log -1 --format=%H -- neural/DOT.md` and record the audited SHA independently. Base 0556e1784d1cc215aebd45dd52a16f3ddc9e18a2 includes existing launch protection and progress. Preserve ab30ddc pilot, Qwen local-only boundary, stable, signing, and updates. SPEC.md holds the full instruction and numerical gates. The owner subsequently requested an immediate checkpoint, stop all work and leave continuation to Dot. Do not resume without direction. No direct Dot channel was available. No production run or final-test optimization occurred.

**First implementation step on resumption** — fix neural/evaluate.py stimuli and metrics before more training. In evidence/rows.json all eight quiet clean references are below the >1 PCM-count RMS threshold. Seven round to zero at three decimal places. Random input gain followed by another 0.075 multiplier invalidates the recall denominator. Keep that negative control. Add a deterministic level sweep using isolated effects, identify measurable clean V2 onsets before pairing with louder opposite speech, freeze the validation fixture and report excluded, measurable and missed counts separately. Reject wrong-side or background-only detections with paired distractor controls. Missing evidence fails. Do not loosen section 27. Pool squared energies before dB conversion alongside per-clip tails, report lag separately from missing events, check every transient and gate startup/reset counts as well as misses. Compare the existing balanced GRU on this corrected validation fixture before deciding on more training. Never tune on test.

## Tracker by SPEC section

| Sections | Evidence and remaining gates |
| --- | --- |
| 1–5 | Partial. Branch and history checked. See RUNTIME.md, docs/2.7.0_TRACKER.md and docs/2.7.0_PROFILING_WAIT.md. Neural V2 before static routing, no second remap or listening write, current trusted events and downstream native arbitration. Verify live Windows local/wireless priority, capture, bypass and profiler coexistence. Reconcile actual laptop 2.6.5 in a separate worktree. |
| 6–9 | Four causal candidates, DSP comparator and isolated-reference bounds implemented. No architecture selected. Compare richer spectral and temporal heads against constrained gains on real renderer, test identity, spatial ambiguity and other games before expensive training. |
| 10–14 | See DATA.md (five data tests and 66 ffprobe checks), data.py, data_steam.py, data_* reports. Pinned game SFX and speech acquired. Pilot 3,489 rows before quarantine. Wider survey 6,442 rows, screened 5.75 h dialogue, 0.371 h effects, 0.252 h environment, zero music. Survey streamed audio is not the training manifest. No protected music acquisition. Require rights evidence for local files, including Steam. Missing music and environment coverage precludes a locked production corpus. Independently review group links, semantic errors, stereo, reused packs and bandwidth confounds, approach 80/10/10 and add external games. FSD50K, DnR, MUSAN and BigSoundBank remain leads only, see docs/2.7.0_NEURAL_FILTER_DATA_PILOT.md. |
| 15–17 | Sequential checks, on-demand scenes, shared bus gain and energy, envelope, temporal and pan losses implemented. No validated shard rotation, loss ablation, controller-specific optimization or calibrated confidence. Add realistic mastering, hard quiet and sustained cases, match bandwidth across classes. Test storage failure at boundaries. |
| 18–25 | Windows launcher, guard, preflight, supervisor and inspection code committed. See LOCAL.md and local-probe.json. Ten portable tests reported. No live Windows, Task Scheduler, CUDA, reboot, thermal, Thunderbolt or AI inspection validation. Enforce all limits unchanged. Campaign orchestration remains unproven. Exercise real optimizer restart, interrupted best generation, pause during export, changed manifest, OOM, invalid values and held-out marker recovery. Check total budget across retries. Require Dot review before any local training. |
| 26–29 | FP32, selective dynamic and static MatMul quantization, CPU ORT and renderer replay exercised. No validated INT8 advantage. Separate calibration from scoring, evaluate low precision through all paths, consider QAT only if justified. Validate actual provider timing, install rollback, resets and batching. Section 27 failed. Section 28 incomplete for all architectures, unseen games, worst groups, static and native interactions. |
| 30–31 | See RUNTIME.md for exact regressions and intermittent failure. Preserve 0556e17. Rerun portable suite unloaded and cover full Windows/Android, Apollo, Artemis, hotspot, launch, cancellation, UI accessibility, curves and teardown matrix on devices. |
| 32–34 | Real CPU smoke and failure detection only. No verified persistent corpus transfer. Regenerate locally from pinned sources. Independent clean checkout, optimizer continuity, provider quality and rights review outstanding. |
| 35–39 | REVIEW.md assignments pending. Complete adversarial audit against every SPEC bullet, fix omissions, commit and retest. Prepare final one-prompt laptop handoff pinned to reviewed implementation only after that. LOCAL.md is operational reference, not approval. No qualified model, hardware requirements, stable release or production claims. |

## Decisions and measured evidence

Research reviewed [DeepFilterNet](https://arxiv.org/abs/2110.05588), [RNNoise](https://arxiv.org/abs/1709.08243), [Conv-TasNet](https://arxiv.org/abs/1809.07454), [DnR v3](https://arxiv.org/abs/2407.07275), [ORT quantization](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html) and [Android haptic principles](https://developer.android.com/develop/ui/views/haptics/haptics-principles). Use compact band gains and deterministic rendering to avoid phase reconstruction, delayed analysis and unconstrained synthesis. Dialogue is a reject class here. DnR motivates three-role overlap and pack separation, not audible loss. Fixed 40 × 5 ms history simplifies resets at the cost of recomputing context. Compare GRU, dilated depthwise TCN, hybrid and split encoders using the same 42 features and 28 outputs. No claim that this family is sufficient.

evidence/oracle.json gives relative fine-energy L2 error under perfect stem knowledge. Opposite-side linked 0.257 versus independent 0 and constrained 0.131. Exact cancellation loses all evidence. The ideal separated and direct feature references are tautological upper bounds, not working estimators. Mid/side power-only omits cross terms. Runtime ties by maximum gain, oracle uses least-squares linked projection.

evidence/{gru,tcn,hybrid,split}.json cover 100 CPU steps each at c5d39cd. The first GRU passed more dialogue than effect energy. Balanced sampling plus 200 steps selected step 175, with held-out feature RMS gains 0.272 dialogue and 0.566 effect versus original 0.754 and 0.695. Confounded by step count and narrowband digit speech. No demonstrated generalization. Balanced renderer run interrupted at owner checkpoint. evidence/benchmark.json, rows.json, failures.json and runtime-evidence/providers.csv refer **only to the first GRU**. Synchronous 11,300 predictions, inference P99 8.859 ms, block P99 38.492 ms under contention, isolated effect mean retention 62.47% on three measurable clips, opposite off-window attenuation 1.59 dB. Silence passed. Off-window attenuation compares to unfiltered V2 when clean envelope is low. It cannot isolate nonlinear contributions. Review source code for exact masks and denominators. Six adversarial probes passed, including damaged generation fallback and rejecting mute, swaps and delays.

## Recovery commands for a future authorized continuation

From repository root on Linux use Python 3.12, torch 2.7.1+cpu, NumPy, SciPy, soundfile, onnx, onnxruntime and psutil, .NET 10.0.405, FFmpeg with flite and JDK 17. See RUNTIME.md and LOCAL.md. No raw recordings, machines' inventory, credentials, weights or private checkpoints belong in Git. Cloud scratch /workspace/scratch/data is ephemeral. If retained, check manifest digest against evidence/gru.json and verify .pt.sha256 before restoring. Otherwise regenerate. Never reuse a checkpoint with a different manifest or sampler.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
D=/path/to/new/managed/data
python neural/data.py prepare --root "$D"
python neural/data_test.py -v
python neural/local_test.py -v
python neural/test_pipeline.py -v
python tools/generate-neural-filter-fixtures.py "$D/pilot" --sets 3
python neural/oracle.py "$D" "$D/pilot"
dotnet build tests/NeuralLab -m:1 -c Release
python tests/NeuralLab/verify_features.py
# Only for reproducing bounded cloud CPU smoke when authorized
python neural/train.py --root "$D" --smoke-kind gru
python neural/evaluate.py "$D" --pilot "$D/pilot" --kind gru
python tests/NeuralLab/providers.py "$D/balanced/gru/render"
```

For the historical four-way experiment, copy the neural directory outside Git and replace mix.py, train.py, models.py and evaluate.py in that copy using git show c5d39cd:neural/FILE. Run copied train.py without --smoke-kind on the pilot, then current evaluate.py with --run smoke --kind gru. Reconstruct the old fixture only for comparison. Absolute source paths affect manifest digest. Compare source hashes and partitions as well. No need to repeat completed runs if reports suffice. Never use --production in Cloud.

## December 29 Dot foundation checkpoint
The exact newer instruction is preserved in FOUNDATION_REQUEST.md. FOUNDATION.md and evidence/foundation record direct tactile evidence feasibility and four bounded learning failures. The first outstanding blocker is no longer clean-informed representation on the same-side fixture (29/29 versus prior 23/29); it is mixed-only semantic inference and corpus diversity. Do not initiate production training. Preserve existing mask fallback, profile ordering, native priority, all SPEC gates and device routes. The new direct API is explicit/experimental, not enabled in live gameplay. Read the recorded failure metrics before any continuation and verify current HEAD. Do not repeat unchanged trials. No protected music acquisition or unlocked holdout.
