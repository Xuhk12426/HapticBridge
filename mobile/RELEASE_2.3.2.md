# HapticBridge Mobile 2.3.2 configuration comparison

Use Windows 2.2.9 with Mobile 2.3.2. Profile A is the default. B and C are selected in **Settings → Haptics** for the next manual wireless connection. The selection and requested configuration are fixed for that connection and its automatic retries. The following manual connection defaults to A.

## What Cortex actually sends

Analysis used the authenticated Cortex 6.0.3 base and ARM64 split from the 2.3.1 investigation. JADX traced the settings and controller lifecycle. Android DEX disassembly confirmed floating-point division and integer truncation for the Android volume percentage, which was ambiguous in decompiled Java. Capstone and the native Protocol 2.5 command registrations resolved the command class and ID.

| Command | Feature class / ID | Argument bytes | Cortex behavior |
| --- | --- | --- | --- |
| Grip enable | `11 / 01` | `00 <01 left or 02 right> <00 off or 01 on>` | One command per grip. The state restore calls enable and then applies sensitivity. |
| Grip sensitivity | `11 / 02` | `00 <01 left or 02 right> <value>` | Low 33, Medium 66, High 100. Default is Medium in the app preference. The UI writes the selected value to both grips, and the state restore reapplies it. |
| Master volume | `08 / 06` | `00 <volume>` | One controller-wide value, 0–100. Cortex derives it from Android media volume as the truncated percentage of the available stream range. It sends at haptics startup and on media-volume changes. There is no fixed default percentage in Cortex. |

The leading argument selects profile 0 for these setters. The feature route is the Protocol 2.5 HID interface. On the captured `1532:0717` firmware `1.01` descriptor, the route uses interface 3, endpoint zero control transfer `SET_REPORT (21 09 0300 0003)`, feature report ID 0, and 90 bytes. The established feature framing puts the argument count, class and command at offsets 5–7, payload at 8, and XOR over bytes 2–87 at byte 88. Grip sensitivity and master volume are control-plane writes. They are not part of the waveform reports. The static path shows independent grip addressing for sensitivity and global addressing for volume. Firmware persistence, effective gain, and interaction between the two controls are unknown.

HapticBridge and RetroRazer already send `08 / 06 00 21` as their first startup report, so the legacy apps command a master setting of **33**. They do not send the identified two grip sensitivity setters. The remaining five reports in the verified legacy six-report startup are kept in the same order. The Cortex path uses generic descriptor negotiation and an independent raw waveform sender. No Kishi-specific microcontroller sample-rate setter or fixed startup sleep was found on the traced path. This is not a captured full Cortex startup transcript. The initialization order of concurrently scheduled native writes, firmware behavior on prior settings, and whether legacy output actually runs at lower gain require a physical trace. [Phase 0 report layout and descriptor](<../../../research/kishi-v2-pro/PROTOCOL.md>) · [RetroRazer reference](https://github.com/XipleETH/RetroRazer-/blob/60f05d8642f9b6e00885be4612372c649571089f/patches/retroarch-sensa/RRSensa.java)

Profile C changes the first master-volume value if selected, runs the remaining five baseline reports, and sends left and right sensitivity before claiming the waveform interface. The experimental defaults are **Medium and master 33** to isolate sensitivity from the legacy volume. The profile permits only the three supported sensitivities and a master value from 0 to 100. Both commands are issued only during initialization, with requested values and each USB transfer result recorded. A short or failed transfer aborts playback and suppresses automatic retries on the same attachment. A completed write is transport evidence only. HapticBridge preserves its validated silence-on-start and stop sequence, along with its existing enable behavior. It sends no extra Cortex grip enable, firmware, or playback-mode commands. The user strength and grip trims remain PCM attenuators, independent from the configuration experiment.

## PCM and timing results

Cortex's Kishi delegate passes signed 16-bit AudioRecord samples to packet construction in stereo order, without a software multiplier or limiter found in that path. Android's capture processing and the controller's firmware may still condition the signal. The sample-rate inference remains 4,000 stereo pairs per second, 12 pairs per 64-byte frame, 3 ms per full read, or 333⅓ reports/s with continuous reads. Cortex skips all-zero reads and queues synchronous endpoint writes through a dedicated USB handler. Actual firmware clock, buffering, partial reads, and hardware write intervals remain unmeasured. B and C reuse HapticBridge's exact 3,000,000 ns period and age-bounded buffer.

| Profile | Setup | Scan RMS retained | Swing RMS retained |
| --- | --- | ---: | ---: |
| A · Legacy | 12 kHz with legacy setup and limits | 67.8% | 40.8% |
| B · Cortex rate | 4 kHz with legacy setup and limits | 67.9% | 41.1% |
| C · Cortex configuration | 4 kHz with tested feature-report encoding and the same limits | 67.9% | 41.1% |
| D · Transparent offline | 4 kHz without application amplitude limits | 98.7% | 99.0% |

C's waveform packets match B byte for byte by design. A and B each match their 2.3.1 archives byte for byte. All limited profiles peaked at 8,500 PCM codes. B and C replayed 2,667 packets for each eight-second fixture, including four padded tail pairs, with zero underruns or discarded samples. The aligned C-to-D waveform cosine was .935/.935 for scan and .941/.925 for swing. Stereo separation is inherited from B, and the 4 kHz filter response and cadence are covered by the 2.3.1 fixtures. Scan's dominant 80–180 Hz band had normalized RMS .021417 in A, .021494 in C and .034226 in D. Swing's 180–320 Hz band had .029072 in A, .029480 in C and .071069 in D. See [the rate comparison](RELEASE_2.3.1.md) for limiter timing and anti-alias response.

D had zero PCM16 clipping, but its actual 100 ms exposure was much higher than the whole-capture RMS suggests. Scan reached about 31,139 peak codes and 9,949 rolling RMS in both grips. Swing reached about 32,101 peak codes and maximum rolling RMS of **16,210 / 18,839**. Swing spent 175 / 140 ms above the old peak limit. These are computed waveform metrics. Static evidence confirms that Cortex transports the PCM16 numeric range, but does not establish either the firmware's safety response or what these broadband drive levels do at a given configuration. D remains offline. The useful next evidence is a same-device Cortex USB trace at known settings, plus actuator current, temperature and output during comparable short and sustained effects. No new physical amplitude ceiling was invented.

## Hardware A/B

1. Record the real Cortex sensitivity and Android media level. Run the Horizon swing, right-stick scan and brief independent grip cues in 1.x with Cortex.
2. Repeat with A and B, keeping Mobile strength and trims fixed. Record strength, subtle detail, left/right separation, duration and responsiveness.
3. Select C while disconnected. Begin with Medium and master 33 using the same brief effects. Repeat C at the equivalent Cortex master setting if needed, keeping sensitivity constant for the volume trial. Export each run using **Settings → Haptics → Export haptic diagnostics**. Confirm the three intended configuration writes completed and compare the 3 ms USB intervals. Stop on abnormal heating or persistent output. Test A and B before C because the firmware's handling of sensitivity after release or power loss is unknown.
4. Use `Trace-WirelessWave.ps1 -Profile CortexConfig` for the C PCM trace and `-Profile Transparent4k` for D, which includes per-grip rolling exposure. To qualify D for device playback, compare a real Cortex packet and configuration capture against D, then measure actuator current and temperature at matched settings and controlled duty. Mechanical parity remains a hardware result.
