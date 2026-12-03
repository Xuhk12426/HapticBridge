# Profile E · Firmware-native haptics

This is the Alpha 3.2 rollback record. [Current firmware-native Profile E playback](PROFILE_E_ALPHA34.md)

Profile E is an offline experiment in HapticBridge Mobile 2.5.0 Alpha 3.2. It preserves a native 4 kHz stereo input at full strength. It converts 12 or 48 kHz PCM16 with a centered, unity-gain low-pass FIR and rounds once to signed PCM16 with saturation. E uses the selected linear strength without peak compression, rolling RMS conditioning, DC removal, edge fades, or automatic normalization. The analysis result is separate from the USB playback type. A, B, C and their cancellation and disconnect handling continue to use the existing playback path.

## Compare in Diagnostics

1. Select a built-in cue or import a 4, 12 or 48 kHz stereo PCM16 WAV of up to eight seconds. Choose **E · Firmware-native (offline)** and tap **Compare B/C with E**.
2. If available, import a matching **4 kHz stereo PCM16** stock Cortex recording with the same duration and timeline. Use the same firmware intensity and routing. Run the comparison again. The app checks format and duration. It cannot establish capture provenance or alignment.
3. Use **Export local test report** to save the digital peak and maximum 10 ms, 100 ms, and one-second RMS per grip and the reference comparison. **Play selected** remains disabled on E. Switch to A, B or C for existing physical playback controls.

The displayed gain is the smallest ratio of the reference to E across the measured peaks and maximum windows on either grip, capped at unity. It gives one computational ceiling for the cue. A fixed shared gain avoids time-varying compression and preserves the relationship between channels. This statistic compares maximum window energy and does not establish equivalence at corresponding times, measured actuator exposure, or a hardware safety threshold.

## Archived reference comparison

The earlier stock Cortex reconstruction models the 1.x Android/Artemis route with a corrected stereo downmix. It is an estimate, without a matched 4 kHz USB capture from the same device, verified installed firmware and settings. The table uses the new Profile E implementation at full app strength. It includes both grips when determining the fixed gain estimate. [Cortex reconstruction](CORTEX_INPUT_AMPLITUDE.md) · [Firmware instruction-level findings](KISHI_FIRMWARE_02.02.md)

| Archived cue | B/C right peak | E right peak | Stock estimate right peak | E / stock right 100 ms RMS | Shared fixed gain estimate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Scan | 8,500 | 31,224 | 18,103 | 9,950 / 5,578 | 55.7% |
| Swing | 8,500 | 32,684 | 17,907 | 18,841 / 9,488 | 50.3% |

At the estimated fixed gains, the digital right peaks would still be about 17,392 and 16,440, respectively. A constant gain of that size would avoid the 8,500 block compression seen in B/C while lowering long-duration output for these two cues. Two reconstructed recordings cannot qualify those gains for other effects or sustained playback.

Firmware 02.02.00.00 normalizes PCM16, scales the input by 0.95, filters and renders each grip independently, conditionally attenuates, and saturates signed RTP output. The amplitude ceiling of the resulting digital command cannot establish actuator temperature or sustained current. Physical qualification needs paired stock and test captures using identical source cues, controller, verified firmware, sensitivity and master intensity. Capture both grips and include short transients, sustained patterns and stop/detach. Start with stock or already qualified playback. Compare USB peaks and rolling energy with mechanical response and sustained exposure before enabling E on hardware.
