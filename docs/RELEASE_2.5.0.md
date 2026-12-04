# HapticBridge 2.5.0 — Firmware-Native Haptics

Firmware Native is the default on Android. The owner physically verified Alpha 3.5 Profile E at 100% in Diagnostics on a Vivo S7e and Razer Kishi V2 Pro, describing strength and punch comparable to HapticBridge 1.x gameplay through Razer Cortex. Equivalent wireless PCM and USB delivery have software verification. Physical wireless verification is pending.

## Install and play

1. Download the [signed Mobile APK](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.0/HapticBridge-Mobile-2.5.0.apk) and install it over the previous signed APK. Android 10 or later and data-capable USB-C host/OTG are required.
2. For local use, connect a [compatible Kishi V2 Pro](COMPATIBILITY_2.5.0.md), grant USB access, open **Diagnostics → Connect**, then select **Swing**, **Scan**, or a grip cue. **Replay** repeats the retained source. **Show legacy profiles** opens optional local comparison. **Match A–E firmware settings** requests sensitivity 66 and master 33 for comparison.
3. For standalone wireless, use the existing [Windows Alpha 3.1 portable ZIP](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.1), Windows 11 x64, .NET Desktop Runtime 10 and the documented audio-capable VIIPER/USB/IP setup. Extract the full ZIP and start DualSense Wireless on a private LAN. Select the PC on Mobile, confirm the six-digit PIN on both devices, then open **Controller**. Start the game after the virtual pad and haptic audio endpoint are ready. [Windows setup](RELEASE_2.5.0_ALPHA3.md) · [Compatibility matrix](COMPATIBILITY_2.5.0.md)

The default is 100% when a saved strength is absent. A deliberately saved strength applies locally and wirelessly. Alpha 3.5's 25% Diagnostics-only default was never persisted. The app ignores historical profile preferences. Local legacy comparisons reset on launch, return to the foreground, USB detach, or when the legacy section is closed.

## Troubleshooting and known limits

- **Missing or silent Kishi:** Check OTG, permission and initialization. Verify **Firmware Native — Recommended**, the app strength and Android media volume at playback start. Compare the requested firmware values and USB completions in the report. Matched mode fixes the hardware requests. For a local-to-wireless comparison, set both wireless grip trims to 100%.
- **PC absent or session interrupted:** Use a reachable private LAN and allow TCP 37843 and UDP 37844. Try the PC's private IPv4 address. Stop and reconnect to resample media volume. If paired with no gameplay PCM, check the virtual pad, haptic endpoint and the game's native DualSense mode.
- **Windows latency says Profile unknown:** Alpha 3.1 only recognizes A–C in latency metadata. Check Mobile's actual renderer label and export.
- **Imported WAVs:** The app accepts stereo 16-bit PCM at 4, 12 or 48 kHz up to eight seconds. Identify gameplay imports before full-range E USB playback. Stress variants remain for offline analysis. Physical motion precision, other phones and new Kishi descriptors remain unverified.
- **Artemis — Work in Progress — Implemented, Not Yet Verified.** The separate experiment implements host browsing, pairing, the library and host association. Game launch remains gated while combined video, listening audio, controller ownership and native haptics are unverified. The historical external Apollo/Artemis/Cortex route remains available with 1.4.2. [Artemis handoff](ARTEMIS_WIP.md)

[Alpha 3.5 Mobile rollback](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.5) · [1.4.2 legacy installer](https://github.com/Xuhk12426/HapticBridge/releases/tag/v1.4.2) · [Checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.0/SHA256SUMS.txt)
