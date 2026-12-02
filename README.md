HapticBridge 2.3.3 Alpha 2 pairs the Windows desktop app with the signed Android Mobile 2.3.3 APK for DualSense Wireless testing. Stable users can continue with [HapticBridge 1.4.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v1.4.2) and its Apollo/Artemis setup.

## What’s new

- **Windows design system.** Theme-aware username and secure password fields, dropdowns, menus, dialogs, and focus states. Windows includes Light, Dark, and System themes with six accents.
- **Android interface.** Clearer setup and connection status, a touchpad that adapts to portrait and landscape, and improved layouts for larger text and display cutouts.
- **Haptic profile access.** Choose A, B, or C in Mobile settings before connecting. Profile C exposes controller sensitivity and master volume. **Profile D is available for offline replay only.**

## Verification and hardware status

All 138 Windows and Java interoperability tests, the Mobile host suites, and 59 Android 10 emulator checks passed. The signed APK completed PIN confirmation, authenticated over TLS, saved the pairing, and reconnected after an app restart. A separate hardware preview verified two touch contacts, a separate click, and connection recovery using simulated controller readiness.

**Physical Kishi operation, actuator strength, hardware sensitivity, motion accuracy, and real-device compatibility remain pending verification for Alpha 2.** Some haptic effects may feel weaker than in 1.x.

## Downloads

- Extract the Windows ZIP and keep its files together. Use Windows 11 x64 with the .NET 10 Desktop Runtime and a working VIIPER/USB-IP setup for standalone play.
- Install the signed Mobile APK on Android 10 or later. Connect both devices to the same local network and follow the six-digit PIN prompts.
- Use `SHA256SUMS.txt` to verify both downloads. The release tag contains the corresponding application source from verified development checkpoint `0a2ade1`.
