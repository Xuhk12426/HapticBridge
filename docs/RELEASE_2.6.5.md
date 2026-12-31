# HapticBridge 2.6.5

Christmas break is over. Active development has resumed, and preparation for 3.0.0 is underway.

## New and improved

- Profiles F/G now have independent, draggable strength-response graphs. Settings are applied on the next playback/session; default identity response and Profile E are unchanged.
- Profile G V2 Pro reference PCM preserves quiet fitted carriers before device quantization; the stereo meter reflects successful reconstructed output, not input or physical actuator movement.
- Landscape playback meters and update actions remain accessible; active profile and preview availability are shown on the controller screen.
- Android hotspot settings offer Follow PC (default), Allow and Block. Allow permits an authenticated PC offer, not overriding a disabled hotspot. PC readiness and retry status reflect real host readiness.
- Gamepad topology and attachment reconciliation reject stale input and preserve intentional disconnect. Explicit reconnect waits for the old session owner; discovery recovery is separate from authenticated TCP.
- Windows installer identifies upgrades and refreshes verified existing shortcuts; unrelated shortcuts are not overwritten. If no existing shortcut is found, upgrade setup offers an explicit creation option.
- Existing Windows/Android signing identity and update verification are retained. Android version code 90 and Windows file version 2.6.5.6 are newer than Alpha 5.

## Qualification boundaries

The release qualification asset records digital regressions, isolated upgrade, package signatures, and independent review. The owner physically confirmed Profile G haptics in Horizon Forbidden West with Kishi V2 Pro on Alpha 5; that is not physical acceptance of final stable input/reconnect behavior. Device-specific OTG and network behavior, interactive installation, other controllers and optional Artemis configurations remain manual validation items. Profile E remains the established route; F/G are experimental.

## Looking toward 3.0.0

The intended primary route acquires isolated game effects through authorized game-engine/middleware interfaces, then uses offline adaptive profiling and a shared deterministic full-spectrum spatial renderer. It is not a claim of universal game compatibility or continuous real-time LLM inference. The universal AI audio separator remains unavailable until separately qualified. Native game-authored haptics and normal player audio retain priority. No 3.0.0 release date is announced.
