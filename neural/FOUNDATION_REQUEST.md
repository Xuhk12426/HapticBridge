# Owner follow-up — December 29, 2026

Fix HapticBridge’s Neural Haptics Foundation

The main problem is that the current model suppresses useful physical effects alongside dialogue and music when their frequencies overlap. Even the best clean-informed representation recovered only 79.3% of same-side effects, while the learned model achieved only 7.3% quiet-effect recall. This indicates both a representation problem and a learning problem.

Fix the underlying cause instead of repeatedly training or tuning the existing architecture.

Required corrections

1. Change what the AI predicts. Instead of primarily predicting which audio frequencies to suppress, investigate directly predicting meaningful physical activity, per-grip intensity, attack, sustain, release, spectral texture and spatial direction. Feed these features directly into the tactile renderer where beneficial, avoiding unnecessary PCM reconstruction and reanalysis.
2. Remove unnecessary audio fidelity constraints. The intermediate signal does not need to sound remotely like the original audio. Aggressively distort, remap or reconstruct information if it improves actual haptic feedback. Preserve physical meaning, relative intensity, timing and spatial direction—not audible waveform quality. Original listening audio must remain untouched.
3. Prove the representation works before training. Use isolated source references to establish whether the redesigned representation can achieve at least 90% physical-effect retention and quiet-effect recall through the actual renderer. Prioritize same-side and same-frequency overlap, not artificially easy stereo-separated examples. If even clean-informed predictions fail, correct the representation or renderer before training.
4. Fix what the model learns. Eliminate dataset shortcuts such as recognizing dialogue by its limited recording bandwidth. Use diverse genuine game effects, dialogue and music, including difficult overlapping sounds. Train the model to preserve meaningful physical events rather than indiscriminately suppressing entire frequency bands.
5. Verify the correction. Conduct bounded training experiments using mixed audio alone. Compare against the previous model and unfiltered V2. Ensure evaluation measures genuine physical-event retention rather than coincidental threshold crossings.

Clarifications

* Direct tactile feature prediction is the preferred investigation, not a predetermined architectural requirement. Choose a better alternative if evidence supports it.
* Aggressive dialogue and music suppression is desirable, but not at the expense of meaningful physical effects.
* Do not fabricate physical events, exaggerate intensity or invent spatial information.
* Clean-informed feasibility is not proof of learned-model performance.
* Do not increase model size or training duration as a substitute for correcting the foundation.
* Preserve native haptics, controller calibration, Profiles E/F/G, the offline Qwen profiler and all existing requirements in neural/SPEC.md.

Completion

Implement the corrections yourself. Independently challenge the results and preserve all original acceptance targets and resource limits.

Do not launch the 48-hour production training campaign until architectural feasibility and preliminary learnability are established.

Commit the work to the current development branch and report the actual root cause, what changed, before-and-after measurements and remaining blockers.

The goal is to teach the AI what should become haptics, rather than merely teaching it what audio to remove.

Additional owner clarification: Also the model is supposed to output the audio to the controller instead of the game audio
