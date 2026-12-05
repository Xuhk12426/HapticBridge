# HapticBridge 2.5.1-pre.1 compatibility

Experimental prerelease. [Downloads and checksums](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.1-pre.1) [Artemis status](ARTEMIS_STATUS.md) · [Stable 2.5.0 compatibility](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/COMPATIBILITY_2.5.0.md)

| Area | Evidence |
| --- | --- |
| Windows | Windows 11 x64 companion with .NET 10 Desktop Runtime, VIIPER and USB/IP. Ownership, mode selection and controller status were exercised in fixtures. |
| Android | API 29+ builds for arm64-v8a, armeabi-v7a, x86 and x86_64. ARM runtime remains unverified. The signed debug-variant package installs alongside stable Mobile. Android identifies it as HapticBridge Streaming Lab, package `dev.hapticbridge.artemislab.noirdebug`, build 58. |
| Apollo | PIN pairing, encrypted RTSP, ordinary audio, video, input and motion ran concurrently on an API 29 x86_64 emulator with isolated forwarding and simulated hardware. |
| Controller and haptics | Supported Kishi V2 Pro USB descriptor. Stereo Firmware Native PCM and cleanup were tested with simulated USB. Sustained physical haptic cadence, end-to-end input latency and recovery remain unverified. |
| Network | Start on the laptop hotspot based on earlier physical tests. Use the hotspot address and Apollo port displayed by Windows. Direct physical hotspot gameplay remains unverified. |
