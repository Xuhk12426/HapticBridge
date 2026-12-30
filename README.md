# HapticBridge

<img src="src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png" alt="HapticBridge logo" width="160">

**Your phone. Your controller. Wireless DualSense.**

HapticBridge turns an Android phone and compatible Razer Kishi controller into a wireless DualSense for PC gaming. In the native authored-haptics mode, VIIPER exposes an audio-capable virtual DualSense to Windows so compatible games can generate dedicated haptic waveforms. HapticBridge forwards those waveforms to Android unchanged by spatial processing. The 3.0 development engine path described below is separate and does not require virtual DualSense emulation solely for haptics.

**Current stable release: 2.6.4 · Active development: 3.0.0 Alpha 1 (unpublished)**

The development branch adds authorized per-effect game-engine integration,
offline adaptive profiling, and a shared deterministic full-spectrum spatial
haptics renderer. Native game-authored haptics retain priority; the
universal audio fallback does not require the optional profiler. The
revised real-time AI separation fallback remains disabled until independently
qualified. Compatibility depends on the exact authorized engine adapter,
game build and controller. See the [architecture and limitations](docs/3.0.0_ARCHITECTURE.md)
and [engine compatibility evidence](docs/2.7.0_ENGINE_COMPATIBILITY.md).
These are development results, not released or physically qualified features.

**2.6.4 installation maintenance:** the recommended Windows x64 installer detects the required .NET Desktop Runtime and offers approved dependency installation. The portable ZIP is also available. [Setup and qualification](docs/RELEASE_2.6.4.md).

> [!IMPORTANT]
> **Portable ZIP prerequisite — install .NET 10 Desktop Runtime (Windows x64) BEFORE launching HapticBridge.** [Official Microsoft download](https://dotnet.microsoft.com/en-us/download/dotnet/10.0). Select **.NET Desktop Runtime 10.x → Windows → x64** (not just the .NET Runtime or ASP.NET Core Runtime). The Windows ZIP does not bundle .NET; PC Setup cannot open until the runtime is installed.

[Recommended Windows x64 installer](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/HapticBridge-2.6.4-Setup-x64.exe) · [Portable Windows x64 ZIP](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/HapticBridge-2.6.4-Windows-x64.zip) · [Android ARM64 APK](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/HapticBridge-Mobile-2.6.4-arm64-v8a.apk) · [All downloads and other Android ABIs](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.4)

[Release notes and installation warnings](docs/RELEASE_2.6.4.md) · [PC Setup](docs/PC_SETUP.md) · [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/SHA256SUMS.txt) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/HapticBridge-2.6.4-Corresponding-Source.zip) · [2.6.2 screenshots](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Screenshots.zip) · [Qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/HapticBridge-2.6.4-Qualification.md)

## 2.6.3 — PC Setup maintenance update

Integrated dependency management is restored for VIIPER and USB/IP, with optional Apollo and HidHide. Clean installation, real vendor repair, UAC cancellation, restart behavior, Apollo configuration preservation and signed in-place update/rollback remain unverified. [Read the setup and compatibility warnings](docs/RELEASE_2.6.3.md#known-limitations--read-before-installing).

## 2.6.2 — A complete frontend rewrite

2.6.2 is the culmination of eight alpha iterations, replacing both first-party frontends while retaining the existing haptic engine, controller input, USB transport, networking, security and streaming foundations.

| Platform | Previous frontend | New frontend |
| --- | --- | --- |
| Windows | WPF | Avalonia Fluent on .NET 10, with CommunityToolkit.Mvvm |
| Android | Java platform-view interface | Kotlin and Jetpack Compose Material 3, with the existing Java backend and native views where needed |

The reason for the rewrite was to make the interfaces easier to maintain as HapticBridge grew beyond a simple controller bridge: more consistent controls and themes, clearer navigation and readiness, better adaptation to different window sizes and phone orientations, and a cleaner separation of UI from the signal-processing and session-management code. Neither app uses Electron. The rewrite is not a replacement of the haptic algorithms or Artemis streaming engine.

During the final alpha, the older Java gameplay and preparation layouts were used as visual references to recover the large touchpad, compact side controls, controller illustration and structured loading indicators. The goal was to preserve the usability of the earlier design while benefiting from the new frameworks.

### Feature highlights

- **Two play modes:** use the phone as a wireless DualSense while playing on the PC display, or stream video and ordinary audio to the phone via integrated Artemis/Apollo (experimental).
- **Reliable controller sessions:** improved button and trigger forwarding, stale-input recovery and session teardown; switching play modes ends the active stream without forgetting the saved Apollo pairing.
- **Clear USB readiness:** controller detection, permission and initialization are separate. Retry missing USB permission or failed initialization; controller-only mode requires readiness while video streaming can warn when haptics are unavailable.
- **Polished gameplay and setup:** responsive navigation, modern paired-PC dialogs, balanced Remote play layout, compact gameplay controls, optional PC audio and a structured preparation checklist.
- **Live stereo haptic visualization:** independent left/right signal levels on Windows and Android, including edge meters in the Android DualSense gameplay screen. These show digital signals, not measured actuator motion.
- **Test the actual setup without launching a game:** Windows grip tests default to the production virtual DualSense endpoint and WASAPI capture when available. Direct wireless diagnostics remain an explicit alternative.
- **Native and reconstructed haptics:** Profile E retains the Kishi V2 Pro's native signed stereo PCM path; experimental F/G render device-specific Sensa HD effects. G can also preview five target constraints on the V2 Pro.
- **Secure updates:** signed packages, checksum verification, Android package/signer checks and Windows transactional recovery.

[Frontend architecture and rationale](docs/FRONTENDS.md) · [Streaming status](docs/ARTEMIS_STATUS.md) · [Profile G technical guide](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/PROFILE_G_UNIVERSAL.md)

## Test haptics without a game

| Test method | Path exercised |
| --- | --- |
| Android local cues / WAV | Android renderer → USB → controller |
| Windows Direct wireless | Synthetic stereo PCM → wireless → Android renderer → USB |
| Windows End-to-end (default when ready) | Synthetic game signal → virtual DualSense haptic audio endpoint → WASAPI capture → wireless → Android renderer → USB |

On Windows, open **Haptics → Controller → Grip tests**, connect the phone and use Left, Right, Stereo, Pulse or Sweep. End-to-end testing requires the actual production endpoint; if it is unavailable, use Direct wireless deliberately to isolate downstream issues. Stop ends the cue. A successful test does not establish a particular game's DualSense implementation or physical actuator fidelity on untested controllers.

## Sensa HD haptics

The V2 Pro accepts a stereo PCM waveform directly, but the newer Sensa HD controllers use a different protocol. Instead of sending individual PCM samples, HapticBridge has to describe the vibration using frequencies, amplitudes and, where supported, separate transient effects.

The new renderer analyzes the incoming DualSense signal in real time, separates its frequency components and reconstructs the closest effect it can represent on each controller. For example, a controller supporting three frequency bands can reproduce more of a mixed vibration than one supporting a single band. This conversion is lossy; it is not the same as sending the original PCM waveform.

During development, I used automated waveform comparisons to test frequency tracking, rapid changes, simultaneous tones and impacts. In the final XL dual-carrier stereo tests, the mean digital reconstruction error across 48 randomized clips decreased by about 37% compared with corrected Alpha 8. In 2.6.1, the Ultra renderer now fits its single available carrier directly. Synthetic texture reconstruction error decreased from 0.3862 to 0.0263 (about 93%), and the close-frequency fixture improved by about 93%. Other Sensa HD routes retained their previous encoded output. Broadband effects are still difficult to reproduce accurately.

I don't have a physical Sensa HD controller to test with, so this support is experimental. The benchmarks measure digital reconstruction, not how the vibration actually feels. [2.6.0 technical notes](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/RELEASE_2.6.0.md) · [2.6.1 test results](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.1/docs/verification/261/REPORT.md)

## Controller compatibility

| Controller | Haptics | Status |
| --- | --- | --- |
| Razer Kishi V2 Pro | HyperSense, native stereo PCM (E); reconstruction preview (G) | E physically tested on the owner's setup; G preview remains experimental |
| Razer Kishi Ultra | Sensa HD (F/G), one band per grip | Experimental |
| Razer Kishi V3 Pro | Sensa HD (F/G), up to three bands and two transients | Experimental |
| Razer Kishi V3 Pro XL (`0727`) | Sensa HD (F/G), negotiated HID mode | Experimental |
| Razer Kishi V3 Pro XL (`0729`) | Sensa HD (F/G), up to two bands per grip | Experimental |

Controller input compatibility does not necessarily mean native haptics are supported. Sensa HD output requires approval of the attached controller and firmware in the app.

**Haptic profiles**

- **E — HyperSense Native:** for the Kishi V2 Pro. Preserves independent signed PCM16 waveforms at 100% strength without host-side attenuation, while retaining firmware protections.
- **F — Sensa HD Direct:** device-specific rendering and USB transport options.
- **G — Sensa HD Universal:** a common effects renderer that adapts to supported Sensa HD USB transports. On the V2 Pro, G reconstructs effects and plays them through the existing HyperSense PCM transport for comparison. This is not the official Razer runtime and does not automatically support every Sensa HD controller.

F and G share much of the reconstruction engine, but F allows device-specific mode selection while G automatically chooses a rendering mode for the detected Sensa HD controller. The V2 Pro preview lets you select the device constraints manually for comparison.

### Why Profile G exists

Profile G was inspired by how games using Razer's Interhaptics SDK can describe haptic effects without having to implement a separate USB protocol for every controller. My original idea was to make HapticBridge act like a game with native Sensa HD integration, using the DualSense haptic waveform to generate effects in real time instead of converting ordinary game audio into vibration.

During Alpha 6, I experimented with the official Android Interhaptics engine and was able to generate dynamic effects for independent left and right virtual grips. However, the public Android SDK materials I reviewed did not contain a working Sensa HD controller provider. The publicly available Razer provider was for Windows.

The current G implementation follows the same general idea with an independent provider: it creates a common representation of the haptic effects, then adapts and encodes them for the controller's USB protocol. It does not use the official Interhaptics engine for controller output, and each new controller still needs a compatible USB backend.

The longer-term goal is to investigate Razer's actual Android haptic implementation and bring G closer to the original idea. The 2.6.1 research confirmed the public engine's provider interfaces but could not establish Cortex Mobile's internal rendering path or obtain the official Android Sensa controller provider. The production renderer therefore remains independent of Interhaptics.

[Original Alpha 6 research](docs/RELEASE_2.6.0-alpha.6.md) · [2.6.1 Android research](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.1/docs/SENSA_ANDROID_RESEARCH_2.6.1.md) · [Current Profile G implementation](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.1/docs/PROFILE_G_UNIVERSAL.md)

### Testing Profile G on a Kishi V2 Pro

Since the V2 Pro is the controller I own, 2.6.1 adds a way to test the Sensa HD reconstruction algorithm without buying another controller.

Connect the V2 Pro, open **Devices → Review rendering options**, and choose a Profile G target:

- V2 reference effects
- Kishi Ultra
- Kishi V3 Pro
- Kishi V3 Pro XL HID
- Kishi V3 Pro XL Android dual-carrier

G runs the production reconstruction algorithm, encodes and decodes the effects using the selected target's limits, and synthesizes the result back into stereo PCM. This includes the frequency and amplitude quantization of the simulated route. The V2 Pro receives its normal HyperSense PCM packets, not newer Sensa HD USB commands.

Try the same Haptics cue, imported WAV or game with E and G to compare the original and reconstructed waveforms. E remains the default; G approval lasts for the current USB attachment. Return to E using the same selector.

This is an experimental reconstruction preview, not native Sensa HD protocol support on the V2 Pro. The preview uses the V2 Pro's own actuators, so it cannot reproduce or verify the actual physical response of the Ultra or V3 series. The owner's broad Alpha 8 feature acceptance is not a quantified physical comparison of all five preview targets.

### Games tested with native haptics

| Game | Version | Controller | Result |
| --- | --- | --- | --- |
| Ace Combat 8 | 2.5.1 | Kishi V2 Pro, Profile E | Haptics working, comparable to earlier versions |
| Horizon Forbidden West | 2.5.1 | Kishi V2 Pro, Profile E | Haptics working |

These are my earlier hands-on tests, not new 2.6.1 physical tests. The gameplay transport mode was not recorded. Other games supporting DualSense haptics may work, but have not all been tested.

## Getting started

**Requirements:** Windows 11 x64, .NET 10 Desktop Runtime, VIIPER/USB-IP setup; Android 10 or newer with USB host/OTG; shared local network.

1. Run the recommended Windows x64 installer as your normal user; approve .NET Desktop Runtime and required VIIPER/USB-IP installation if missing. Portable ZIP users must first install the [Microsoft .NET 10 Desktop Runtime (Windows x64)](https://dotnet.microsoft.com/en-us/download/dotnet/10.0), extract the complete ZIP and open PC Setup. Restart Windows if requested, then refresh.
2. Install the matching Android APK (ARM64 is common on phones). Open both apps on the same local network or PC hotspot.
3. Select the PC in Android Play, enter the six-digit PIN on Windows and confirm the match on the phone.
4. Attach the Kishi and grant USB access. Enable OTG if required. Retry USB access or initialization if prompted.
5. Select **DualSense controller** to play on the PC display. For experimental video streaming, use **Stream to phone** and pair the Apollo host if needed.

Standalone play does not need Apollo, Artemis, Cortex or virtual audio cables. Physical adaptive triggers are not provided. In streaming mode, Artemis/Apollo provides video and ordinary game audio; HapticBridge handles the dedicated haptic waveform and its controller path. See [streaming status](docs/ARTEMIS_STATUS.md) for verification boundaries.

On Android, the **Haptics** page provides local cues, WAV playback, grip strength controls and signal visualization. Local testing does not require a PC.

## Updates and security

Both apps support automatic updates. Windows checks the signed file manifest, archive digest and signing identity before replacing files, with recovery and rollback. Android checks the APK's package, version and signer before handing installation to the system installer. The 2.6.2 qualification verified upgrade paths from 2.6.1 and Alpha 8 and production updater discovery.

Windows uses the project's established self-signed certificate, so Windows may report an untrusted publisher. Verify checksums and keep the entire ZIP together. Do not disable signature validation or uninstall Android to bypass a signer mismatch.

[Windows updater](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/WINDOWS_UPDATE.md) · [Android updater](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/AUTO_UPDATE.md)

## Verification and known limitations

**2.6.3:** 173 Windows regression tests passed, 11 skipped; configured-PC virtual DualSense/WASAPI and Android host tests passed. Package signatures and hashes were reported verified. No fresh Windows installation, real vendor repair, signed in-place upgrade/rollback or physical phone/controller test was performed for 2.6.3. See [current installation and compatibility warnings](docs/RELEASE_2.6.3.md).

**Historical 2.6.2 evidence:**

| Check | 2.6.2 qualification |
| --- | --- |
| Windows regression | 177/177 |
| Android integrated regression | 61/61 |
| Alpha 8 live WASAPI-to-wireless loopback | All five cues, independent stereo PCM |
| Physical Alpha 8 feature acceptance | Owner confirmed all features function as intended on their setup |
| Stable upgrade and updater discovery | Passed |
| Published assets | 12; digest matches reported during publication |
| Fresh driver installation and UAC | Not repeated during final stable qualification |

The live loopback is host evidence, not a physical actuator measurement. Owner acceptance applies to the tested setup, not every phone, game, controller or firmware. Sensa HD F/G and integrated Artemis remain experimental. The official Android Sensa HD controller provider remains unconfirmed. Direct Wi-Fi reliability can depend on the network; the PC hotspot worked in owner testing.

[Full stable qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md) · [Alpha 8 implementation and test record](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/ALPHA8.md) · [Historical 2.6.2 known issues](docs/KNOWN_ISSUES_2.6.2.md) · [Current 2.6.4 warnings](docs/RELEASE_2.6.4.md)

## Screenshots

[Download the full 2.6.2 screenshot archive](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Screenshots.zip), including the updated frontends. Earlier screenshots and fixture captures are historical; they should not be confused with the current interface or hardware measurements.

## Development status and roadmap

**Active development has resumed on the isolated 3.0.0 prototype.** Stable 2.6.4 remains the recommended published release. The 2.6.5 Alpha 1 maintenance candidate is separate and unpublished; no experimental 3.0 changes are merged into it.

- **2.6.2:** completed frontend rewrite and released.
- **2.6.3:** released PC Setup maintenance update.
- **2.6.4:** installer and dependency management maintenance update.
- **2.6.5 Alpha 1 (unpublished):** separate maintenance candidate for controller signal fidelity and PC-hosted hotspot reliability; requires maintainer signing and physical acceptance.
- **3.0.0 Alpha 1 (unpublished):** authorized game-engine per-effect acquisition, offline engine-only adaptive profiles, full-spectrum deterministic spatial rendering, controller-specific output, and a revised game-library/companion workflow. The [exact engine/version evidence](docs/2.7.0_ENGINE_COMPATIBILITY.md) distinguishes actual gameplay from SDK/source-only evidence. Native Windows/physical device, broad game/middleware compatibility, and qualified causal AI audio separation remain separate acceptance gates. No unqualified AI separator is activated.
- Longer-term platform and controller expansion is exploratory.

[Stable maintenance and development policy](docs/MAINTENANCE.md) · [Report an issue](https://github.com/Xuhk12426/HapticBridge/issues) — include versions, device models, reproduction steps and relevant redacted logs. Never include pairing secrets, signing keys or credentials.

## Build from source

For the exact release, use [tag v2.6.4](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.4), the [corresponding source archive](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/HapticBridge-2.6.4-Corresponding-Source.zip) and [manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/manifest.json). The default branch may contain older website/source history; use the tagged source for the exact published baseline. For active unpublished work use the [isolated development branch](https://github.com/Xuhk12426/HapticBridge/tree/dev/2.7.0-prototype).

See [frontend and build guide](docs/FRONTENDS.md) and [Android standalone QA build guide](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/BUILD.md). Independent builds use their own signing identity and do not replace official signed packages.

Independently licensed first-party source retains its MIT license. The combined Artemis-enabled distribution includes GPLv3-covered code and third-party dependencies. See [third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/THIRD-PARTY-NOTICES.md).

[Project website](https://xuhk12426.github.io/HapticBridge/) · [Previous releases](https://github.com/Xuhk12426/HapticBridge/releases) · [Legacy 1.x setup and earlier roadmap](https://github.com/Xuhk12426/HapticBridge/blob/ee249ce7dc6c7f4012da8ce4504956286061bca1/README.md#getting-started-with-1x)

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

- [.NET](https://github.com/dotnet/runtime), [Avalonia](https://github.com/AvaloniaUI/Avalonia), [CommunityToolkit.Mvvm](https://github.com/CommunityToolkit/dotnet), [WPF](https://github.com/dotnet/wpf) (historical), and [System.Management](https://www.nuget.org/packages/System.Management) — Windows application framework and system integration.
- [Jetpack Compose](https://developer.android.com/compose) and [Kotlin](https://kotlinlang.org/) — Android UI and language tooling.
- [Inno Setup](https://jrsoftware.org/isinfo.php) — Windows installer creation.
- Microsoft Visual C++ Redistributable — runtime required by the controller tools.
- Razer — Audio to Haptics support on compatible controllers.

Thanks to the maintainers and contributors of these projects and their upstream dependencies. These acknowledgments include open-source projects as well as separately licensed third-party software; each retains its own license and terms. HapticBridge is not affiliated with or endorsed by these projects or vendors.

Additional Sensa HD research references: [Rumblebridge](https://github.com/Mokomis/rumblebridge), [Moonlight V+ R](https://github.com/peterHPY/moonlight-vplus-r), [Moonlight V+ PR #636](https://github.com/qiin2333/moonlight-vplus/pull/636) and [WYVRN haptic performance documentation](https://doc.wyvrn.com/docs/interhaptics-sdk/haptic-performance/).
