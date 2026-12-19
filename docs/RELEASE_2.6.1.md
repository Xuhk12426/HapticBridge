# HapticBridge 2.6.1

This focused release improves update reliability, Windows audio continuity and experimental Profile G reconstruction. The native Windows and Android interfaces remain in place. Sensa HD and integrated streaming retain their experimental labels.

## Android

* The Android 10 updater collects archive signing information using the required flags. It checks package identity, increasing version code, release version, signing identity or verified lineage, and CPU compatibility before handing the package to Android.
* Release selection requires the matching version and ABI. Downloads require a published SHA-256 digest and validate resumed ranges. Installation cancellation and confirmation failures leave the updater ready to retry.
* V2 Pro keeps Profile E as its default. In Devices, select Profile G to compare reconstructed stereo PCM through the existing V2 Pro USB transport. Select V2 reference, Ultra, V3 Pro, XL HID or XL Android software constraints. Local Studio, imported WAVs and wireless gameplay share the production reconstruction path. Return to E in the same selector.
* Profile G now fits Ultra's single available carrier directly. Other Sensa routes retain their previous encoded output. Preview output includes the selected route's quantization, stereo separation and timed event synthesis where supported.

The V2 preview evaluates a reconstruction algorithm through V2 PCM. It cannot establish Sensa HD behavior on Ultra or V3 hardware. Approval lasts for the current USB attachment.

## Windows

Shared-mode capture now preserves partial network packets across small device-position variations. Flagged small gaps and overlaps receive bounded correction. Larger discontinuities still reset framing. The silent endpoint probe observed small position variations and no timestamp errors across three runs. Audible loss and virtual DualSense capture remain unverified.

## Compatibility and verification

The existing Apollo association and Artemis ownership paths are preserved. Automated association, controller, audio, cancellation and recovery tests passed. An isolated Android 10 emulator upgraded the signed integrated app from 2.6.0 to 2.6.1 and launched it. A separate QA installer test reached the system confirmation, cancelled, then successfully retried. Physical gameplay, controller hotplug, Sensa actuator output and network recovery still need hardware validation.

See the [qualification report](verification/261/REPORT.md), [Profile G details](PROFILE_G_UNIVERSAL.md) and [Android Sensa research](SENSA_ANDROID_RESEARCH_2.6.1.md) for evidence and limitations.

Windows downloads contain the complete x64 package and its signed file manifest. The existing HapticBridge certificate is self-signed. Android downloads are integrated builds for the named ABI and retain the established signing identity. Corresponding source and licensing notices are included with the release.
