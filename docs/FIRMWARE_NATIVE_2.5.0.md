# Firmware Native in 2.5.0

The finite renderer preserves the Alpha 3.5 transfer function, including exact 4 kHz stereo PCM16 at unity, native-rate bypass, centered 12/48 kHz anti-alias conversion, and PCM16 rounding and saturation. Alpha 3.5 gameplay cues are unchanged. Native output has no automatic peak, RMS, sustained-bias or clip-wide gain conditioning. [Firmware and transport evidence](PROFILE_E_ALPHA34.md) · [Cue and baseline measurements](DIAGNOSTICS_CUES_ALPHA35.md)

## Wireless parity

Windows transports independent 48 kHz signed stereo PCM16 in 5 ms records over the existing authenticated TCP/TLS session. Listening audio uses separate records. Mobile decodes those words and uses the same 181-tap 1.5 kHz FIR coefficients as the local 48 kHz path. The continuous stereo ring waits for 90 future input samples (1.875 ms) to center each output sample on the same source timeline. Start and valid end boundaries use endpoint extension. Short missing records inject silence through the FIR. Long gaps discard buffered history and restart the filter. Stale frames are discarded and unavailable output becomes silence. When the queue dries, the FIR tail is finished before silence because Windows' idle marker can arrive later.

Local and wireless use the same rounding and signed saturation after explicit strength gain. Wireless optionally applies grip trims in addition to strength. Both use the full-range FE/79 encoder, twelve stereo pairs per 3 ms slot, identical start and stop silence framing, and the same firmware configuration and initialization. They request the sampled media-volume percentage and selected sensitivity or the fixed 66/33 comparison settings. The existing native firmware still owns waveform rendering and hardware regulation.

The foreground service always instantiates the native renderer when a wireless attempt begins. Reconnect rebuilds the queue and reapplies the same settings. The Alpha 3.1 desktop decodes only A–C identifiers in trace metadata. Mobile uses its unspecified slot to avoid a false legacy label. Mobile shows the actual renderer.

## Simulated USB payload comparison

The host test fed the production payload decoder signed 48 kHz stereo in Windows-sized records and drove the production live packet writer with a virtual clock. It compared complete frames including checksums with the same input through finite E at unity. Live priming silence was accounted for separately. Both paths write final silence on Stop. Matching packets have identical waveform shape, stereo mapping, RMS and spectrum. There were zero mismatching waveform packets and zero dropped output pairs.

| Source | Equal waveform packets | USB peak L/R | Whole-clip RMS L/R |
| --- | ---: | ---: | ---: |
| Archived Horizon scan | 2,667 | 31,224 / 31,224 | 1,557 / 1,554 |
| Archived Horizon isolated swing | 2,667 | 32,233 / 32,684 | 2,549 / 2,617 |
| Left grip | 160 | 28,761 / 0 | 6,133 / 0 |
| Right grip | 160 | 0 / 28,761 | 0 / 6,133 |
| Stereo | 327 | 27,621 / 28,851 | 4,081 / 4,910 |
| Swing | 240 | 26,275 / 29,399 | 4,666 / 5,424 |
| Scan | 467 | 16,018 / 13,120 | 2,368 / 2,294 |
| Pulse | 147 | 24,171 / 25,799 | 3,464 / 3,863 |

The cue rows supplied the same 48 kHz mapping to each renderer. The published local cues are still authored at 12 kHz. Passing the mapped 48 kHz input through its 181-tap FIR yields a small expected difference against rendering the original 12 kHz cue using its 45-tap FIR. The largest measured absolute peak change was 74 PCM codes on Stereo right. Asymmetric signed rail fixtures matched at 100%, 75%, 50%, 25% and 0%. The archived finite Profile E output digests match the prior Profile E processing. Physical wireless actuator behavior remains pending.
