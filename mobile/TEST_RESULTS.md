# HapticBridge Mobile Phase 1 test results

Candidate HapticBridge Mobile 2.0.0 (version code 1), package dev.hapticbridge.mobile. APK SHA-256 `7883e0bfb974934e32fe4f29840ffdc203c5c23dc92703f3dd517528d1389a8c`. Generated fixture SHA-256 `7ddb36a65497b12e27daaa8a14856c38b2d956a5b7f09ca051a56d8724f8c920`, matching the Phase 0 fixture.

## Automated and wired checks

| Check | Result |
| --- | --- |
| Phase 0 ProtocolTests | Passed. Startup, frame digest, stereo order, independent channels, clipping, CRC and tail padding. |
| Phase 0 PcmTests | Passed. WAV validation, PCM shape and limits, supported cadence, bounded duration, cancellation and silence, short write, simulated detach and missed deadline. |
| Full-strength wire comparison and strength | Independently compiled the archived 0.1.6 module and Mobile. The imported WAV and sustained cue each produce the same packet sequence, including start and stop silence, on both. The digests are pinned in PcmTests, which also verifies 50% halves each signed sample and 0% is silent. |
| Mobile SessionTests | Passed with a controlled USB backend. Permission denial and retry, initialization, buffer bounds, invalid PCM, repeated Start/Stop/Disconnect, queued-work cancellation, failure reporting, detachment, reattachment with a reused device ID, safe foreground invalidation and resource cleanup. |
| APK | Java, DEX, resource linking, ZIP alignment and API 29 APK Signature Scheme v3 verification passed. |
| Clean-source build | A Git archive of Mobile source commit `1c20dda12a13828b56782c66ef1527e7bd3860b1` built independently with the same toolchain. The rebuilt DEX, manifest and resource table match the installed APK byte-for-byte. The MIT notice matches after line-ending normalization. |
| Vivo S7e install and launch | Wired ADB installed and cold-launched the APK. Android reported model V2031EA, API 29 and the expected package version. The fixture was copied to Downloads and scanned. |
| Archived lab rollback hashes | 0.1.5 and 0.1.6 matched their original SHA-256 digests. |

## Docked physical check

Vivo S7e on Android 10 with Razer Kishi V2 Pro USB 1532:0717, descriptor version 1.01. The tester reported that the docked checklist worked. Full strength felt weak and 50% could not be felt, including with the imported fixture WAV. Permission and initialization, left and right cues, WAV import, concurrent controller input, attached Stop, detach and fresh playback after reconnect, and app restart are covered by this aggregate report. No individual event trace, Mobile packet-rate reading, or instrumented strength measurement was collected. Rotation and Home cancellation were optional and were not confirmed individually. The Lab 0.1.6 physical results are the comparison baseline in research/kishi-v2-pro/TEST_RESULTS.md in the original workspace.

1. Undock from the PC, enable OTG if needed, dock the Kishi and open Mobile. Grant USB permission and tap Connect. Expect Ready and verified HyperSense.
2. Select Left test and Start. Expect output only in the left grip. Tap Stop during a pulse and check cessation. Repeat with Right test for the right grip.
3. Import Downloads/hapticbridge-stereo-fixture.wav and tap Start. Expect left, right, then both. During Stereo test, press buttons and move sticks, triggers and D-pad. Confirm the readout changes and the during-playback count increases.
4. Run the same Stereo test at 100% and 50%. Expect lower strength at 50%. Repeat at a perceptible level if a short portion is hard to compare.
5. Undock during a pulse. Expect vibration to cease and the buffer to clear. Redock, grant permission as needed and Connect. Confirm silence until a fresh selection and Start. Close and reopen Mobile, then run a fresh cue.
6. Rotate during a foreground run and verify input and playback continue. Go Home during a separate run and verify playback stops and a fresh run can be started after returning.

Compare the direction, behavior, recovery and reported host delivery against the 0.1.6 results. A qualitative check by feel cannot establish physical frequency or mechanical stop latency.

## Phase 2 Windows capture

Tested on the existing VIIPER virtual DualSense and Windows shared-mode WASAPI. The endpoint reported 48,000 Hz, four channels, 32-bit float, mask 0x33. The original 1.4.2 Windows test suite passed, then the expanded suite passed 123 tests. The added tests cover exact signed PCM and float stereo extraction, speaker rejection, cancellation before open, and restart. The capture utility built with zero warnings or errors.

| Live input using existing test mode | Captured frames | Left peak | Right peak | Result |
| --- | ---: | ---: | ---: | --- |
| Left rumble | 41,760 | 0.56000 | 0.00000 | Left only |
| Right rumble | 42,336 | 0.00000 | 0.56000 | Right only |
| Concurrent left and right rumble | 42,336 | 0.56000 | 0.56000 | Both, with 28,386 frames active on both |
| Ordinary front speaker tones | 52,896 | 0.00000 | 0.00000 | No haptic PCM |

Windows flagged one to three discontinuities across each short run. The capture interface exposes those flags and the source clock. File previews append the available PCM in packet order without filling time gaps. The raw test WAVs retain the 48 kHz float samples in .cache/hapticbridge-phase2-captures under the original workspace. Offline FFmpeg conversion produced `dualsense-check-mobile.wav` from the left, right and concurrent captures in that order. The unchanged Mobile parser accepted 31,608 pairs at 12 kHz, with both active channels present after conditioning.

Horizon Forbidden West Complete Edition v1.5.80.0 produced rear-channel PCM through the same VIIPER and WASAPI session with the built-in cues idle. The eight-second gameplay export saved 384,000 native float32 stereo frames. Both channels reached a peak of 0.97051, 16,752 frames had simultaneous samples above 0.01, and 44,120 frames had different left and right sample words. WASAPI flagged one discontinuity. The converted `horizon-gameplay-mobile.wav` (SHA-256 `44ad75c1c66e8136ee3013e6035ef26d2798555d6dbc39e41a4525f7d887a470`) was accepted by the unchanged Mobile parser as 96,000 stereo PCM16 pairs at 12 kHz. Conversion used no gain adjustment. [Nixxes DualSense support](https://support.nixxes.com/hc/en-us/articles/48738348799123-Which-controllers-are-supported-in-Horizon-Forbidden-West-Complete-Edition-on-PC)

Both previews were copied into Downloads on the Vivo S7e through wired ADB. The installed Mobile package remains 2.0.0 (version code 1, API 29). With the Kishi docked, the tester felt the exported playback and described it as much lighter than the preceding live haptics. This was a qualitative playback confirmation. Separate per-grip feel and mechanical output levels were not recorded for these previews. Mobile's existing conditioning limited the converted gameplay clip to 8,289 left and 8,500 right peak codes. The capture and offline conversion applied no gain changes, and Mobile's safety limits were retained.

## Phase 3 verification

- Windows passed all 124 tests. The interoperability fixture launched the production Mobile Java receiver against the production .NET TLS server and supplied deterministic WASAPI-format samples at the capture boundary. It checked that incorrect pins and tokens could not start capture, that valid TLS delivered left-channel PCM with a silent right channel, that the receiver's retry loop recovered from a forced disconnect, and that Windows shutdown closed an authenticated connection.
- The Mobile build passed all host suites. Wireless tests rejected duplicate, malformed and late PCM records and verified stale PCM removal on idle or sequence loss. The existing playback tests verified bounded buffering, channel isolation, cancellation, and three final silent USB packets.
- Windows Release publish succeeded. Mobile 2.0.1 built and passed v3 signature verification for API 29. The original Phase 1 APK retained SHA-256 7883e0bfb974934e32fe4f29840ffdc203c5c23dc92703f3dd517528d1389a8c.
- The cross-platform TLS test ran on the Windows host with desktop Java. On-device TLS, Android foreground playback with Artemis, physical grip separation, Wi-Fi recovery and game feel await the bench checklist.

## Standalone wireless and Vivo network verification

- The standalone Windows cue source uses the same TLS sender, receiver, buffering and HyperSense path as WASAPI streaming. Automated TLS tests received each production cue on the expected stereo channel with the other channel silent. The Windows suite passed 124 tests.
- Signed Mobile 2.0.3 was installed and its APK hash matched the build. With the Kishi detached, the Vivo authenticated at 192.168.137.25 over Wi-Fi to Windows at 192.168.137.1. Mobile displayed 1,376 received PCM packets from the standalone cue source. Wired ADB supplied installation, file transfer and diagnostics.
- Initial runs showed reconnections. Mobile clears delayed PCM and continues the authenticated session when it encounters a late record. A missing Windows virtual endpoint now leaves the authenticated client waiting on silence, and a missing Mobile USB device leaves pairing available. Physical grip playback, live WASAPI capture through Phase 3, and game-authored playback alongside Artemis still require the ordered docked test.

The tester confirmed physical left and right grip playback over Wi-Fi in standalone mode on the Vivo S7e with the Kishi V2 Pro docked. Pairing succeeded after importing a file that matched the running listener. The next checks are live WASAPI cues through the virtual DualSense and game-authored haptics alongside Artemis.

During the wireless gameplay check, the tester felt vibration and reported weaker output and a substantially different right-stick scan effect compared with their prior setup. Windows enumerated the DualSense audio endpoint and had an established connection to the Vivo. This is a qualitative gameplay result. No matched scan captures or actuator measurements were collected, and the separate WASAPI left/right cue check was not confirmed in this report.

The tester also reported that only portions of some game cues were perceptible, with the swing attack particularly weak. A host replay of the earlier eight-second Horizon Forbidden West capture through the Mobile live PCM buffer at 100% measured 0.9705 native peak and 0.2594 conditioned peak, with a conditioned-to-native RMS ratio of 0.38. These values describe PCM from the earlier capture. The exact swing and scan were not isolated, and no measurements separated limiter effects from receive underruns or actuator response during those cues.

## Phase 3 waveform fidelity investigation

A stage trace of the archived eight-second Horizon Forbidden West capture at 100% strength produced the following normalized PCM levels. This capture has no isolated swing or scan labels. Wire decode used the Windows float-to-PCM16 rule in the replay and the production Android decoder. The trace used real Mobile processing and compared every encoded USB sample word with its limited input. The replay supplied data on schedule, so its zero underruns give a control for measuring processing loss.

| Stage | Peak | RMS |
| --- | ---: | ---: |
| Windows WASAPI float32 | 0.970510 | 0.087423 |
| PCM16 wire decode | 0.970520 | 0.087423 |
| 48-to-12 kHz resampler | 1.001057 | 0.087049 |
| DC filter | 1.116577 | 0.084517 |
| Peak and rolling RMS limiter | 0.259399 | 0.031360 |
| Decoded HyperSense USB packet | 0.259399 | 0.031360 |

The largest level reduction was in the limiter. The old path also clipped filter overshoot to PCM16 before applying its safety limits. The live buffer now keeps wider intermediate samples and applies one gain to both channels for each 1 ms USB packet. The 8,500-code peak and 6,000-code rolling 100 ms RMS ceilings remain enforced. Phase 0 records these ceilings as conservative lab controls. It did not establish hardware strength or thermal ratings.

Run tools/Trace-WirelessWave.ps1 with the labeled 48 kHz float32 stereo WASAPI WAV, an output CSV path, and the JDK compiler path for each cue. Mobile 2.0.4 reports active underrun pairs and late packets while streaming. The HapticBridgeStream log also records packet sequence gaps, queue discards and explicit idle silence. An active underrun means the USB worker ran out of samples before receiving an idle marker. Isolated swing and scan captures and their live counters remain outstanding. Mobile tests and all 124 Windows tests passed.

### Isolated game cues

The tester triggered one right-stick scan and one swing in separate eight-second recordings. The tester felt nothing on the isolated swing. Each Windows recording reported one WASAPI discontinuity across its capture session. The deterministic replay contained zero underruns and zero discarded pairs for both recordings. Wire decoding preserved RMS to six decimal places, and the USB encoder preserved every limited word. The on-device log is still needed to determine whether the live swing encountered an underrun, late packet, or sequence gap.

| Cue | WASAPI peak / RMS | Resampled peak / RMS | DC-filtered peak / RMS | Limited and encoded peak / RMS |
| --- | --- | --- | --- | --- |
| Scan | 0.955962 / 0.048076 | 0.959274 / 0.047827 | 0.908539 / 0.046645 | 0.259399 / 0.033108 |
| Swing | 0.970510 / 0.079647 | 0.984821 / 0.079269 | 1.149506 / 0.076631 | 0.259399 / 0.030156 |

The raw WAVs and stage CSVs are in the original workspace under .cache/hb-matched-game-cues. The swing replay retained about 38% of the source RMS and the scan about 69%. Those ratios measure PCM across each recording. They do not measure perceived strength.

Wired ADB confirmed Mobile 2.0.4 and an active foreground service after the isolated swing, but logcat returned no HapticBridge counters. The prior run cannot establish whether USB initialized or underruns occurred at the cue. Mobile 2.0.5 now retains timestamped diagnostics in its app-specific external files directory using a bounded asynchronous writer. The authenticated-session entry was verified on the Vivo over Wi-Fi with the Kishi detached. Docked USB initialization and counter records await the next swing.

### Live playback diagnostics

The November 30 file recorded 96 authenticated Wi-Fi sessions, 85 HyperSense USB initializations and 66 Mobile playback stops for a missed timing deadline. It also recorded 24 Windows-initiated stream closures and six receive timeouts. One USB playback interval reached 4,092 underrun pairs before a receive timeout. The log confirms both active underruns and repeated session interruptions, in addition to the attenuation measured offline. It does not map each perceptual report to a specific counter interval or establish the Windows-side cause of its stream closures.

Mobile 2.0.6 recovers from a late live USB worker wake by clearing queued PCM, sending silence and resuming the normal schedule in the same connection. It counts those events separately as timing recoveries. A deterministic 40 ms late-wake test verified stale PCM clearing, silence, fresh PCM resumption and final Stop silence. Finite playback and USB transfer failure handling retain their existing behavior. The Mobile build and regressions passed. Physical confirmation and the separate causes of Windows-initiated closures remain open.

### Fidelity candidate 2.0.7

- Live peak headroom is 12,000 codes, the existing packet encoder ceiling and the transient peak exercised in Phase 0. The exact 6,000-code RMS limit over every 100 ms and the finite clip ceiling remain in effect. Level anticipation spreads the RMS budget through a cue. The live DC filter retains more low-frequency waveform while rejecting steady DC.
- The matched swing and scan both reached a normalized USB peak of 0.36621 versus 0.25940. Swing RMS moved from 0.03016 to 0.03053 and scan RMS from 0.03311 to 0.03368. The goal of the gain changes is stronger transients and fewer lost waveform sections within the existing sustained limit. These are replay measurements.
- The live buffer preserves fresh PCM after scheduling pauses and brief packet gaps, rejects stale samples, and resumes at 15 ms of buffered PCM after underrun. Windows now tolerates a 350 ms blocked write and Mobile allows a 600 ms receive timeout. Sequence and latency checks still drop late waveform. Mobile tests and all 124 Windows tests passed. Physical retest is pending.

### Fidelity candidate 2.0.8

The host replay used the Windows sender's float-to-PCM16 conversion, the Mobile receiver's PCM decoder, and the production resampler, limiter, pacing loop and USB encoder. It checked that every decoded network PCM word matched the sender payload and every decoded USB PCM word matched the final limiter stage. Each ideal eight-second replay emitted 96,000 stereo pairs with zero underrun or discarded pairs. The resampler changed RMS by less than 1% on both captures and passed stereo, ordering, 400 Hz passband and 9 kHz rejection tests.

| Saved cue at 100% | WASAPI RMS | Resampled RMS | After live DC filter | After 2.0.8 peak limit | 2.0.7 USB peak / RMS | 2.0.8 USB peak / RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Swing | 0.079647 | 0.079269 | 0.078442 | 0.034732 | 0.366211 / 0.030852 | 0.259399 / 0.032523 |
| Scan | 0.048076 | 0.047827 | 0.047543 | 0.033451 | 0.366211 / 0.035639 | 0.259399 / 0.032578 |

Normalized values use 32,768 PCM codes as full scale. Strength at 100% made no numerical change. Most attenuation occurred in peak limiting. The quiet right grip in the synthetic fixture increased from 179 to 614 RMS codes with a loud left grip. The slider produces an exact 50% reduction within integer quantization at its midpoint. The default restores the Phase 0 lab limit of 8,500 peak codes and retains the exact 6,000-code rolling 100 ms RMS ceiling. The experimental 12,000-code run reached 0.033985 swing RMS, ahead of the 2.0.7 replay at the same peak ceiling. This trial is available exclusively in the host replay pending hardware validation.

Aligned waveform cosine similarity against the DC-filtered reference went from 0.873 to 0.935 for the swing and from 0.947 to 0.937 for the scan. The swing previously had ten zero-valued USB samples whose input exceeded 0.5% of full scale. None remained in 2.0.8. Neither scan replay had such zeroes.

With a simulated 3 ms worker stall and periodic coalescing of three TCP records, 2.0.8 improved the minimum waveform packet interval from 0 to 1 ms and went from 12 underrun pairs to zero. Both versions reached a 4 ms maximum interval. A short-refill test verified that an isolated 5 ms packet leaves priming instead of expiring in the queue. USB initialization starts at pairing so the first cue can arrive after setup. The simulated clock does not establish Android USB transfer or actuator timing.

All 124 Windows tests passed, including authenticated TLS interoperability with the production Java receiver, pin/token rejection, reconnect and stop. Mobile host protocol, PCM, session, wireless framing and rollback fixtures passed. The Android 10 APK signature verified, and the Windows Release application published successfully. The verified Phase 1 APK hash is unchanged. Wired ADB could not start its daemon in the unattended session. Updated APK installation, foreground playback alongside Artemis and physical vibration comparison are pending.

Run `tools/Trace-WirelessWave.ps1 -Capture <48 kHz float32 WAV> -OutputCsv <path> -JavaCompiler <javac.exe> -Dotnet <dotnet.exe>` after restoring the Windows PCM tool. The output includes the PCM stages, simulated USB timestamps and a companion `.usb.bin` with full HyperSense reports. Use `-Jitter` for the timing replay. Relative to the Windows workspace, the traces are under `.cache/hb-fidelity-208`, the signed APK is `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.0.8.apk` and the Windows build is `.cache/hb-fidelity-208/windows/HapticBridge.exe`.

Razer Nexus documents an Audio Haptics Sensitivity control. The published support material provides no transfer function or actuator compensation settings. A matched Kishi comparison is needed to determine how much of the remaining difference is in the mechanical response. [Razer Kishi V2 Pro support](https://mysupport.razer.com/app/answers/detail/a_id/13412/kw/accessories)
