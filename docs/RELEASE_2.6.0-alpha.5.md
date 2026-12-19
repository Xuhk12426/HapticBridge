# HapticBridge 2.6.0-alpha.5

Review branch `dev/signal-studio` builds on [Alpha 4](RELEASE_2.6.0-alpha.4.md) at `75d954a`. Android version code 68. Keep 2.5.3 as the stable release. The new USB routes and Windows rendering still require qualification.

## Native workspaces

* Windows uses the existing WPF shell. Wireless shows the phone, input and haptic states separately. The vector diagram reflects readiness, never signal magnitude. Session details distinguish Android hardware, owner, capture and feedback. Remote Play splits Artemis streaming from PC display. Studio groups controller and motion monitoring, grip cues, latency and PC playback. Diagnostics can search the report. Settings owns update controls, with an offer shortcut on the main screen. Existing streaming and external audio commands keep their ownership checks.
* Mobile uses platform views. Play shows the next setup action, a tappable controller and display options. Studio opens the mixer, listening controls and individual diagnostics. Devices brings USB review, paired hosts and streaming setup together. A missing integrated Artemis library opens setup guidance. Named presets reuse the original A–C digital values and leave firmware settings alone. The default Lagoon accent preserves existing color selections.
* Android 10 software emulator, 720 × 1440 and rotated, during development. [Play](screenshots/alpha5-play.png) · [landscape](screenshots/alpha5-play-wide.png) · [Studio](screenshots/alpha5-studio.png) · [landscape](screenshots/alpha5-studio-wide.png) · [Devices](screenshots/alpha5-devices.png) · [mixer](screenshots/alpha5-mixer.png) · [Settings](screenshots/alpha5-settings.png). Inspection caught a collapsed landscape Play view. The shared split layout now sets its own orientation. Captures show no physical controller.

## Profile F

**Experimental only.** HapticBridge has no physical measurements for these routes. An echo confirms a USB transaction. It cannot establish grip motion, correct firmware interpretation or safe amplitude and duration. Full-scale digital values are representation bounds. No automatic family probing, raw PCM writes, fallback report types or synthesized bass boost.

| Razer USB PID | Gate and transport | Basis and limitations |
|---|---|---|
| 071a Ultra | Interface 4, 05/85. 20-byte command 0E, 10 ms cadence and duration field 10. Four envelope values per grip from the current slot, 30 ms pitch history. | [Moonlight V+ R sink](https://github.com/peterHPY/moonlight-vplus-r/blob/3148262728bc10985530797aa3698a54df5ee941/app/src/main/java/com/limelight/binding/input/haptics/RazerKishiHapticsSink0E.kt) and [encoder notes](https://github.com/peterHPY/moonlight-vplus-r/blob/3148262728bc10985530797aa3698a54df5ee941/docs/OPEN-HAPTICS-ENCODER.md). The sink documents replies. Exact echo semantics are uncertain. Our stricter echo requirement may reject working units. No SET_REPORT fallback. |
| 0724 V3 Pro | Interface 4, 04/84. Operator must confirm HID firmware 2.0.0.0. Preserves 30 ms comparison and two 10 ms three-band candidates with transient slots. | [rumblebridge](https://github.com/Mokomis/rumblebridge/tree/ee612c47cc88427c7e1931466b4f458371142d84) physical account for 30 ms. [Prior SDK evidence](2.6.0-SENSA-HD-HANDOFF.md) covers the competing duration fields and offline PCM work. |
| 0727 V3 Pro XL HID | Interface 4, 04/84. Read capabilities, validate firmware layout, enter design mode only when needed. Padded 64-byte reports every 10 ms, duration 40, up to three bands, no transient events. | [Moonlight V+ PR 636](https://github.com/qiin2333/moonlight-vplus/pull/636), [reviewed code](https://github.com/qiin2333/moonlight-vplus/tree/7138f4170bc5b8a2f5906dd03b156e2710e06f81/app/src/main/java/com/limelight/binding/input/haptics). Author reports five device checks at zero strength. Physical pulse and descriptor dump skipped. |
| 0729 V3 Pro XL Android | Interface 4 named `Razer HD Haptics Specifications`, paired IN/OUT endpoint numbers. Stream only, 64 bytes every 30 ms during effects. One band or explicitly selected two-band analysis, four 7.5 ms points per band. No metadata or mode writes. | [DELOS device rules](https://github.com/DELOS-STREAM/DELOS-android/blob/6c89639efbd5ca53b9f8012b4970eef73c0a3254/docs/RUMBLE.md), [wire format and analysis](https://github.com/DELOS-STREAM/DELOS-android/tree/6c89639efbd5ca53b9f8012b4970eef73c0a3254/app/src/main/java/com/limelight/binding/input/razer), issues [284](https://github.com/DELOS-STREAM/DELOS-android/issues/284), [288](https://github.com/DELOS-STREAM/DELOS-android/issues/288), [307](https://github.com/DELOS-STREAM/DELOS-android/issues/307). Third-party XL testing on Odin and Mac. Issue 288 explicitly leaves the Android waveform implementation untested on an XL. Mac calibration cannot qualify Android. |

Other IDs remain excluded, including Apple 0728 on another interface, 0719, 0037 and 0721. No further independently qualified Kishi route was found. Historical 55AA and interface-index PCM experiments do not establish a working raw PCM transport.

### Lifecycle and failure handling

1. Disconnect the wireless session and stop local playback. Devices offers review only for an eligible USB interface. Check the model and installed firmware in Nexus and close Nexus. Enter the installed version and explicitly choose a transport. Ultra and XL have no verified firmware allowlist. Their numeric version is an operator record only. USB bcdDevice is checked for attachment consistency and never treated as firmware. Approval stays in memory and can be revoked in Devices. Detach clears it. Profile E takes priority.
2. `UsbController` and `SensaHdOutput` recheck the attachment, permission and mode. All routes require VID 1532, one configuration and a unique interface 4 with alternate 0, HID class and exactly two 64-byte interrupt endpoints. Only the haptic interface is claimed. The session never automatically tries another mode on failure.
3. Only 0727 runs `SensaDesignSession`. Commands 90 and 91 read 1–4096 bytes of UTF-8 JSON in chunks of at most 50 bytes with echoed offsets. Require stream body type 1, ordered body IDs 216 and 116, three bands, four points, two transient slots and 30–400 Hz. Read mode 87. Accept 0 or 2 only. For 2, request 0 using command 07 and attempt restoration to 2 even after a lost mode-change acknowledgement. A disconnect can prevent restoration.
4. Local and wireless playback share the full-range 4 kHz stereo front end. `SensaHdPlayback` clocks frames, requires a silent startup echo, resets history on discontinuity and attempts silence on failure or stop. 0729 suppresses repeated idle writes even in finite clips. The optional two-band path fits actual carriers over 40 ms with 30 ms new audio, independent per grip. No phase field is known. These reports cannot reproduce arbitrary PCM exactly.
5. The Android adapter uses synchronous OUT then IN with 30 ms per stream transfer and 100 ms per setup transfer. Checks cover ID 1 and the complete logical echo. Unlike the 0727 reference, IN is not prequeued. Check for missed immediate replies on device. Unlike DELOS we abort on missing ACKs. Reconnect after failure and review the mode again. Do not weaken validation to force playback.

## Verification

Use .NET SDK 10, JDK 17, Android SDK platform 29, build-tools 35, ripgrep and Python 3. See [Mobile build instructions](../mobile/BUILD.md). From the checkout root run

```sh
tools/test-mobile-host.sh "$ANDROID_HOME/platforms/android-29/android.jar"
tools/test-portable-dotnet.sh
```

* The Mobile script compiled the Java 8 sources and passed the host suites, offline experiments and three Python checks. [SensaRouteTests](../mobile/tests/SensaRouteTests.java) uses generated fixtures, a simulated firmware peer and a virtual clock. It covers wrong endpoints and identities, invalid metadata, cancellation, lost mode-change ACK, failed restoration, startup and exit silence, failed effect writes, cadence, idle traffic and left/right isolation. The two-band fixture resolves simultaneous 80 and 260 Hz on the left with a silent right channel. The existing 744-window software sweep measured 0.724 Hz MAE. These checks exercise software encoding and scheduling only.
* Profile E retained the archived startup and cue digest and 34 exact asymmetric rail packets per strength at 100, 75, 50, 25 and 0 percent. The renderer preserves unity gain and independent PCM16 at 100 percent.
* Windows-targeted build succeeded with zero warnings and errors. All 48 selected portable MSTest cases passed, including Java interop, metadata, 100 authenticated fault and recovery cycles and simulated update rollback. The filter in the script lists the four Windows-specific exclusions. Windows UI tests including the new simulated XL preview compiled only.
* Standalone Android APK v3 signing verified with a disposable development key. Installed the final APK on API 29 and verified the installed APK hash against the build. The software emulator showed Quickstep and System UI timeout dialogs. After dismissing those, Play and Settings rendered. No distribution build or keys in source control.

| Comparable local build artifacts, bytes | Alpha 4 | Alpha 5 |
|---|---:|---:|
| Windows UI debug DLL | 2,298,880 | 2,309,632 |
| Standalone DEX | 397,092 | 417,812 |
| Aligned v3 test APK | 1,897,119 | 1,909,407 |

### Remaining qualification

* On Windows run the full test assembly and [interop script](../tools/Test-WirelessInterop.ps1). Inspect keyboard navigation, high contrast, both themes, display scaling, the update confirmation owner and the paired-device dialog. Verify VIIPER, WASAPI, Apollo host ownership and installer elevation, locked-file recovery and restart on Windows.
* On Android repeat portrait and landscape with large fonts, real USB permission and detach, input, motion and sleep/resume. Build the integrated Artemis variant and verify launch, audio routing and ownership handoff. Measure in-game CPU, memory, GPU, startup and end-to-end latency on representative native systems. Emulated elapsed times are unsuitable for those comparisons.
* Before broadening eligibility or changing defaults, record firmware and descriptors for each identity, capture OUT/IN while idle, during effects, stop, detach and recovery, and verify 0727 restoration. Establish physical channel assignment, mechanical response, amplitude, duration semantics, latency and sustained operating limits independently. Keep the comparison paths available for qualification.
