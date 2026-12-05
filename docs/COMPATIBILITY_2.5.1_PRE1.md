# HapticBridge 2.5.1-pre.1 compatibility

Experimental prerelease. [Downloads](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.1-pre.1) · [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/SHA256SUMS.txt) · [Artemis status](ARTEMIS_STATUS.md) · [Stable 2.5.0 compatibility](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/COMPATIBILITY_2.5.0.md)

| Area | Evidence |
| --- | --- |
| Windows | Windows 11 x64 companion with .NET 10 Desktop Runtime, VIIPER and USB/IP. Ownership, mode selection and controller status were exercised in fixtures. |
| Android | API 29+ builds for arm64-v8a, armeabi-v7a, x86 and x86_64. ARM runtime remains unverified. The signed debug-variant package installs alongside stable Mobile. Android identifies it as HapticBridge Streaming Lab, package `dev.hapticbridge.artemislab.noirdebug`, build 58. |
| Apollo | PIN pairing, encrypted RTSP, ordinary audio, video, input and motion ran concurrently on an API 29 x86_64 emulator with isolated forwarding and simulated hardware. |
| Controller and haptics | Supported Kishi V2 Pro USB descriptor. Stereo Firmware Native PCM and cleanup were tested with simulated USB. Sustained physical haptic cadence, end-to-end input latency and recovery remain unverified. |
| Network | Start on the laptop hotspot based on earlier physical tests. Use the hotspot address and Apollo port displayed by Windows. Direct physical hotspot gameplay remains unverified. |

## Verification boundaries

- The published ARM APKs passed build, signing and native-library checks, not physical runtime tests. The replacement x86 and x86_64 OpenCV libraries were checked on Android.
- Integrated emulator gameplay used isolated forwarding and simulated controller ownership, capture and USB hardware. This is not verification of a real VIIPER device, a physical Kishi or sustained direct hotspot gameplay.
- The corrected capture fixture delivered approximately 200 frames/s; standalone simulated USB tests achieved 331.8–333.0 writes/s with zero underrun pairs. These are not physical or integrated-streaming cadence measurements.
- Test the laptop hotspot first, using the displayed address and Apollo port. The hotspot recommendation is based on prior 1.x experience; integrated discovery, pairing, reconnect and gameplay over Windows tethering are still pending physical verification.

## Source and licensing

The experimental release uses OpenSSL 4.0.2 and IPP-free OpenCV 4.12.0 for x86 and x86_64. The [corresponding source archive](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/HapticBridge-2.5.1-pre.1-Corresponding-Source.zip) and [third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/THIRD-PARTY-NOTICES.md) accompany the release. Keep stable 2.5.0 available for rollback and use the matching Windows companion for each version.
