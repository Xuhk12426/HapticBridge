# Phase 4 independent input

Windows Wireless haptics has three modes. Standalone plays grip tests, existing controller input streams haptics from an already running virtual DualSense, and **Use Mobile for controller input** owns one virtual DualSense with input from the phone. Close any existing relay or disconnect an existing virtual DualSense before starting independent mode. If using Artemis and Apollo for video and ordinary audio, disable controller forwarding for that stream before connecting. Check Windows game controllers for a single gamepad.

Mobile collects Kishi VID/PID-matched Android gamepad events in its focused activity. It uses Android HID dispatch and the existing HyperSense USB interfaces. The wireless service can keep playing haptics when the activity loses focus. Focus loss sends a neutral input state. Independent foreground input works through Mobile's activity. Independent input while Artemis owns focus requires a separate supported input mechanism. Background HID and HyperSense coexistence on the Vivo and Kishi remains a physical test.

The existing certificate pin and pairing secret authenticate the single TLS connection. The host responds with HB04 for independent mode and HB03 for existing modes. Windows-to-Mobile PCM stays in its original framing. Mobile-to-Windows HB04 records are 20 bytes:

| Bytes | Content |
| --- | --- |
| 0–3 | Big-endian sequence, starting at zero |
| 4–7 | Big-endian elapsed milliseconds |
| 8–9 | Controller available flag and D-pad position, with 8 neutral |
| 10–11 | Big-endian standard button mask, with the low nibble reserved |
| 12–17 | Four unsigned stick axes, then two unsigned triggers |
| 18–19 | Reserved zeroes |

The report sender preserves button and D-pad transitions, coalesces queued analog updates with identical digital state, and sends the full current state every 50 ms when idle. A congested input queue expires or closes the connection. Windows validates reports and releases inputs on detach, invalid data, disconnect, or 350 ms without a complete report. Phone reconnects reuse the same virtual device while the listener is running. The Windows legacy relay and the new bridge use the same local VIIPER ownership guard. Mobile USB reconnects can retain the authenticated network session. Motion, touchpad, adaptive triggers, and special Kishi buttons are outside the input mapping.

## Local builds

Paths are relative to the Windows workspace. Keep Windows executable dependencies together.

| Version | Windows | Mobile |
| --- | --- | --- |
| Phase 4 | `.cache/hb-phase4/windows/HapticBridge.exe` | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.1.0.apk` |
| Phase 3 at `8c278c7` | `.cache/hb-fidelity-208/windows/HapticBridge.exe` | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-2.0.8.apk` |
| Phase 1 rollback | | `.cache/hapticbridge-2x/mobile/build/hapticbridge-mobile-phase1-verified.apk` |

Run `tools/Test-WirelessInterop.ps1` with the JDK compiler and .NET SDK to run the desktop Java fixture against the Windows TLS server. The fixture checks short controller transitions and plays simultaneous PCM through the production HyperSense packet encoder into a simulated sink. The separate VIIPER fixture checks the generated reports and neutralization without removing the virtual device. The existing `tools/Trace-WirelessWave.ps1` replays archived PCM. The current bench and gameplay checks require the Vivo and Kishi.

All 128 Windows tests passed with local loopback enabled. That run covered both Phase 3 and Phase 4 authentication, disconnection and reconnection. The Mobile host tests passed, including controller scaling and queue overflow with a deliberately blocked writer. The Windows Release build and the signed Android 10 APK built successfully. Replaying the saved swing and scan generated USB packet files with the same SHA-256 as the corresponding 2.0.8 files. The replay measured zero lost or discarded pairs in either ideal schedule. APK installation, physical gamepad enumeration and live USB playback remain pending.

## Physical checklist

1. **Phase 3 fidelity.** Use the preserved builds. Pair, check standalone left and right grips, then compare the Horizon Forbidden West swing, right-stick scan, and subtle or sustained effects with the existing 1.x setup. Compare strength, feel, and latency.
2. **Phase 4 input.** Install 2.1.0, dock the Kishi, close Apollo and Artemis, and keep Mobile in focus. On Windows clear **Standalone test**, enable **Use Mobile for controller input**, start, and import the new pairing file. Verify one virtual DualSense. Exercise buttons, diagonals, stick extremes and center, trigger sweeps, and simultaneous inputs. Hold an input during Kishi detach and then during a network interruption. Check that Windows returns to neutral and input resumes after reconnect.
3. **Combined operation.** With Mobile focused, verify simultaneous control and native haptics in gameplay and compare haptic fidelity with 2.0.8. Try Artemis with controller forwarding disabled. Confirm no double input, check haptics when Artemis gains focus, and verify that independent input pauses and returns to neutral during the focus change. Switch back to Mobile and verify input resumes. Stop and reconnect from each side.

## Direct USB diagnostic build

Mobile 2.1.1 adds a local USB input probe. The Phase 0 capture verified three dedicated input endpoints on interfaces 0–2 and haptic output on interfaces 3–4. The advertised HID descriptor lengths alone cannot identify the gamepad report layout. The earlier descriptor requests failed on every interface. Android requires exclusive interface ownership for direct endpoint reads, so the Vivo still needs a test with haptics active.

1. Install `mobile/build/hapticbridge-mobile-2.1.1.apk`, dock the Kishi, and grant USB access. Pair with the preserved Windows Phase 4 build in **Standalone test** mode.
2. Under **USB input diagnostic**, select interface 0 and tap **Capture USB input**. Switch to Artemis within five seconds. During the ten-second capture, hold neutral briefly, press and release A, then move the left stick and pull a trigger. Trigger a standalone haptic cue from Windows while the capture runs and note whether you feel it.
3. Return to Mobile and export the transcript before probing the next interface. Use a distinct filename for each interface. Repeat on interfaces 1 and 2 as needed. A useful transcript contains a full report descriptor or raw report changes correlated with the controls.
4. If the regular claim reports that the interface is busy, the optional driver detachment setting retries an exclusive claim using the Android USB Host API. Use it only for the selected interface during this diagnostic. Android gamepad input may disappear during the capture. Verify that normal input returns afterwards. If it does not, reattach the Kishi.

The probe records the claim result, descriptor response, raw input changes and wireless status. It never claims the haptic interfaces. The signed 2.1.0 APK and its Windows build remain available from checkpoint `5832782`. Mobile host tests passed for 2.1.1, including the descriptor and raw-byte transcript tests. Hardware capture, driver recovery and concurrent HyperSense playback are pending.
