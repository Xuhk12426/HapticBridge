# HapticBridge

<img src="src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png" alt="HapticBridge logo" width="160">

**An open-source, AI-assisted spatial haptics platform for PC gaming.**

HapticBridge began as a wireless DualSense bridge for Android phones and compatible Razer Kishi controllers. It is now expanding into an independent haptic rendering platform: preserving native game-authored haptics while developing generated, directional haptics for games without dedicated support. The released 2.6.x line uses VIIPER's audio-capable virtual DualSense to forward dedicated stereo haptic waveforms to Android.

**Current stable release: 2.6.5 · Active development resumed · Next major version: 3.0.0 (prototype)**

**2.6.5:** Christmas break is over, and active development has resumed. This stable release adds adjustable F/G haptic response curves, fixes Profile G V2 Pro quiet-signal precision and live meters, improves landscape controls and active-profile visibility, adds phone hotspot policy and PC readiness, and hardens installer upgrades, controller attachment and wireless reconnection. Profile E remains unchanged. [Release notes](docs/RELEASE_2.6.5.md).

**3.0.0:** the former 2.7.0 spatial haptics research has expanded into a major development cycle. See the [development prototype](https://github.com/Xuhk12426/HapticBridge/tree/dev/2.7.0-prototype) and [technical handoff](https://github.com/Xuhk12426/HapticBridge/blob/dev/2.7.0-prototype/docs/SPATIAL_PROTOTYPE.md). The historical branch name is retained for now; the prototype is not an official release.

[Project website](https://xuhk12426.github.io/HapticBridge/) · [Release notes](docs/RELEASE_2.6.5.md) · [Report an issue](https://github.com/Xuhk12426/HapticBridge/issues)

## Downloads

| Platform | Download | What you need to do |
| --- | --- | --- |
| **Windows 11 x64 (recommended)** | **[Windows installer](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Setup-x64.exe)** | Run setup. It detects and offers to install missing .NET 10 Desktop Runtime, VIIPER and USB/IP. |
| Android 10+ | [ARM64 APK](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-Mobile-2.6.5-arm64-v8a.apk) | Install on your phone; USB host/OTG is required. |
| Windows x64 | [Portable ZIP](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Windows-x64.zip) | Install the runtime manually, extract all files and use PC Setup. |

[All release files and Android architectures](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.5) · [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/SHA256SUMS.txt) · [Qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Qualification.md) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Corresponding-Source.zip)

### Windows installer (recommended)

Run setup from your regular Windows account. Choose a writable installation location and approve any missing required dependencies. No separate .NET download is needed.

- **Required:** .NET 10 Desktop Runtime x64, VIIPER and USB/IP. Setup detects existing installations and offers installation or safe managed repair where applicable.
- **Optional (unchecked by default):** Apollo for integrated game streaming and HidHide for controller visibility management. Standalone play does not require either.
- Restart Windows if requested, then refresh PC Setup. Windows may show a publisher warning for the project's self-signed certificate. See [PC Setup and troubleshooting](docs/PC_SETUP.md).

### Portable ZIP

The portable ZIP contains the same Windows application and PC Setup as the installer, without automatic runtime setup. Install the [Microsoft .NET 10 Desktop Runtime (Windows x64)](https://dotnet.microsoft.com/en-us/download/dotnet/10.0) before launching. Choose Desktop Runtime 10.x for Windows x64, not the base .NET Runtime or ASP.NET Core Runtime. Extract all ZIP files to a writable directory and open PC Setup to approve missing dependencies.

## What's new in 2.6.5

- **Haptic control:** separate draggable response curves for Profiles F and G, applied to real output on the next playback/session. Profile E remains unchanged.
- **Profile G V2 Pro:** preserve quiet PCM effects that were previously lost in an unnecessary intermediate quantization stage; meters show the reconstructed digital output.
- **Android usability:** visible landscape release-update controls and grip meters, active profile labels, accurate preview availability and explicit disconnect.
- **Networking:** preferred PC hotspot, Android Follow PC/Allow/Block policy and explicit readiness; discovery retries after transient UDP failures without disturbing an active authenticated connection.
- **Reliability:** reconcile controller attachment/input topology and prevent stale reconnect work from reopening ended sessions.
- **Installation:** recognize upgrades, preserve settings and validated existing desktop shortcuts, and distinguish optional shortcut creation.

[Detailed release notes](docs/RELEASE_2.6.5.md) · [PC Setup guide](docs/PC_SETUP.md)

## Getting started

**Requirements:** Windows 11 x64 PC, Android 10+ phone with USB host/OTG, a compatible controller and a shared local network. Windows 10 is unqualified; automatic setup on ARM64 is unsupported.

1. Install HapticBridge on the PC using the recommended installer above. Complete required setup and restart if requested.
2. Install the matching Android APK (ARM64 is common on phones). Open both apps on the same local network or PC hotspot.
3. Select the PC in Android Play, enter the six-digit PIN on Windows and confirm the match on the phone.
4. Attach the Kishi and grant USB access. Enable OTG if required. Retry USB access or initialization if prompted.
5. Select **DualSense controller** to play on the PC display. For experimental video streaming, use **Stream to phone** and pair the Apollo host if needed.

Standalone play does not need Apollo, Artemis, Cortex or virtual audio cables. Physical adaptive triggers are not provided. In streaming mode, Artemis/Apollo provides video and ordinary game audio; HapticBridge handles the dedicated haptic waveform and its controller path. See [streaming status](docs/ARTEMIS_STATUS.md) for verification boundaries.

On Android, the **Haptics** page provides local cues, WAV playback, grip strength controls and signal visualization. Local testing does not require a PC.

## Haptic profiles in 2.6.x

A profile determines how HapticBridge turns the game's native DualSense haptic signal into output for the connected controller. It is not a game preset.

| Profile | Name | What it does | Availability |
| --- | --- | --- | --- |
| **E** | **HyperSense Native** | Sends independent left/right PCM waveforms through the V2 Pro's native HyperSense transport, retaining firmware protections. | **Default and recommended for Kishi V2 Pro**; physically tested on the owner's setup. |
| **F** | **Sensa HD Direct** | Reconstructs the PCM signal as frequency, amplitude and transient effects using selectable, device-specific rendering modes and USB commands. | **Experimental** on matching Kishi Ultra, V3 Pro and V3 Pro XL hardware/firmware. |
| **G** | **Sensa HD Universal (custom provider)** | Uses a shared effects renderer similar in concept to Razer's Sensa HD runtime, automatically selecting the supported device mode and encoding effects for that controller. It is an independent implementation, not the official runtime. | **Experimental** on matching Sensa HD controllers; also has a V2 Pro reconstruction preview that uses its normal PCM output. |

For the Kishi V2 Pro, choose **HyperSense Native (E)** for ordinary gameplay. F and G require approval of the recognized controller/firmware; G on V2 Pro is a comparison tool, not native Sensa HD output or evidence of how another controller physically feels.

Profiles A–D were retired in 2.6.0 and are not selectable in the current release. See [Profile G's technical guide](docs/PROFILE_G_UNIVERSAL.md) for route limits, preview targets and the 2.6.5 response controls.

## Controller compatibility

| Controller | Haptics | Status |
| --- | --- | --- |
| Razer Kishi V2 Pro | HyperSense Native (E); Universal reconstruction preview (G) | E physically tested on the owner's setup; G output physically confirmed in Horizon Forbidden West on 2.6.5 Alpha 5; preview remains experimental |
| Razer Kishi Ultra | Sensa HD Direct (F) / Universal (G), one band per grip | Experimental |
| Razer Kishi V3 Pro | Sensa HD Direct (F) / Universal (G), up to three bands and two transients | Experimental |
| Razer Kishi V3 Pro XL (`0727`) | Sensa HD Direct (F) / Universal (G), negotiated HID mode | Experimental |
| Razer Kishi V3 Pro XL (`0729`) | Sensa HD Direct (F) / Universal (G), up to two bands per grip | Experimental |

Controller input compatibility does not necessarily mean native haptics are supported. Sensa HD output requires approval of the attached controller and firmware in the app.

## Features in the current stable 2.6.5 release

- **Two play modes:** use the phone as a wireless DualSense while playing on the PC display, or stream video and ordinary audio to the phone via integrated Artemis/Apollo (experimental).
- **Controller sessions:** buttons, triggers, touchpad and motion input, with session recovery and teardown. Switching play modes ends the active stream while preserving the saved Apollo pairing.
- **Clear USB readiness:** controller detection, permission and initialization are separate. Retry missing USB permission or failed initialization; controller-only mode requires readiness while video streaming can warn when haptics are unavailable.
- **Native Windows and Android interfaces:** Avalonia and Jetpack Compose, responsive navigation, paired-PC management, compact gameplay controls, optional PC audio and preparation status.
- **Live stereo haptic visualization:** independent left/right signal levels on Windows and Android, including edge meters in the Android DualSense gameplay screen. These show digital signals, not measured actuator motion.
- **Test the actual setup without launching a game:** Windows grip tests default to the production virtual DualSense endpoint and WASAPI capture when available. Direct wireless diagnostics remain an explicit alternative.
- **Native game-authored haptics:** separate stereo DualSense haptic waveforms rather than vibration inferred from ordinary game audio. Experimental Sensa HD reconstruction is described below.
- **Secure updates:** signed packages, checksum verification, Android package/signer checks and Windows transactional recovery.

[Frontend architecture and rationale](docs/FRONTENDS.md) · [Streaming status](docs/ARTEMIS_STATUS.md) · [Profile G technical guide](docs/PROFILE_G_UNIVERSAL.md)

## Test haptics without a game

| Test method | Path exercised |
| --- | --- |
| Android local cues / WAV | Android renderer → USB → controller |
| Windows Direct wireless | Synthetic stereo PCM → wireless → Android renderer → USB |
| Windows End-to-end (default when ready) | Synthetic game signal → virtual DualSense haptic audio endpoint → WASAPI capture → wireless → Android renderer → USB |

On Windows, open **Haptics → Controller → Grip tests**, connect the phone and use Left, Right, Stereo, Pulse or Sweep. End-to-end testing requires the actual production endpoint; if it is unavailable, use Direct wireless deliberately to isolate downstream issues. Stop ends the cue. A successful test does not establish a particular game's DualSense implementation or physical actuator fidelity on untested controllers.

## Screenshots

[Download the full 2.6.2 screenshot archive](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Screenshots.zip), including the updated frontends. Earlier screenshots and fixture captures are historical; they should not be confused with the current interface or hardware measurements.

## Verification and known limitations

**2.6.5 qualification:** digital regression, package/signature, isolated upgrade and recovery testing are recorded in the [qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Qualification.md). The owner physically confirmed Profile G haptic output in Horizon Forbidden West on Kishi V2 Pro with Alpha 5; this does not qualify every controller or the final stable input and reconnection fixes. Profile F/G and integrated Artemis remain experimental. Interactive installation and device-specific behavior require physical/manual retesting.

<details>
<summary>Historical 2.6.4, 2.6.3 and 2.6.2 qualification</summary>

**Historical 2.6.4 installation and Windows PC Setup maintenance release:** Actual Windows 11 x64 VM testing confirmed runtime and required dependency installation, UAC cancellation/retry, final installer launch, dependency recognition, virtual DualSense creation, production WASAPI capture and cleanup. Managed VIIPER repair passed in isolated directories.

| Check | Result |
| --- | --- |
| Final Windows regression | 189 passed, 0 failed, 1 skipped (optional live Apollo) |
| Android host suites | Four passed; four signed APKs verified |
| Published release assets | All 12 SHA-256 digests verified |
| Physical controller/phone | No new physical tests for this maintenance release |

The VM encountered a restart watchdog error and recovered. Exhaustive restart variants, optional driver repair/configuration preservation, protected installation paths and full uninstall remain unverified. Kishi V2 Pro Profile E is the established route; Sensa HD F/G and integrated Artemis streaming remain experimental. Other controllers, firmware and games are not guaranteed. See [the 2.6.4 release notes](docs/RELEASE_2.6.4.md) and [complete qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.4/HapticBridge-2.6.4-Qualification.md).

**Historical 2.6.3 evidence:** 173 Windows regression tests passed, 11 skipped; configured-PC virtual DualSense/WASAPI and Android host tests passed. Package signatures and hashes were reported verified. No fresh Windows installation, real vendor repair, signed in-place upgrade/rollback or physical phone/controller test was performed for 2.6.3. See [2.6.3 historical warnings](docs/RELEASE_2.6.3.md).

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

[Full stable qualification report](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.2/HapticBridge-2.6.2-Qualification.md) · [Alpha 8 implementation and test record](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/ALPHA8.md) · [Historical 2.6.2 known issues](docs/KNOWN_ISSUES_2.6.2.md) · [Current 2.6.5 warnings](docs/RELEASE_2.6.5.md)

</details>

## Updates and security

Both apps support automatic updates. Windows checks the signed file manifest, archive digest and signing identity before replacing files, with recovery and rollback. Android checks the APK's package, version and signer before handing installation to the system installer. The 2.6.2 qualification verified upgrade paths from 2.6.1 and Alpha 8 and production updater discovery.

Windows uses the project's established self-signed certificate, so Windows may report an untrusted publisher. Verify checksums and keep the entire ZIP together. Do not disable signature validation or uninstall Android to bypass a signer mismatch.

[Windows updater](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/WINDOWS_UPDATE.md) · [Android updater](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/AUTO_UPDATE.md)

## Advanced Sensa HD research

<details>
<summary>Technical details, Profile G, and prior game testing</summary>

### Sensa HD haptics

The V2 Pro accepts a stereo PCM waveform directly, but the newer Sensa HD controllers use a different protocol. Instead of sending individual PCM samples, HapticBridge has to describe the vibration using frequencies, amplitudes and, where supported, separate transient effects.

The renderer analyzes the incoming DualSense signal in real time, separates its frequency components and reconstructs the closest effect it can represent on each controller. For example, a controller supporting three frequency bands can reproduce more of a mixed vibration than one supporting a single band. This conversion is lossy; it is not the same as sending the original PCM waveform.

During development, I used automated waveform comparisons to test frequency tracking, rapid changes, simultaneous tones and impacts. In the final XL dual-carrier stereo tests, the mean digital reconstruction error across 48 randomized clips decreased by about 37% compared with corrected Alpha 8. In 2.6.1, the Ultra renderer now fits its single available carrier directly. Synthetic texture reconstruction error decreased from 0.3862 to 0.0263 (about 93%), and the close-frequency fixture improved by about 93%. Other Sensa HD routes retained their previous encoded output. Broadband effects are still difficult to reproduce accurately.

I don't have a physical Sensa HD controller to test with, so this support is experimental. The benchmarks measure digital reconstruction, not how the vibration actually feels. [2.6.0 technical notes](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/docs/RELEASE_2.6.0.md) · [2.6.1 test results](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.1/docs/verification/261/REPORT.md)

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

[Original Alpha 6 research](docs/RELEASE_2.6.0-alpha.6.md) · [2.6.1 Android research](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.1/docs/SENSA_ANDROID_RESEARCH_2.6.1.md) · [Current Profile G implementation](docs/PROFILE_G_UNIVERSAL.md)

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
| Horizon Forbidden West | 2.6.5 Alpha 5 | Kishi V2 Pro, Profile G | Owner confirmed haptic output; not final stable qualification |

These are version-specific hands-on tests; the Alpha 5 result does not establish full physical qualification of the final 2.6.5 build. The gameplay transport mode was not recorded. Other games supporting DualSense haptics may work, but have not all been tested.

</details>

## Development history

<details>
<summary>2.6.5, 2.6.4, 2.6.3 and the 2.6.2 frontend rewrite</summary>

### 2.6.5 haptics, connection and installer improvements

Added independent F/G strength-response curves, quiet-signal precision and corrected digital meters for Profile G on V2 Pro, Android hotspot controls, connection recovery and upgrade shortcut handling. See [2.6.5 release notes](docs/RELEASE_2.6.5.md).

### 2.6.4 installation maintenance

Added the recommended Windows installer and fixed the underlying in-app PC Setup. No unrelated frontend or haptic algorithm changes.

### 2.6.3 — PC Setup maintenance update

Integrated dependency management is restored for VIIPER and USB/IP, with optional Apollo and HidHide. Clean installation, real vendor repair, UAC cancellation, restart behavior, Apollo configuration preservation and signed in-place update/rollback were unverified in 2.6.3. [Read the setup and compatibility warnings](docs/RELEASE_2.6.3.md#known-limitations--read-before-installing).

### 2.6.2 — A complete frontend rewrite

2.6.2 is the culmination of eight alpha iterations, replacing both first-party frontends while retaining the existing haptic engine, controller input, USB transport, networking, security and streaming foundations.

| Platform | Previous frontend | New frontend |
| --- | --- | --- |
| Windows | WPF | Avalonia Fluent on .NET 10, with CommunityToolkit.Mvvm |
| Android | Java platform-view interface | Kotlin and Jetpack Compose Material 3, with the existing Java backend and native views where needed |

The reason for the rewrite was to make the interfaces easier to maintain as HapticBridge grew beyond a simple controller bridge: more consistent controls and themes, clearer navigation and readiness, better adaptation to different window sizes and phone orientations, and a cleaner separation of UI from the signal-processing and session-management code. Neither app uses Electron. The rewrite is not a replacement of the haptic algorithms or Artemis streaming engine.

During the final alpha, the older Java gameplay and preparation layouts were used as visual references to recover the large touchpad, compact side controls, controller illustration and structured loading indicators. The goal was to preserve the usability of the earlier design while benefiting from the new frameworks.

</details>

## Development status and roadmap

**HapticBridge has exited maintenance mode and resumed active feature development.** Version 2.6.5 is the current stable download; the former 2.7.0 research direction is now the planned 3.0.0 major release. There is no fixed release date.

| Version | Status | Focus |
| --- | --- | --- |
| 2.6.4 | Previous stable | Installation and dependency reliability |
| 2.6.5 | Current stable | Adjustable F/G response, V2 Pro precision, connection recovery, UI and upgrade improvements |
| 3.0.0 | Active prototype development | Independent AI-assisted spatial haptic generation, profiling and cross-device rendering |

### 3.0.0 — AI-assisted spatial haptics

HapticBridge is moving beyond translating existing controller effects to generating its own haptic signals, while retaining native DualSense support and the existing controller transports.

- **Primary engine integration:** authorized middleware-level access to isolated effect instances, source spectrum, timing, intensity and spatial metadata is the intended main path. Offline adaptive profiles classify and select effects before a shared deterministic renderer; no continuous LLM inference during gameplay.
- **Full-spectrum audio analysis:** analyze stereo game audio in real time, including fine filter centers from 32 Hz to 19 kHz, and map meaningful sound components into actuator-compatible effects. This is analysis bandwidth, not the physical vibration bandwidth of a controller.
- **Spatial rendering:** use frequency-dependent stereo direction estimates, independent left/right effects and a shared event model; use explicit game-event metadata when available through authorized integrations. Stereo fallback does not recover true elevation, front/back position or distance.
- **Offline AI profiling:** an optional local model investigates game-specific evidence and proposes bounded, validated haptic routing changes. Saved profiles run without the model during play. Incremental optimization uses opt-in bounded gameplay observations; rollback and independent replay checks protect existing effects.
- **Hybrid native/generated haptics:** prioritize native game-authored haptic signals when present; generate effects when appropriate rather than requiring constant vibration. Retain the E/F/G controller paths and device-specific constraints.
- **Game library and diagnostics:** game discovery, per-game configuration, waveform analysis and controlled test tools support reproducible tuning.
- **Open development:** pursue hardware-independent rendering and authorized game integration without claiming universal controller support, official Razer SDK integration or compatibility with protected games.

The development prototype already contains spatial DSP, authorized effect acquisition and offline adaptive profiling. Several actual games and offline Qwen inference have undergone scoped cloud qualification; verified game-specific profile activation, native Windows runtime, physical actuator fidelity and broad compatibility remain open. The universal AI dialogue/music separator is deferred and experimental; deterministic fallback remains usable. Full 3D localization is not an established capability. No 3.0.0 binaries or release date are announced.

[Prototype branch](https://github.com/Xuhk12426/HapticBridge/tree/dev/2.7.0-prototype) · [Development handoff and verification boundaries](https://github.com/Xuhk12426/HapticBridge/blob/dev/2.7.0-prototype/docs/SPATIAL_PROTOTYPE.md) · [Development and maintenance policy](docs/MAINTENANCE.md)

Security, reproducible bug fixes and installation/update reliability remain priorities for the 2.6.x line. Longer-term controller expansion and additional middleware integrations remain exploratory.

[Report an issue](https://github.com/Xuhk12426/HapticBridge/issues) — include versions, device models, reproduction steps and relevant redacted logs. Never include pairing secrets, signing keys or credentials.

## Build from source

For the exact release, use [tag v2.6.5](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.5), the [corresponding source archive](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/HapticBridge-2.6.5-Corresponding-Source.zip) and [manifest](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/manifest.json). The default branch may contain older website/source history; use the tagged source for current development.

See [frontend and build guide](docs/FRONTENDS.md) and [Android standalone QA build guide](https://github.com/Xuhk12426/HapticBridge/blob/v2.6.2/mobile/BUILD.md). Independent builds use their own signing identity and do not replace official signed packages.

Independently licensed first-party source retains its MIT license. The combined Artemis-enabled distribution includes GPLv3-covered code and third-party dependencies. See [third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.6.5/THIRD-PARTY-NOTICES.md).

[Project website](https://xuhk12426.github.io/HapticBridge/) · [Previous releases](https://github.com/Xuhk12426/HapticBridge/releases) · [Legacy 1.x setup and earlier roadmap](https://github.com/Xuhk12426/HapticBridge/blob/ee249ce7dc6c7f4012da8ce4504956286061bca1/README.md#getting-started-with-1x)

## Development credits

HapticBridge is an AI-assisted development project. The original concept, direction, hands-on testing and validation are provided by me, with development assistance from [OpenAI Codex](https://openai.com/codex/) and [Google Antigravity](https://antigravity.google/). Both are credited as AI development collaborators, not affiliated project maintainers.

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
