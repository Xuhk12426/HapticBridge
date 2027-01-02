# Jan 1 cloud checkpoint — N3 actual data and acoustic baseline audit

**Research only; no POC GO.** Original causal architecture, representative DnR gate, actual renderer and production requirements unchanged. No NC media or weights committed. No production training, activation, laptop execution or release.

## Actual acquisitions

- Sound2Hap fixed 99-source train expansion complete: 495 files, 75,360,780 original bytes, 396 candidate-rating pairs and 792 individual ratings. Including original 24 sources: 123 clips, 111 train / 6 validation / 6 test. Validation/test remain sealed. Source/uploader split and publisher file hashes are retained in private receipts. Agreement on top-ranked candidate occurred on only 37/99 expanded sources; ratings are preferences over algorithm-generated vibrations, not calibrated waveform targets. NC lineage remains segregated.
- SENS3 complete tapping acquisition: 50 materials, 100 participant sessions, 300 raw members, publisher member CRC and retained SHA verification. Training restoration verified 240 files across 80 sessions, 760,938,596 bytes. Validation/test remain sealed. Clock audit of 18 fixed training sessions: audio header 48 kHz vs nominal sensor 10 kHz; common timing model median residual 5.16 ms, max 91.1 ms; only 4/16 repeat sessions had all three associations within 5 ms. No precise tactile alignment claim.
- First prospective sliding session Material32 Participant1: 423.369 s native mono 44.1 kHz PCM16, 4,240,000 nine-channel sensor rows, 25,272 position rows; three official selected ZIP members passed CRC/size and private SHA. Independent reviewer observed distinct clocks (nominal sensor 424 s vs actual audio 423.369 s), IR reacquisition/speed discontinuity, ambiguous absolute acceleration conversion. The publisher identifies first three acceleration channels and next six force/torque. Next coarse texture study must use valid contact and position/speed masks, sensitivity to timing uncertainty, independent material groups; no precise target waveform or spatial claim from mono. Fixed remaining five sources only, no videos.
- Actual unchanged renderer on 18 fixed native training tap sessions: observe/render identity byte-exact for all; 19,233 5-ms blocks, only 9 active blocks across one session and 9/13,122 quiet native blocks active. No normalization or threshold change. Taps are not sufficient direct evidence of reachable enhancement.

## Acoustic-only N3 representation experiment

Exact 250-row plan (commercial-compatible source corpus, separate from NC lineage), 239 valid native observations (11 out-of-PCM-range rejected rather than clipped); 189 training originals / 181 independent groups, 50 internal-monitor originals / 49 groups. 378 actual optimizer updates, same fixed schedule, original runtime gain head remains zero/identity. Checkpoint and trunk-only state private. Continuous/irregular streaming parity and prefix causality preserved; post-fit max differences 1.73e-16 and 1.67e-16 respectively.

| Monitor macro | Untrained | TCN probe | Linear | Zero (independent) |
|---|---:|---:|---:|---:|
| Current descriptor MAE | .163680 | .004999 | .005457 | .003134 |
| Causal history MAE | .195860 | .005604 | .005564 | .003658 |
| Quiet current MAE | .166189 | .002631 | .002992 | .000466 |
| Quiet history MAE | .199388 | .002794 | .002529 | .000714 |

Independent adversarial reviewer calculated the zero baseline directly from exact monitor records using NumPy (no model training). It wins all four reported MAE comparisons; TCN also loses both RMSE and all separate side-level errors against trained linear. Low-magnitude dominance and directly computable current/past targets invalidate any useful learned-representation claim. Preserve checkpoint solely as research provenance; no transfer promotion and no repeat same-panel optimizer tuning. A future warranted experiment must include explicit zero/analytic baselines, active-only relative metrics and independent tactile supervision.

## N1 matched corrective study

200-update ordinary control recovered exactly after cloud reset at update175, completed and evaluated using original renderer: strict physical 42/2713, quiet 13/1196, pooled speech digital attenuation 14.75 dB, acoustic median 11.03 dB, zero invalid PCM; no gate GO. Matched conditional-source-transfer arm is actively running from original parent, same exposures/calibration and budget. Do not interpret isolated control failure as architecture failure or advance curriculum. Candidate outcome not yet known.

Sources: [Sound2Hap](https://huggingface.co/datasets/yinanli1215/Sound2Hap), [SENS3 surfaces and channel descriptions](https://www.sens3.net/surfaces), [recording setup](https://www.sens3.net/recording-setups), [existing noncommercial lineage](NONCOMMERCIAL_RESEARCH_LINEAGE.md), [acoustic protocol](N3_UNPAIRED_DESCRIPTOR_PROTOCOL.md). Private reproducibility archives retain exact source hashes, raw acquisition receipts, optimizer checkpoint, environment and renderer identity. 
