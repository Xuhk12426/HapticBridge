# H3 – prospectively registered, train-only causal-history information probe

**Status:** implementation and numerical/metadata fixture checks only. No actual
source decoding, fitting, inference or assessment authorized before parent
review of the +800 N1 checkpoint. This is an information-availability diagnostic,
not a separation model, actual renderer evaluation, development gate, curriculum
advancement or original representative DnR qualification. The current trained
N1/N2 checkpoint and active runner are untouched.

1. **Question.** Does real additional past observation (~85 ms, 32 past
   128-sample hops) provide transferable speech/effect discrimination beyond
   the baseline four past hops (~10.7 ms)? The same 512-sample analysis frame
   supplies the existing future support; no additional lookahead.
2. **Sources.** Bind ordered exact active N1 base + additive index SHA-256
   list and active config SHA, using only train-designated media. Conservative
   family/raw closure plus reviewed original recording identity and nested
   parent asset hash determine grouping. Mixed-role closure excluded and
   counted before decode. Select equal up-to-64 groups each role with fixed
   hash order, one original recording and one interval per group. Deterministic
   third of each role's group sequence is probe; remaining two-thirds fit.
   Actual support, failures, source/recording identities and source durations
   remain separately reported. This split is within previously eligible TRAIN,
   not new independent final/official development evidence. No music retrieval.
3. **Draw and frame geometry.** Exact unchanged Phase-1 generator, variable
   .4–.64 s true scene context, .5–1.5 s score, 720 sample tail, attenuation-only
   gains/common mastering. Same role-independent mixture schedule with fixed
   selected source and no replacement on failure. Same 512/128 STFT grid and
   periodic sqrt-Hann, no flush samples. Freeze <=24 active scored-overlap
   frames per source using ID/frame hash, not observations or model results.
   Report older-span actual nonzero source occupancy/silence and placement
   against full active scored frame denominator before matching.
4. **Evidence.** Fixed eleven non-Nyquist spectral energy fractions after
   channel average and square root; no metadata, levels, labels, channel
   differences or explicit missingness in semantic classifier inputs. Primary
   controls: same current, t-1 and t-2 features, short t-3/t-4 vs long t-8/t-32,
   with identical dimensions and absolute differences to current. Secondary
   equal-dimension 4-vs-32 active history mean/std summaries distinguish
   sparse-tap information from temporal averaging (exploratory, no selection).
   Spectral summaries cannot prove the U-Net can learn this information,
   and a negative probe does not establish impossibility.
5. **Matching and counterfactual.** Strict primary uses genuine full
   source-occupied current, short and long analysis windows with measurable
   activity, whole 28-older-hop span real source. Equal role frame counts
   within fixed current-RMS bins, full-current support, recent/older occupancy
   and native/effective channel geometry; report actual matched groups and
   dropped support rather than force comparison. Role-blind same-stratum
   independently selected unrelated group donor older taps; never modify
   current/recent inputs. Donor assignment only within fit or probe separately;
   report donor roles and target↔donor dependency closure. Two assignments with
   distinct donor groups per target frame where available are compared on the
   same dual-supported subset. Shared donor groups are correlated; these
   sensitivity comparisons are descriptive only, with no target-only CI. This is an intentionally synthetic feature control,
   not a claim of realistic audio or a renderer target.
6. **Fixed fit.** Deterministic weighted ridge logistic regression (L2=1
   on normalized mean loss, max100 iterations). Equal role/group weight,
   one original per group, frame counts divided within group. Standardize
   from fit only; no held group tuning. Separate short, true long, unrelated,
   level-only and exploratory summary arms. Primary frozen grouped-fit
   three-fold baseline estimates practical resolution as half-width of
   95% stratified family bootstrap CI prior to probe outcomes. Report actual
   convergence counts.
7. **Uncertainty and interpretation.** Min12 independently grouped actual
   matched families per role in fit and probe is an explicit *support screen*,
   not a guarantee of adequate power. Report paired estimated role-macro
   accuracy delta and 5,000 role-stratified family bootstrap CI; no frame-level
   independence. A positive diagnostic requires primary long-vs-short CI
   entirely above zero, effect at least fit-only practical resolution, and
   consistently positive descriptive true-vs-unrelated same long model effects
   for both distinct donor assignments on the same subset with >=12 actual
   target families per role. No precision claim from dependent donor reuse. CI crossing zero or poor
   support => inconclusive; upper CI ≤0 contradicts improvement at this
   measured resolution only. Level-only control and leave-one-corpus-out score
   sensitivity disclose corpus/domain confounds; same-role corpus shortcut
   may remain and no held-corpus retraining/generalization is claimed.
8. **Budget/reproducibility.** At most128 authorized original source draws,
   max3072 selected frames, fixed small NumPy/SciPy computation and one-thread
   BLAS. No separator training or model mutation; fixed diagnostic logistic fits only
   after approval, no GPU, no new downloads, no dev/test media.
   Config/index and canonical metadata plan binding required. Generate plan
   separately before any decode. Private JSON outputs carry exact provenance,
   mixture and target hashes (whole and scored), geometry and exact generator metadata hash; keep audio and source IDs out of public Git.
9. **Decision.** Root approval after actual N1 +800 evidence is mandatory.
   Positive extra-history information may justify exactly one matched
   parameter-neutral causal-history learning experiment, not architecture
   promotion/renderer performance. Negative or inconclusive probe does not
   justify repeated tweaking; report support and alternative hypotheses. N2,
   N3 and production qualification independent.

## Reproduction (root supply exact eight index paths in active config order)

Run with the restored pinned cloud Python and one-thread BLAS:

```bash
python probe_train_history.py plan --config "$EXACT_CONFIG" --config-sha256 "$CONFIG_SHA" \
  --index "$BASE1" --index "$BASE2" --index "$BASE3" --index "$BASE4" --index "$BASE5" \
  --index "$ADD1" --index "$ADD2" --index "$ADD3" --output "$PRIVATE_PLAN"
# Only after +800 review and explicit root authorization:
python probe_train_history.py run --config "$EXACT_CONFIG" --config-sha256 "$CONFIG_SHA" \
  --index "$BASE1" --index "$BASE2" --index "$BASE3" --index "$BASE4" --index "$BASE5" \
  --index "$ADD1" --index "$ADD2" --index "$ADD3" --plan "$PRIVATE_PLAN" \
  --plan-sha256 "$PLAN_SHA" --approved-after-n1-checkpoint --output "$PRIVATE_RESULT"
```

`test_probe_train_history.py`: 4/4 pure metadata/numerical geometry tests pass
(no waveform acquisition, actual fitting or separation inference). Covers
train-only grouping, correct frame geometry and prefix causality,
matched unrelated donor preservation, paired no-difference uncertainty.
