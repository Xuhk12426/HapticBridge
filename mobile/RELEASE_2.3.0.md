# HapticBridge Mobile 2.3.0 fidelity candidate

Use Mobile 2.3.0 with Windows 2.2.9. This candidate changes Mobile and host-side analysis tools. It uses the existing Windows executable and wireless protocol.

## Cortex evidence and limits

Razer documents an audio haptics sensitivity control for the Kishi V2 Pro. The official China Android download redirects through `rzr.to/nexus-app-android` and `rzr.to/cortex-mobile-app-android` to Google Play package `com.razer.bianca`. No authorized APK or splits were available locally, and this host had no Play-enabled Android environment. JADX 1.5.7 was downloaded from its upstream release and hash-verified. Once an authorized Play installation is available, preserve its original base and all split APKs, verify signer consistency and check the installed version and sensitivity feature. The base manifest and DEX can then be checked for media projection, playback capture, USB calls, and JNI registration, with the ABI splits supplying native libraries. An authorized install from the device that already reproduces the stronger 1.x behavior is the most relevant sample. [Razer Mobile](https://www.razer.com/mobile/razer-cortex-mobile) · [Official China download link](https://rzr.to/nexus-app-android) · [Play listing](https://play.google.com/store/apps/details?id=com.razer.bianca)

The 1.x route sends game-authored haptic PCM as the Apollo/Artemis listening stream and uses Cortex to generate Kishi output from Android audio. The reported stronger feedback establishes a behavioral difference. Cortex's capture position relative to listening volume, PCM format, DSP, amplitude and protection, firmware behavior, USB protocol and actual cadence remain unverified. Its sensitivity control alone cannot establish any of these details.

RetroRazer's pinned source maps per-grip strength through scale, curve and a floor to synthesized sine or square cues. It targets 240 Hz, defaults to 16,000 peak codes, notes a previous 24,000 setting and caps tuning at 32,767. The interface 3 initialization and interface 4 packet path use 64-byte packets with 12 signed 16-bit little-endian stereo pairs and CRC-8/XOR. Its 1,500 writes/s is a software target for 18 kHz synthesis. Phase 0 measured roughly 1,000 successful writes/s on the Vivo and Kishi, including 600/600 writes and 0.8–1.2 ms intervals in one recorded run. Neither measurement establishes the firmware consumption clock or physical frequency. The reference demonstrates a wider numeric range for synthesized cues. Safe peak and sustained ratings for arbitrary broadband playback remain unknown. [Pinned RetroRazer source](https://github.com/XipleETH/RetroRazer-/blob/60f05d8642f9b6e00885be4612372c649571089f/patches/retroarch-sensa/RRSensa.java) · [Phase 0 measurements](<../../../research/kishi-v2-pro/TEST_RESULTS.md>)

## Comparison results

The transparent host path uses the production 48-to-12 kHz anti-alias filter and HyperSense framing. It omits DC suppression, gain, compression, peak and RMS limits. The final conversion rounds and saturates only at the signed PCM16 bounds. It emits a disk trace and has no USB playback entry point. Run `tools/Trace-WirelessWave.ps1 -Profile Transparent -Capture <float32 stereo 48 kHz WAV> -OutputCsv <trace stem> -JavaCompiler <javac.exe>` to write the packet file and numerical summary. Run the same command with `-Profile Legacy` or `-Profile Comparison` for the full stage traces and pass the Windows PCM tool or restore it first.

All levels are normalized to 32,768 PCM codes. Both captures and each replay represent 8 seconds. Each replay produced 96,000 stereo pairs, with zero queue drops or underruns. The production stage applies independent per-grip gain and the user strength exactly once. Neither transparent capture needed PCM16 saturation.

| Effect / stage | Peak | RMS | Capture RMS retained | Crest factor |
| --- | ---: | ---: | ---: | ---: |
| Scan capture | .955962 | .048076 | 100% | 19.88 |
| Scan 2.2.9 / legacy | .259399 | .032578 | 67.8% | 7.96 |
| Scan transparent | .959259 | .047827 | 99.5% | 20.06 |
| Scan comparison | .259399 | .032581 | 67.8% | 7.96 |
| Swing capture | .970510 | .079647 | 100% | 12.18 |
| Swing 2.2.9 / legacy | .259399 | .032523 | 40.8% | 7.98 |
| Swing transparent | .984802 | .079269 | 99.5% | 12.42 |
| Swing comparison | .259399 | .032535 | 40.8% | 7.97 |

Legacy was byte-identical to 2.2.9 for both cues. In the scan's 80–180 Hz band, stereo RMS fell from .034265 captured to .021417 legacy, with .034262 transparent and .021416 comparison. In the swing's 180–320 Hz band, .070920 captured became .029072 legacy, .070902 transparent and .029077 comparison. The decimator retained the dominant bands. Its 400 Hz passband and 9 kHz alias rejection have fixture coverage. The 5 kHz anti-alias cutoff and transport's 12 kHz sample rate constrain the bandwidth.

Against the time-aligned transparent reference, scan shape cosine was .9325 on both grips for both device profiles. Swing left/right was .9412/.9228 legacy and .9410/.9227 comparison. Inter-grip swing cosine was .8090 transparent, .7770 legacy and .7765 comparison. Stereo isolation with unilateral input is covered by fixtures. For swing, measured peak reduction time remained about 258/207 ms and additional RMS reduction about 133/99 ms. For scan the corresponding figures were about 121/120 ms and 76/74 ms. The comparison changes individual quiet samples and moved whole-cue RMS by less than 0.04%.

The comparison profile softens packet-wide peak reduction on below-ceiling samples while rolling energy is low and the sustained limiter is idle. It keeps the per-grip 8,500 peak and 6,000 RMS over 100 ms, plus the independent USB encoder guard and existing shutdown behavior. It is opt-in for one manual connection and stays selected only across that connection's automatic retries. A more aggressive sample-wise soft knee within the ceilings improved swing RMS to .033964 but degraded swing shape to .883/.834 relative to pre-limit. It also extended the longest continuous sustained reductions to 123/80 ms. That behavior was excluded from the build.

## Hardware A/B and export

1. With the same Kishi, firmware, Vivo, game state and grip, record several right-stick scans and identical swing attacks in 1.x with Cortex. Record Cortex sensitivity and phone listening volume. Check whether changing phone listening volume alone changes vibration. Keep that experiment separate from the main comparison.
2. Repeat in 2.2.9, then in 2.3.0 using Windows 2.2.9. Use the same Mobile strength and both grip trims, and repeat a quiet and a sustained effect. Use left/right test cues for separation. Compare onset, duration, detail, strength and any abnormal behavior.
3. Disconnect, open **Settings → Haptics**, enable **Compare on next connection**, and reconnect. Repeat the same events and export using **Export haptic diagnostics**. A fresh manual connection defaults to legacy. Stop on unexpected sustained vibration or heat.
4. Export after disconnect to include the session summary. Reports contain per-grip received 48 kHz PCM, pre-limiter, after-peak and prepared USB peak/RMS in PCM codes, reduction duration and largest gain loss, successful USB write rate, interval buckets and maximum gap, underruns, sequence gaps, discarded pairs, stop writes and session/profile state. The incoming stage reports the decoded Windows PCM. Use a Windows WASAPI WAV export for exact original float values. Two rolling files of up to 128 KiB each exclude endpoints and pairing material and can also be retrieved later from `Android/data/dev.hapticbridge.mobile/files/haptic-fidelity-2.3*.txt`.
5. To separate USB delivery from actuator behavior, measure grip acceleration at the same mount position for the pulse and sweep in both workflows. Compare frequency and duration to the known encoded cue and USB completion intervals. A Play APK for static work and a trace of Cortex USB traffic on the same hardware would let us compare its actual sample format, drive levels and timing before changing limits.
