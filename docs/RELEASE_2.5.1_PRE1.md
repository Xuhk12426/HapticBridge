# HapticBridge 2.5.1 Pre-Release 1 — Integrated Game Streaming

**Artemis remains Work in Progress.** [HapticBridge 2.5.0](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0) remains the latest stable release. Use the matching Windows companion and the signed Android APK for your device’s ABI. The experimental Android package installs alongside stable Mobile.

- Integrated Artemis video and ordinary game audio with exclusive VIIPER DualSense controller ownership.
- Automatic Legacy/Cortex and Native DualSense selection. Windows shows detected Android controller identity and readiness.
- Simultaneous Firmware Native stereo haptics with gyroscope and accelerometer forwarding.
- Explicit Controller preparation and optional stationary gyro recalibration.
- Windows hotspot address detection and refresh.
- OpenSSL 4.0.2 in the existing pinned streaming engine.

Integrated gameplay passed on an API 29 x86_64 emulator with simulated controller ownership and USB writes. The test used isolated pairing forwarding and an encrypted RTSP relay. Physical ARM runtime, direct hotspot gameplay, sustained physical haptic cadence, controller latency and recovery remain unverified.

Start physical testing on the laptop hotspot based on earlier physical experience. Use the hotspot address Windows displays and include the displayed Apollo port when entering the host in Artemis.

The signed Android debug-variant builds use the separate package `dev.hapticbridge.artemislab.noirdebug`, version code 58. OpenCV 4.12.0 for x86 and x86_64 was rebuilt without Intel IPP, and both replacements passed Android JNI smoke tests.

- [Corresponding source, pinned native inputs and build instructions](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/HapticBridge-2.5.1-pre.1-Corresponding-Source.zip)
- [Third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/THIRD-PARTY-NOTICES.md) · [Build manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/BUILD-MANIFEST.json) · [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/SHA256SUMS.txt)
- [Compatibility matrix](https://github.com/Xuhk12426/HapticBridge/blob/main/docs/COMPATIBILITY_2.5.1_PRE1.md) · [Artemis development status](https://github.com/Xuhk12426/HapticBridge/blob/main/docs/ARTEMIS_STATUS.md)
