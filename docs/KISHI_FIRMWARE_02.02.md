# Kishi V2 Pro firmware 02.02.00.00

Read-only analysis of the official Razer Bianca T1 update image for the RZ06-0458. The Android Cortex production resolver selects this manifest for Kishi V2 Tier 1 HID, which reports USB VID/PID 1532:0717. The tested Vivo controller's installed firmware is unverified. Its historical USB descriptor revision 1.01 is a descriptor field. [Razer update manifest](https://mobileapp-assets.razerzone.com/BiancaFw/T1/firmware_update_v3.json) · [Firmware Intel HEX](https://mobileapp-assets.razerzone.com/BiancaFw/T1/02.02.00.00/firmwareHex.hex)

| Item | SHA-256 |
| --- | --- |
| Update manifest from the investigation | `401f57b611aec046d5a9a02e7ad1f7176c55e899988e8d08375580b0182ee7e0` |
| Official HEX | `e1d440a03cef8668aa465f900a95bba5666e32c5a9a47acbeeebd3b7487a3619` |
| Decoded flash image, 93,184 bytes | `39c7ffc164f4e1bc5596ded5d53830b88da4dec7a572bfe936f1a8f21459bdb3` |

Obtain the Intel HEX from Razer. Run `python tools/FirmwareModel/compare.py PATH_TO_HEX` to verify the original and decoded hashes, Intel HEX record checksums and selected data literals. With Capstone 5 installed, append `--disassemble` for short anchored Thumb disassembly windows. Use decoded flash address = file offset + 0x8000. Disassemble known entry points and follow branches, since linear output also interprets data as instructions. The full temporary evidence was recovered into the maintainer's ignored firmware cache. Neither the image nor the full disassembly belongs in release assets.

| Evidence in the official image | Interpretation |
| --- | --- |
| Reset vector `0x8215`; `MSR MSPLIM` at `0x8218`; Thumb and float instructions; Flexcomm register bases and NXP SDK paths | Armv8-M Mainline with FPU, consistent with NXP Cortex-M33. Exact MCU SKU unconfirmed. |
| `0x118E6` arms endpoint 3 for 64 bytes; `0x1B74C` checks FE/79 and payload length; `0x15DD0`, `0x15DE6` signed halfword loads; literals at `0x15E80`, `0x15E78` | Interleaved left/right PCM16 at byte 10. Each channel is normalized by 1/32768 and scaled by 0.95. |
| `0x15CA8` hands independent channel states to the `0x12E98` five-term biquad; mode selects coefficient sets at `0x1D66C`, `0x1D680`; default initialization selects the wider set | Host and firmware filter stages compound. The firmware biquad alone does not substitute for anti-aliasing before host decimation. |
| `0x156A0` 128-value window and FFT handoff; `0x13634` spectral magnitudes; `0x13764` maximum/index; `0x1601A` signed transient analysis; `0x15F04` renderer | Firmware analyzes the waveform and renders an 80-value envelope. The spectral branch writes 60 full, 10 half and 10 negative-quarter values. Window scheduling, the exact spectral gate and the nonlinear envelope height transfer are incompletely reconstructed. |
| `0x15B14–0x15B34` compares a signed truncated value to 61, selects 0.75 after 15 consecutive qualifying blocks; `0x15B46–0x15B54` selects 0.125 on a separate spectral-state condition at `0x16398` | Conditional attenuation applies before command saturation. The spectral branch can replace the sustained multiplier. The confirmed control structure supplies no general actuator exposure limit. |
| `0x15B84–0x15B94` clamps signed actuator commands to −127…+127; `0x162DE`, `0x162F0` write register 2 on separate I²C buses, address 0x5A | Independent grip RTP paths. Command saturation bounds the digital request. Actual coil current and acceleration were unmeasured. |
| `0x14700` tests a calibration result; `0x147DA` initializes driver registers; `0x1BEC4` fallback includes 0x4C/0x89 for each grip's rated-voltage / overdrive clamp registers | TI DRV2604/DRV2605-family compatible register map is likely. Exact part, per-unit configuration and actuator thermal/current limits remain unknown. [TI DRV2605L datasheet](https://www.ti.com/lit/ds/symlink/drv2605l.pdf) |
| `0x18394–0x183A4` accepts a nonzero selector then enters shared setter `0x15E88`; separate master command `0x1783C` indexes `0x1D784` | Both sensitivity report selectors write the same gain, last write wins. Percentage division applies to sensitivity. The master control uses a nonlinear table and its full relationship to output remains unverified. |

The reviewed PCM path did not identify a rolling waveform RMS limit. The literal 6000 at `0x9430` feeds a clock delay. The square root at `0x13664` computes complex magnitudes. Other controls may exist, including driver-level protection. The 8,500 peak and 6,000 rolling RMS limits are HapticBridge development guardrails. Their choice does not establish a Razer requirement or a safe replacement threshold.

## Offline comparison and qualification

Use `tools/Trace-WirelessWave.ps1` on each archived 48 kHz WAV with `CortexRate`, `CortexConfig`, `CortexNoPeak`, `CortexNoRms`, `CortexNoLimits` and `Transparent4k`. Pass `--compare REPLAY_PREFIX CORTEX_4K_ESTIMATE_WAV` to the model for each archive. The reference stock reconstruction follows the existing Cortex input research. The independent scaling row uses explicit 1.15× left and 0.95× right with PCM16 saturation as a PeaSyo-inspired example. Those multipliers are study settings. Cortex sends its captured raw 4 kHz PCM through a separate path from the Interhaptics encoder. PeaSyo routes stereo and uses host scaling and saturation. Neither establishes actuator qualification for this application. [Cortex reconstruction and alignment](CORTEX_INPUT_AMPLITUDE.md)

The proxy reproduces the normalization, the wider biquad recurrence, stereo independence, known envelope section ratios, the output threshold/count structure, sensitivity factor and digital saturation. It uses a Hann window and estimated spectral and transient heights with a 20 ms analysis step. The two spectral scenarios separate the known attenuation multiplier from the unverified decision rule. Compare output as relative, estimated command exposure only. Timing, actual selection thresholds, nonlinear master intensity, driver current and mechanics remain outside the model. The script verifies output-stage limit vectors and emits active-effect RMS, peaks, 100 ms RMS, saturation duration and waveform and 10 ms envelope similarity.

| Archived cue, right grip | USB PCM peak | Estimated active-effect RTP RMS | Estimated max 100 ms RTP RMS |
| --- | ---: | ---: | ---: |
| Scan B/C | 8,500 | 5.61 | 8.05 |
| Scan peak bypass, sustained guard retained | 15,979 | 7.72 | 12.73 |
| Scan RMS bypass, peak retained | 8,500 | 5.61 | 8.05 |
| Scan both bypassed | 30,515 | 10.03 | 18.14 |
| Scan D / stock Cortex estimate / independent scale | 31,138 / 18,103 / 29,581 | 10.17 / 5.48 / 9.62 | 18.52 / 9.50 / 17.40 |
| Swing B/C | 8,500 | 8.12 | 9.42 |
| Swing peak bypass, sustained guard retained | 24,422 | 11.76 | 17.51 |
| Swing RMS bypass, peak retained | 8,500 | 8.89 | 10.14 |
| Swing both bypassed | 32,768 | 20.78 | 27.09 |
| Swing D / stock Cortex estimate / independent scale | 32,064 / 17,907 / 30,461 | 21.08 / 10.16 / 20.00 | 27.72 / 12.46 / 26.12 |

At matched sensitivity 66, no command reached ±127 in these two proxy comparisons. The unconditioned swing approached transparent output digitally and exceeded the stock proxy's sustained command exposure. Peak conditioning caused more reduction than RMS in these examples. Removing upstream anti-aliasing or increasing playable ceilings would require separate evidence. The capture history includes a router session. Native USB, mechanical and thermal behavior require matched physical stock and candidate playback at identical firmware intensity and recorded settings. Alpha 3 uses the existing bounded output paths. B/C's live conditioning and unrestricted D's offline status are preserved.
