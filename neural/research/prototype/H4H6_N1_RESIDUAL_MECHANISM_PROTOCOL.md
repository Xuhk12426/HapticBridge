# H4/H6 N1 residual mechanism diagnostic — preregistered before decode

**Research diagnostic only.** This source was reconstructed from the previously
reviewed bounded implementation following a cloud reset; the prior lost source
SHA was fed8480e9efa50a7d39af7f2f809e1889af2bf328493d97ff8fd5db2a4ad44a0.
The recovered source is not claimed byte-identical. No new objective,
optimizer step, architecture, weights mutation, final held-out access, music
retrieval or production claim. Root approval after independent plan freeze required.

1. **Question.** Has N1 learned mostly broad shrinkage of both source roles,
   preferential residual gain by role with lost physical detail, or both?
   Scalar decomposition cannot by itself infer optimization failure, semantic
   recognition, gradient conflict or superiority of a new loss.
2. **Fixed controls.** Exact retention parent d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9,
   suppression specialist c0731413e09e2556da09df47c9a8f0bb818008705421a119ab21815c259df5c4,
   mixed+800 cc7751be8baad7819ddafb7563bd27300c7dbd2b9b339cd474b67b025395cc5e.
   Same signed joint-stereo N1 and residual, exact renderer/Core/profile SHA.
   Raw pass-through and zero-output anchors; no post-hoc checkpoint selection.
3. **Frozen TRAIN-only panel.** Bind current ordered base+additive index SHA,
   exact config, prior H3 metadata and tracked parent+continuation exposure.
   Exclude whole H3 raw/family/alias/original closure, mixed-role components
   and non-TRAIN rows. One original and interval per group, equal cap
   min(24, remaining speech, remaining FX), fixed hash selection. Report
   support, failures, tracked recording/group/source exposure. Untracked
   ancestral training may remain: non-H3 is not independent development.
4. **Waveforms.** Exact isolated Phase1 generator, genuine .4–.64s context,
   .5–1.5s score and 720-sample tail, attenuation-only gains/common mastering.
   Record whole/scored mixture/target and metadata hashes. Freeze before decode.
   No replacement of failed source, arbitrary amplification or equalization.
5. **Measurement.** Scored stereo residual y and input x: signed scalar
   a=<x,y>/<x,x>, e=y−ax. Report a, absolute/relative orthogonal energy, input
   and output energy/RMS, same per 5ms renderer hop. Ratio support floor
   1e−6 RMS (−120dBFS) preserves original quiet support; separate absolute
   silent-input leakage. Verify y+estimated DX ≈ x and spectral complement.
   Energy-weighted mask real/imaginary/range statistics on complete
   score-overlap analysis frames, descriptive not fractional training weights.
6. **Matching.** Input-only RMS bins −70/−60/−48/−36/−24/−12 dBFS, scored
   input active occupancy bins <.25/.25–.75/>.75, full placement support,
   effective/native channel geometry. Equal role hops within matching strata
   with at least two groups per role; family-first sampling, report unmatched
   counts. All-active and matched family macro, within level/occupancy/corpus
   and quiet strata, paired actual checkpoint deltas.
7. **Actual renderer.** Exact reference-pipe with unchanged context; strict,
   quiet, onset, direction, unsupported, nuisance output and actual
   reference-positive-to-zero transitions. No inferred private activation
   threshold from zero output. Noncausal analytical oracle applies one signed
   scalar from whole scored observation to whole scene/context, no per-hop
   seams or clamping; invalid projected PCM recorded and skipped. Contrasts
   simple gain loss with residual distortion, not valid deployment output.
8. **Interpretation.** Family gain differential FX minus speech, role-family
   projection metrics with actual renderer. Similar broad role attenuation
   supports shrinkage; differential gain and orthogonal errors/tactile losses
   support role-selective distortion. Both may coexist. Corpora and TRAIN group
   confounding persist. Paired cluster intervals descriptive, invalid or missing
   support reported, no POC or production acceptance change.
9. **Execution.** Max48 draws, likely fewer due H3 speech-group exclusion,
   one PyTorch thread, one actual forward per checkpoint per draw, actual
   reference-pipe, no optimization/retrieval. C1 co-load means not a latency
   claim. Exact hashes and private input plan/result. No new objective sweep.

## Reproduction (only after root-approved review)

Use restored pinned cloud Python with one-thread BLAS. Exact active config,
H3 metadata plan, exposure and eight index paths in active config order:

```bash
python audit_n1_residual_mechanism.py plan --config "$CONFIG" \
  --config-sha256 "$CONFIG_SHA" --h3-plan "$H3_PLAN" \
  --exposure "$EXPOSURE" --exposure-sha256 "$EXPOSURE_SHA" \
  --index "$BASE1" --index "$BASE2" --index "$BASE3" --index "$BASE4" --index "$BASE5" \
  --index "$ADD1" --index "$ADD2" --index "$ADD3" --output "$PRIVATE_PLAN"
# Only after root approval of independent review:
python audit_n1_residual_mechanism.py run --config "$CONFIG" \
  --config-sha256 "$CONFIG_SHA" --h3-plan "$H3_PLAN" \
  --exposure "$EXPOSURE" --exposure-sha256 "$EXPOSURE_SHA" \
  --index "$BASE1" --index "$BASE2" --index "$BASE3" --index "$BASE4" --index "$BASE5" \
  --index "$ADD1" --index "$ADD2" --index "$ADD3" \
  --plan "$PRIVATE_PLAN" --plan-sha256 "$PLAN_SHA" \
  --retention-parent "$PARENT_PT" --suppression-200 "$MIXED200_PT" \
  --mixed-800 "$MIXED800_PT" --renderer-dll "$NEURALLAB_DLL" \
  --renderer-profile "$PROFILE" --dotnet "$DOTNET" --approved-by-root \
  --output "$PRIVATE_RESULT"
```

Private receipts contain source IDs and attribution; only sanitized summary
in Git. Reconstructed test suite checks signed projection, stereo 5ms block
alignment, conservative H3 group exclusion and matching support, no actual
source decode, model inference or training.
