# HapticBridge 2.6.2 Alpha 1

This opt-in prerelease replaces the Windows and Android companion interfaces. **2.6.1 remains the stable release.** Stable update channels exclude this alpha.

* On Windows, open Wireless to pair, Remote play for Apollo, or Studio for controller input, latency and PC playback. The app now uses Avalonia Fluent and CommunityToolkit.Mvvm on .NET 10.
* On Android, Play connects to Windows, Studio holds the mixer and local tests, and Devices shows USB and pairing options. The companion uses Kotlin and Compose Material 3. Stream to phone opens the existing Artemis library.
* The existing haptic profiles, audio, USB, streaming, authentication and updater implementations carry forward from 2.6.1. Existing experimental hardware limitations still apply.

## Install

Extract the entire Windows x64 ZIP to a separate folder and run HapticBridge.exe with .NET 10 Desktop Runtime x64 installed. The established signing certificate is self-signed, so Windows can show an untrusted publisher warning. Use the matching Android ABI, typically arm64-v8a on modern phones. The APK installs over 2.6.1 with the same application ID and signer. Android can block a downgrade to an older version code. Back up important settings before opting in.

## Evaluation scope

The Windows build used less working memory but took longer to create its first window. Both downloads grew. Android was tested on an API 29 x86_64 emulator. Physical latency, real USB output, controller ownership and a complete live Artemis session remain unverified. See the [qualification report](verification/262-alpha1/REPORT.md) for measurements, coverage and limits.

## Screenshots

Windows Studio uses rendered fixture data. Android Play is captured from the signed x86_64 application. Additional full-resolution screenshots accompany the downloads.

![Windows Studio](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2-alpha.1/Windows-Studio.png)

![Android Play](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2-alpha.1/Android-Play.png)
