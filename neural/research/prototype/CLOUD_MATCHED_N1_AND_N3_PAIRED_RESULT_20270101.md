# Matched N1 result, paired N3 data and research continuation

2027-01-01 16:53 Pacific. Exact execution source commit 1ca7a7b81df6579874c59eff73821c207b5fcf8a. **No POC GO or production authorization.**

## N1 paired source-transfer experiment

Both arms: same original parent Adam920 SHA d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9; 200 attempted and verified updates, identical data, sample receipts and configuration except arm, 200 speech + 200 retained draws (160 FX/40 music), 46 speech and 168 retained groups, 201.85 scored seconds. Candidate adds one conditional residual supervision term with prospectively fixed .24372989425005892 coefficient, calibrated on 12 exact training examples, independently verified base objective/gradient parity. Evaluation is the fixed isolated 186-example development panel, not representative mixed-source qualification.

| Actual renderer metric | Original parent | Matched control | Candidate |
|---|---:|---:|---:|
| Physical strict retention | 1602/2713 | 42/2713 | 39/2713 |
| Quiet retention | 522/1196 | 13/1196 | 12/1196 |
| Onsets | 204/271 | 117/271 | 127/271 |
| Pooled speech digital attenuation dB | .246 | 14.75 | 14.20 |
| Acoustic speech median attenuation dB | — | 11.03 | 9.71 |
| Unwanted speech blocks | — | 1364 | 1375 |
| Retained music strict | — | 9/550 | 13/550 |
| Retained music quiet | — | 2/171 | 2/171 |
| Invalid PCM | — | 0 | 0 |

Candidate retained-music attenuation 24.15dB vs control 27.65dB, both undesirable. Independent reviewer: paired leakage-group FX macro strict delta −.183pp (4 improved/5 worsened/35 ties; bootstrap 95% [−.705,+.230]pp); quiet −.030pp (2/2/36, CI [−.264,+.173]pp); onset +4.20pp [1.08,7.66], still substantially below parent; 7/8 speech groups lose suppression. Both fail the unchanged joint gates. No claim that isolated dev directly validates mixed conditional mechanism. Stop this specific objective and preserve checkpoints, do not repeat same-panel calibration or architecture tuning. Continue materially distinct source diversity and prospective learning research.

Evaluated checkpoint SHA control 83ef6693550f398bccba04ad46c7f06558370a8b25f1c35be42b6d79829775c5; candidate aae4595e25e98001bca20068ced1f7b2c8003928c74e6f184edba14bc8984400. Candidate result SHA c53f3e3280ecb6b18f67bfc0d2b961ce8045f724b0e312c71a848f6e61f9fb20 and metrics SHA1116ae2a8cbb0b2d1540f50bd751ebd120160cd1bca2bd2b9189eafa3bd6583b. Full optimizer, raw source and exact per-example private evidence are not committed.

## N3 actual paired evidence

- All 123 Sound2Hap clips acquired and verified, 111 train + 12 reserved eval. Prospective 17-source/17-category probe: 13 valid native conversion without arbitrary clipping/amplification, 4378 threshold-active and 52 quiet active hops. Fine-only route 104/104 byte-identical; independent reviewer located unsupported bands. Bounded route-aware correction 104/104 nonidentity, 14 meet the prior strict preservation guard; 9/40 preference pairs small proxy-margin gains, **zero wrong pair ordering corrected**. This disqualifies that clip-aggregate distance objective, not relative human preference modeling or the dataset itself. Distinguish native waveform/candidate and actual controller domain, ratings variance, per-source relative ordering.
- SENS3 six fixed distinct sliding materials/participants complete, 423.369+304.321+694.625+534.430+390.560+489.384 s (~47.3 minutes); 36 fixed 5s scored windows plus causal context all valid, 12,802 quiet input 5ms hops, zero baseline active. This is a native baseline observation, not evidence that all physical response is irrelevant or that N3 must preserve baseline silence. Sensor calibration, contact/speed validity, alignment uncertainty and actual tactile relevance require explicit separate analysis.
- New CC BY 4.0 Dortmund ADL Place Plate: official [dataset](https://zenodo.org/records/7937591), [paper](https://www.mdpi.com/2306-5729/9/12/144). Publisher MD5 verified 85,317,441B; 370 underlying trials shared across five sensor locations, nine participants. Fixed six training trials, three subjects and 30 synchronized sensor captures: all native PCM valid, all observe/render identity; 15 captures with activity across five of six trials, 109 threshold-active and 108 quiet active hops; duration disagreement −.932 to +.941ms, still not proof of exact clock alignment. Coarse active-trial median 250ms relative acceleration-envelope Spearman raw audio .521 → existing renderer .707; stable positive delta in five trials across ±100ms sensitivity. Baseline already captures useful physical information; controller/human tactile improvement unqualified. Close-door and walk extensions legitimate physical categories; no held-out waveform decode. CC BY lineage separate from NC.
- Maintainer clarification at 16:53: do not equate baseline activation with dataset usefulness or forbid independently justified new physical activation. Do not boost arbitrary recordings or change thresholds. Auxiliary learning needs zero, identity, analytic and simple learned baselines, active/quiet/inactive and absolute-intensity supervision, and ultimate independent paired scratch-vs-pretraining comparison. Sound2Hap preferences, SENS3 response and XCapture force excitation are complementary, not interchangeable. Fresh initially unanchored independent scientific review before choosing actual paired learning. No production, no laptop, no model activation.

## Reproduction

Exact recovery runner sources are archived in [cloud_recovery_20270101](../cloud_recovery_20270101/); copy the scripts into the matching private recovery paths when reproducing the pinned source environment, not production build inputs. Earlier root-level runner files correspond to `paired-recovery/`; subfolders preserve their original workspace-relative names. Private source plans, licenses, author-level grouping and archive hashes must be restored and validated before execution. The scripts intentionally fail closed when fingerprints or dataset preconditions differ. Source versions remain exact Git blobs; no private source data, model weights, test labels or release artifacts are included. Prior [acoustic and paired acquisition audit](n3_cross_source/NC_ACQUISITION_AND_ACOUSTIC_AUDIT_20270101.md) remains applicable.
