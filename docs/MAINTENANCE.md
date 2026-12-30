# Development and maintenance status

**HapticBridge has exited maintenance mode. Active feature development has resumed.** Version 2.6.4 remains the current stable release; 3.0.0 is the next major development cycle.

## Stable release and maintenance

The 2.6.x line continues to prioritize reproducible regressions, security, installation/update reliability and necessary compatibility fixes. Issues are welcome; there is no guaranteed response time or release schedule.

Use [v2.6.4](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.4) as the exact published baseline. Preserve immutable release tags, signed assets and existing updater trust. The default branch may differ from published source.

## 2.6.5 — pending release

The separate 2.6.5 Alpha 1 candidate corrects F/G output strength against the existing digital meter without response curves, preserves Profile E, and enables the preferred PC-hosted hotspot by default with opt-out. See [the qualification report](2.6.5_ALPHA_QUALIFICATION.md). Official release remains pending physical controller/network qualification and established signing. Do not substitute a new signing identity, bypass signature validation, publish unsigned official assets, or commit keys or credentials. No 2.6.5 release is announced here.

## 3.0.0 — active major development

The former 2.7.0 spatial research has expanded into 3.0.0: an independent, AI-assisted spatial haptics platform that retains the existing native haptic bridge.

Development includes full-spectrum audio analysis, stereo directional rendering, authorized game-event inputs, optional offline AI game profiling and incremental optimization, and reusable controller-specific output paths. The prototype uses deterministic replay to validate profile edits and retains rollback. AI inference is intended to remain outside the real-time gameplay path.

The existing [prototype branch](https://github.com/Xuhk12426/HapticBridge/tree/dev/2.7.0-prototype) retains its historical name; this is not a published 3.0.0 release. See the [technical handoff](https://github.com/Xuhk12426/HapticBridge/blob/dev/2.7.0-prototype/docs/SPATIAL_PROTOTYPE.md) for evidence and remaining acceptance gates. Actual local Qwen inference and selected game integrations have scoped cloud evidence; full adaptive profile acceptance, native Windows runtime, physical controllers and broad retail-game qualification remain outstanding. Do not claim universal compatibility, true 3D reconstruction from stereo, or verified dialogue/music separation. Authorized integrations only; no bypass of anti-cheat or interference with protected games.

No release date is committed. Android developer APIs, additional middleware integration and controller expansion remain exploratory.

## Reporting issues

Open a [GitHub issue](https://github.com/Xuhk12426/HapticBridge/issues) with Windows/Android and app versions, phone/controller model, play mode, network route, expected behavior, actual behavior and reproducible steps. Attach redacted logs if useful; exclude PINs, saved pairing tokens, signing keys and personal information.

[Current stable release](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.4) · [Release history](https://github.com/Xuhk12426/HapticBridge/releases) · [Project roadmap](../README.md#development-status-and-roadmap)
