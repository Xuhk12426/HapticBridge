# HapticBridge 2.5.0 — Alpha 3.1

Alpha 3.1 fixes reversed left/right D-pad highlights in the shared controller artwork. It supersedes the first Alpha 3 build and preserves the existing Android signing identity.

Alpha 3 pairs the Windows portable app and signed HapticBridge Mobile. Android Diagnostics can also run on its own with a compatible Razer Kishi V2 Pro.

## Install or update

- **Android** uses Android 10 or later with USB host support. Download the signed APK and install it over the existing HapticBridge Mobile package. On the Vivo S7e, enable OTG if Android does not see the attached Kishi.
- **Windows** uses Windows 11 x64 with the .NET 10 Desktop Runtime. Unpack the complete ZIP to a new folder and run HapticBridge.exe. Keep the previous folder for rollback. The standalone virtual DualSense still needs the supported VIIPER and USB/IP setup. Follow existing prerequisites before connecting a game.
- Install matching Windows and Mobile versions for routine use. For Android rollback, Android may require uninstalling the newer APK, which can remove saved app data and pairings.

## Changes

- Dashboard keeps Controller, Game Streaming and Diagnostics in view and reports their requirements. The combined Artemis experiment remains private. The standalone release keeps game launch unavailable.
- Offline Diagnostics uses the same component artwork and PlayStation button conventions as the Windows Testing tab. It shows live Kishi input, local touchscreen contacts and phone motion. Local cues include left, right and stereo grip patterns, pulse, sweep and selectable test frequencies. Import stereo PCM16 WAV at 4, 12 or 48 kHz for up to eight seconds and replay the same source. Stop is always visible during diagnostics.
- Local playback offers legacy A and 4 kHz B/C replay. B and C use the same host PCM processing and matched sensitivity and master settings during local comparison. Meters indicate digital PCM activity. The local export includes source and USB PCM metrics, USB state and timing, and motion calibration. Controller firmware is reported as unverified.
- Android has compact and expandable latency views. Windows uses simpler input and haptic panels. Reset establishes a fresh peer-clock exchange to reject old observations. Per-stage statistics include all accepted observations since Reset and retain recent raw rows for export. Software endpoints and clock uncertainty are shown.
- Windows checks a returned VIIPER bus identifier before removing a device registration. Native USB/IP import rejection 0xe1020001 can still require a paired trace. Docked motion calibration needs physical follow-up.
- Firmware research identified native filtering, envelope rendering, conditional attenuation and driver command saturation. The experimental amplitude comparisons run offline. Playable paths stay within the existing guardrails. [Firmware findings](KISHI_FIRMWARE_02.02.md)

## Test locally on the Vivo

1. Open **Diagnostics** with Wi-Fi off. Attach the Kishi, grant USB permission and select **Connect** inside Diagnostics to initialize HyperSense. Check face buttons, D-pad, sticks and clicks, shoulders, triggers and menus. Test two fingers on the illustrated touchpad. Hold the phone still and run **Measure stationary motion**.
2. Start with **Left grip**, then **Right grip**, **Stereo**, **Pulse** and **Sweep**. Check which grip moves. Stop a pattern midway. Unplug during another pattern, then reconnect and initialize again. Check that playback waits for a new action.
3. Import an eight-second-or-shorter stereo PCM16 WAV containing quiet effects, a transient and a sustained segment. Compare A and B at the same app strength. Replay with B/C matched, with the understanding that both now share firmware settings for this local control. Note texture, perceived strength, relative strengths, sharpness, decay and stereo separation. Export the local report with your impressions.
4. When the Windows PC is available, pair to standalone, rotate and return to Controller, check Windows Testing and reset the latency panel during activity. Record router or hotspot topology with the results.

The standalone software and test suite cover emulator and simulated runs. Alpha 3 needs a fresh physical Vivo/Kishi session for USB cadence, tactile output, reconnection and docked sensor validation. The latency views report software delivery endpoints and cannot time actuator movement or button-to-display response.
