# Integrated Artemis development status

## 2.5.2 — current release

[HapticBridge 2.5.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.2) is the latest recommended regular release. It corrects Android application branding and the display name sent for new Apollo pairings, without changing the experimental streaming architecture or haptic processing. Clean installation, upgrade and Apollo pairing were verified on an Android 10 emulator. Physical integrated gameplay, ARM runtime, direct hotspot operation, actuator latency and recovery remain unverified. Physical USB permission, controller and gameplay verification on 2.5.2 remain pending. Automatic host discovery and Sunshine pairing were not included in the 2.5.2 emulator checks. See [current release notes](RELEASE_2.5.2.md), [2.5.1 release notes](RELEASE_2.5.1.md) and [compatibility](COMPATIBILITY_2.5.1.md).

## 2.5.3 development candidate — unpublished

The public recommended release remains 2.5.2. On branch codex/hapticbridge-2.5.3, automatic host association is implemented over the authenticated HapticBridge controller stream and uses the existing signed HBAP1 association format. The normal Artemis workflow still requires Apollo PIN pairing, VIIPER ownership, USB readiness and haptic capture. The manual Diagnostics import remains an advanced recovery path.

The 165 Windows/protocol tests and Mobile build/JVM suite passed again after the 2.5.3 version bump. All four signed ABI APKs report version 2.5.3/code 63, preserve the 2.5.2 Android signer and native-library hashes, and pass the branding check. The final signed x86_64 Artemis APK installed and launched on API 29; an in-place upgrade from 2.5.2/code 62 to 2.5.3/code 63 passed. The earlier portrait/landscape dashboard runs used code 62 artifacts. No Apollo test host or physical Android/Kishi was available; automatic association through a real Apollo session and integrated physical gameplay remain pending. See the [candidate release notes](RELEASE_2.5.3_CANDIDATE.md), [development checkpoint](DEVELOPMENT_CHECKPOINT_2.5.3.md) and [Sensa HD research](SENSA_HD_RESEARCH_2.5.3.md).


HapticBridge 2.x native haptics currently target HyperSense-compatible Razer Kishi controllers, with physical local-playback and 2.5.1 in-game verification limited to the Kishi V2 Pro. Newer Razer Sensa HD controllers, including the Kishi Ultra, V3 Pro and V3 Pro XL, may not work properly or may produce no haptic output because their communication protocols and firmware processing may differ. Sensa HD compatibility has not been established. See the [model-specific research report](SENSA_HD_RESEARCH_2.5.3.md). Users may experiment where existing hardware checks permit; controller input support is separate from native haptic compatibility.

## Historical 2.5.1-pre.1 experimental release

Artemis remains **Work in Progress**. The OpenSSL 4.0.2 candidate passed integrated emulator gameplay with isolated forwarding and simulated controller and USB hardware. The Windows hotspot picker now refreshes as adapters appear. 2.5.0 remains available for rollback. See the [prerelease downloads](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.1-pre.1), [corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/HapticBridge-2.5.1-pre.1-Corresponding-Source.zip) and [experimental compatibility matrix](COMPATIBILITY_2.5.1_PRE1.md).

**Work in Progress — Integrated Gameplay Emulator-Tested; Physical Verification Pending**

The sections below record the Artemis.2 development checkpoint and its reported validation as of December 4, 2026.

## Releases available today

- [HapticBridge 2.5.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.2) is the latest recommended release, with corrected branding, standalone wireless input, V2 Pro-tuned native haptics and experimental integrated streaming.
- [HapticBridge 2.5.1](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.1) is the previous stable release.
- [HapticBridge 2.5.0](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.0) is the previous standalone release and rollback option.
- [HapticBridge 1.4.2](https://github.com/Xuhk12426/HapticBridge/releases/tag/v1.4.2) remains available for the established external Apollo/Artemis/Razer Cortex workflow.
- [HapticBridge 2.5.1-pre.1](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.1-pre.1) is the earlier experimental integrated streaming release.

## Integrated architecture in development

| Responsibility | Component |
| --- | --- |
| Video and ordinary listening audio | Artemis / Apollo |
| Physical controller input | HapticBridge Mobile |
| Virtual DualSense | VIIPER |
| Game-authored haptic audio capture | HapticBridge Windows |
| Direct stereo haptic playback | Firmware Native |

The integrated design advertises zero gamepads to Apollo during integrated sessions and suppresses Artemis gamepad reports, controller arrivals, USB driver binding and conventional rumble. This is intended to avoid competing DS4/Xbox 360 emulation without changing Apollo's global settings. Launch requires an authenticated host association, confirmed VIIPER ownership and active haptic capture; failure blocks launch without falling back to Apollo emulation. Session termination neutralizes input and releases ownership.

The candidate also selects the native or legacy route automatically, retains an established legacy configuration, and sends bounded event-driven Android controller status to Windows. Phone connection, physical controller detection, input readiness, virtual controller ownership and HyperSense readiness are distinct states. First-time Legacy/Cortex setup instructions are provided; an established legacy route is retained rather than automatically rewriting Apollo's global settings.

## Verification

| Item | Evidence / status |
| --- | --- |
| Manual host entry, PIN pairing and library browsing | Emulator-tested with isolated Apollo |
| Exclusive controller route | Automated fixture: one injected press to one sink, simulated USB Firmware Native PCM, neutral input and lease release |
| Automatic mode selection and controller metadata | Automated fixtures, including attach/detach, older-peer compatibility, failed acquisition and rapid reconnect |
| Windows/JVM and Mobile host tests | Private candidate reports 157 passing Windows/JVM tests and nine passing Mobile host suites |
| Invalid gameplay launch | API 29 emulator verified rejection without ownership |
| Successful integrated gameplay | API 29 emulator completed an Apollo H.264 video session with an active 48 kHz ordinary audio track, simulated VIIPER ownership/capture and USB, and simultaneous stereo Firmware Native writes |
| Motion during focused gameplay | Fixture observed 74 reports containing each of gyro and accelerometer data |
| Teardown | Back delivered neutral input, three USB silence writes and lease release in the fixture; failed launch also released ownership |
| Navigation and controller loading | Emulator checked dashboard return, Android Back and cancellation; explicit Controller selection alone triggers a two-second minimum transition |
| Lab package upgrade | Same-signer API 29 upgrade from code 57 to 58 retained an appearance setting and saved Apollo fixture record |
| Physical Windows gamepad count, one response per Kishi input, latency and USB cadence under streaming load | Pending hardware verification |
| Stable Firmware Native local playback | Physically verified on Alpha 3.5 with Vivo S7e and Kishi V2 Pro at 100%; stable local/wireless waveform parity tested with simulated USB |

## Artemis.2 test conditions and user experience

The direct emulator connection received a truncated encrypted RTSP DESCRIBE response. The successful integrated test used a loopback-only relay to forward the complete response. Neither the relay nor the simulated devices are included in the published APKs. Direct-network gameplay still needs verification. The simulated USB writer averaged approximately 314 writes/second during the sampled playback interval; this is not a physical USB measurement or proof of sustained cadence.

The integrated app forwards Android's calibrated motion sensors during focused Artemis gameplay. Standalone Controller preparation starts only on explicit Controller selection, has a two-second visual minimum, and uses optional stationary residual gyro calibration without extending preparation solely for calibration. Artemis uses its own launch transition. Dashboard return controls are present in the host browser, library, streaming settings and in-game menu. Diagnostics remains available when disconnected.

## Historical pre.1 package and distribution

The public 2.5.1-pre.1 includes a matching Windows x64 companion and signed Android APKs for arm64-v8a, armeabi-v7a, x86 and x86_64. The Android lab package is separate from stable Mobile, with a different signer and independent app data; it is not an in-place upgrade from stable 2.5.0. The lab version code is 58. The stable pair remains the rollback option.

The prepared-source archive records pinned upstream revisions, dependencies, native hashes, notices and build steps. OpenSSL 1.1.1q blocked distribution of the original private build. The experimental release uses upstream Moonlight OpenSSL 4.0.2 (Apache-2.0) and IPP-free OpenCV 4.12.0 for x86 and x86_64. The reported publication audit matched all nine asset digests against verified local files. [SHA-256 checksums](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/SHA256SUMS.txt) · [Corresponding source](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/HapticBridge-2.5.1-pre.1-Corresponding-Source.zip) · [Third-party notices](https://github.com/Xuhk12426/HapticBridge/releases/download/v2.5.1-pre.1/THIRD-PARTY-NOTICES.md). See the [GNU license compatibility reference](https://www.gnu.org/licenses/license-list.html#OpenSSL).

## Follow-up runtime investigation

The earlier capture fixture delivered about 64 frames/s instead of its configured 200 frames/s because of timer scheduling. A high-resolution fixture timer restored approximately 200 frames/s; matched standalone simulated USB windows then delivered 331.8–333.0 writes/s with zero underrun pairs. These were standalone fixture measurements, not physical or sustained integrated streaming measurements. The original gameplay TLS disconnect was not conclusively explained. The replacement OpenSSL candidate subsequently passed integrated emulator gameplay using isolated forwarding, but physical direct-network behavior remains unverified.

## Subsequent physical native-haptic verification

On December 9, 2026, the owner physically verified Firmware Native (Profile E) in Ace Combat 8 and Horizon Forbidden West on a Razer Kishi V2 Pro using 2.5.1. Haptics worked in both games; Ace Combat 8 performance was reported comparable to previous versions. The gameplay transport was not recorded, so these results do not establish controlled wireless or integrated Artemis gameplay verification.

## Remaining work

- Physically verify the 2.5.2 Android USB permission prompt, controller and gameplay; separately validate automatic host discovery and Sunshine pairing.

- Verify direct-network gameplay on physical hardware, without the emulator relay.
- Confirm the intended VIIPER device is the only session-created Windows gamepad, actual Kishi identity and one response per physical input.
- Measure sustained stereo haptics, actuator response, input latency and USB cadence under media load; test USB detach, Wi-Fi loss and recovery.


Additional controllers and Android models require separate qualification. The 2.5.1 Firmware Native renderer remains unchanged from the approved candidate; previous published assets remain available.

For the original release snapshot, see [Artemis status at v2.5.0](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/ARTEMIS_WIP.md). For the stable release, see [setup and troubleshooting](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/RELEASE_2.5.0.md), [compatibility](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/COMPATIBILITY_2.5.0.md) and [Firmware Native parity evidence](https://github.com/Xuhk12426/HapticBridge/blob/v2.5.0/docs/FIRMWARE_NATIVE_2.5.0.md).
