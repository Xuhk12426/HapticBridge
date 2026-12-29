# Blind stereo speech overlap diagnostic

**Reject as a general teacher.** A fixed pan difference made eight additional
events recoverable without losing any V2 passes in that condition. One
reflection erased the advantage. The same-pan and isolated regressions,
low suppression and failed learnability gates rule out proceeding to music.

The upstream hypothesis comes from Pham and Cardoso, *Blind separation
of instantaneous mixtures of nonstationary sources* (IEEE TSP, 2001).
With two independent source images whose activity changes over time,
a stereo mixture can reveal the mixing directions. This offline implementation
whitens both channels, jointly diagonalizes normalized 20 ms block covariances
in closed form and projects both signed sources back to their original
channels. A 48-hidden-unit speech network trained from scratch on spectral
and periodicity statistics resolves the permutation. It receives neither
pan angles nor clean stems. A rank-one clip offers no second direction.
There the network keeps or rejects the whole clip. All inputs including
speech-only controls are processed independently. No renderer gain,
downstream tuning or paired information is used for extraction.

## Fixed evaluation

FSD50K individual CC0 or CC BY recordings, metadata, license, mirror
revision, attribution and hashes are in [the manifest](evidence/pan/manifest.jsonl.gz).
The training set contains 96 previously audited recordings per role,
93 uploaders. Excluded every uploader and ID from the earlier FSD50K
acquisitions and both speech holdouts from the new official eval selection.
Two more clips matched prior corpus hashes, fingerprints or sketches and
were quarantined. The remaining 62 recordings have 62 distinct uploaders.
No prior audio vectors were available for exhaustive near-duplicate checks.
The frozen panel draws 24 pairs from 48 of those new uploaders with
matched bandwidth tiers. No pretrained model. Do not use this exposed
panel for further checkpoint selection.

Each pair uses the same effect, speech, timing and gain across controlled
variants, with the speech peak placed inside the event window. The effect
is at −4 or −12 dB relative to speech over the 0.8 s scoring window.
Half the pairs share a 250–2500 Hz bandpass. The 2.4 s offline context,
constant equal-power panning of mono recordings and artificial reflection
are diagnostic conditions, not native stereo gameplay. Both sources are
on the same half of the stereo image. The angles parameterize mixing gains,
not physical azimuth. Reflection adds a −12 dB delayed copy of speech
at the mirrored pan after 12 ms, then renormalizes total speech power.

[Measured results](evidence/pan/diagnosis.json.gz) use unchanged NeuralLab
semantic-reference, semantic-observe, semantic-render with the observed
mixture bound, and final_mixture_eval.assess. Each cell gives strict
retention /24 and quiet strict /12. Rows reuse the same 24 effects.

| Condition | V2 | Bounded clean | Spatial | Control reduction vs V2 |
|---|---|---|---|---|
| Isolated | 24, 12 | 24, 12 | 20, 9 | silent input |
| Coincident | 5, 1 | 20, 8 | 1, 0 | 4.16 dB |
| 24° offset | 5, 1 | 20, 8 | 13, 5 | 3.48 dB |
| Offset with reflection | 3, 0 | 20, 8 | 2, 0 | 1.57 dB |

The clean speech controls are exactly silent. On the offset condition,
relaxed retention rose from 14 to 16, below the existing learnability
gate. Median relative two-grip level/rise field error against bounded
clean was 2.83% (3.17% quiet), rising to 139.85% with reflection.
The estimator returned two components for 0/24 dry speech-only controls
and 24/24 reflected speech-only controls. Spatial rank alone cannot count
source identities. The specific unresolved acoustic problem is distinguishing
a delayed copy of speech from a second source. Coincident cases also
lack a separable stereo direction. No Windows or hardware validation.

## Replay and checkpoint

Repository root, Linux Python 3.12.14, CPU Torch 2.7.1, numpy 2.5.5,
scipy 1.18.1, soundfile 0.14.0 and .NET SDK 10.0.405. DATA is a dedicated
directory outside Git. PANEL must be fresh when freezing. The first command
after build can resume interrupted acquisitions with verified files.
Set HB_DOTNET if the runtime is outside PATH.

```sh
export OPENBLAS_NUM_THREADS=1
dotnet build tests/NeuralLab -c Release -m:1
python neural/teacher_pan_sources.py DATA
python neural/teacher_pan.py fit DATA assignment.json
python neural/teacher_pan.py freeze DATA PANEL
python neural/teacher_pan.py score PANEL assignment.json
python -m unittest discover -s neural -p 'teacher_pan_test.py' -v
```

The private checkpoint HapticBridge-spatial-assignment.json can replace
assignment.json and skip fit. SHA-256
`0c478925ff7c32591bf3bc5e02bde34d6f9650d05edb334bb95a87c859175f7c`.
Fit used 768 views and a fixed final 160-update checkpoint. The score
command requires the recorded checkpoint and panel hashes. Use the saved
weights if local floating point differences change the fit digest.
Expected spatial tactile PCM SHA-256
`b01efb4c94f7574217999b4ac266796bf44d6baa309d2f9d560de3838f75e792`.
The script stores per-case output in PANEL/diagnosis.json. Stop here for
independent review. No production qualification, student or release.
