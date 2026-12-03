# HapticBridge mobile release candidates

See the [Mobile 2.3.2 Cortex configuration comparison](RELEASE_2.3.2.md) for the current local build and hardware A/B procedure. The [2.3.1 Cortex-rate notes](RELEASE_2.3.1.md) cover the earlier timing experiment. The [Mobile 2.3.0 notes](RELEASE_2.3.0.md) and [2.2.9 notes](RELEASE_2.2.9.md) describe earlier candidates.

## HapticBridge 2.2.8 hardware-test candidate

Windows and Mobile 2.2.8 are the local candidate. Windows 2.2.7 and Mobile 2.2.6 remain the public Alpha 1 rollback pair. The [local workspace](<../../../START HERE.md>) points to the staged builds.

Mobile shows the themed preparation screen when USB, Windows and the virtual device report ready. **Dashboard** leaves the authenticated session and the foreground haptics service running. **Return to controller** reopens the panel. Leaving the panel clears touch contacts and virtual buttons. Physical input still depends on Android window focus.

Windows reserves the virtual DualSense for an authenticated standalone session. The **Remote Play**, **Streaming Haptics**, and **External Audio** tabs explain why conflicting controls are disabled while **DualSense Wireless** owns the controller. **Testing** and Diagnostics remain available. Disconnect Mobile to release the wireless controller and restore other operating modes. The separate Apollo / Artemis compatibility setting keeps its existing endpoint and transport behavior.

## Haptic strength findings

Hands-on Alpha 1 feedback confirmed every tested Horizon Forbidden West swing and scan was detectable. Overall strength still felt substantially weaker than 1.x. The 2.2.8 investigation preserved the production waveform, stereo path, 12 kHz nominal sample cadence, and the 8,500 peak and 6,000 rolling RMS ceilings.

The archived captures were replayed at 100% strength. Values below are normalized to 32,768 PCM codes. The Windows sender payload and Android PCM matched. Final packets matched the archived Mobile 2.0.8 outputs byte for byte.

| Effect | Capture peak / RMS | Resampled RMS | After DC filter and strength | After peak limiter RMS | Final USB peak / RMS | Final left / right RMS |
| --- | --- | --- | --- | --- | --- | --- |
| Right-stick scan | 0.9560 / 0.04808 | 0.04783 | 0.04754 | 0.03345 | 0.2594 / 0.03258 | 0.03263 / 0.03253 |
| Swing | 0.9705 / 0.07965 | 0.07927 | 0.07844 | 0.03473 | 0.2594 / 0.03252 | 0.03387 / 0.03112 |

Conversion and transport showed no meaningful loss. Resampling reduced RMS by about 0.5%. The mobile peak limiter accounted for most of the drop, with further reduction from sustained-level protection. Strength at 100% introduced no additional reduction. Both ideal replays scheduled 8,000 packets at 1 ms intervals with zero underruns or discarded samples. These are software measurements.

The reference uses interface 3 for startup, interface 4 for waveform output, and a nominal 1,500 packets/s for its generated cues. HapticBridge's 1,000 packets/s live schedule transports 12 stereo pairs per packet. Neither software schedule establishes the firmware's playback clock or the actuator's frequency response. Cortex exposes haptic sensitivity. Its frequency shaping, compression, or gain behavior could not be verified from the public materials. [RetroRazer protocol reference](https://github.com/XipleETH/RetroRazer-/blob/60f05d8642f9b6e00885be4612372c649571089f/patches/retroarch-sensa/RRSensa.java) · [Razer Cortex Mobile](https://www.razer.com/mobile/razer-cortex-mobile)

Live diagnostic logs now include `usbHostWriteHz` alongside underrun, discarded-pair and late-packet counts. That rate describes successful Android USB writes. To compare physical output, play the same swings and scans with the same Kishi, phone and grip in each mode. Record both grip strengths, Cortex sensitivity, and the Mobile diagnostic counters. Compare steady cues and short impacts at matched settings. Direct measurement of per-grip vibration and frequency response is needed before changing ceilings or sample timing.

## Previous 2.2.7 Windows and 2.2.6 Mobile candidate

Open the **DualSense Wireless** tab to see pairing and controller readiness. The listener starts when Windows HapticBridge opens. Select the PC in Mobile. The **Testing** tab still shows HID readback when available and labels generated VIIPER reports separately. Wireless tests become available when the relevant session is ready.

Choose **Apollo / Artemis compatibility** in **DualSense Wireless → Connection settings** when Apollo and Artemis handle controller input. Use the **Apollo** tab for Apollo setup. Phone audio and network interface options remain in Connection settings. Haptic cues can also be used in **Haptic testing only** mode.

The Windows executable and its published dependencies are in `.cache/hb-2.2.7/windows`. The WPF captures in `.cache/hb-2.2.7/screenshots` use simulated phone and controller data for the connected states. Test haptic output on the handset for physical confirmation.

## Mobile 2.2.6 OTG indicator

The controller readiness panel shows **✓ OTG enabled** when Android enumerates any USB host peripheral. If Android reports no peripherals and there is no supported switch reading, the panel shows **OTG status unknown** and offers **USB setup**. The shortcut opens Vivo's OTG page when available and general Android Settings otherwise. Mobile refreshes the status after USB attach or detach and when returning to the app. OTG status is independent of Kishi detection, USB permission, and HyperSense initialization.

Use the signed `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.2.6.apk` with Windows 2.2.4. Mobile 2.2.5 remains available independently.

## Mobile 2.2.5 controller setup

Mobile 2.2.5 uses the Windows 2.2.4 build. In standalone mode the dashboard stays visible until the Windows session is authenticated, the virtual DualSense reports ready, a compatible Kishi is detected, Android grants USB access, and the live HyperSense worker completes its first USB packet. USB detach returns to the dashboard and neutralizes controller input while keeping Wi-Fi connected.

Mobile requests USB access while the app is in the foreground. After a denial, **Grant USB access** retries on demand. **Enable OTG** opens the Vivo OTG settings page when no controller is detected. Return to Mobile after turning OTG on. Controller detection and setup resume without another pairing. Missing hardware leaves OTG state unknown.

The Vivo S7e Android 10 firmware on the test device exposes the `android.settings.OTG_SETTINGS` Settings activity. No supported ordinary-app OTG toggle was found. `MANAGE_USB` is signature/privileged on that firmware. The app uses the Android per-device USB permission prompt and does not request privileged permissions. The OTG settings page opened successfully via ADB without changing its toggle. The updated USB prompt, physical detach/reattach, and HyperSense playback await a docked Kishi test.

The Mobile host suites and all 137 Windows tests passed. The readiness fixtures checked the five conditions independently, denied permission without auto-reprompting, detach, and USB reuse without inheriting an earlier initialization. The signed APK is `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.2.5.apk`, relative to the workspace. The 2.2.4 Android APK remains available as a separate build.

## Pairing and connection

1. Open both apps on the same local network. Windows starts a discovery and TLS listener automatically.
2. Tap **Connect** in Mobile and select your PC. Type the six-digit PIN from the phone into the Windows pairing request and select **Pair**.
3. Check that HapticBridge on your PC says **PIN matched**, then tap **Confirm match** on Mobile. The pinned session starts automatically. Mobile opens the companion screen once Windows reports that VIIPER is ready.

For later sessions, select the PC marked **Saved**. A matching certificate fingerprint identifies the same PC at a new local IP. If discovery is filtered, select **Advanced** on the PC picker for manual IP or pairing-file recovery. Saved trust survives transient failures. A new Windows certificate requires explicit pairing.

On Windows, **Wireless haptics → Paired devices** lists and revokes phone credentials. Revocation disconnects an active session owned by the revoked credential. Existing 2.2.3 pairings and legacy files share a single compatibility credential and must be revoked together. Mobile can forget a host in connection settings. Windows only creates the virtual device after authentication. Select the existing-input or standalone test modes in **Wireless haptics** when using those workflows.

## Pairing security

The PIN is a short authentication string derived from fresh random nonces and the first TLS connection’s certificate fingerprint. The phone commits to its nonce before Windows supplies its challenge. The named request also binds the displayed phone label to the comparison. Windows allows one submission per request, with a two-minute lifetime and a five-second interval between network-initiated requests. Approval is local. The Mobile confirmation is required because a fake first-use TLS server can claim success. Confirm only after seeing the match in HapticBridge on the actual PC. Six digits provide a probabilistic comparison, so unexpected requests should be rejected.

Each new phone receives a separate 256-bit token over TLS. Windows persists token hashes under the current user. Mobile saves credentials in Android Keystore-backed AES-GCM after the authenticated connection succeeds. Discovery advertisements are unauthenticated address hints. The receiver verifies the pinned certificate before sending its saved token. The Windows certificate and legacy compatibility credential retain their existing storage.

## 2.2.4 verification

All 137 Windows tests and the Mobile host suites passed. Cross-language fixtures exercised automatic pairing requests, wrong and expired PIN attempts, cancellation, transcript tampering, pinned reconnect, and concurrent controller, touch, motion, haptic and audio traffic. The Windows fixture also verified stored phone revocation and active-session termination. The Mobile discovery fixture selected a saved identity at a changed IP. The archived Horizon swing and scan produced byte-identical USB waveform packets to Mobile 2.0.8.

The Windows pairing dialog was rendered with a simulated request. Android screenshots, migration on the Vivo, discovery and reconnect across an actual Wi-Fi address change, and hardware playback remain pending.

## Build and setup

The Windows build is `.cache/hb-2.2.4/windows/HapticBridge.exe` and the signed Android APK is `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.2.4.apk`, relative to the workspace. The Windows build requires the .NET 10 Desktop Runtime and the existing VIIPER/USB-IP setup. The original Windows 2.2.3 build and Mobile APK remain at their versioned locations.

Once Windows reports a ready virtual DualSense over the pinned connection, Mobile opens the landscape touchpad. Physical Kishi state, two touch contacts, PS, Create, Options, touchpad click, and phone motion share one VIIPER report. A separate click control is always visible. Settings can enable tap-to-click and an on-screen Options button. The motion settings use Android sensor timestamps, landscape remapping, the existing raw input convention of 16 gyro counts per degree per second and 8192 accelerometer counts per g, and an optional gyroscope zero at rest. Real axis direction and game recognition still need testing. The companion screen gives up input when it loses Android window focus. For Apollo or Artemis, choose the existing Windows input mode and forward controller input through the remote-play client.

Game audio is opt-in at Windows listener start and in Mobile settings. Windows captures the default physical playback endpoint in 48 kHz stereo PCM or float. Windows and Android maintain separate bounded listening queues. Playback volume controls the Android AudioTrack. Haptics remain on the dedicated DualSense lanes. Unsupported endpoint formats appear as a listening error and the haptic path continues.

## Protocol

The existing paired TLS connection carries HB05 in standalone mode. Mobile 2.2.0 also accepts HB03 and HB04 from earlier Windows builds. Use Mobile 2.2.0 with the new Windows standalone mode. The original PCM record size and haptic layout are retained. HB05 adds server record `-2` for virtual controller readiness and record `-3` for stereo listening PCM. The controller snapshot extends the HB04 20-byte record to 42 bytes. Bytes 18 and 19 encode virtual PS and touchpad click and physical controller availability. Each of the next two 5-byte slots holds two unsigned 16-bit coordinates and an active bit plus a 7-bit contact ID. The final 12 bytes are signed 16-bit gyro and accelerometer axes. Multibyte input fields are big-endian. The Windows reader rejects invalid coordinates, duplicate contacts and malformed reports, and neutralizes input on interruption.

Phase 5 retains the established peak of 8,500 PCM codes and rolling RMS ceiling of 6,000. New grip trims only attenuate the bounded signal. The local diagnostic offers a short pulse and a low-amplitude sweep per grip. Replay and packet comparisons use the existing `tools/Trace-WirelessWave.ps1`.

## Artifacts

Paths relative to the workspace root. Keep the Windows executables with their published dependencies.

| Candidate | Windows | Mobile |
| --- | --- | --- |
| Pre-hardware audit 2.2.1 | `.cache/hb-2.2.1/windows/HapticBridge.exe` | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.2.1.apk` |
| Integrated 2.2.0 | `.cache/hb-2.2.0/windows/HapticBridge.exe` | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.2.0.apk` |
| Phase 3 `8c278c7` | `.cache/hb-fidelity-208/windows/HapticBridge.exe` | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.0.8.apk` |
| Phase 4 `5832782` | `.cache/hb-phase4/windows/HapticBridge.exe` | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.1.0.apk` |
| USB diagnostic `146871f` | Phase 4 build | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.1.1.apk` |
| Phase 1 rollback | | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-phase1-verified.apk` |

## Verification

The Windows Release publish succeeded and all 129 Windows tests passed with local loopback enabled. The Mobile host suites passed and the APK signature verified on API 29. The cross-language TLS test sent physical and virtual input, two contacts, signed motion axes, synthetic game audio, and haptics on one paired connection. Host fixtures checked actual VIIPER report bytes, interruption recovery, malformed reports, and motion scaling. The saved Horizon swing and scan produced USB packet files identical to 2.0.8. No Android emulator or requested mockup files were available. The UI uses the supplied repository logo and the written layout. Installation, visual comparison, saved pairing across real listener restarts, actual WASAPI and AudioTrack timing, and physical testing remain pending.

The 2.2.1 audit corrected premature listening-audio flushes, stale virtual input after a disconnect or detach, and pairing retries after an interrupted handshake. It also made the notification reuse the Mobile activity, guarded service shutdown and USB detach, and prevented a failed discovery broadcast from aborting the scan on other interfaces. A bad token now has an explicit rejection response from the updated Windows listener. An older listener may close without a response, which Mobile treats as retryable.

The 2.2.1 Windows suite passed all 129 tests, including the cross-language TLS fixture. Mobile host tests covered audio drain timing, expired touch gestures, handshake outcomes and independent grip trims. The audited replay produced byte-identical USB packet files to 2.0.8 for swing and scan. The Windows build is framework-dependent and requires .NET 10 Desktop Runtime and the existing VIIPER/USB-IP setup.

## Consolidated physical verification

1. **Phase 3 fidelity.** Pair the preserved 2.0.8 build with its Windows build. Play standalone left and right cues. Compare the Horizon Forbidden West swing, right-stick scan, and subtle and sustained effects with 1.x. Assess strength, shape, and perceived latency.
2. **Standalone input and recovery.** Install the 2.2.1 APK, connect the Kishi, and pair with the matching Windows build. Leave Apollo, Artemis, and Cortex closed. Check discovery, pairing, one virtual DualSense, physical inputs, detach and reattach, then interrupt Wi-Fi with an input held. Verify neutral recovery and reconnection.
3. **Touch and motion.** In a DualSense-compatible game, test contacts, swipes, two fingers, the separate click, and virtual buttons during physical input and haptics. Check axes, both landscape orientations, gyro zero, and responsiveness.
4. **Interface.** Test automatic dashboard-to-controller transition, battery percentage, system/light/dark options, accent themes, black and dim views, settings persistence, back/disconnect, and touch targets.
5. **Audio and compatibility.** Enable game audio at both ends. Test phone speakers and headphones, quality and perceived latency, independent volume and haptic strength, disable and re-enable audio, and listener restart. Compare haptics with 2.0.8. Try the existing controller relay with Apollo and Artemis and verify a single virtual controller and continued haptics.
