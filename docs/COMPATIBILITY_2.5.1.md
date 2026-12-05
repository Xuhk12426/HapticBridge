# HapticBridge 2.5.1 compatibility

[Downloads](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.1) · [Release notes](RELEASE_2.5.1.md) · [Artemis status](ARTEMIS_STATUS.md)

2.5.1 is the latest recommended release. Experimental features and hardware verification are distinguished from release classification.

The new 2.x native haptics implementation is tuned for and has prior physical local-playback verification on the Razer Kishi V2 Pro (HyperSense). Compatibility with newer Razer Sensa HD controllers, including the Kishi Ultra and V3 Pro, has not been established: their haptic communication protocols and firmware processing may differ. Other controllers may be tried where existing device and protocol checks permit, but recognition, input support and native haptic playback are separate, and functionality, strength and fidelity are not guaranteed.

| Controller | 2.x native haptics |
| --- | --- |
| Razer Kishi V2 Pro | Target hardware; prior local physical verification; revised 2.5.1 physical verification pending |
| Razer Kishi Ultra | Sensa HD; compatibility unestablished |
| Razer Kishi V3 Pro | Sensa HD; compatibility unestablished |
| Other controllers | Unverified; existing recognition and protocol checks apply |

Legacy 1.x Cortex-based feedback is a separate route; these native-haptics limitations do not establish whether a controller works with legacy feedback or generic input.

| Area | Requirements / evidence |
| --- | --- |
| Windows | Windows 11 x64, .NET 10 Desktop Runtime, VIIPER and USB/IP for standalone PC play |
| Android | Android 10+ (API 29), USB host/OTG; signed arm64-v8a, armeabi-v7a, x86 and x86_64 downloads; ARM64 is recommended for most modern phones |
| Local diagnostics | Earlier V2 Pro playback physically verified; candidate-specific strength verification pending |
| Standalone wireless | Automated waveform parity under equivalent settings; physical wireless haptic fidelity and actuator latency pending |
| Integrated Artemis | Experimental; candidate emulator tests used isolated forwarding and simulated controller/USB hardware; physical ARM runtime, direct hotspot gameplay and sustained recovery pending |

The revised candidate reported 157 passing consolidated tests. Screenshot review and automated checks do not establish physical controller compatibility. Windows executables use a self-signed Authenticode certificate not trusted by Windows by default. Verify release digests before use.

[Checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/SHA256SUMS.txt) · [Build manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/BUILD-MANIFEST.json) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-2.5.1-Corresponding-Source.zip) · [Third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/THIRD-PARTY-NOTICES.md).

Historical evidence: [2.5.0 firmware parity](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/FIRMWARE_NATIVE_2.5.0.md) · [2.5.1-pre.1 compatibility](COMPATIBILITY_2.5.1_PRE1.md).
