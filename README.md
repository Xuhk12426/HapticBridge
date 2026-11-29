# HapticBridge

<img src="src/HapticBridge.UI/Assets/RazerDualSenseInstaller.png" alt="HapticBridge logo" width="160">

Bring game-authored DualSense haptics from compatible Windows games to supported Android-connected controllers, such as the Razer Kishi V2 Pro, using Apollo and Artemis.

Instead of deriving vibrations from the ordinary game soundtrack alone, HapticBridge lets compatible games recognize an audio-capable virtual DualSense and generate their own dedicated haptic feedback. The Android controller's Audio to Haptics feature provides the physical feedback.

**[Download HapticBridge 1.4.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v1.4.2) · [Project website](https://xuhk12426.github.io/HapticBridge/)**

## How it works

### DualSense Haptics (native path, recommended)

HapticBridge manages the controller relay and PC listening audio directly, replacing much of the original external-tools workflow.

- Apollo and Artemis forward controller input from Android to a virtual DualShock 4 on the PC.
- HapticBridge reads that controller's HID input and relays it directly to VIIPER, which presents an audio-capable virtual USB DualSense to Windows.
- Compatible games generate their DualSense feedback through the virtual controller. HapticBridge automatically sets the virtual DualSense audio endpoint volume to maximum.
- HapticBridge receives the DualSense speaker PCM and uses Windows WASAPI to play it through the selected PC speakers or headphones.
- Enable Audio to Haptics on the Android device to experience feedback through the supported controller.

The native path does not require Voicemeeter Banana, VB-CABLE, SoundSync, or a running DS4Windows process. The matching VIIPER backend and its USB/IP driver are still required; they are provided through the supported DS4Windows distribution.

### External tools (alternative path)

The original workflow is also available for users who need it. It uses DS4Windows with VIIPER for virtual DualSense emulation, Voicemeeter Banana and VB-CABLE for audio routing, and SoundSync to deliver the haptic audio to Android.

## Getting started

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

## Compatibility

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

### HapticBridge 2.x — Direct Haptics
- [ ] Lower latency through direct haptic waveform transmission.
- [ ] More faithful reproduction of native DualSense haptics.
- [ ] Direct stereo waveform playback without intermediate audio-to-haptics conversion.
- [ ] Hardware-specific frequency response calibration.
- [ ] Dedicated Android companion app.
- [ ] Reduced third-party software dependencies.
- [ ] Streaming-client independence.

### HapticBridge 3.x — Cross-Platform Support
- [ ] Experimental iOS compatibility.
- [ ] Native controller recognition on iOS.
- [ ] Direct HyperSense playback on iOS.
- [ ] Consistent functionality across Android and iOS.

### HapticBridge 4.x — Controller Expansion
- [ ] Expand support to additional controllers with compatible haptic hardware.

*Roadmap features are subject to technical feasibility, hardware compatibility, and testing.*

## Build from source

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

**External-tools path**

- [SoundSync](https://github.com/sugumar247/SoundSync) — audio streaming to Android.
- [Voicemeeter Banana](https://vb-audio.com/Voicemeeter/banana.htm) and [VB-CABLE](https://vb-audio.com/Cable/) by VB-Audio — audio routing and virtual audio cable.

**Development and installation**

- [.NET](https://github.com/dotnet/runtime), [WPF](https://github.com/dotnet/wpf), and [System.Management](https://www.nuget.org/packages/System.Management) — Windows application framework and system integration.
- [Inno Setup](https://jrsoftware.org/isinfo.php) — Windows installer creation.
- Microsoft Visual C++ Redistributable — runtime required by the controller tools.
- Razer — Audio to Haptics support on compatible controllers.

Thanks to the maintainers and contributors of these projects and their upstream dependencies. These acknowledgments include open-source projects as well as separately licensed third-party software; each retains its own license and terms. HapticBridge is not affiliated with or endorsed by these projects or vendors.
