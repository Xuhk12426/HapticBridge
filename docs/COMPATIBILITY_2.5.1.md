# HapticBridge 2.5.1 compatibility

[Downloads](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.1) · [Release notes](RELEASE_2.5.1.md) · [Artemis status](ARTEMIS_STATUS.md)

2.5.1 is a previous stable release. The latest recommended release is [2.5.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.2), which preserves controller compatibility and haptic processing. Experimental features and hardware verification are distinguished from release classification. See [2.5.2 release notes](RELEASE_2.5.2.md) for patch-specific verification.

HapticBridge 2.x native haptics currently target HyperSense-compatible Razer Kishi controllers, with physical local-playback and 2.5.1 in-game verification limited to the Kishi V2 Pro. Newer Razer Sensa HD controllers, including the Kishi Ultra and V3 Pro, may not work properly or may produce no haptic output because their communication protocols and firmware processing may differ. Sensa HD compatibility has not been established. Users may experiment where existing hardware checks permit; controller input support is separate from native haptic compatibility.

| Controller | 2.x native haptics |
| --- | --- |
| Razer Kishi V2 Pro | Target hardware; prior local playback and 2.5.1 in-game Profile E haptics physically verified |
| Razer Kishi Ultra | Sensa HD; compatibility unestablished |
| Razer Kishi V3 Pro | Sensa HD; compatibility unestablished |
| Razer Kishi V3 Pro XL | Sensa HD; compatibility unestablished |
| Other controllers | Unverified; existing recognition and protocol checks apply |

Legacy 1.x Cortex-based feedback is a separate route; these native-haptics limitations do not establish whether a controller works with legacy feedback or generic input.

| Area | Requirements / evidence |
| --- | --- |
| Windows | Windows 11 x64, .NET 10 Desktop Runtime, VIIPER and USB/IP for standalone PC play |
| Android | Android 10+ (API 29), USB host/OTG; signed arm64-v8a, armeabi-v7a, x86 and x86_64 downloads; ARM64 is recommended for most modern phones |
| Local diagnostics | Earlier V2 Pro local playback physically verified; controlled 2.5.1 local strength measurements pending |
| Standalone wireless | Automated waveform parity under equivalent settings; physical wireless haptic fidelity and actuator latency pending |
| Integrated Artemis | Experimental; candidate emulator tests used isolated forwarding and simulated controller/USB hardware; physical ARM runtime, direct hotspot gameplay and sustained recovery pending |

## Physical gameplay evidence

On December 9, 2026, the owner physically verified Firmware Native (Profile E) in Ace Combat 8 and Horizon Forbidden West on a Razer Kishi V2 Pro using 2.5.1. Haptics worked in both games; Ace Combat 8 performance was reported comparable to previous versions. The gameplay transport was not recorded, so these results do not establish controlled wireless or integrated Artemis gameplay verification.

Physical USB permission, controller and gameplay verification on 2.5.2 remain pending. Automatic host discovery and Sunshine pairing were not included in the 2.5.2 emulator checks.

The revised 2.5.1 candidate reported 157 passing consolidated tests. Screenshot review and automated checks do not establish physical controller compatibility. Windows executables use a self-signed Authenticode certificate not trusted by Windows by default. Verify release digests before use.

[Checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/SHA256SUMS.txt) · [Build manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/BUILD-MANIFEST.json) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-2.5.1-Corresponding-Source.zip) · [Third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/THIRD-PARTY-NOTICES.md).

Historical evidence: [2.5.0 firmware parity](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/FIRMWARE_NATIVE_2.5.0.md) · [2.5.1-pre.1 compatibility](COMPATIBILITY_2.5.1_PRE1.md).
