# Development and maintenance status

**Christmas break is over. HapticBridge has exited maintenance mode and active feature development has resumed.** Version 2.6.5 is the current stable release; 3.0.0 is the next major development cycle.

## Stable release and maintenance

The 2.6.x line continues to prioritize reproducible regressions, security, installation/update reliability and necessary compatibility fixes. Issues are welcome; there is no guaranteed response time or release schedule.

Use [v2.6.5](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.5) as the exact published baseline. Preserve immutable release tags, signed assets and existing updater trust. The default branch may differ from published source.

## 2.6.5 — published stable release

The signed [2.6.5 release](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.5) includes adjustable F/G response curves, V2 Pro reference PCM quiet-effect precision, connection recovery, hotspot policy and installer upgrade improvements. Profile E is unchanged. The [qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Qualification.md) distinguishes digital and isolated upgrade checks from remaining physical and interactive verification. Do not substitute a new signing identity, bypass verification, publish unsigned official packages or commit keys or credentials.

## 3.0.0 — active major development

The former 2.7.0 spatial research has expanded into 3.0.0: an independent, AI-assisted spatial haptics platform that retains the existing native haptic bridge.

The intended primary path acquires isolated game effects through authorized game-engine or middleware interfaces, then uses offline adaptive profiling and the deterministic full-spectrum spatial renderer with reusable controller-specific outputs. Saved profiles run without the model during gameplay. The universal AI audio separator is deferred until separately qualified; deterministic fallback remains independent of local LLM profiling.

The existing [prototype branch](https://github.com/Xuhk12426/HapticBridge/tree/dev/2.7.0-prototype) retains its historical name; this is not a published 3.0.0 release. See the [technical handoff](https://github.com/Xuhk12426/HapticBridge/blob/dev/2.7.0-prototype/docs/SPATIAL_PROTOTYPE.md) for evidence and remaining acceptance gates. Actual local Qwen inference and selected game integrations have scoped cloud evidence; full adaptive profile acceptance, native Windows runtime, physical controllers and broad retail-game qualification remain outstanding. Do not claim universal compatibility, true 3D reconstruction from stereo, or verified dialogue/music separation. Authorized integrations only; no bypass of anti-cheat or interference with protected games.

No release date is committed. Android developer APIs, additional middleware integration and controller expansion remain exploratory.

## Reporting issues

Open a [GitHub issue](https://github.com/Xuhk12426/HapticBridge/issues) with Windows/Android and app versions, phone/controller model, play mode, network route, expected behavior, actual behavior and reproducible steps. Attach redacted logs if useful; exclude PINs, saved pairing tokens, signing keys and personal information.

[Current stable release](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.5) · [Release history](https://github.com/Xuhk12426/HapticBridge/releases) · [Project roadmap](../README.md#development-status-and-roadmap)
