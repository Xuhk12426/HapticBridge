# H4-informed N1 tactile preservation: one matched objective hypothesis

**Preregistered isolated-Phase1 research, not production.** The H4/H6
actual diagnostic showed role-selective information and substantial physical
detail/scale loss; it did not justify replacing the architecture. Test ONE
auxiliary on the existing signed-complex causal joint-stereo head. Do not
add a semantic classifier, contrastive objective, extra context, new mask
range, changed renderer or unrelated architecture in this paired test.
Those are separate research hypotheses if eventually justified.

1. **Specific mechanism.** Original full-band signed spectral and aligned
   waveform losses do not directly emphasize the existing 5ms renderer
   envelope or its attack/decay. The proposed auxiliary adds per-grip
   causal aligned RMS and signed adjacent-block RMS changes. Unlike the
   earlier privileged q99/observation proxy experiments, this is ordinary
   shared learnable model supervision on the same actual native waveforms,
   not an optimized mask/oracle, filter bank, threshold approximation,
   hardware calibration or renderer target. Actual unchanged renderer is
   independent digital evaluation. No claim of equivalence to renderer,
   spectral texture or physical device perception.
2. **Exact objective.** For each scored 240-sample block and grip use
   sqrt(mean(x²)+eps²)−eps, eps=1e−8 identically for prediction and clean
   target. N1 target is actual clean MX+FX residual, not FX alone.
   Squared per-grip RMS difference plus squared signed adjacent-hop
   RMS difference, summed over score and divided by shared whole-score
   target sample energy/240. The original isolated clean-mean positive
   role denominator is used (same score-only denominator, no invented
   per-side or per-hop −35dB floor). Absent clean residual explicitly
   uses mixture energy/240 and squared RMS leakage only. All blocks,
   including clean zeros, are retained. Exclude first delta consistently,
   no synthetic history zero or future score. Equal component units,
   no normalization/gain/time shifting of training input or target.
   Existing full-band signed spectral + aligned WOLA waveform + PCM20,
   intermediate DX supervision, clip5, replay schedule unchanged.
   The exact zero waveform has zero RMS gradient; retain original
   waveform gradient rather than pretending the auxiliary alone escapes
   silent output. Tests compare original objective *and gradients*
   bit-exact against shared-forward implementation.
3. **Train-only freeze.** Exact evaluated retention parent Adam920 SHA
   d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9;
   ordered five base/three additive index SHA list, parent plan bytes,
   exact existing renderer/Core/profile, source code hashes, immutable
   recording-deck prior exposure. Choose first eight attempts from the
   unchanged mixed-deck train schedule (speech/FX each, music at 0 and 4),
   before any decode. All draws bound by exact source ID and SHA, metadata,
   waveform/target whole/scored hashes, no substitutions. This is the
   calibrated stage, not final representative data.
4. **Sanity support.** Additional fixed four train-only DX+FX overlapping
   source draws (two original comparable-volume, two −12dB effect diagnostic)
   using the original Phase2 generator and exact source binding. This is
   not entering or training Phase2 and does not change the coefficient.
   Up to two original FX attack-labelled groups selected solely with
   source-title/official label match (impact/knock/hammer/footstep/slam/
   thump/hit/clap), hash order and non-overlapping conservative groups,
   before audio decode; no post-outcome replacement. Report actual quiet
   renderer support, attack/onset and nuisance-only/mixed evidence, including
   missing/insufficient support. Original phase2 generator does not accept
   DX+MX-only pair; music retention examined in actual isolated replay.
5. **Counterfactuals.** Per source fixed identity, zero and retain-all;
   0.7 whole-target attenuation, quiet-block 0.5 attenuation with causal
   5ms ramp and return ramp after score, separate 0.5 left/right grip
   attenuation, 5ms delay (no circular wrap), causal adjacent-sample
   averaging (brightness/phase detail attenuation), orthogonal score-wide
   0.1 relative L2 residual from 128-sample shifted own target with projection
   removed; bound perturbation to existing PCM headroom, no clipping or
   original gain alteration. Nuisance-only quarter/half input leakage;
   mixed quarter/half real DX addback to clean MX+FX. Auxiliary may miss
   competing sources when envelope cancels: quantify, not conceal.
   Identity zero/zero-grad and nuisance-only monotonic error are checked.
   Per-grip interference and original live waveform gradient at silent
   positive target are checked. Measure actual unchanged renderer strict,
   quiet, onsets, direction, unsupported and nuisance energy for each;
   classify any disagreement explicitly, never tune perturbations to
   match renderer. Orthogonal perturbation unavailable if no support.
6. **Coefficient.** Actual unchanged parent full terms and gradients
   separately verified against shared-forward terms. One raw per-case
   base/aux and per-component gradient, frozen update-average norm using
   actual roles. Coefficient is min(1, .25 median(base)/median(aux),
   .25/median(per-update aux/base), .25/max(role-median aux/base)).
   If zero/invalid median or missing frozen complete attempts, calibration
   fails; report maximum scaled case/update ratios and role-specific
   medians, no dev-based retuning. Supplemental diagnostics excluded.
   Root and independent reviewer must accept actual preflight before either
   matched learning arm begins; mathematically large worst-case ratios,
   silent-gradient and counterfactual/renderer discrepancies must be judged,
   not hidden by medians.
7. **Matched learning.** Separate runner preserves active original runner
   and refuses without exact preflight SHA and root approval. Both arms
   restore same Adam920/RNG/model, same full source deck/attempt schedule,
   same real scene/score/context/gain, same existing optimizer and threads,
   same evaluation cadence and renderer. Both compute base+aux from one
   forward; control backprop exactly base, candidate base+frozen coefficient
   × auxiliary. Same source failure handling and successful optimizer update
   counts. Checkpoint 50; actual frozen primary dev at paired 200 then
   paired 400 if continuation justified; 200 interim is not convergence.
   Prior cloud training ~0.29 paired updates/s under constrained CPU, so
   200 per arm roughly 23min combined before actual renderer scoring;
   execution time measured not promised. Fixed budget400 per arm registered,
   root may stop both at200; if continued use same exact config/Adam,
   both arms to400. No asymmetric budget, selecting winner at interim,
   changing coefficient or evaluating fresh independent extension repeatedly.
   Exact paired exposure comparison must pass before interpretation.
8. **Advancement.** Compare paired actual digital family macro physical,
   quiet, nuisance attenuation, timing/onset/unsupported, actual direction
   if supported, raw acoustic errors and invalid PCM together. Report
   paired family uncertainty and existing production readouts unchanged.
   Need jointly favorable trend versus exact control and parent, not specialist
   retention/rejection tradeoff. Record actual exposure, convergence, cost.
   200 inconclusive is not failed architecture; continuation to400 only
   both arms under same preregistered condition and resources. A fresh
   independent panel once selected requires root approval; final test sealed.
9. **Limits.** No protected music acquisition, real controller calibration,
   representative DnR gate change, Phase2 training, production training,
   model activation or laptop/release. No actual preflight/training by
   implementation agent. Source-only tests are engineering evidence.

## Commands (all exact paths and SHA values supplied by root)

Shared arguments:
```
--base-index $BASE1 ... --base-index $BASE5
--train-index $ADD1 ... --train-index $ADD3
--parent $PARENT_PT --parent-sha256 $PARENT_SHA
--parent-dev-plan $EXACT_PARENT_PANEL
--renderer-dll $DLL --renderer-profile $PROFILE --dotnet $DOTNET
```

`python preflight_n1_tactile_envelope.py plan [shared] --output $PLAN`
then only after independent source/plan review:
`python preflight_n1_tactile_envelope.py run [shared] --plan $PLAN --plan-sha256 $PLAN_SHA --approved-by-root --output $ACTUAL_PREFLIGHT`.
Both source plan and result are private.

After root approval of actual preflight:
`python train_n1_tactile_matched.py [shared] --arm control --preflight $ACTUAL_PREFLIGHT --preflight-sha256 $RECEIPT_SHA --output $CONTROL --stop-after 200 --approved-by-root`
and identical candidate arm with its own output folder and `--arm candidate`.
Add `--validate-only` for metadata/checkpoint binding checks only.
Resume each with original config and `--stop-after 400 --resume-sha256 $CURRENT_SHA`
only after paired review. Compare exact matched histories using
`train_n1_tactile_matched.compare_histories(control_checkpoint,candidate_checkpoint)`
before evaluating learning differences. Do not compare a historical run as
sole control.

Fixture verification: seven lightweight nonmusic numerical tests across
`test_n1_tactile_envelope_objective.py` and
`test_preflight_n1_tactile_envelope.py`; original complete base loss and
gradients exactly equal, identity/zero, signed deltas, per-grip, nuisance,
orthogonal perturbation, mixed DX addback and coefficient cap. No actual
source decoded or model training.
