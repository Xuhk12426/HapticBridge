# HapticBridge

<img src="src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png" alt="HapticBridge logo" width="160">

Bring game-authored DualSense haptics from compatible Windows games to supported Android-connected controllers, such as the Razer Kishi V2 Pro. HapticBridge lets compatible games recognize an audio-capable virtual DualSense and generate dedicated haptic feedback rather than deriving vibration solely from the ordinary game soundtrack.

HapticBridge 2.x introduces **DualSense Wireless**, turning an Android phone and Kishi V2 Pro into a standalone wireless virtual DualSense for PC gaming. Play on your PC display while the phone provides touchpad, motion controls, optional audio and direct HyperSense feedback. The existing 1.x Apollo/Artemis workflow remains available. Mobile 2.5.0 also includes a standalone controller and haptic testing laboratory that works without a PC connection.

| Release | Status | Downloads |
| --- | --- | --- |
| 1.4.2 | Latest stable — Apollo/Artemis integration | [Windows installer](https://github.com/Xuhk12426/HapticBridge/releases/download/v1.4.2/HapticBridge-Setup-1.4.2.5-x64.exe) · [Release notes](https://github.com/Xuhk12426/HapticBridge/releases/tag/v1.4.2) · [Checksum](https://github.com/Xuhk12426/HapticBridge/releases/download/v1.4.2/HapticBridge-Setup-1.4.2.5-x64.exe.sha256) |
| 2.5.0 Alpha 3.5 | Latest Android prerelease — gameplay-style Diagnostics cues | [Signed Android APK](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.0-alpha.3.5/HapticBridge-Mobile-2.5.0.apk) · [Release notes](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.5) · [Checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.0-alpha.3.5/SHA256SUMS.txt) |
| 2.5.0 Alpha 3.1 | Matching Windows prerelease — DualSense Wireless | [Windows portable ZIP](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.0-alpha.3.1/HapticBridge-2.5.0-alpha.3.1-windows-x64.zip) · [Release notes](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.1) · [Checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.0-alpha.3.1/SHA256SUMS.txt) |

**[Project website](https://xuhk12426.github.io/HapticBridge/)**

## HapticBridge 2.x — DualSense Wireless (alpha)

### Features

- Standalone wireless controller input over the local network, with an audio-capable virtual USB DualSense provided by VIIPER/USB-IP.
- Direct stereo playback of game-authored haptic waveforms on the Kishi V2 Pro through HyperSense; no Apollo, Artemis, Razer Cortex, or virtual audio cables are required in standalone mode.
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
- Existing Apollo/Artemis compatibility workflow; integrated Game Streaming is still experimental and not enabled in the public standalone release.

Standalone mode does not stream video or provide physical adaptive triggers. The Android-only Diagnostics mode can be used without Windows, Apollo, Artemis or internet access.

### Getting started with 2.x

1. Download the [Windows Alpha 3.1 portable release](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.1). Extract the ZIP and keep all published files together. Standalone wireless play requires Windows 11 x64, the .NET 10 Desktop Runtime and a working VIIPER/USB-IP setup.
2. Install the [signed Mobile Alpha 3.5 APK](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0-alpha.3.5) on Android 10 or later with USB host support. For wireless play, open both applications on the same local network (home Wi-Fi or a PC hotspot).
3. On Mobile, select the PC, enter the phone's six-digit PIN in the Windows pairing dialog, then confirm the match on Mobile. Saved PCs can reconnect without repeating pairing.
4. Attach the Kishi and grant USB access. Enable OTG if required by your phone. The dashboard keeps Controller, Game Streaming and Diagnostics visible and reports missing prerequisites.
5. Select **Controller** for standalone wireless play, or open **Diagnostics** on Mobile and **Testing** on Windows to verify input, motion and haptics. Integrated game launch is not available in the public alpha.

### Test your controller without a PC

Open **Diagnostics**, attach the Kishi V2 Pro, grant USB access and select **Connect** inside Diagnostics. The PlayStation-style controller visualization shows live buttons, D-pad, sticks, triggers, local touchpad contacts and phone motion.

- Test left, right and stereo grip output with original gameplay-style cues. Swing, Scan and Pulse cover impact and texture. Sweep and Test frequency provide technical checks.
- Import a stereo PCM16 WAV (4, 12 or 48 kHz, up to eight seconds) and replay the same source.
- Enable **Match A–E firmware settings (66 / 33)** and use **Next profile and replay** for a more consistent local comparison.
- Use **Stop** to cancel playback. Export a local report for PCM metrics, applied gain, USB status, packet timing and calibration information.

No Windows connection is needed for these local tests. See the [cue comparison and phone test procedure](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0-alpha.3.5/docs/DIAGNOSTICS_CUES_ALPHA35.md).

### Haptic processing profiles

| Profile | Output rate | Processing and availability |
| --- | --- | --- |
| A — Legacy | 12 kHz | Original playable processing path. |
| B | 4 kHz | Existing conditioned waveform playback. |
| C | 4 kHz | Same host PCM processing as B; additional firmware configuration in wireless use. Local matched comparisons use the same settings. |
| D — Transparent | 4 kHz | Experimental local playback using causal resampling and a single fixed clip-wide gain. |
| E — Firmware-native | 4 kHz | Local playback with bit-preserving native-rate input at unity, delay-compensated resampling for higher-rate files, and full-range USB PCM16. |

Profile D retains its fixed clip limit. Profile E plays built-in cues and selected gameplay WAVs through full-range PCM16 USB encoding. Its separate strength slider starts at 25% and sets the linear gain directly. At 100%, native 4 kHz stereo PCM16 passes sample for sample. **Compare offline** evaluates waveforms and stock reference captures, including stress WAVs.

Research into official Kishi V2 Pro firmware 2.2 identified internal filtering, envelope rendering, conditional attenuation and output saturation. Profile E uses the existing controller processing and output regulation. Physical actuator response and sustained stress workloads remain unverified. See the [firmware research](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0-alpha.3.4/docs/KISHI_FIRMWARE_02.02.md) and [Profile E engineering and validation](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0-alpha.3.4/docs/PROFILE_E_ALPHA34.md).

### Alpha testing and known limitations

- Alpha 3.1 introduced the standalone Android graphical tester, improved dashboard, latency diagnostics and VIIPER registration cleanup. The reported validation included 155 Windows/JVM tests and 68 release-candidate emulator checks.
- Alpha 3.3 added controlled local D/E playback and profile comparison. Alpha 3.4 removes automatic Profile E attenuation and verifies full-range PCM16 packets, Stop, simulated detach, USB faults and an in-place Android upgrade.
- Fresh physical verification of the published candidate remains pending for actuator strength, USB playback, native reconnection reliability and docked motion calibration. Some haptic effects may still feel weaker than 1.x.
- Latency values measure software delivery endpoints, not physical actuator motion or button-to-display response.
- Integrated Artemis Game Streaming remains a private experiment. Host entry, PIN pairing and game library navigation have been tested, but exclusive controller/USB ownership, gameplay launch, video, audio, native haptics and distribution compliance are not yet complete.

The Kishi V2 Pro is the initial 2.x hardware target. Other controller models are not confirmed compatible with direct HyperSense playback. Use 1.4.2 for the stable Apollo/Artemis workflow.

## HapticBridge 1.x — Stable Apollo/Artemis integration

The following setup and compatibility information describes the stable 1.x release.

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

### HapticBridge 2.x — DualSense Wireless (public alpha)
- [x] Direct stereo waveform playback without intermediate audio-to-haptics conversion.
- [x] Dedicated Android companion app.
- [x] Standalone wireless controller input and reduced third-party dependencies.
- [x] Local discovery, PIN pairing and saved-device reconnection.
- [x] Native touchpad, motion controls and optional phone audio.
- [x] Dedicated Windows interface and graphical controller tester.
- [ ] Restore haptic strength relative to 1.x while preserving the original waveform character and quieter effects.
- [x] Implement live stage-by-stage input and haptic latency diagnostics on Windows and Android.
- [x] Add offline Android graphical controller testing, WAV playback and controlled A–E comparison.
- [x] Investigate Kishi V2 Pro firmware processing and implement fixed-gain D and firmware-native E playback.
- [ ] Physically validate latency diagnostics and qualify improved haptic operating levels.
- [ ] Improve virtual controller attachment and reconnection reliability.
- [ ] Validate hardware-specific calibration and wider Android/controller compatibility.
- [ ] Complete extended physical testing and stabilize the release.

Checked items indicate implementation in the public alpha, not exhaustive hardware verification.

### HapticBridge 2.x — Integrated Game Streaming (in development)
- [ ] Validate simultaneous game audio on the phone or headphones and direct game-authored Kishi haptics without audio interference.
- [x] Add a visible Game Streaming entry point to the Android dashboard.
- [ ] Integrate the original Artemis host browser, pairing, game library and streaming engine into HapticBridge Mobile (private prototype; host entry, pairing and library tested).
- [ ] Complete authenticated host association and exclusive controller ownership for actual game launch.
- [ ] Automatically coordinate video, game audio on Android and direct native haptics.
- [ ] Resolve controller input routing, conflicting rumble commands, USB access and Android background operation when both apps are used together.
- [ ] Simplify setup and connection for users playing away from their PC display.

The intended experience is an integrated Artemis-based Game Streaming mode with the original Artemis interface, return navigation to the HapticBridge dashboard and an optional latency overlay. The existing streaming engine will be reused rather than building a new video streaming protocol or decoder. The private prototype is not a completed public feature; distribution must satisfy upstream licensing and corresponding-source requirements.

### HapticBridge 3.x — Cross-Platform Support
- [ ] Experimental iOS compatibility.
- [ ] Native controller recognition on iOS.
- [ ] Direct HyperSense playback on iOS.
- [ ] Consistent functionality across Android and iOS.

### HapticBridge 4.x — Controller Expansion
- [ ] Expand support to additional controllers with compatible haptic hardware.

*Roadmap features are subject to technical feasibility, hardware compatibility, and testing.*

## Build from source

The following Windows build instructions apply to the stable source on the main branch. For the 2.x alpha binaries and corresponding source, see the linked prerelease tags above.

Use the .NET 10 SDK on Windows x64.

```powershell
dotnet test tests/HapticBridge.Tests -c Release
dotnet publish src/HapticBridge.UI -c Release -r win-x64 --self-contained false -o build/portable
```

Run `build/portable/HapticBridge.exe` with the Windows x64 .NET 10 Desktop Runtime. Use **Check PC setup** in HapticBridge for separately acquired dependencies. The optional custom Apollo host is a separate integration.

The installer scripts require Inno Setup 7.1.1 and the exact staged payload described by the versioned SHA-256 manifest. A fresh local publish can differ from the release payload.

First-party source is licensed under MIT. Third-party applications retain their own licenses. HapticBridge is an independent project.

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
