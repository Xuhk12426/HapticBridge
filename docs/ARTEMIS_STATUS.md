# Integrated Artemis development status

**Work in Progress — Implemented, Not Yet Verified in Live Gameplay**

Status as of December 4, 2026, based on the private 2.5.0-artemis.1 candidate and its reported validation. This is a development update, not a public binary release.

## Available today

- [HapticBridge 2.5.0](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0) is the latest stable public release, with standalone wireless DualSense input and Firmware Native direct stereo haptics. Its Windows counterpart is Alpha 3.1.
- [HapticBridge 1.4.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v1.4.2) remains available for the established external Apollo/Artemis/Razer Cortex workflow.
- The combined Artemis candidate is private; it is not included in the stable 2.5.0 APK.

## Integrated architecture in development

| Responsibility | Component |
| --- | --- |
| Video and ordinary listening audio | Artemis / Apollo |
| Physical controller input | HapticBridge Mobile |
| Virtual DualSense | VIIPER |
| Game-authored haptic audio capture | HapticBridge Windows |
| Direct stereo haptic playback | Firmware Native |

The private candidate advertises zero gamepads to Apollo during integrated sessions and suppresses Artemis gamepad reports, controller arrivals, USB driver binding and conventional rumble. This is intended to avoid competing DS4/Xbox 360 emulation without changing Apollo's global settings. Launch requires an authenticated host association, confirmed VIIPER ownership and active haptic capture; failure blocks launch without falling back to Apollo emulation. Session termination neutralizes input and releases ownership.

The candidate also selects the native or legacy route automatically, retains an established legacy configuration, and sends bounded event-driven Android controller status to Windows. Phone connection, physical controller detection, input readiness, virtual controller ownership and HyperSense readiness are distinct states. First-time setup of an unconfigured legacy host is not yet fully automated.

## Verification

| Item | Evidence / status |
| --- | --- |
| Manual host entry, PIN pairing and library browsing | Emulator-tested with isolated Apollo |
| Exclusive controller route | Automated fixture: one injected press to one sink, simulated USB Firmware Native PCM, neutral input and lease release |
| Automatic mode selection and controller metadata | Automated fixtures, including attach/detach, older-peer compatibility, failed acquisition and rapid reconnect |
| Windows/JVM and Mobile host tests | Private candidate reports 157 passing Windows/JVM tests and nine passing Mobile host suites |
| Invalid gameplay launch | API 29 emulator verified rejection without ownership |
| Successful gameplay launch and simultaneous video, audio, input and haptics | Not yet demonstrated in the reported integrated tests |
| Physical Windows gamepad count, one response per Kishi input, latency and USB cadence under streaming load | Pending hardware verification |
| Stable Firmware Native local playback | Physically verified on Alpha 3.5 with Vivo S7e and Kishi V2 Pro at 100%; stable local/wireless waveform parity tested with simulated USB |

## Remaining work

- Exercise the positive launch path and shared lifecycle under streaming load; validate cleanup, interruption recovery and reconnection.
- Finish any outstanding dashboard return navigation, motion input while Artemis has focus, and controller-entry preparation UX.
- Verify combined APK package/signing and upgrade compatibility; complete applicable corresponding-source, dependency licensing, attribution and build instructions before public distribution.
- Physically test integrated gameplay and confirm that the intended VIIPER device is the only session-created gamepad.

The private implementation is not a compatibility guarantee or a downloadable release. Additional controllers and Android models require separate qualification. The existing standalone Firmware Native renderer and published stable assets remain unchanged.

For the original release snapshot, see [Artemis status at v2.5.0](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/ARTEMIS_WIP.md). For the stable release, see [setup and troubleshooting](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/RELEASE_2.5.0.md), [compatibility](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/COMPATIBILITY_2.5.0.md) and [Firmware Native parity evidence](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/FIRMWARE_NATIVE_2.5.0.md).
