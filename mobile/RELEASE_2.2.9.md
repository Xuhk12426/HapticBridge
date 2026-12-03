# HapticBridge 2.2.9 local hardware-test candidate

Use the matching Windows and Mobile 2.2.9 builds. The workspace's **Latest Builds** launcher selects 2.2.9, and the separate 2.2.8 folder remains available for rollback.

## Motion and touch

Mobile measures the residual offset of Android's calibrated gyroscope for at least 1.25 seconds. Rotation, acceleration away from 1 g or a changing gravity vector restarts the stationary window. After 3.5 seconds the attempt ends and Mobile continues using available calibration. The gravity vector passes through the existing landscape transform. Dashboard navigation preserves calibration, and **Recalibrate motion sensors** starts another attempt from the connected dashboard.

The phone draws locally captured contacts. Windows prefers HID readback and labels the generated VIIPER report fallback. Each draws a separate bounded trail per contact with an 850 ms fade, a touch-down ripple and a separate clicked border.

## Haptic limits and USB cadence

- The ±8,500-code peak came from Phase 0 short cue experiments. Lab 0.1.4 found detectable output at an 8,500-code peak with rate-matched synthesis, and separately at 12,000 codes with 18 kHz synthesis. Lab 0.1.6 carried 8,500 forward as a conservative cap for imported PCM and added the per-grip 6,000-code RMS ceiling for each 100 ms window. Both entered the Mobile source in commit `1c20dda`. The tests establish perceptibility and software behavior. Rated peak, sustained and thermal limits remain unknown. [Phase 0 protocol](<../../../research/kishi-v2-pro/PROTOCOL.md>) · [Phase 0 measurements](<../../../research/kishi-v2-pro/TEST_RESULTS.md>)
- RetroRazer generates stereo sine or square rumble from channel strengths, with a 240 Hz default, configurable scale, curve and floor, and a 16,000-code default amplitude capped at 32,767 for its tuning input. The code targets 1,500 writes/s for synthesized audio and uses the interface 3 startup sequence and 64-byte interleaved stereo packets on interface 4. Its nominal synthesis rate is 18 kHz. The pinned source does not provide measured firmware cadence or sustained-output ratings. HapticBridge preserves the game's stereo waveform and targets 1,000 packets/s, with 12 stereo pairs per packet. [Pinned RetroRazer source](https://github.com/XipleETH/RetroRazer-/blob/60f05d8642f9b6e00885be4612372c649571089f/patches/retroarch-sensa/RRSensa.java)
- The archived Vivo/Kishi lab run completed 600/600 writes in 599,992 µs and recorded all 599 gaps in the 0.8–1.2 ms interval. That establishes roughly 12,000 delivered stereo pairs/s in that trial. Mobile 2.2.9 logs successful steady-stream write intervals in four buckets, maximum gap, write rate, underruns and dropped pairs. Current live timing and the independent actuator clock require hardware measurement.

## Controlled replay

Values are divided by 32,768. Both archived cues ran through production Windows quantization, Mobile decoding, resampling, limiting, and USB packet encoding. Network samples matched exactly. At 100% the strength stage did not add gain reduction. Default USB PCM matched Mobile 2.0.8 byte for byte.

| Effect | WASAPI peak / RMS | Pre-limit peak / RMS | After peak RMS | Final USB peak / RMS | Captured RMS retained |
| --- | ---: | ---: | ---: | ---: | ---: |
| Scan | 0.955962 / 0.048076 | 0.951416 / 0.047543 | 0.033451 | 0.259399 / 0.032578 | 67.8% |
| Swing | 0.970510 / 0.079647 | 1.102264 / 0.078442 | 0.034732 | 0.259399 / 0.032523 | 40.8% |

Peak gain acts immediately and independently per grip over each 1 ms packet, with no release tail. The sustained stage uses up to 10 ms of lookahead, an 8 ms exponential release and a hard 100 ms rolling budget. Measured relative to samples of at least one PCM code and counting reductions above one code:

| Cue | Peak reduction time L/R | Sustained reduction time L/R | Lowest peak gain L/R | Lowest additional RMS gain L/R | Final shape cosine L/R |
| --- | ---: | ---: | ---: | ---: | ---: |
| Scan | 121 / 120 ms | 76 / 74 ms | 27.3% / 27.3% | 38.9% / 36.8% | .937 / .937 |
| Swing | 258 / 207 ms | 133 / 99 ms | 24.5% / 23.5% | 25.0% / 0% | .946 / .926 |

The longest uninterrupted peak reductions were 14 ms for scan and 126/44 ms for swing. The swing's repeated peaks, with pre-limit crest factor 14.1, drove the largest drop. The longest uninterrupted sustained reductions were about 11 ms for scan and 13 ms for swing. Per-grip gains keep the opposing grip out of the limiter decision. Inter-grip waveform cosine changed from .9998 to .9996 for the nearly identical scan tracks and from .809 to .777 for swing. Existing isolated-channel tests also passed.

The host-only 12,000-peak trial raised final RMS by 9.4% on scan and 4.5% on swing. It reduced the swing's shape cosine from .946/.926 to .893/.840 and extended its longest sustained reduction to 128/109 ms. That tradeoff and the absence of hardware ratings support keeping the current defaults. Ideal and jitter-injected replays completed 8,000 packets per cue with zero underrun or discarded pairs. The injected 3 ms scheduler pause produced a single 4 ms completion gap. This describes the replay clock.

## Hardware checks

1. Start the matching 2.2.9 apps and hold the docked Kishi still to calibrate. Reconnect while moving to test timeout, then recalibrate at rest. Check both landscape orientations. Return from the dashboard and confirm it skips recalibration.
2. Check the two trails, releases and clicked border with two fingers. Detach and reconnect, then verify input, pairing, audio and stop behavior.
3. Test independent grip cues, the same Horizon swing and scan, and subtle sustained effects. Compare 2.2.9 with 2.2.8 and 1.x using the same controller and recorded strength settings. Record USB completion telemetry with `adb logcat -d -s HapticBridgeStream`. For quantitative comparison, record acceleration on each grip at a fixed mount and repeat the safe pulses and sweep. Compare measured frequency, duration, onset and RMS with the generated cue before proposing a different ceiling or cadence.
