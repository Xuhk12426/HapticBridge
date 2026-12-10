# HapticBridge 2.5.2 — Android Branding Fix

Android now uses HapticBridge as the application name in the launcher, Android settings and system prompts. New pairings send HapticBridge as the device display name to compatible hosts. Existing host records may retain their saved name. The APK check verifies the application and launcher labels across packaged locales.

Firmware Native (Profile E) remains the default at 100% strength on fresh installations. Existing controller compatibility and haptic processing are unchanged. Integrated Artemis game streaming remains a work in progress.

Download the [Windows x64 ZIP and signed Android APKs](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.2). APKs are available for arm64-v8a, armeabi-v7a, x86 and x86_64. Windows uses the same self-signed Authenticode certificate as 2.5.1.

## Verification

The 2.5.2 release report records 151 passing Windows tests (six skipped), nine passing Mobile host suites, and four final APKs passing merged-manifest, packaged-label, version and signing checks. The branding regression check rejected the 2.5.1 APK. An Android 10 emulator verified a clean installation, in-place upgrade from 2.5.1, launcher and App info labels, foreground notification, retention of an existing Apollo host and pairing, fresh pairing under HapticBridge, and fresh-install Firmware Native at 100% with legacy profiles hidden. Native libraries match 2.5.1 byte for byte and signing identities are unchanged. All nine published assets were reported SHA-256 verified.

On December 9, 2026, the owner physically verified Firmware Native (Profile E) in Ace Combat 8 and Horizon Forbidden West on a Razer Kishi V2 Pro using 2.5.1. Haptics worked in both games; Ace Combat 8 performance was reported comparable to previous versions. The gameplay transport was not recorded, so these results do not establish controlled wireless or integrated Artemis gameplay verification.

Physical USB permission, controller and gameplay verification on 2.5.2 remain pending. Automatic host discovery and Sunshine pairing were not included in the 2.5.2 emulator checks.

Integrated streaming remains experimental. Existing Sensa HD compatibility limitations are unchanged; there is no dedicated Sensa HD renderer. See the [compatibility matrix](COMPATIBILITY_2.5.1.md), [Artemis status](ARTEMIS_STATUS.md) and [Android branding developer note](ANDROID_BRANDING.md).

[SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.2/SHA256SUMS.txt) · [Build manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.2/BUILD-MANIFEST.json) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.2/HapticBridge-2.5.2-Corresponding-Source.zip) · [Third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.2/THIRD-PARTY-NOTICES.md).

Source commit: `d809281f6c6de09cde23d2a4f753d83fbb33be2b`.
