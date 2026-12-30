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
