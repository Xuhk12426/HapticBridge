# HapticBridge 2.6.2 Alpha 3

This prerelease is for evaluation. HapticBridge 2.6.1 remains the latest stable release.

## Changes

* Mobile now opens directly into Play, Haptics and Diagnostics. Diagnostics opens within the companion interface and shows controls for the selected task.
* Select Universal, Sensa HD Hardware-Specific or V2 Pro Specific rendering while offline. Known controller limitations appear as dismissible warnings. Hardware output still requires the existing validation and approval.
* Advanced customization adds independent grip trims and saved presets. V2 Pro sensitivity and the reconstruction preview target remain available in their relevant sections.
* PC display and Artemis have independent audio controls. Tap touchpad to click controls tap-generated clicks while tracking and swipes remain active.
* Artemis host selection is integrated into Compose. The existing game library, streaming settings and player remain available through their established interfaces.
* HapticBridge-owned Android update prompts use the Compose design system. Android still owns installation confirmation.
* Windows contextual actions and button states are refined. A hardware-rendering trial informed the decision to retain the software renderer for this build.

## Downloads

Choose the Windows x64 ZIP or the Android APK matching your device architecture. The Windows ZIP includes its signed file manifest. The release manifest and checksums cover the published assets. The signing certificate is the existing self-signed HapticBridge identity.

See the [qualification report](verification/262-alpha3/REPORT.md) for measurements, test coverage and hardware limitations. Sensa HD and integrated streaming remain experimental. Physical controller output and end-to-end haptic latency require device testing.
