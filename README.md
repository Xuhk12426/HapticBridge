# HapticBridge 2.5.0 — Alpha 3.2

This Android update adds **Profile E · Firmware-native (offline)** to the PlayStation-style Diagnostics screen. Choose a cue or import stereo PCM16, select E, then tap **Compare B/C with E**. Import a matched stock Cortex WAV to compare per-grip digital peaks and rolling RMS on the same recording.

E preserves 4 kHz stereo PCM input and uses anti-alias resampling and PCM16 saturation for higher-rate files. The comparison removes the host peak compressor and rolling RMS conditioning and applies only the selected linear strength. **Profile E is computational only. Physical playback is disabled pending qualification.** The available Cortex references are reconstructions. Two archived cues exceeded their estimates, particularly over sustained windows.

A, B and C keep their existing USB playback behavior and amplitude guardrails. This APK uses the existing Android signing identity and increases the version code to 34. Install it over the current Mobile app. The [Alpha 3.1 Windows build](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.1) remains the matching desktop release.

The signed APK passed Android 10 emulator and host playback regression checks. The Vivo and Kishi hardware were unavailable for qualification. [Profile E method and qualification requirements](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0-alpha.3.2/docs/PROFILE_E.md)
