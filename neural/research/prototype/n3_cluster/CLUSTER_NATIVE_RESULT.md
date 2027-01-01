# Cluster Haptic Texture Dataset: bounded native-level digital reachability

**Disposition: scoped NO-GO for the tested cleaned texture inputs as current
native N3 supervision.** Not an architecture or dataset-wide impossibility
claim. No N3 fitting, challenge acquisition, gain adjustment, controller
calibration or spatial qualification was performed.

## Source and experiment

[Primary article](https://doi.org/10.1038/s41597-026-06760-z),
[dataset record](https://doi.org/10.6084/m9.figshare.29438288),
[author-linked HF distribution](https://huggingface.co/datasets/tamago117/cluster-haptic-texture-dataset)
advertises Apache-2.0 for the dataset, distinct from the article license.
Pinned publisher revision b7c2fb70ed2d68219389478660f35c2cd49c69fb.
25 actual per-trial original FLAC/Parquet files (2,263,792 bytes) acquired
and verified against publisher file sizes and SHA-256. Four broadly
different development materials (wood, HDPE, stainless steel, nylon)
on the same controlled sliding-contact rig, not four independent
physical mechanisms. First lower condition and four higher conditions
predeclared before examining higher-condition waveforms. Challenge
materials remain unacquired. Sensor timestamp cohorts confirm samples
without large gaps but not true cross-modal sample alignment. Accel
timestamps observed at approximately 8.58–8.67 kHz despite nominal 6 kHz;
force rows share sensor timestamps, not evidence of 6 kHz force
sensor bandwidth. The article describes 80 Hz force acquisition.
Movement from position/force is a nominal common envelope, not
guaranteed continuous contact or 5 ms audio-to-acceleration alignment.

The noise-cancelled mono, raw main mic, and machine reference are three
separate diagnostic inputs, not stereo cues. Each independently duplicated
to both renderer channels. Fixed rational 44.1→48 kHz polyphase resample,
no gain or normalization, reject overflow, truncate only incomplete final
5 ms hop. FIR zero-padding is part of resampling, not extra renderer
hops. Exact versioned renderer and same-source continuous bridge,
actual Core TPA verified in all three command types; all 15 reference
and continuous-observe/identity-render PCM sequences byte-identical.

Source and receipt:
- [Exact executed source](cluster_native_feasibility.py), SHA256
  e1016311e36f3c5c60c35913464126a24058d7dda486ad4b81adff215fca37ed.
- [Sanitized actual result](CLUSTER_NATIVE_ACTUAL_SANITIZED.json), SHA256
  8afd37539deae3092e04df8c5540a18ed3ab85fc119de58b6d484d1bb61cdab8.
- Full private receipt SHA256
  0b89ef26ce7da0bc70d72bc20abbdd68aa032dc6bbd9d918ef6b86ce2f22b0c5;
  source archive SHA256
  58cb602b9c21a5975b096b6175ed99a7dd30e1677349b161626eb6a7b66f5a26.
  Both privately preserved, not in Git. For reproducibility, copy the
  exact script into the authorized source directory alongside the pinned
  metadata/payload, supplying only the five development trials and the
  restored exact SDK/Core/reference/bridge paths; execute normal Python,
  not `-O`, and preserve the failure-closed checks.

## Actual digital output

| Input | Active / 2,442 hops | Nominal movement active / 2,144 | Nominal quiet active / quiet hops | Max output LSB |
|---|---:|---:|---:|---:|
| Official cleaned mono | 1 | 0 | 0/726 | 1 |
| Raw main mic | 113 | 92 | 88/2,130 | 50 |
| Raw machine reference | 13 | 13 | 13/2,139 | 36 |

All three streams contain nonzero observer evidence on all hops. The
cleaned route's one single-LSB hop is outside nominal movement, on
high-condition wood. Raw main nominal activation occurs only on stainless
steel (53) and nylon (39); machine reference activates stainless steel
(13). Do not subtract 13 from 53 or infer the remainder is physical:
reference microphone may include structure/friction leakage, source
separation and aligned haptic outcome are not verified. Publisher noise
cancellation may remove relevant low-band texture. Raw main levels
(roughly .0032–.0075 RMS) are much larger than cleaned (.000164–.000488)
without proving a valid target or a justified gain. The original
renderer was not modified.

An independent reviewer reaggregated the exact private receipt and
confirmed each count and scope. This stops the fixed native Cluster
diagnostic and avoids more identical policy experiments. Relative
texture/contact-vibration association may remain supplemental after
a distinct, independently justified hypothesis. Do not rebrand
acceleration, force or laboratory contact as calibrated controller
response, preference, or true spatial haptics. Production N3 and all
original acceptance gates remain unchanged.
