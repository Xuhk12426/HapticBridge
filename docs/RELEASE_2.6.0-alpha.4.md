# Native workspaces · 2.6.0-alpha.4

Review branch `dev/native-signal` starts at `8d539c2`, the remote development head and tag v2.6.0-alpha.3 at checkout. Keep 2.5.3 as the stable download. Android version code 67 follows 66. No new dependencies, permissions, updater channel changes or protocol versions.

## How the applications fit together

* Windows WPF `MainWindow` hosts the wireless listener, Apollo workflows, existing streaming and external paths, and Testing. Navigation switches at 850 × 540 DIPs between grouped rail and compact routes. Testing separates controller, latency and PC playback. Only the visible latency view refreshes its meters. Both bars share a millisecond scale, and text retains the exact stage, P95 and uncertainty. The endpoint is software completion at VIIPER or USB.
* Android `CompanionScreen` builds native Play and Signal views. The dashboard uses current authentication, USB permission and readiness to guide standalone setup. The streamed library retains its independent eligibility. Signal opens haptics, listening, diagnostics and timing. Presets A–C store digital strength and independent L/R levels in existing private preferences, with explicit recall. They cannot approve a device, select a transport or change firmware sensitivity. The touchpad checks battery on entry and every 30 seconds, previously every render including the dashboard.
* Windows `WirelessHapticServer` authenticates before controller acquisition and transports game PCM. An acquisition exception reported via HBCE now follows the session I/O failure path even during concurrent disposal. Android `StreamingService` and `LivePcmBuffer` feed the selected USB writer. See [mobile architecture](../mobile/ARCHITECTURE.md), [Windows updates](WINDOWS_UPDATE.md) and [Android updates](AUTO_UPDATE.md).
* Profile E retains priority, firmware-native processing and independent signed PCM16 at unity. No changes to its transport. Profile F still requires explicit approval in Diagnostics on an exact V3 Pro HID attachment and operator confirmation of firmware 2.0.0.0. Test only with a separate physical qualification plan. Full-scale encoding establishes no sustained operating limit.

## Sensa HD evidence

[Protocol handoff](2.6.0-SENSA-HD-HANDOFF.md) records descriptor bounds, hardware accounts, USB fixtures, historical raw PCM and source licenses. Rechecked [Rumblebridge](https://github.com/Mokomis/rumblebridge/tree/ee612c47cc88427c7e1931466b4f458371142d84), [WYVRN DevKit](https://github.com/WyvrnOfficial/RazerSensa_DevKit/tree/b12e2c3239cd2ae08269f4ea27b0f63fe3c54067) and [Unity CoreSDK](https://github.com/Interhaptics/Unity_CoreSDK/tree/c945515ad3b8904372aa4079baccea95019f9651) heads against the prior research. Re-ran the ARM64 libHAR encoder oracle using the pinned SHA-256 and obtained the matching 47-byte body. This verifies the synthetic writer fixture only.

* V3 Pro 1532:0724 has third-party physical evidence for 30 ms reports. Both 10 ms candidates (duration 10 and 40) remain experimental. Direct software tests confirm three bands per grip and two transient slots can be encoded. Firmware interpretation, phase, padding, stop and ACK timing need capture. The renderer shares residual loads across quadratures without changing sum order. A source or render stall of a full period now cancels stale finite playback or recovers live, clearing history and silencing outstanding output. Oversized and truncated ACKs fail closed.
* Ultra 071a and Pro 0724 are present in [PeaSyo controller](https://github.com/Geocld/PeaSyo/blob/953067545d71b3dc197442d244d833b3a6738d76/android/app/src/main/java/com/peasyo/input/RazerKishiController.java). The [sender](https://github.com/Geocld/PeaSyo/blob/953067545d71b3dc197442d244d833b3a6738d76/android/app/src/main/java/com/peasyo/input/RazerKishiHapticSender.java) writes to an endpoint from interface array index 3. This does not qualify PCM for either device. Retain offline packetization and resampling only. Ultra 05/85 remains a separate capture lead.
* XL 0727 is absent from that implementation. The previous [OpenNOW PR](https://github.com/OpenCloudGaming/OpenNOW/pull/1125) remains a lead. The historical source path was unavailable at upstream head 6099270. Require independent XL descriptors, metadata, firmware and transaction traces. No XL or Ultra USB route is enabled.

## Repeatable measurements

Use .NET 10 SDK, JDK 17, Android platform 29, Python 3 and ripgrep. From the repository root on Linux run

```sh
tools/test-mobile-host.sh "$ANDROID_HOME/platforms/android-29/android.jar"
tools/test-portable-dotnet.sh
```

For the signed local test APK use [Mobile build](../mobile/BUILD.md) with build-tools 35.0.0. Keep the same private test key across upgrades. For Windows runtime testing run the full PowerShell interop suite listed in [AGENTS.md](../AGENTS.md).

| Linux x64 checks | 8d539c2 | Alpha 4 |
|---|---:|---:|
| Stereo render + pack, median / P95, μs | 185.7 / 302.6 | 121.5 / 190.5 |
| Mixed-slot CRC32 | 0f700db3 | 0f700db3 |
| Overview allocation, stopped / active, bytes per read | 36,660 / 49,580 | 56 / 360 |
| Windows UI debug DLL bytes | 2,294,784 | 2,298,880 |
| Standalone DEX bytes | 391,580 | 397,092 |
| Local v3-signed APK bytes | 1,897,119 | 1,897,119 |

RenderBench reports the median of three JVM runs here, 2,000 warmup plus 8,000 timed 10 ms slots each. Compile the same fixture against the historical renderer for comparison. Timings vary with CPU load. For allocation, compile WirelessLatency.cs alone in a .NET 10 Release console, Begin(1,true,true), add 128 samples of 1–128 ms to each of the five Overview endpoints plus Android input queue and Haptic USB transfer. Warm 50 reads then measure GC.GetAllocatedBytesForCurrentThread over 1,000 alternating Overview calls with Selected 0 and 3. The UI copies one endpoint window to stack storage and sorts outside the lock. These are allocation counts, not working set or gameplay latency.

The existing synthetic checks retained 504/504 carrier matches, ideal phase-aligned NRMSE 0.011, 0.732 Hz steady off-grid MAE and 0.263 ms mean transient offset error. The original moving sweep remains 4.792 Hz MAE. New offline CarrierTracking tests a same-slot sinusoidal recurrence across both directions and eight starting phases. On 896 clean glide observations it reduced dominant-frequency MAE from 4.746 to 0.736 Hz. It worsened 24 mixed-tone and three DC-offset observations. Keep it offline until evaluated on captured content with better mixture rejection and consistent amplitude refitting.

## Verification and outstanding work

* Clean Windows cross-build. The Linux runner uses a temporary .NET Core runtime config against the compiled MSTest assembly. 48 selected tests passed including Java TLS interop, association, 100 authenticated failure/reconnect cycles, metadata validation, timing, input, upgrade commit, rollback and recovery. A preliminary run saw the simulated controller acquisition exception escape disposal. The post-fix interop and filtered MSTest runs passed.
* Four updater cases attempted separately require Windows. Two failed loading PresentationCore, one needs cmd.exe and the locked-file rollback assertion failed under Linux file semantics. They are explicitly excluded from the Linux command. Recheck all four plus real installer elevation, signature verification and process restart on Windows.
* The Mobile script compiles both source trees and runs 14 Java host suites, offline Sensa experiments and three Python tests. Archived Profile E digest, signed rails, stereo isolation and strength checks passed. All four generated TSV streams matched the alpha.3 fixtures byte for byte. Both local APKs passed v3 signature verification with a disposable test key.
* Still needed on Windows are WPF rendering, scaling, focus order, assistive technology, theme contrast, VIIPER ownership, real WASAPI capture, idle CPU, GPU load and active gameplay memory. Check standalone and bundled Artemis on real phones including motion, sleep/wake, roaming, permission denial and firmware-specific detach/reconnect. Collect USB OUT/IN and accelerometer traces on a common clock before promoting any Profile F mode.

## Emulator observations

On Android 10 AOSP x86_64 revision 8, 720 × 1440 at 320 dpi, installed code 66, upgraded in place to 67 and installed the refined code 67 with the same disposable certificate. Initial ADB install clients hung after Package Manager registered the versions. The final streamed install with `adb install --no-incremental -r` reported success. Use this option if the client hangs. Verify the installed version with `adb shell dumpsys package dev.hapticbridge.mobile`.

| Play | Signal | Haptics |
|---|---|---|
| ![Local PC and USB readiness](screenshots/alpha4-play.png) | ![Audio, haptics and testing](screenshots/alpha4-signal.png) | ![Digital strength and presets](screenshots/alpha4-haptics.png) |

The first render exposed a lock on Diagnostics caused by sharing controller status references. Binding status to the specific row fixed it. Reduced wrapping at 360 dp and moved presets above firmware sensitivity. System UI stalled in the baseline capture. One cold launch per build reported 13,912 → 8,536 ms and process PSS samples of 30,111 → 32,053 KiB. The earlier alpha.4 layout also sampled 29,061 KiB. Software CPU emulation, different system load and unaligned sampling make these inconclusive. Repeat on a phone with a steady foreground session before attributing a startup improvement or memory regression.

Preset interaction check passed. In Signal → Haptics, save A at 100/100/100, change master to 54% and left to 27%, then reopen A. The [confirmation dialog](screenshots/alpha4-recall.png) shows both sets of values. Apply restored all three sliders to 100%. This checks the UI and preferences path only.

After the portrait pass, the first landscape inspection showed testing below the fold. The final layout puts tabs in the header at regular font sizes on wide devices, with two columns for [Play](screenshots/alpha4-play-wide.png) and [Signal](screenshots/alpha4-signal-wide.png). Both were inspected after rotation. The final install launched in 5,745 ms under software emulation. A sample during launch reached 41,103 KiB PSS and a later sample was 31,615 KiB. The variation reinforces the need for repeated device profiling. Night mode did not activate in this emulator.
