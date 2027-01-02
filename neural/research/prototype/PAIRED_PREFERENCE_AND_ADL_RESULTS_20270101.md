# Actual paired preference learning and measured ADL comparison

2027-01-01 16:58 Pacific. Research only. No new production acceptance or activation.

## Sound2Hap NC preference model

Exact 111 authorized TRAIN sources (555 source/candidate files independently SHA verified), 81 fit/30 internal-dev source-distinct groups across 17 categories. All four alternatives and two ratings retained; 666 soft pair targets, 289 decisive (200 fit/89 dev); 139 soft ties. Rater order is anonymous; use all cross-rater comparisons and decisive disjoint intervals rather than falsely aligning anonymous rater identities. Independent exhaustive permutation audit and deterministic rerun reproduced trained weights and summary exactly. No official validation/test reads.

| Group-macro dev model | Log loss | Decisive accuracy |
|---|---:|---:|
| Tie | .6931 | 50% |
| Algorithm only | .6449 | 71.37% |
| Candidate + algorithm | .6470 | 67.56% |
| Source-conditioned | .6416 | 67.14% |
| Analytic | .6838 | — |
| Shuffled ratings | .7515 | — |

Source-conditioned fit accuracy 85.32%, drops on new groups. Conditioned vs algorithm logloss gain .00329 (95% CI −.0302,+.0360); accuracy −4.23pp (CI −11.55,+1.96). No defensible source-conditioned advantage; no learned renderer reward. Algorithm ID feature has no equivalent for arbitrary HapticBridge output, so no transfer without independent domain bridge. Retain direct within-source uncertain ordinal supervision only; normalized candidate signals do not define absolute controller intensity. Preserve actual weights privately, no same-panel optimizer sweeps. This fulfills a genuine paired learning diagnostic, not tactile enhancement GO.

## ADL CC BY 4.0 complementary physical response

Official [ADL release](https://zenodo.org/records/7937591), [paper](https://www.mdpi.com/2306-5729/9/12/144). Actual selected archives publisher MD5 and per-member CRC/size/SHA verified: plate 85,317,441B, door 182,401,481B, walk 307,054,238B; combined 1,288 physical trials, 6,440 sensor recordings across 13 participants. Global participant role map 8 train/3 val/2 test. Independent prospective diagnostics 18 train trial groups (90 captures), all native valid and exact renderer observe/render identity. Only data needed for training-type diagnostics decoded, eval sealed. All mono sensor channels have exact L/R equality; not spatial evidence. Sensor durability, cross-correlation alignment, microphone vibration contamination and calibration uncertainties retained.

- Plate: 15/30 captures active, 5/6 trial groups, 109 active hops, 108 quiet active. Active-trial macro median 250ms coarse envelope Spearman raw .521→renderer .707.
- Door: 22/30 captures active, 6/6 trial groups; 632/25093 active, 118/21900 quiet active. Raw .559→renderer .516 at 250ms, negative median paired delta across ±100ms. Actual objective opportunity, not calibrated tactile enhancement.
- Walk: 0/55407 native digital nonzero hops, but raw audio-vibration association .0083/.0061 at 100/250ms and strongest window mismatch medians 1.88/2.0s; no justified direct aligned quiet-footstep supervision on these placements. Exclude this specific mapping because cross-modal evidence is not informative, **not because deterministic renderer is silent**.

Fresh independent scientific review supports separate actual paired scratch response training (ADL clean lineage and SENS3 NC lineage), absolute raw physical response scale, interval-aware coarse targets, fit-only event floors, evidence-supported enhancement of baseline-silent events, no arbitrary boost or altered threshold. Current experiments underway. Sony auxiliary concept should be assessed only via causal masked-history/future latent or measured crossmodal representations compared against scratch, not copying directly computable descriptors. Strong zero, identity, analytic, simple learned, permutation controls, separate active/quiet/inactive and actual renderer evaluations. No new production gate.

## N2 additional legitimate source diversity

Official [Freesound Loop Dataset](https://zenodo.org/records/3967852) [paper](https://arxiv.org/abs/2008.11507). Metadata-only exact root member and annotations first; 9,493 metadata rows, 9,486 actual audio-member IDs, 3,225 CC0-labelled members, 1,931 metadata candidates across 277 uploaders after conservative exclusions. Individual authorization required creator original creation/recording and exact dedication evidence, not CC0 label alone. Six precisely selected original author groups acquired and independently byte/CRC/SHA verified, 180.173855 s / 15,891,802 raw WAV bytes; all mono 44.1k PCM16 conversion (not original native stereo). No sealed examples accessed, no unauthorized unselected audio fetched or production bank promotion. Fifteen further independently sourced originals prospectively selected, acquisition underway. Existing N2 evidence does not justify another optimizer sweep; independent review suggests causal history-based role distinction diagnostic after sufficient new diverse source material, matched short/long/shuffled and source-family held-group controls. Official DnR remains mandatory representative dataset.

All raw recordings, private plans, labels and weights in private archives; exact research runner code and aggregate sanitized receipts only in this commit.
