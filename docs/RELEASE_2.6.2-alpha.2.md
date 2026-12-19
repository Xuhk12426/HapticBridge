# HapticBridge 2.6.2 Alpha 2

This opt-in prerelease focuses on navigation, motion and control clarity. **2.6.1 remains the latest stable release.** Stable update channels skip Alpha 2.

## What to try

* **Windows** — Switch from Wireless to Studio using the new rail. Resize the window to collapse the labels. Studio and Remote play have segmented controls. Network and Artemis pairing sit side by side on wide screens. Navigation remembers scroll positions and short transitions can be interrupted.
* **Android** — Swipe between Play, Studio and Devices, or tap the navigation bar. Landscape moves the controls into the header. In Studio, choose Local playback, select a grip and adjust strength. The cue grid adapts to larger text. Appearance settings are now at the top of Settings.
* **Both** — Enabled and unavailable buttons have visible outlines. Selected cues and navigation states use the chosen accent. The original icons, controller artwork, backend and Artemis library and player are retained.

## Install and evaluation

Download the full Windows x64 ZIP, extract into a separate folder and run HapticBridge.exe with .NET 10 Desktop Runtime x64. The existing self-signed certificate can trigger a Windows trust warning. On Android, install the APK matching your ABI, usually arm64-v8a for recent phones. The package and signing identities are unchanged. Android can block downgrades from version code 75, so back up important settings first.

See the [qualification report](verification/262-alpha2/REPORT.md) for timing results and coverage. Android runtime checks used an x86_64 emulator. Physical controllers, haptic latency, pairing and gameplay still need hardware review.

## Interface previews

The Windows preview uses an Avalonia test fixture. The Android preview is from the signed application on an emulator. More screenshots are included in the downloads.

![Windows Studio](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2-alpha.2/Windows-Studio.png)

![Android Play](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2-alpha.2/Android-Play.png)
