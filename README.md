# HapticBridge 2.6.3

HapticBridge forwards game-authored DualSense haptic audio to compatible Android-connected Razer Kishi controllers. Windows provides an audio-capable virtual DualSense through VIIPER. The Android companion handles controller input, touchpad and motion, USB permissions and haptic playback.

## Downloads

[Stable release and downloads](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.3)

Download the Windows x64 ZIP and the Android APK matching your device ABI. Extract the full Windows ZIP before launching HapticBridge. Windows requires the [.NET 10 Desktop Runtime](https://dotnet.microsoft.com/en-us/download/dotnet/10.0) for the framework-dependent distribution.

## PC setup

Open **PC Setup** and review the required components. Select **Install required dependencies**, then approve the listed downloads. Windows may request administrator approval for the USB/IP driver. Restart Windows if requested, then refresh status. VIIPER 0.1.9-rc4.6.6 and USB/IP 0.9.7.7 are the qualified versions. Existing incompatible versions require review before changing them. Apollo and HidHide are optional. Standalone controller mode works without Apollo.

See [PC setup and maintenance](docs/PC_SETUP.md) for package sources, repair guidance and qualification limits.

## Features

- Avalonia Windows interface and Android Compose Material 3 interface.
- Wireless pairing, controller input forwarding and session recovery.
- Preparation and gameplay screens with live stereo haptic meters.
- End-to-end gameplay haptic cues through captured DualSense audio, plus an explicit direct wireless diagnostic.
- USB permission recovery and signed application update packages.
- Experimental integrated Artemis streaming with Apollo.

Profile E provides the established V2 Pro HyperSense path. Profiles F and G provide experimental Sensa HD routes with attachment-specific approval and device restrictions. Physical compatibility varies by controller and firmware. The owner's Alpha 8 acceptance covers the features tested on their setup and does not establish compatibility for every model.

## Security

Windows binaries use the project's self-signed certificate. Windows may warn that the publisher is untrusted. Verify the published SHA-256 checksums and signed package manifest. Do not disable certificate validation.

See [release notes](docs/RELEASE_2.6.2.md), [frontend details](docs/FRONTENDS.md), and [third-party notices](THIRD-PARTY-NOTICES.md).

## Historical README and compatibility notes

The following material describes earlier releases. Refer to the stable release section above for current downloads.

# HapticBridge

<img src="src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png" alt="HapticBridge logo" width="160">

Bring game-authored DualSense haptics from compatible Windows games to compatible Razer Kishi controllers connected to Android. HapticBridge lets compatible games recognize an audio-capable virtual DualSense and generate dedicated haptic feedback rather than deriving vibration solely from the ordinary game soundtrack.

HapticBridge 2.x introduces **DualSense Wireless**, turning an Android phone and a compatible Razer Kishi controller into a standalone wireless virtual DualSense for PC gaming. Play on your PC display while the phone provides touchpad, motion controls, optional audio and direct HyperSense feedback. The existing 1.x external Apollo/Artemis/Cortex workflow remains available. HapticBridge 2.5.3 is the latest recommended release, including experimental integrated Artemis game streaming and an offline controller and haptic testing laboratory.

**Controller compatibility (2.5.3): Native haptics target compatible Razer Kishi controllers; physical verification is limited to the Kishi V2 Pro (HyperSense). The Kishi Ultra, V3 Pro and V3 Pro XL (Sensa HD Haptics) may use a different protocol and are not supported by a dedicated native driver. I'm investigating backward compatibility and dedicated Sensa HD support.** See the [controller compatibility table](#firmware-native-and-compatibility) below. Controller input compatibility is separate from haptic compatibility.

| Release | Downloads |
| --- | --- |
| **2.5.3 — Latest** | [Windows x64](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/HapticBridge-2.5.3-RC3-Windows-x64.zip) · [Android ARM64](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/HapticBridge-Mobile-2.5.3-arm64-v8a-RC3.apk) · [All assets](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.3-rc3) |
| 1.4.2 — Legacy | [Windows installer](https://github.com/Xuhk12426/HapticBridge/releases/download/v1.4.2/HapticBridge-Setup-1.4.2.5-x64.exe) · [Release details](https://github.com/Xuhk12426/HapticBridge/releases/tag/v1.4.2) |

[2.5.3 release notes](docs/RELEASE_2.5.3.md) · [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/SHA256SUMS.txt) · [Previous releases](https://github.com/Xuhk12426/HapticBridge/releases)

**[Project website](https://xuhk12426.github.io/HapticBridge/)** · [2.5.1 compatibility](docs/COMPATIBILITY_2.5.1.md)

**Windows signing:** 2.5.3 Windows binaries use a self-signed Authenticode certificate not trusted by Windows by default. Verify the archive against the published SHA-256 checksums before use.

## HapticBridge 2.x — DualSense Wireless

### Features

- Standalone wireless controller input over the local network, with an audio-capable virtual USB DualSense provided by VIIPER/USB-IP.
- Direct stereo playback of game-authored haptic waveforms through the Kishi V2 Pro's native HyperSense protocol; no Apollo, Artemis, Razer Cortex, or virtual audio cables are required in standalone mode.
- Automatic PC discovery, six-digit PIN pairing, saved-device reconnection and device management.
- Dedicated Windows DualSense Wireless tab with separate phone and controller readiness indicators.
- Native two-contact touchscreen touchpad, touchpad click, virtual DualSense buttons, and phone gyroscope and accelerometer input.
- Optional phone listening audio with separate volume control.
- Graphical Testing tab with live buttons, sticks, triggers, fading touch trails, motion telemetry, stereo haptic cues and listening tones. Windows HID readback is preferred, with a labeled generated-report fallback.
- Automatic Android USB permission requests, controller readiness checks, and OTG setup assistance.
- Android connection dashboard with visible Controller, Game Streaming and Diagnostics entry points and readiness-based access.
- Offline Android Diagnostics with a PlayStation-style graphical controller tester, live inputs, touchpad and motion feedback, stereo haptic cues, WAV import, profile comparison and local diagnostic export.
- Optional compact and expanded Android latency overlay; simplified Windows input and haptic latency panels with stage breakdowns, percentiles, uncertainty and exports.
- Independent per-stage latency trace retention and improved Reset behavior.
- **Artemis — Work in Progress — Integrated Gameplay Emulator-Tested; Physical Verification Pending.** Version 2.5.1 includes integrated Apollo video/audio, exclusive VIIPER controller ownership, forwarded motion and Firmware Native stereo haptics. Integrated emulator testing used isolated forwarding and simulated controller/USB hardware. Direct physical hotspot gameplay, ARM runtime, latency and recovery remain unverified. [Current development status](docs/ARTEMIS_STATUS.md)

### New in 2.5.3

This release fixes automatic Apollo association and Open Apollo service startup, and uses the HapticBridge logo across Android launcher, splash and recent apps. Integrated Artemis remains experimental. Physical game audio and controller haptic routing verification is pending. Existing host records may retain their saved name. Clean installation and in-place upgrade were verified on an Android 10 emulator; new physical USB and gameplay verification remains pending. [2.5.3 release notes](docs/RELEASE_2.5.3.md) · [Android branding developer note](docs/ANDROID_BRANDING.md).

### New in 2.5.1

- Refined dashboard and preparation indicators, visible Diagnostics categories, selected haptic cues and grouped advanced diagnostics.
- Artemis launch readiness, grouped in-game controls and improved landscape haptic settings.
- Model-specific Windows controller artwork and fallback states, mode-aware readiness, independent capture/HyperSense status and retained latency results.

[Full release notes](docs/RELEASE_2.5.1.md).

Standalone mode does not stream video or provide physical adaptive triggers. The Android-only Diagnostics mode can be used without Windows, Apollo, Artemis or internet access.

### Screenshots

Representative captures from the approved revised 2.5.1 candidate. Android screenshots use an emulator; Windows readiness and latency values are simulated fixtures, not measured physical-device results.

**Android — dashboard and offline diagnostics**

<p>
  <img src="assets/site/screenshots/2.5.1/android-dashboard.png" alt="Android dashboard with Controller, Game Streaming, Diagnostics and settings" width="225">
  <img src="assets/site/screenshots/2.5.1/android-diagnostics.png" alt="Offline Android controller diagnostics with five categories" width="225">
</p>

**Windows — standalone controller readiness and latency diagnostics**

<p>
  <img src="assets/site/screenshots/2.5.1/windows-standalone.png" alt="Windows standalone readiness with model-specific controller artwork" width="720">
  <img src="assets/site/screenshots/2.5.1/windows-latency.png" alt="Windows wireless latency panel with simulated input and haptic timing samples" width="720">
</p>

**Experimental Artemis — in-game haptic settings**

<img src="assets/site/screenshots/2.5.1/android-artemis-haptics.png" alt="Landscape Artemis haptic settings in an emulator with simulated USB hardware" width="720">

### Getting started with 2.x

1. Download the [Windows 2.5.3 portable release](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/HapticBridge-2.5.3-RC3-Windows-x64.zip). Extract the ZIP and keep all published files together. Standalone wireless play requires Windows 11 x64, the .NET 10 Desktop Runtime and a working VIIPER/USB-IP setup.
2. Install the [signed Mobile 2.5.3 APK](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/HapticBridge-Mobile-2.5.3-arm64-v8a-RC3.apk) (ARM64; [other architectures](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.3-rc3)) on Android 10 or later with USB host support. For wireless play, open both applications on the same local network (home Wi-Fi or a PC hotspot).
3. On Mobile, select the PC, enter the phone's six-digit PIN in the Windows pairing dialog, then confirm the match on Mobile. Saved PCs can reconnect without repeating pairing.
4. Attach the Kishi and grant USB access. Enable OTG if required by your phone. The dashboard keeps Controller, Game Streaming and Diagnostics visible and reports missing prerequisites.
5. Select **Controller** for standalone wireless play, or open **Diagnostics** on Mobile and **Testing** on Windows to verify input, motion and haptics. See the compatibility guide for game and USB requirements.

### Test your controller without a PC

Open **Diagnostics**, attach a compatible Razer Kishi controller, grant USB access and select **Connect** inside Diagnostics. The PlayStation-style controller visualization shows live buttons, D-pad, sticks, triggers, local touchpad contacts and phone motion.

- Test left, right and stereo grip output with original gameplay-style cues. Swing, Scan and Pulse cover impact and texture. Sweep and Test frequency provide technical checks.
- Import a stereo PCM16 WAV (4, 12 or 48 kHz, up to eight seconds) and replay the same source.
- **Firmware Native — Kishi V2 Pro Tuned** is selected automatically and starts at 100% unless you have a saved strength. For legacy comparisons, enable **Show legacy profiles** and optionally **Match A–E firmware settings (66 / 33)**.
- Use **Stop** to cancel playback. Export a local report for PCM metrics, applied gain, USB status, packet timing and calibration information.

No Windows connection is needed for these local tests. See the [cue comparison and phone test procedure](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0-alpha.3.5/docs/DIAGNOSTICS_CUES_ALPHA35.md).

### Firmware Native and compatibility

**Firmware Native — Kishi V2 Pro Tuned (Profile E)** is the default renderer on every launch for Diagnostics and standalone wireless. Fresh installs start at 100% unity gain; deliberately saved strength settings are preserved. It delivers full-range stereo PCM16 without the historical host peak/RMS or clip-wide attenuation, while retaining the controller's native firmware protections. The owner physically verified local Alpha 3.5 playback on a Vivo S7e and Razer Kishi V2 Pro at 100%. Software tests found byte-identical USB payloads for identical 48 kHz input under equivalent settings. The owner also physically verified in-game Profile E haptics on 2.5.1 with a Kishi V2 Pro in Ace Combat 8 and Horizon Forbidden West, reporting working haptics in both and performance comparable to previous versions in Ace Combat 8. The gameplay transport mode was not recorded; controlled wireless latency, reconnect and integrated Artemis verification remain pending. Profiles A–D remain available as optional local legacy comparisons, not production wireless renderers. Nine Mobile host suites, 138 Windows/JVM checks and 128 API 29 emulator checks passed in the reported stable-release validation.

Android requires 10 or later and compatible USB host/OTG. Standalone PC play uses the Windows 11 x64 counterpart, .NET 10 Desktop Runtime and an audio-capable VIIPER/USB-IP setup. HapticBridge 2.5.3 communicates directly with controller firmware over USB, bypassing the Razer Cortex/Nexus software compatibility layer. The current native haptic driver targets the Kishi V2 Pro (`1532:0717`) and its USB endpoint layout. Native haptic support is not interchangeable with general controller input support.

| Controller | Haptic technology | Native haptics in 2.5.3 (physical evidence from 2.5.1) | Protocol research |
| --- | --- | --- | --- |
| Razer Kishi V2 Pro | HyperSense | Supported; local playback and 2.5.1 in-game Profile E haptics physically verified | Legacy stereo PCM16 (`55 AA … FE 79`) |
| Razer Kishi Ultra | Sensa HD | Not supported | Third-party `0x0E` playback demonstrated; legacy PCM probes reportedly silent |
| Razer Kishi V3 Pro | Sensa HD | Not supported | Third-party `0x0E` playback demonstrated; legacy PCM acceptance unverified |
| Razer Kishi V3 Pro XL | Sensa HD | Not supported | Third-party Sensa playback demonstrated; legacy PCM acceptance unverified |
| Other controllers | Device-dependent | Not established | Further investigation required |

**Sensa HD compatibility is under investigation.** The demonstrated newer-controller playback paths use host-side conversion of PCM into encoded amplitude/frequency effects rather than the V2 Pro's raw PCM streaming protocol. The same game-authored haptic source can be used, but USB protocol compatibility cannot be assumed. Whether newer firmware retains a legacy PCM decoder remains unconfirmed. Third-party results are not HapticBridge hardware validation, and no dedicated Sensa HD renderer is included in 2.5.3.

Research references: [RetroRazer](https://github.com/XipleETH/RetroRazer-/blob/claude/razer-sense-vibration-qswmy8/patches/retroarch-sensa/HAPTICS_RESEARCH.md) (V2 Pro), [Moonlight V+ R](https://github.com/peterHPY/moonlight-vplus-r/blob/rebuilt/app/src/main/java/com/limelight/binding/input/haptics/RazerKishiHapticsSink0E.kt) (Ultra), [Rumblebridge](https://github.com/Mokomis/rumblebridge#the-haptics-protocol-briefly) (V3 Pro), and [Moonlight V+ PR #636](https://github.com/qiin2333/moonlight-vplus/pull/636) (V3 Pro XL).

#### Physically tested games — 2.x native haptics

| Windows game | HapticBridge version | Controller | Profile | Hands-on result |
| --- | --- | --- | --- | --- |
| Ace Combat 8 | 2.5.1 | Razer Kishi V2 Pro | E — Firmware Native | Passed; haptic performance comparable to previous versions (December 9, 2026) |
| Horizon Forbidden West | 2.5.1 | Razer Kishi V2 Pro | E — Firmware Native | Passed; haptics working (December 9, 2026) |

These are owner-reported physical gameplay results, not automated tests or measured latency/strength comparisons. They confirm native haptic playback for the tested combinations only; the gameplay transport mode was not recorded, and integrated Artemis streaming and other controllers are not verified by these tests. Earlier 1.x game results remain listed separately below.

See the [2.5.1 compatibility matrix](docs/COMPATIBILITY_2.5.1.md) for release requirements and verification boundaries. The following links describe earlier 2.5.0 evidence. [Compatibility matrix](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/COMPATIBILITY_2.5.0.md) · [Setup and troubleshooting](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/RELEASE_2.5.0.md) · [Wireless parity measurements](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/FIRMWARE_NATIVE_2.5.0.md)

## Getting started with integrated game streaming (2.5.3)

**Experimental — physical verification pending.** The latest release includes both standalone play and integrated streaming.

1. Download the matching Windows companion and the APK for your Android device's architecture from the [2.5.3 release page](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.3-rc3). Most modern Android phones use arm64-v8a. Android 10 or later, Windows 11 x64, .NET 10 Desktop Runtime, VIIPER/USB-IP and a compatible Apollo host are required.
2. Install the 2.5.3 Mobile APK and use its matching Windows companion. Do not run competing controller sessions.
3. Start the laptop hotspot and connect your phone to it. Use the hotspot address and Apollo port displayed by Windows. This is the recommended initial network based on earlier 1.x physical testing, not a verified 2.5.1 integrated hardware result.
4. Pair HapticBridge and connect a compatible Razer Kishi controller. Open Game Streaming, pair the Apollo host if needed and select a game. Integrated launch requires authenticated host association, virtual DualSense ownership and active haptic capture.
5. Check ordinary audio, video, controller input, motion and stereo haptics. Report any connection or recovery problems, with versions and device models, in [GitHub Issues](https://github.com/Xuhk12426/HapticBridge/issues). Never include pairing secrets.

[Compatibility and verification](docs/COMPATIBILITY_2.5.1.md) · [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/SHA256SUMS.txt) · [First-party source snapshot](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/HapticBridge-2.5.3-RC3-Source.zip) · [Third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.2/THIRD-PARTY-NOTICES.md)

## HapticBridge 1.x — Stable Apollo/Artemis integration

The following setup and compatibility information describes the legacy 1.x release.

### DualSense Haptics (native path, recommended for 1.x)

HapticBridge manages the controller relay and PC listening audio directly, replacing much of the original external-tools workflow.

- Apollo and Artemis forward controller input from Android to a virtual DualShock 4 on the PC.
- HapticBridge reads that controller's HID input and relays it directly to VIIPER, which presents an audio-capable virtual USB DualSense to Windows.
- Compatible games generate their DualSense feedback through the virtual controller. HapticBridge automatically sets the virtual DualSense audio endpoint volume to maximum.
- HapticBridge receives the DualSense speaker PCM and uses Windows WASAPI to play it through the selected PC speakers or headphones.
- Enable Audio to Haptics on the Android device to experience feedback through the supported controller.

The native path does not require Voicemeeter Banana, VB-CABLE, SoundSync, or a running DS4Windows process. The matching VIIPER backend and its USB/IP driver are still required; they are provided through the supported DS4Windows distribution.

### External tools (alternative path)

The original workflow is also available for users who need it. It uses DS4Windows with VIIPER for virtual DualSense emulation, Voicemeeter Banana and VB-CABLE for audio routing, and SoundSync to deliver the haptic audio to Android.

## Getting started with 1.x

1. Download and install HapticBridge from the GitHub releases page.
2. Open **Check PC setup** and follow the prompts to install or verify the required dependencies.
3. In the **Apollo** tab, choose **Set up Apollo**. HapticBridge applies the required DualShock 4 mode automatically. If Apollo is running and needs that change, finish your stream and confirm the restart. For a new Apollo installation, create an account using **Open Apollo web UI**.
4. Start a stream in Artemis (launched through Razer Cortex). Close DS4Windows if it is running, then open **DualSense Haptics** in HapticBridge, enable haptics, and press a controller button.
5. Run the built-in haptics test before starting a compatible game.

### PC hotspot for offline controller use

The PC hotspot was much more stable than home Wi-Fi in my testing. The direct connection lets Artemis send controller input and receive haptics without internet access once the hotspot is running. Windows may need a connected network to start Mobile hotspot.

### Android setup (Razer Kishi)

1. Install Razer Cortex and Artemis on your Android device.
2. Enable **USB OTG (On-The-Go)** in your Android settings if your phone requires it and it is not already enabled. Some devices enable OTG automatically.
3. Connect your compatible Razer Kishi controller to your phone.
4. Open **Razer Cortex** and enable **Audio to Haptics** for your controller.
5. Add Artemis to the Razer Cortex game launcher if it is not already listed, then launch **Artemis from within Razer Cortex**, rather than directly from the Android home screen.
6. If the PC hotspot is off, select **Start hotspot**. Select **Show hotspot password** for the Wi-Fi name and password, then join it on your phone before opening Artemis. You can instead select **Home Wi-Fi / Ethernet** and use the same local network on both devices.
7. Add the displayed PC address in Artemis. If a PIN is shown, enter it in **Pair or manage devices**, then start the stream. Keep Audio to Haptics enabled while playing.

If your controller is not detected, check that OTG is still enabled and reconnect the controller. If controller input works but haptics do not, check that Audio to Haptics is enabled and that you launched Artemis through Razer Cortex, then run HapticBridge's built-in haptics test.

For playing on the PC display without streaming game visuals, the optional Controller + Audio mode requires a compatible Apollo host build.

The same x64 installer supports Windows 10 22H2 and Windows 11. I verified installation, setup, and working haptics with 1.4.0 on an Intel Mac running Windows through Boot Camp.

## 1.x compatibility

HapticBridge is intended to work with Windows games that support DualSense haptics and Razer Kishi controllers with advanced haptics and Audio to Haptics support on Android. The tables below show what I’ve verified so far; untested combinations are not guaranteed.

### Games

| Windows game | Hands-on result |
| --- | --- |
| DEATH STRANDING 2: ON THE BEACH | Game audio and haptics worked |
| Horizon Forbidden West | Game audio and haptics worked |

Both games were verified in HapticBridge 1.3.2 using Apollo, Artemis, and the Razer Kishi V2 Pro. The subsequent changes through 1.4.0 were primarily refinements and UI improvements rather than changes to the core haptics mechanism. I verified controller input and haptic feedback in the built-in testing mode on 1.4.0 instead of repeating the individual in-game tests.

### Controllers

| Controller | Haptics status |
| --- | --- |
| Razer Kishi V2 Pro | Tested through Android with Artemis and Audio to Haptics |
| Razer Kishi Ultra | Unverified |
| Razer Kishi V3 Pro | Unverified |
| Razer Kishi V3 Pro XL | Unverified |

The legacy 1.x workflow relies on Razer's Audio to Haptics software. Its compatibility with Sensa HD devices is separate from the 2.x native USB driver and has not been verified in HapticBridge.

Controller input and haptic feedback are separate checks. If your controller or game is unlisted, use HapticBridge’s built-in haptics test to check the controller, then test audio and haptics in the game.

## Development Roadmap

### HapticBridge 1.x — DualSense Haptics Integration
- [x] Game-authored DualSense haptics on the Razer Kishi V2 Pro through Android Audio to Haptics.
- [x] Automated dependency setup and configuration.
- [x] Apollo and Artemis controller input integration.
- [x] Audio-capable virtual DualSense emulation through VIIPER.
- [x] Integrated controller relay and PC audio routing without requiring Voicemeeter, VB-CABLE, SoundSync, or a running DS4Windows process.
- [x] Built-in controller and haptic testing.
- [x] Direct PC hotspot connectivity for offline controller use.
- [x] Windows 10 and Windows 11 installer support.

### HapticBridge 2.x — DualSense Wireless
- [x] Direct stereo waveform playback without intermediate audio-to-haptics conversion.
- [x] Dedicated Android companion app.
- [x] Standalone wireless controller input and reduced third-party dependencies.
- [x] Local discovery, PIN pairing and saved-device reconnection.
- [x] Native touchpad, motion controls and optional phone audio.
- [x] Dedicated Windows interface and graphical controller tester.
- [x] Restore local haptic strength relative to 1.x with Firmware Native; owner reported comparable punch at 100% on Alpha 3.5. 2.5.1 in-game Profile E haptics also physically verified in Ace Combat 8 and Horizon Forbidden West; controlled wireless verification remains pending.
- [x] Implement live stage-by-stage input and haptic latency diagnostics on Windows and Android.
- [x] Add offline Android graphical controller testing, WAV playback and controlled A–E comparison.
- [x] Investigate Kishi V2 Pro firmware processing and make Firmware Native (E) the production renderer for local and wireless playback.
- [x] Verify local/wireless USB waveform parity under matched input and settings in automated tests.
- [x] Publish 2.5.1 with signed Mobile APKs and matching Windows counterpart.
- [x] Publish 2.5.3 as the latest recommended release with Android branding corrected and emulator upgrade/pairing verification.
- [ ] Physically verify 2.5.3 USB permission prompts, controller input and in-game Firmware Native haptics.
- [x] Physically verify in-game Firmware Native haptics in 2.5.1 on Kishi V2 Pro (Ace Combat 8 and Horizon Forbidden West).
- [ ] Complete controlled physical wireless Firmware Native playback, latency and extended reconnect reliability verification.
- [ ] Validate hardware-specific motion behavior and wider Android/controller compatibility.

Checked items indicate public implementation. See the compatibility matrix for hardware verification.

### HapticBridge 2.x — Integrated Game Streaming (experimental feature)

**Work in Progress — Integrated Gameplay Emulator-Tested; Physical Verification Pending.** The following milestones describe the experimental integration included in 2.5.1; historical emulator evidence does not establish physical gameplay compatibility.

| Milestone | Current status |
| --- | --- |
| Game Streaming dashboard entry | Available in 2.5.1 |
| Artemis host browser, manual entry, pairing and library | Implemented; emulator-tested |
| Authenticated host association and launch readiness gate | Implemented; positive and negative paths emulator-tested with simulated ownership |
| Exclusive HapticBridge controller ownership, VIIPER DualSense and per-session Apollo gamepad suppression | Implemented; automated fixture-tested |
| Automatic legacy/native route selection and Android-to-Windows controller status | Implemented; automated fixture-tested |
| Legacy setup guidance, return navigation, focused motion input and controller-entry preparation | Implemented; motion and navigation emulator-tested; first-time legacy setup guidance available |
| Simultaneous video, ordinary audio, controller input and Firmware Native haptics | Integrated emulator session passed using an RTSP relay and simulated controller/USB; direct-network and physical verification pending |
| Combined APK upgrade/signing and corresponding-source/licensing readiness | Earlier lab upgrade tested; first-party source snapshot and notices published for 2.5.1 |

The intended architecture uses Artemis and Apollo for video and ordinary game audio, HapticBridge for physical controller input and haptic capture, VIIPER for the virtual DualSense, and Firmware Native for direct haptic playback. Integrated sessions suppress Apollo's competing gamepads without changing its global configuration. The established legacy workflow remains separate.

2.5.3 uses a matching Windows x64 companion and signed Android APKs for arm64-v8a, armeabi-v7a, x86 and x86_64. See the [release downloads](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.3-rc3), [first-party source snapshot](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/HapticBridge-2.5.3-RC3-Source.zip) and [Artemis development status](docs/ARTEMIS_STATUS.md).

### HapticBridge 3.x — Cross-Platform Support
- [ ] Experimental iOS compatibility.
- [ ] Native controller recognition on iOS.
- [ ] Direct HyperSense playback on iOS.
- [ ] Consistent functionality across Android and iOS.

### HapticBridge 4.x — Controller Expansion
- [ ] Investigate legacy HyperSense PCM acceptance on Sensa HD controllers (Kishi Ultra, V3 Pro and V3 Pro XL), develop a separate Sensa HD backend if needed, and physically verify support before declaring compatibility.

*Roadmap features are subject to technical feasibility, hardware compatibility, and testing.*

## Build from source

The following Windows build instructions describe the public main-branch source. For the 2.5.3 first-party source and build provenance, use the [first-party source snapshot](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/HapticBridge-2.5.3-RC3-Source.zip) and [build manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.3-rc3/PUBLIC-MANIFEST.json).

Use the .NET 10 SDK on Windows x64.

```powershell
dotnet test tests/HapticBridge.Tests -c Release
dotnet publish src/HapticBridge.UI -c Release -r win-x64 --self-contained false -o build/portable
```

Run `build/portable/HapticBridge.exe` with the Windows x64 .NET 10 Desktop Runtime. Use **Check PC setup** in HapticBridge for separately acquired dependencies. The optional custom Apollo host is a separate integration.

The installer scripts require Inno Setup 7.1.1 and the exact staged payload described by the versioned SHA-256 manifest. A fresh local publish can differ from the release payload.

Independently licensed first-party source retains its MIT license. The combined Artemis-enabled distribution includes GPLv3-covered code and third-party dependencies; see its published first-party source snapshot and notices for applicable terms. Third-party applications retain their own licenses. HapticBridge is an independent project.

## Development credits

HapticBridge is an AI-coded project developed using OpenAI Codex and Google Antigravity, with the original concept, development direction, hands-on testing, and validation provided by me.

### Third-party projects and acknowledgments

HapticBridge would not be possible without the work of these projects and their developers.

**Controller emulation and streaming**

- [Apollo](https://github.com/ClassicOldSong/Apollo) and [Artemis](https://github.com/ClassicOldSong/moonlight-android) — streaming and controller input, built on the work of the Sunshine and Moonlight communities.
- [DS4Windows (hbashton fork)](https://github.com/hbashton/DS4Windows) — controller emulation and distribution of the VIIPER backend; thanks also to the original DS4Windows developers and contributors.
- [VIIPER](https://dualsenseclient.github.io/VIIPER/) — virtual USB controller emulation, including audio-capable DualSense devices.
- [ViGEmBus](https://github.com/nefarius/ViGEmBus) — virtual gamepad driver used by Apollo.
- [usbip-win2](https://github.com/nefarius/usbip-win2) — Windows USB/IP driver used by VIIPER.
- [HidHide](https://github.com/nefarius/HidHide) — controller visibility and access management.

**Direct HyperSense and controller visualization (2.x)**

- [RetroRazer / XipleETH](https://github.com/XipleETH/RetroRazer-) — direct Kishi V2 Pro haptics protocol reference, particularly [RRSensa.java](https://github.com/XipleETH/RetroRazer-/blob/60f05d8642f9b6e00885be4612372c649571089f/patches/retroarch-sensa/RRSensa.java).
- [DualSense Tester / Xuezhou Dai (daidr)](https://github.com/daidr/dualsense-tester) — original layered DualSense vector artwork used in the Windows graphical tester, under the MIT License (copyright © 2023 Xuezhou Dai).
- [PlayStation Controller Tester](https://github.com/hammadxcm/playstation-controller-tester) — graphical testing reference and source of the [controller artwork attribution and license notice](https://github.com/hammadxcm/playstation-controller-tester/blob/main/LICENSES.md#controller-artwork).
- [PeaSyo](https://github.com/Geocld/PeaSyo) — technical reference for Kishi waveform delivery and amplitude handling; its public source retains its own AGPL license.
- Sunshine and Moonlight contributors — upstream streaming and pairing workflow references, including the experimental Artemis integration.

**External-tools path**

- [SoundSync](https://github.com/sugumar247/SoundSync) — audio streaming to Android.
- [Voicemeeter Banana](https://vb-audio.com/Voicemeeter/banana.htm) and [VB-CABLE](https://vb-audio.com/Cable/) by VB-Audio — audio routing and virtual audio cable.

**Development and installation**

- [.NET](https://github.com/dotnet/runtime), [WPF](https://github.com/dotnet/wpf), and [System.Management](https://www.nuget.org/packages/System.Management) — Windows application framework and system integration.
- [Inno Setup](https://jrsoftware.org/isinfo.php) — Windows installer creation.
- Microsoft Visual C++ Redistributable — runtime required by the controller tools.
- Razer — Audio to Haptics support on compatible controllers.

Thanks to the maintainers and contributors of these projects and their upstream dependencies. These acknowledgments include open-source projects as well as separately licensed third-party software; each retains its own license and terms. HapticBridge is not affiliated with or endorsed by these projects or vendors.
