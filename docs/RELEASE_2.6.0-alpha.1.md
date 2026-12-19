# HapticBridge 2.6.0 Alpha 1

Alpha 1 adds three Profile F choices in Android **Diagnostics → Controller → Enable experimental Profile F**. On a Kishi V3 Pro in HID mode, check the firmware in Razer Nexus, close Nexus, confirm version 2.0.0.0, then select a renderer. Connect in Diagnostics for local cues or gameplay WAVs. For wireless use, connect Mobile to the Windows companion through the usual authenticated pairing flow. A new attachment requires fresh approval.

| Choice | Host slot | Wire candidate |
| --- | ---: | --- |
| Single-band comparison | 30 ms | Short HID report with duration field 30 |
| Three-band and transients, SDK timing | 10 ms | Padded HID report with duration field 10 |
| Three-band and transients, OpenNOW timing | 10 ms | Padded HID report with duration field 40 |

Each extended mode can encode three simultaneous 30–400 Hz bands and up to two dedicated transients per grip. Both send the transient offsets used by the SDK-derived renderer. The second transient slot and the interpretation of duration and offsets on actual firmware still need capture. Each USB session checks the dedicated descriptor and requires a silence echo before sending effects. A failure stops the session and attempts silence if an effect may be outstanding. Wireless playback drops stale samples after a missed slot.

Fresh-install intensity is 100%. The renderer uses the PCM16 scale and quantizes to the protocol fields without adding attenuation, normalization, compression, equalization, or an RMS limiter. It sends no firmware mode or gain commands. The frequency and amplitude fields follow the documented descriptor and wire bounds. Continuous full-scale drive, current, temperature, acceleration and firmware protection thresholds have yet to be measured.

## Compatibility

| Controller | Alpha haptics |
| --- | --- |
| Kishi V2 Pro (HyperSense) | Profile E remains the preferred path. Its packet and waveform parity fixtures passed. |
| Kishi V3 Pro (Sensa HD) | Profile F is opt-in for HID PID 0724, interface 4 with 64-byte interrupt endpoints 04/84, and operator-confirmed firmware 2.0.0.0. |
| Kishi Ultra (Sensa HD) | Disabled. Independent work reports 0x0E streaming on PID 071a, interface 4, endpoints 05/85. That differs from the V3 Pro pair and the historical interface-3 PCM attempt. [Moonlight Harmony field report](https://github.com/AlkaidLab/moonlight-harmony/issues/181) · [Moonlight V+ R source](https://github.com/peterHPY/moonlight-vplus-r) |
| Kishi V3 Pro XL (Sensa HD) | Disabled. OpenNOW identifies HID PID 0727. Another Windows product claims PCM haptics for the XL, with no published Android wire trace or firmware qualification found. [OpenNOW experiment](https://github.com/OpenCloudGaming/OpenNOW/pull/1125) · [KishiBridge 1.0.5](https://www.axixi.top/products/kishibridge/) |

The historical 4 kHz raw PCM packetizer and phase-continuous 3→4 kHz stereo resampler remain available as host research tools. No qualified device binding exists for raw USB output. Device-specific initialization, stop behavior, grip order, timing and accepted drive range still need corroboration before a separate hardware opt-in can be exposed.

## Verification scope

- Windows and Java interoperability passed 166 tests. Mobile host suites covered Profile E signed rails, exact waveform packets, wireless session behavior and finite and live Profile F playback with a simulated USB writer. The new tests exercised both duration fields, three simultaneous bands from live 48 kHz PCM, dedicated transient encoding, short echo rejection and final silence.
- The Sensa DSP, PCM and metadata fixtures passed. The SHA-pinned vendor SDK oracle reproduced its reference frame. In the Windows JVM runs, render plus encode took 89.7 µs median and 145.3 µs p95 for the 30 ms baseline, and 340.8 µs median and 648.8 µs p95 for the 10 ms three-band workload. These were synthetic workloads with different signal mixes. The slots collect 30 ms and 10 ms of fresh PCM respectively, and the extended renderer uses 40 ms of causal history. These measurements exclude network, USB and actuator latency.
- API 29 emulator smoke passed for standalone Mobile and for the release-signed x86_64 combined APK, including an in-place upgrade from 2.5.3 version code 63 to alpha version code 64. All four released APKs verified against the established signing certificate and the pinned native-library hashes. The Windows ZIP uses the established self-signed HapticBridge certificate. See the accompanying build manifest for package checks and upstream Artemis test results.
- No physical controller measurements were made for Alpha 1. Effective duration, USB round-trip distribution, audible and tactile output, in-game behavior, grip mapping and actuator safety margins require physical testing.

Continue using [2.5.3 stable](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.5.3-rc3) for the established release. See the [Sensa HD handoff](2.6.0-SENSA-HD-HANDOFF.md) for the remaining work.
