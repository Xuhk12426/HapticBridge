# HapticBridge 2.5.1

**Latest recommended release.** Replaces 2.5.0 with the revised interface and integrated experimental Artemis streaming. Older releases remain available for rollback.

## What's new

- Refined Android dashboard with Controller, Game Streaming, Diagnostics and Haptics/Audio settings; clearer preparation and connection indicators.
- Five visible Diagnostics categories, improved cue selection and expandable advanced diagnostics.
- Experimental integrated Artemis host browser, launch readiness stages, grouped in-game controls and landscape haptic settings.
- Windows model-aware controller artwork with generic and disconnected fallbacks, balanced mode-aware readiness cards, separate capture and HyperSense status, and clearer network addresses.
- More prominent input and haptic latency results, including retention of the last measurement after stopping.
- **Firmware Native — Kishi V2 Pro Tuned (Profile E)** remains the default. The waveform processing, firmware master 33 and media-volume compatibility option are unchanged.

## Compatibility and verification

HapticBridge 2.5.1 native haptics support the Razer Kishi V2 Pro (HyperSense), with prior physical local-playback verification. The current native USB driver does not support the Kishi Ultra, V3 Pro or V3 Pro XL (Sensa HD). Dedicated Sensa HD support and legacy PCM firmware compatibility are under investigation. Controller input support is separate from native haptic compatibility. See the [README compatibility table](../README.md#firmware-native-and-compatibility) for details.

Earlier local playback was physically verified on the Vivo S7e and Kishi V2 Pro. The revised private candidate reported 157 passing consolidated tests and emulator validation; 23 revised screenshots were reviewed. Emulator and simulated hardware results are not physical gameplay verification. Physical strength on 2.5.1, direct hotspot gameplay, sustained wireless haptics, end-to-end actuator latency, integrated ARM runtime and extended recovery remain pending. **Artemis remains experimental / Work in Progress.**

## Downloads and setup

- [Windows x64 ZIP](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-2.5.1-Windows-x64.zip)
### Which Android APK should I download?

All four APKs require **Android 10 (API 29) or later**. The ABI in the filename identifies the processor architecture, not the Android OS version.

| APK | Intended devices |
| --- | --- |
| [arm64-v8a](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-Mobile-2.5.1-arm64-v8a.apk) | **Recommended for most users.** Modern 64-bit ARM Android phones and tablets, including most Snapdragon, MediaTek, Exynos and Tensor devices running a 64-bit Android OS. |
| [armeabi-v7a](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-Mobile-2.5.1-armeabi-v7a.apk) | Older or legacy devices running 32-bit ARM Android. Must still meet the Android 10+ requirement. |
| [x86_64](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-Mobile-2.5.1-x86_64.apk) | Primarily 64-bit x86 Android emulators and development/testing environments; also architecture-compatible Intel/AMD Android devices. |
| [x86](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-Mobile-2.5.1-x86.apk) | Primarily 32-bit x86 Android emulators and legacy x86 testing environments. |

**If you are installing HapticBridge on a normal modern Android phone, choose `arm64-v8a`.** The x86 builds are primarily provided for testing and emulation, not typical ARM phones. If unsure, check your device's supported ABIs (for example, `adb shell getprop ro.product.cpu.abilist`). Emulator availability does not imply physical USB haptics verification.

Windows 11 x64, .NET 10 Desktop Runtime, VIIPER/USB-IP and Android 10+ with USB host support are required for standalone PC play. Integrated streaming also requires a compatible Apollo host.

Windows binaries use a self-signed Authenticode certificate, which Windows does not trust by default. Windows may display an unknown-publisher or trust warning. Verify the downloaded archive against the published SHA-256 checksums; do not disable Windows security protections.

[SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/SHA256SUMS.txt) · [Build manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/BUILD-MANIFEST.json) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/HapticBridge-2.5.1-Corresponding-Source.zip) · [Third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1/THIRD-PARTY-NOTICES.md) · [Compatibility](https://github.com/Xuhk12426/HapticBridge/blob/main/docs/COMPATIBILITY_2.5.1.md) · [Artemis status](https://github.com/Xuhk12426/HapticBridge/blob/main/docs/ARTEMIS_STATUS.md).

Source commit: `a7fc8efd1cb970b5b85d37bcf93297ef5abd4211`.
