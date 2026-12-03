# HapticBridge 2.5.0 — Alpha 3.3

This Android prerelease enables controlled USB haptic playback for **D · Transparent** and **E · Firmware-native** in Diagnostics. Choose a built-in cue or import a stereo PCM16 WAV up to eight seconds. Both profiles use 4 kHz USB output, one fixed gain across the clip and both grips, and the existing Stop and USB lifecycle.

The fixed-gain slider starts at 25% of the allowed gain for the current clip. Its maximum holds output within the existing 8,500 peak and 6,000 per-grip rolling 100 ms RMS limits and limits sustained bias. The published stock Cortex reconstructions do not qualify higher levels. **Compare offline** still analyzes unrestricted D/E without sending their PCM to USB.

For manual testing, attach and initialize the Kishi in Diagnostics. Enable **Match A–E firmware settings (66 / 33)**, choose **Pulse** or an imported WAV, then use **Next profile and replay**. The clip is retained while stepping through the profiles. The exported report includes the actual fixed gain for D/E. Existing A/B/C behavior remains available, including the original local configuration with the matching option unchecked.

The existing Android signer and package are used with version code 35. Install over Alpha 3.2. The [Alpha 3.1 Windows build](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.1) remains the matching desktop release.

Android host and emulator validation cover digital playback packets, 4 kHz cadence, Stop, simulated detach and USB faults, and the Diagnostics interface. Physical actuator behavior and any higher operating envelope remain unverified. [Operating envelope and test procedure](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0-alpha.3.3/docs/PROFILE_DE.md)
