# N3 research-only separated-effect evidence boundary

This standalone console fixture is an independent controlled verification aid.
It is not loaded by the HapticBridge application and does not change
`HapticBridge.Core`, default V2 rendering, the existing NeuralLab, providers,
calibration, native priority, or deployment. No models, waveform training,
external data, actuator measurements or generated audio files are involved.

## Hypothesis

The existing `TactileEvidence.Bound` constrains per-side levels and rises, but
when both grips retain energy it may preserve contradictory **predicted** pan
and correlation. For example observed L=.1, R=.02, pan=-.9; predicted identical
levels but pan=+.9. The old bound admits +.9, despite observed left dominance.
This is a source-level falsifier; actual shared-renderer output must be checked
rather than assumed.

N3 should consume trusted evidence from **aligned separated physical-effect PCM**
using the real `SpatialEngine.ObserveTactile` path. Only candidate level/texture
adjustments within measured support may be considered. The guard reuses the
existing strict per-band bound, then chooses the largest common scalar gain per
band consistent with both permitted side levels. This retains measured relative
grip intensity rather than permitting a fabricated lateral shift by independent
side attenuation. The candidate's pan/correlation are not authoritative.
Measured smoothed covariance is preserved for bilateral observations; actual
unilateral support implies its measured side with no bilateral correlation.
Both sides are cleared for silence, old anti-phase veto, impossible common gain
or underflow that would fabricate a one-sided source. Measured rise and total
rise cap candidate transient values. Timing may survive only when the old bound
accepts an actual matching measured lag/confidence and bilateral evidence
remains; no new timing lag is inferred. Timing from the observed waveform is
not a guarantee that a spectrally changed signal has the exact same measured
delay; this is only a conservative research constraint.

The final synthesis remains `SpatialEngine.RenderTactile`, exactly the shared
existing renderer. It is nonlinear and stateful (routing thresholds, envelopes,
carrier mapping, limiter); a bound on feature energy does not prove every PCM
sample or actual actuator response is monotone. The experiment explicitly
compares the same profile/strength and unmodified observed-evidence playback
against the contradictory old-bound prediction and corrected candidate.

This is intentionally conservative. Asymmetrically reducing one side (or
proposing zero on one side of a genuinely bilateral source) may attenuate useful
content on the other side as well. Common gain is a falsifiable safety boundary,
not a qualified model architecture or claim that every good enhancement must
obey this rule. An actually useful N3 requires independently justified
rights-cleared improved targets and blind holdout comparisons against the
deterministic renderer using the same upstream separator. See
[TACTILE_SUPERVISION.md](../../neural/research/TACTILE_SUPERVISION.md).
No perceptual, physical spatial, learned-model or production qualification
follows from this diagnostic.

## Reproduction

From repository root (portable .NET 10):

```sh
dotnet run --project tests/NeuralN3Lab/NeuralN3Lab.csproj -c Release
```

Tests use controlled mathematical evidence and nonmusical damped mechanical
fixture signals entirely in memory. The manual falsifier and actual PCM
observation path compare independent shared-engine instances at the same
Universal profile and 0.35 strength. Additional checks challenge quiet/
silence, centered diffuse ambiguity, anti-phase cancellation, unilateral
support, transient bounds, timing mismatch, subnormal underflow, input alias,
asymmetric gain, motion, reset, repeatability, actual renderer parity and
unchanged input PCM. All output measures are digital signed PCM power/RMS
quantities, not physical actuator measurements.

## Actual verification receipt

Portable Linux, .NET SDK 10.0.405, Release, exit code 0. This
environment's SDK was installed outside PATH; first attempts encountered
read-only home directory errors (exit 1, no test executed). Re-run with
writable `HOME`, `DOTNET_CLI_HOME`, `XDG_RUNTIME_DIR` and `NUGET_PACKAGES`
and the existing SDK executable. Final focused rerun used `dotnet run --no-restore --project tests/NeuralN3Lab/NeuralN3Lab.csproj -c Release`, exit 0; exact stdout in [actual-receipt.txt](actual-receipt.txt). No dependency or model download.

Digital power pan = (sum R² - sum L²) / (sum R² + sum L²); sign
negative means leftward digital output. Same profile, same strength:

| Fixture / path | Left power sum (PCM count²) | Right power sum (PCM count²) | Digital power pan |
|---|---:|---:|---:|
| Manual observed baseline | 59562712800 | 4180900089 | -0.8688213642 |
| Manual old opposite-pan bound | 3524003670 | 67062366516 | +0.9001505911 |
| Manual guarded | 59562712800 | 4180900089 | -0.8688213642 |
| Manual asymmetric conservative attenuation | 535048493 | 79773797 | -0.7404980324 |
| Cross-band observed baseline | 179381577501 | 84632861234 | -0.3588770248 |
| Cross-band selective attenuation | 3297892645 | 51523446368 | +0.8796858047 |
| Actual observed damped PCM baseline | 71894571134 | 3163676580 | -0.9157007610 |
| Actual observed PCM, old inverted bound | 3163676125 | 71894594661 | +0.9157007991 |
| Actual observed PCM, new guarded | 71894571134 | 3163676580 | -0.9157007610 |
| Moving early window | 30227157873 | 1581113887 | -0.9005847348 |
| Moving late window | 949756388 | 8080500236 | +0.7896501888 |

The old direction-invention defect reproduces **through the actual shared
renderer**, not just evidence fields. Corrected manual playback equals the
unmodified observed baseline byte-for-byte. Actual damped 82 Hz PCM had 72
active observed hops and 106/120 identical evidence hops after correction;
the corrected playback has identical power sums and is within one PCM count
of unmodified observed playback per sample (same tolerance for raw direct vs
observer/reference replay). In this run the observed/guarded PCM power sums
are identical; the assertion intentionally checks at most one-count PCM
deviation rather than an overly general always-bit-identical requirement.
Input listening PCM remained unchanged. Seedless deterministic repeat of
the full corrected frame sequence matched byte-for-byte; reset silence passed.

Reported asymmetric request L=.03/R=.02 for measured L=.1/R=.02 was
bounded to L=.03/R=.006; preserving relative grip ratio loses R=.014 of
requested retained feature amplitude deliberately. The guard lowered digital
power on this nonlinear-envelope fixture, not necessarily for every source
or candidate. An independent reviewer identified a global-steering limitation;
the new targeted actual renderer counterexample confirms it. The measured
Low band is left-heavy (.14/.02 RMS), the Body band is right-heavy (.02/.09);
a common 0.1 attenuation of the Low band preserves each local pan and L/R
ratio, yet reverses aggregate digital dominance from -0.359 to +0.880. This
is **not** globally direction-preserving or safe for arbitrary attenuation:
changing relative source strengths can change aggregate grip direction, and
overlapping broad/fine representations complicate any aggregate-energy
claim. A forced fixed global pan would also suppress legitimate choices
between separate physical effects. The scope is specifically preventing an
invented pan/correlation field within a retained band, not solving global
spatial reconstruction or guaranteeing effect retention. Any later N3
candidate must explicitly be tested for cross-band/frequency direction and
quiet-effect loss on independently justified targets, before qualification.

Manual quiet, exact silence, diffuse ambiguity, anti-phase
veto, unilateral, tiny bilateral underflow, transient, timing match/mismatch,
alias, and predicted/observed NaN, infinity and invalid range checks passed; invalid frames leave the sentinel output unchanged. The moving test measured early and late digital
direction, not absolute 3D position. These are controlled falsification and
mechanism tests, not learned N3 enhancement or human perceptual evaluation.

## Source/time-aware counterfactual evaluation (controlled fixtures)

`SourceDirectionAudit.cs` extends this same test command without changing
the per-band guard, the renderer or any production code. Each mechanical
fixture has aligned, independently generated stereo sources. Targets and
source-specific attenuation (1.0 to retain both, or 0.1 on the designated
source in the positive-control example) are declared **before rendering**.
They are engineering targets, not human-authored tactile preference or
paired production supervision. Render the selected target PCM once through
the unchanged V2 renderer; do not add independently rendered PCM. Compare
unmodified input, identity prediction through the existing guard, and a
deliberately adverse Low-band-only 0.1 prediction through that guard. A separate explicitly privileged diagnostic passes
actual target PCM evidence to the guard as its prediction, to test whether
the current guard can admit even the intended direction change. This is
not a model or candidate inference.

Each full and leave-one-source-out counterfactual gets its own fresh,
identically configured engine, full lead-in and state progression. The
conditional influence is the squared difference of two output PCM streams.
It is **not** a recovered isolated source: nonlinear thresholds, phases,
envelopes and limiting can alter even the sign of marginal direction.
The separately rendered isolated target is another diagnostic, not an
additive decomposition of a mixture. The source labels and prescribed
source gains are used by this evaluator only; candidate inference accepts
only observed mixture evidence. No sum of overlapping broad/fine bins is
treated as partitioned energy.

Measured results (same Universal profile, 0.35 strength; complete stdout
in source-direction-actual-receipt.txt):

* The *identical* opposing cross-band input has two valid conditional
  references: retain both (target pan -0.991285) versus predeclared
  left-source attenuation (target pan +0.739298). The latter is a positive
  control for legitimate aggregate reversal if the attenuation genuinely
  is justified. Even the privileged target-informed proposal through the
  existing guard renders leftward (-0.987712), with 378.001871 times
  the desired reference digital power. A per-band evidence cap does not
  imply an output-power cap relative to a different target in this nonlinear
  renderer. This demonstrates a second limitation of the bound, not learned
  improvement. The alternative desired action is not inferable solely
  from the identical PCM in this example.
* Identity prediction through the current guard matches baseline digital
  power and direction to reported precision in all measured windows.
  The adverse selective attenuation loses nearly all digital power in
  the retain-both cross-band case (ratio 0.000010), same-band opposition
  (0.000009), and single cross-band effect (0.000011), despite preserved
  local direction. The positive-control target is not recovered either
  (actual pan -0.981958). This is a deliberately failing prediction,
  **not a claim that identity use of the guard loses these effects.**
* Quiet transient under a stronger left effect: the clean isolated
  target has power 61,587,766 and paired mixed marginal power 90,627
  during hops 50–65; zero before onset, as checked by executable assertions.
  Selective attenuation loses the mixed marginal response entirely. The
  target marginal onset is 250 ms; candidate onset is not detected at
  the reference-derived diagnostic cutoff (1% of peak target per-hop
  marginal power, 273 PCM count²); candidate pre-onset difference is
  asserted zero. This does not claim physical onset accuracy.
* Moving source: unmodified target pan moves from -0.880966 to +0.792708;
  the adverse prediction nearly silences early output and loses the
  late window entirely. Changing dominance is independently demonstrated
  in a two-source fixture (target -0.941928 to +0.480210); the test records
  power as well as pan because tiny surviving energy with apparently
  correct direction is not retention.

The report marks direction N/A when digital power is less than 1% of
its reference (minimum one PCM count²) rather than reporting silence as
center or treating negligible power as a useful direction. This is a
fixture-reporting safeguard, not an acceptance threshold. The receipt
also lists isolated-target direction alongside marginal direction to
make disagreement visible.

A global pan equality constraint would reject a justified positive-control
target and does not resolve same-band source ambiguity. A source-conditioned
training/evaluation strategy should instead score effect-specific timing,
intensity, direction and retention against aligned independently justified
references, report uncertainty for weak or cancelled effects and use
aggregate direction only against the selected reference, not the unmodified
mixture unconditionally. DnR effects stems themselves do not automatically
provide individual source identities. This evidence does not authorize
runtime source IDs, target gains or independent source decomposition, and
does not establish a trainable enhancement target. Existing N3 guard remains
a conservative research baseline; no new runtime architecture, training,
physical fidelity or deployment qualification is claimed.
