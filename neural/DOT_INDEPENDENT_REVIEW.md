# Independent Dot review — December 29, 2026

**Disposition: reject qualification; no production training or installation approval.** Inspected remote `b3dbbe25ec58f7665c79f1d1d71a7e0826753261` in a separate sparse checkout, and verified HEAD using both git ls-remote and GitHub. The final handoff commit changes only neural/DOT.md and REVIEW.md relative to ca381ed. No change to neural/SPEC.md since 6d54a95 (which was independently compared line-by-line to all 39 sections and the exact later owner clarification; all nonblank lines match). All original requirements and numerical gates remain in force. This is a bounded independent failure review, not section 35 production approval or a completed 39-section verification.

## Independently reproduced checks

Linux CPU Python 3.12.16, NumPy 2.3.5, soundfile 0.14.0, ONNX 1.24.0, ONNX Runtime 1.32.0, PyTorch 2.7.1+cpu. Set OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1. Commands executed at the audited HEAD:

| Command | Result |
|---|---|
| python neural/attainable_test.py | 9 passed |
| python neural/check_attainable.py | Exit 0; derived rows, source cluster and reset evidence consistent |
| python neural/grip_test.py | 7 passed |
| python neural/check_grip.py | Exit 0; rejected grip experiment records consistent |
| python neural/local_test.py Policy.test_device_mismatch -v | 1 passed |
| python neural/data_test.py -v | 7 passed, 1 skipped (vgmstream-cli unavailable) |

24 tests passed and one skipped, plus two evidence consistency commands. No new optimization, model weights, production corpus, Windows execution, or physical hardware testing. Earlier independent audit at 6d54a95 found 29 Python passes, one decoder skip and successful check_replay.py. Avoid repeating unchanged tests solely for counts.

## Independent arithmetic and controls

Recounted committed per-case rows without invoking the project's scoring helper. Of 144 case pairs, 118 eligible, 24 no measurable clean onset (all anti-phase), 2 insufficient overlap. Same-side speech: clean reference 29/29; unfiltered V2 6/29; activity 16/29; attack 19/29; grouped magnitude 23/29; phase 10/29; confidence 15/29; hybrid 23/29. The requirement of at least 90% needs 27/29. The best privileged clean-informed result still fails, and is not a learned estimate. Opposite-side 29/29 for all six clean-informed projections is an artificially easy positive control, not evidence of general separation. Centered hybrid 21/26 compared with magnitude 23/26; center imbalance worsens per ATTAINABLE.md. No credit for excluded anti-phase references or missing music. Prior balanced learned GRU 4/55 quiet detections, 66.89% mean isolated retention, 17.86 dB dialogue attenuation on three measurable references only, 4.50 dB resolvable opposite off-window proxy on one clip. No qualified candidate.

The diagnostic now avoids preceding-stream history contamination using fresh renderers per clip, but this is not continuous playback or an end-to-end runtime, and the current metric matches threshold crossings, not independently annotated physical events. Center, moving and room results are timing-only and can coincide with speech. All six oracle methods rely on privileged clean signal. They do not establish what a causal model can infer. The 12 source effects from one pack and three speech readers are insufficient representative diversity. The original Kenney CC0 archive could not be independently byte-compared to the used pinned mirror, so provenance remains a qualified assumption; OpenSLR's primary LibriSpeech page confirms CC BY 4.0 and 16 kHz read speech. No music ingested. Reproduce public-only pinned acquisitions and source fingerprints before any future fitting; the raw sources and .NET renderer were not independently rerun here. No protected music or local private data downloaded or inspected.

## Remaining gates and next design decision

- Sections 2–9, 16–17, 27–29: investigate a direct, constrained pre-routing tactile representation for per-grip activity/onsets, fine-band spectral residual and uncertain stereo direction, without reconstructing private PCM solely to analyze it again. First establish clean-informed attainable quality through production routing and provider limits with same-band collisions, continuity, static profiles, centered/dropout, realistic speech and eligible sources. Only train a candidate after the representation can meet the fixed gates. Do not infer exact 3D coordinates, invent haptic energy, or alter the listening stream/native authored priority. No runtime design accepted.
- Sections 10–15, 20, 32–33: current data are narrow, no eligible music, no full corpus or real local bank qualification; locked test remains unused. Data/permission revocation and original container checks pass synthetic tests; audit actual source rights and disjoint groups. Local corpus membership checks do not prove duration, coverage or diversity. Keep all resource limits unchanged.
- Sections 18–26: device matching and invalid telemetry cases pass targeted mocks. No actual Windows scheduler/task restart, CUDA/eGPU, thermal/power, disk, resource, operator latency or calibration qualification. Quantized model quality and production supervisor must be qualified locally before any campaign.
- Sections 30–31, 34–39: maintain existing 0556e17 launch/profiling gate, ab30ddc pilot, E/F/G and all application functionality. Full end-to-end Windows/hardware qualification, comprehensive bullet-level audit, and independent launch signoff remain open. No release, stable merge, production signing or training approval. Keep earlier full SPEC, TRACKER, DOT, REVIEW, MEASUREMENT, GRIP and ATTAINABLE records, not only this review.

Next engineering work is a small feasibility test of the direct pre-routing representation; no 48-hour run and no arbitrary retraining of failed heads. Stop automatic additional Codex work to conserve the owner's allowance. Any new continuation must preserve the exact full specification and check the latest remote before editing.
