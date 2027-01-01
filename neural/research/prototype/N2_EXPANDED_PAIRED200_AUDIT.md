# N2 expanded Phase-1 paired update-200 audit

**Status: failed independent clean-residual/isolated physical retention.**
Read-only analysis of the exact original expanded N2 checkpoint and its stored
baseline/final evaluations. No audio decode, model inference or training was
performed for this analysis. Identical reference energy, supported-block,
quiet-block and onset denominators were verified on all 106 effects and 22
music frozen development rows. No new labels or thresholds were introduced.

- Evaluated local +200 checkpoint SHA-256:
  `1a3ee0c0c99964ad4f01789c24e006d2452166865f677799aa0c335670a55590`
- Exact frozen dev-plan SHA-256:
  `ab11429c964102aff504f081de86b61d2be44e6305bce66b3729fc57db460f5a`
- Original N2 Adam200 ancestor SHA-256:
  `5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e`
- Original five ordered data indexes match the first five hashes in
  [NATURAL_LEVEL_EXPOSURE_AUDIT.md](NATURAL_LEVEL_EXPOSURE_AUDIT.md).
  This experiment had not used the newer train-only 9.12-hour extensions.

## Actual paired quality

| Measure | Original baseline | Local +200 |
|---|---:|---:|
| Effects strict retention | 1,089 / 2,713 | 57 / 2,713 |
| Quiet effects retention | 688 / 1,196 | 53 / 1,196 |
| Effects onset retention | 218 / 271 | 127 / 271 |
| Music pooled digital suppression | 24.25 dB | 39.27 dB |
| Positive music-family median suppression | 0.106 dB | 10.13 dB |
| Effects normalized waveform error median | 0.000476 | 0.15062 |
| Music normalized waveform error median | 0.97052 | 0.17168 |
| Equal-role mean normalized waveform error | 0.48455 | 0.25100 |
| Effects median digital candidate/reference energy, 82 supported scenes | 0.97969 | 0.17780 |
| Formerly supported effect examples with zero candidate output | 0 | 5 |

The equal-role acoustic mean improves while physical quality collapses;
therefore optimizing that mean is not sufficient checkpoint selection.
Effects waveform error worsened on 92/106 examples; strict blocks improved
on none and regressed on 57. Seven effects improved waveform error but lost
strict renderer retention. All 22 music examples improved waveform error.
There were no invalid PCM outputs. Music suppression is still inadequate
under family-median and independent-support gates (only 10 positive nuisance
components in the small panel). Pooled suppression cannot substitute.

### Paired effects by actual scored RMS (dBFS)

| Stratum | Examples | Strict baseline -> +200 | Quiet baseline -> +200 |
|---|---:|---:|---:|
| < -45 | 61 | 236 -> 35 / 297 | 218 -> 35 / 274 |
| -45 to < -35 | 30 | 614 -> 20 / 1,204 | 412 -> 18 / 800 |
| -35 to < -25 | 10 | 205 -> 2 / 741 | 55 -> 0 / 119 |
| -25 to < -15 | 5 | 34 -> 0 / 471 | 3 -> 0 / 3 |

Strict retention also regressed across **all three** measured gain terciles
(-24 to -16, -16 to -8, -8 to 0 dB): 319→29/555, 417→17/1,114,
353→11/1,044. The loudest effects stratum's median waveform error improved
0.818→0.436 yet all useful strict haptic output was lost. All development
effects were FSD/Freesound; six FMA music examples had waveform error median
0.508→0.092 and 16 historical LOC examples 0.991→0.296. Those are scoped
corpus results, not representative music or official DnR qualification.

## Actual training exposure and failure interpretation

| Role | Draws | Original recording keys / independent components | Native scored RMS median | Post-gain scored RMS median | Actual gain median |
|---|---:|---:|---:|---:|---:|
| Effects | 200 | 200 / 200 | -35.69 dBFS | -49.30 dBFS | -12.39 dB |
| Music | 200 | 33 / 12 | -19.63 dBFS | -32.34 dBFS | -12.72 dB |

Effects: 149 FSD/Freesound, 51 Oculus Audio Pack draws. Music: 100 FMA,
17 historical LOC, 17 original generated music, 66 creator-dedicated Commons
draws. Music and effects have the same unchanged uniform gain policy, but
natural source/placement differences produce a ~17 dB median scored-level
gap and much higher music repeat exposure. Actual post-gain effects counts
by <-45/-45..-35/-35..-25/-25..-15/>=-15 dBFS: 113/45/29/13/0;
music 21/62/72/42/3. Activity support median was 55.35% effects and 70.81%
music; quiet/sparse legitimate effects must remain in the curriculum.
Aggregate spectral and waveform training loss improved through step 150 and
rose in 151-200. Median PCM penalty was zero throughout, zero updates clipped.

N2 was isolated and independently received clean music/effects (no N1 output).
N1 residual or teacher errors cannot explain this particular failure. The
isolated clean-relative present/absent objective is symmetric in role
normalization; there is no evidence of a direct explicit global music-favoring
loss coefficient. Sampling repetition, natural-level/occupancy confounds and
an acoustic-vs-tactile objective tradeoff are supported hypotheses, not a
proven hidden classifier mechanism. Quiet renderer boundaries amplify some
acoustic errors but cannot explain the large general acoustic regression or
loss across all level bins.

## Next experiment and checkpoint selection

1. Finish the active original +400 checkpoint without changing its run. Preserve
   the exact pre-expanded N2 Adam200 ancestor, original baseline metrics, +200
   and +400. Compare on the same frozen panel. If +400 substantially restores
   physical/quiet/onset fidelity while retaining nuisance improvement, it can
   be a follow-up research parent; otherwise do not extend a collapsed +200/
   +400 model simply because its aggregate loss or pooled suppression improved.
   Use the exact original pre-expanded model/Adam state as a rollback research
   branch, preserving its already measured baseline. Any runner used for that
   branch must independently verify exact lineage; do not fabricate a positive
   evaluated parent or bypass the existing continuation contract.
2. The expanded mixed deck corrects recording exposure, **not yet the level
   confound**: neither effects nor music indexes contain whole-record RMS/peak.
   A bounded train-only level/occupancy census is justified before adding a
   new level deck. After active inference/training finishes, use one low-priority
   CPU worker; benchmark decoding representative exact local recordings from
   each corpus, then stream the 954 effect and 69 music training rows (about
   6.02 indexed hours), verifying source bytes and geometry. For each declared
   exclusive interval record RMS, peak, and 5 ms activity/energy summaries,
   plus PCM integrity. Use bounded chunks and no cached full-bank float arrays.
   Estimate native candidate crop RMS and scored occupancy under the existing
   variable-duration generator, validating estimated boundary geometry against
   exact decoded crops. No development labels or additional external audio.
3. If the measured native crop distributions show adequate common level
   support, retain the ordinary expanded mixed deck and avoid a needless extra
   sampler. If substantial imbalance persists, preregister one matched-budget
   experiment: ordinary mixed deck vs symmetric **native** level/relative-
   activity strata built on common train-only support, maintaining an
   unstratified exposure arm for natural tails, quiet/transient effects and
   family coverage. Candidate/source windows are decided before independent
   role-agnostic gain draws; no artificial amplification, absolute quiet gate,
   renderer threshold change or learned label shortcut. Validate real
   post-gain levels and actual source counts at 200/400 updates, with any later
   continuation justified by learning/evaluation trends rather than a fixed
   tiny budget.
4. Evaluate and select at **checkpoint level**, not individual optimizer steps.
   Original full acceptance requires at least 90% pooled and family-macro
   physical/quiet retention, 15 dB nuisance suppression including independent
   family median, timing/direction, no unsupported/invalid outputs and sufficient
   independent support. For a research continuation (not acceptance) compare
   Pareto tradeoffs against the measured baseline; prioritize joint physical/
   quiet recovery and suppression with onsets/direction intact. Do not select
   based on aggregate acoustic mean or pooled attenuation alone. If no
   checkpoint supports meaningful simultaneous improvement, retain all results
   and diagnose measured error before choosing another hypothesis; do not
   advance to overlapping/cascade or representative POC qualification.
