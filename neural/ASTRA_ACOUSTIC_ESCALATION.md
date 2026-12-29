# Focused acoustic escalation — after actual allowance reset

## Assignment (for Astra High)

Fetch current Xuhk12426/HapticBridge dev/2.7.0-prototype. Review
neural/FIFTH_PASS_AUDIT.md, THIRD_PASS_AUDIT.md, FOURTH_PASS_AUDIT.md,
ROOT_CAUSE_AUDIT.md, SECOND_PASS_AUDIT.md and neural/SPEC.md.
Establish one viable dialogue/physical-effect mixture-only method through the renderer.

Known evidence:
- New field trace: corrected quiet dev rise cosine .877 vs .671 legacy; strict quiet still zero. See last-stage trace.
- MVSEP native nuisance estimate contains about 57% of quiet true effect
  projection; DeepFilterNet on unseen FSD speech fails even on speech-only
  controls. Neither negative subtraction nor mask tuning suffices.
- Exact latent geometry/scale correction and four matched early/late arms
  failed. Complementary fusion and capacity-matched control both 3/16
  strict /0/7 quiet (V2 3/16,0/7); suppression 11.14/6.98 dB.
- Fixed an impossible rise target (77.1% active held-out rise cells
  unreachable under old output cap); per-band clean-informed strict
  11/16 ->14/16, quiet 5/7 ->6/7. Corrected 200-step rise-only train/dev
  20/87 vs34/87 train, 1/8 vs0/8 dev, quiet dev0; 4.18 vs6.52 dB.
  It resolves feasibility, not acoustic learning.
- Fixed exact stereo aggregate rise recurrence and partial paired-contrast
  dead gradient (6.59% quiet dev fields). New gain-head policies
  predicted-level-v1, level-history-v1, signed-v1 are recorded explicitly.
- Fixed artificial temporal/level/splice shortcuts, source-family splits,
  strict scorer/coverage diagnostics. Adjacent guard clean-informed
  16/16 and 7/7 quiet on exposed reserve; no activation. Whole-bank cannot
  justify distant-frequency energy transfer. See evidence/fifth-pass and private frozen checkpoints.

Do:
1. Read exact per-event missed-field/renderer evidence, distinguish acoustic
   information loss, target/latent/optimization limits, and fundamental
   ambiguity. Focus on the first stage at which a failure is evidenced.
2. Choose ONE materially different, justified acoustic or supervision
   hypothesis. Implement it, using corrected guards/heads and new diverse
   training-only data. If the best path requires a different offline teacher
   foundation or full-resolution representation, justify it by measurable
   failure of existing features. Do not merely design a new downstream
   adapter or repeat DeepFilterNet, fixed masks, old weighted-loss or
   curriculum experiments.
3. Verify train and dev learnability, acoustic/field fidelity, then freeze
   candidate selection before untouched evaluation. Actual 48 kHz mixtures
   only at inference; clean sources and paired nuisance controls are
   supervision/diagnostic/evaluation only. The offline teacher may use future
   context; future student may not. No arbitrary gain or invented cues.
4. Run the actual NeuralLab renderer and strict paired evaluator on new
   dialogue-only source-family-disjoint data, retaining both quiet and
   normal physical effects and reducing nuisance. Compare unfiltered V2
   and bounded clean-informed reference. The frozen 12-pair/24-uploader reserve is untouched; never train/tune on it. Respect planned vs measurable cases and report all
   failures. If methodology doesn't transfer, identify the actual cause
   and implement a targeted correction, rather than declaring success
   from lower loss or high isolated classification.
5. Save exact commands, tests, checkpoint and evidence in a scoped dev
   commit, and report measured results early for independent Dot review.

No production training (including the expensive 48-hour campaign), student
distillation, rollout, release, stable merge or signing. Preserve all SPEC
requirements, existing native haptics/calibration/profile paths and
controller-bound—not listening-audio—output. No protected music downloads. No repeat of previously fixed defects. Escalate only after actual reset.
