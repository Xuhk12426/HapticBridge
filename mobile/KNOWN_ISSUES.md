# Known issues and limits

For current 2.6.2 limitations see [stable known issues](../docs/KNOWN_ISSUES_2.6.2.md). The following Phase 0 notes are historical and do not describe the current UI, live transport or Profile E strength.

## Historical Phase 0 limits

- The compatibility gate covers the verified Kishi V2 Pro USB 1532:0717 profile with descriptor version 1.01 and the expected HyperSense endpoints. Device support beyond the Vivo S7e and this Kishi remains unverified.
- The app accepts one finite 12 kHz signed 16-bit stereo clip of up to eight seconds. WAV input uses ordinary RIFF PCM. The development interface requires selecting a clip again after each playback. Strength is latched per Start.
- The bench tester described vibration as weak at 100% and imperceptible at 50%. Strength percentages scale the conditioned PCM samples. The perceptible range for this rig has yet to be measured.
- Controller events are visible while Mobile has foreground input focus. Backgrounding cancels playback. A lost cable can prevent delivery of stop silence. A remote document provider can delay WAV import, while USB playback and cancellation run on a separate worker.
- Approximately 1,000 packets/s and 12,000 stereo pairs/s are the Phase 0 host delivery figures. The firmware playback clock, exact mechanical latency, frequency response, resonance, long-duration thermal behavior, calibration and throughput above the verified cadence remain deferred.
- Windows capture and live transport remain future work. A live producer requires a ring, time base, underrun handling and cancellation tied to the life of the source.
