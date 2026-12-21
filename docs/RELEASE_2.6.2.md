# HapticBridge 2.6.2 — Stable release

Released December 20, 2026 (Pacific time). [Downloads](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.2) · [Exact source](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.2) · [Qualification](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md)

2.6.2 completes the eight-alpha frontend rewrite and stabilization cycle. The owner has confirmed physical feature acceptance on Alpha 8. The stable candidate passed 177 Windows and 61 Android regression tests; upgrade paths and production updater discovery were verified. Fresh driver installation and UAC were not repeated for the stable release.

## Changes since 2.6.1

- **Frontend migration:** Windows WPF → Avalonia Fluent and CommunityToolkit.Mvvm; Android Java platform views → Kotlin/Compose Material 3. The motivation was maintainability, consistent navigation and theming, and responsive layouts. The haptic/audio/USB/streaming backends remain in place.
- **Usability:** compact gameplay controls and large touchpad restored from the older Java design; controller illustration and readiness checklist, themed paired-PC flows, balanced Windows Remote play sections and mode-specific phone audio controls.
- **Controller reliability:** forwarding and analog trigger handling, stale-release recovery, stream teardown and mode switching while preserving saved pairing; bounded preparation and cancellation.
- **USB handling:** actual permission rechecks, explicit retry and initialization recovery; required readiness gating in DualSense controller mode, missing-haptic warning for streaming.
- **Visualization:** live independent digital stereo haptic peaks on Windows, Android Haptics and the gameplay edges; these are not measured actuator output.
- **End-to-end diagnostics:** five synthetic cues through the actual virtual DualSense audio endpoint and production WASAPI capture, then the normal wireless path; explicit Direct wireless mode retained for isolation. The Alpha 8 live loopback recorded all five cues, including independent left/right PCM, using an isolated receiver, not a physical phone.
- **Release reliability:** signed packages and manifests, stable upgrade/discovery checks, package integrity and existing update recovery.

## Scope and limitations

Profile E retains native V2 Pro HyperSense PCM. F/G Sensa HD and integrated Artemis remain experimental. Approval is attachment-specific for experimental Sensa routes. The V2 preview does not prove newer controllers' physical response. Direct Wi-Fi can be network-dependent. The Windows publisher is self-signed, so the system trust warning remains. Do not bypass signature validation.

The stable tag points to `00e1bf111f62f11caab24596b32213ed822956f5`. The 12 published assets and digest metadata are available on GitHub. The historical Alpha 8 record preserves individual observations and earlier pending gates; the owner's subsequent acceptance supersedes the pending owner feature checklist, not all historical untested configurations.

## Development status

2.6.2 closes active development for now. Maintenance will focus on necessary fixes, with no commitment to a next release date. See [maintenance policy](MAINTENANCE.md).
