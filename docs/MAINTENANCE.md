# Maintenance status

**HapticBridge 2.6.4 is the current stable release. Active feature development remains paused.**

After the Windows and Android frontend rewrite and the 2.6.x release cycle, the project is in maintenance mode. The project remains available and issues are welcome; this is not a promise of a response time or release schedule.

## Scope

Maintenance prioritizes reproducible functional regressions, security, installation and update reliability, and necessary compatibility fixes. Avoid speculative rewrites, unrelated features and unnecessary releases during this period.

Use [v2.6.4](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.4) as the released baseline and preserve the immutable release tag and signed assets. The default branch may contain work or history that differs from the published release; use the immutable release tag as the exact published source baseline. Never overwrite the existing signing identity or commit keys, credentials or private diagnostic logs.

## Future work: proposed 2.7.0 research

**2.7.0 is a proposed research and proof-of-concept direction, not a scheduled release or a commitment to broad game compatibility.** The primary direction is Spatial Audio-to-Haptics: investigate whether HapticBridge can use a game's existing 3D audio scene to produce directional controller haptics.

The initial work is to prove whether spatial emitter and listener data can be observed reliably from real games, starting with FMOD Studio and investigating Audiokinetic Wwise. XAudio2/X3DAudio may be considered as a later, lower-level integration path. Middleware APIs expose useful spatial data to integrated games, but external access is not guaranteed and must be demonstrated for each adapter.

If acquisition is feasible, the proof of concept would normalize source identity, listener-relative position and orientation, velocity, timestamps, intensity and confidence into a shared event model, then render direction, distance, elevation and movement through the existing HapticBridge controller and Sensa HD pipeline. Existing game-authored DualSense haptics remain a separate input and should continue working.

WASAPI loopback may provide a broad fallback when spatial metadata is unavailable, but audio analysis only estimates sound characteristics; it is not equivalent to true 3D emitter coordinates. Any game-process instrumentation should remain an internal implementation detail, use read-only and low-impact integration where possible, and never bypass anti-cheat or interfere with protected games.

The first proof-of-concept milestone is limited to reliably acquiring FMOD source and listener positions, converting them into listener-relative directions, and validating moving sources—including sources behind the listener—with measured latency and performance overhead. Wwise support, broader middleware coverage, fallback refinement and public release qualification depend on feasibility results. Universal compatibility must not be claimed before validation across real games.

Android game-authored Sensa HD effects and a public Android developer API remain separate research directions; they are not prerequisites for this initial spatial-audio proof of concept.

## Reporting issues

Open a [GitHub issue](https://github.com/Xuhk12426/HapticBridge/issues) with Windows/Android and app versions, phone/controller model, play mode, network route, expected behavior, actual behavior and reproducible steps. Attach redacted logs if useful; exclude PINs, saved pairing tokens and personal information.

[Latest release](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.4) · [Release history](https://github.com/Xuhk12426/HapticBridge/releases)
