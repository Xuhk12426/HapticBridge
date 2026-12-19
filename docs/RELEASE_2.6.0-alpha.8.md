# HapticBridge 2.6.0-alpha.8

Experimental Sensa HD playback follows pitch changes in the current frame and preserves sparse hits on routes without event fields. Fixes G recovery after missed USB deadlines. Profile E and the existing attachment approvals are unchanged. No physical Sensa output, latency, sustained safety or official Android provider support is claimed.

## Reconstruction

SlotModel fits the symmetric four-sample recurrence with a free intercept for DC. Four samples avoid cosine folding below 500 Hz. For each 10 ms block, a second fit on all 40 samples projects onto centered cosine and sine about the midpoint. This recovers phase-independent peak amplitude without assuming that the slot contains whole periods. Require residual energy ≤0.05% of centered energy. The 30 ms dual route additionally requires consistent pitch across thirds (≤18 Hz end difference and ≤4 Hz second difference). Use the middle pitch and area-weight the thirds into four amplitudes. No future frame is needed. The final 30–400 Hz grid and 6-bit levels still lose phase and fine detail.

When confidence fails, the rolling joint fit still sees the current data. Ultra F keeps its energy envelope fallback. On eventless spectral routes sparse hits use four local sine-equivalent energy levels, keeping the fitted pitch or the existing vendor impact code when unavailable. Ultra G used to interpolate away the hit before deleting its event. G now disables extraction there. G wake and render overruns now reset the actual provider. No gain compensation or transport expansion.

## Reproduction and measurements

Run from repo root with Bash, Git and JDK 17. First eight lines are Alpha 7, then the checkout.

```
bash tools/reconstruction.sh
bash tools/reconstruction.sh 9cf1959 held
tools/test-mobile-host.sh /path/to/android-29/android.jar
```

Reconstruction.java drives finite playback and decodes the writer packets at 4 kHz input. Development uses phase seed 42 and 500 Hz/s. The second set varies phase, noise and slope (813, 735 Hz/s), with the same signal families. It was also inspected during development, so independent replication is desirable. Values below use this second set. Frequency is first-band mean absolute error in Hz including onset, ramp is mean absolute amplitude error in codes relative to slot midpoint, hit is maximum encoded level for repeated single-sample 100% / 4% hits. F uses the matching route mode. No actuator simulation.

|Route|Glide before → after|110/310 Hz steps|Ramp|Hits before → after|
|---|---|---|---|---|
|0724 F/G and 0727 G|9.88 → .76|70.09 → .83|1.06 → .40|63/3 unchanged|
|0727 F|9.88 → .76|70.09 → .83|1.06 → .40|10/0 → 28/1|
|071a F|10.95 → .76|97.67 → .83|1.54 → .43|28/1 unchanged|
|071a G|9.88 → .76|70.09 → .83|1.06 → .40|0/0 → 28/1|
|0729 dual F/G|.78 → .71|.87 → .83|1.34 → 1.15|3/0 → 16/1|

Glide first-difference error dropped from 8.65 (Ultra F 9.09) to 1.47 Hz on 10 ms routes and stayed 1.38 on XL Android. Steady error .66 Hz across all new routes. No silent-grip band leakage observed. Broadband peaks stayed unchanged. Both target pitches within 5 Hz on 96.67% of wide pairs but only 21.67% of close pairs on three-band routes, 100% and 50% respectively on dual, zero by construction on Ultra. These rates matched Alpha 7. The looser .2% fit reduced development close-pair recovery from 26.67% to 21.67%. The older offline recurrence correction still helps some mixtures but worsened 56 DC cases. No blanket retuning. Short fits can merge nearby partials and flatten within-slot modulation. History can lag during complex changes. F retains alternate duration and baseline modes plus distinct Ultra broadband envelopes and eventless 0727. G retains its custom selection and 0727 events. Both share the new model. No new game capture was available.

Host suite includes vendor report bytes, E rails and exact cue packets, 504 three-tone carriers, timing, live buffers, cancellation, recovery, sessions and updates. Three-band host render/pack p95 166.5 µs per 10 ms slot in one run. Android scheduling remains unmeasured.

## Independent references

[Ultra](https://doc.wyvrn.com/docs/interhaptics-sdk/haptic-performance/razer-kishi-ultra/) and [DualSense](https://doc.wyvrn.com/docs/interhaptics-sdk/haptic-performance/playstation-dualsense-controller/) sweep and transient plots show different response shapes and decay without sufficient numerical axes for a transfer function. Preserve pitch and avoid synthesizing a resonance boost or extra decay. The [rumblebridge](https://github.com/Mokomis/rumblebridge) V3 resonance near 59 Hz remains a legacy non-tonal heuristic, with no XL calibration inferred. [Composer](https://doc.wyvrn.com/docs/interhaptics-sdk/haptic-composer/audio-to-haptics-settings/) suggests 20–500 Hz for DualSense, wider than the qualified destination. Composer and desktop DevKit were not run. No official WAV conversion comparison is available.

Ran mobile/universal-lab/run.sh with the Alpha 6 pinned ARM64 HAR under unidbg (see Alpha 6 dependency instructions). It logged missing libandroid.so but completed 43 updates and simulated recovery. The same simultaneous .75/100 Hz and .5/300 Hz palm tones as HarProbe give fourth-report amplitude/frequency codes 47/24 and 31/93 (99.92 and 300.94 Hz) on all matched modes. HAR simultaneous clips passed ±.02 and ±2 Hz. Separate fourth active clips read .7492/99.921 and .5085/300.945. HAR consumes HapticBridge-authored effects, so this checks virtual rendering only. One code of rounding difference at half scale is expected. No SDK shipped.
