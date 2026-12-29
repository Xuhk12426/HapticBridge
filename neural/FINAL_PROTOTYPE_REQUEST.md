# Final prototype correction and gated full training (2026-12-29)
Owner's latest direction supersedes the requirement to pass *every* production
threshold before beginning the mixture curriculum. Preserve neural/SPEC.md,
the clean-informed direct tactile interface and causal feature work. The
production thresholds (90% effect retention and quiet recall, 15 dB suppression,
timing, provider and resource limits) are unchanged. No deployment or release
until independent qualification.

* Expand genuinely eligible, independently sourced data and document source
  licenses, family partitions, content identity and exclusions. Never download
  protected music or install a proprietary game merely to extract it.
* Test hard-negative supervision for speech/music onsets without penalizing
  physical activity that co-occurs with dialogue or music. Implement multi-label,
  mixture-only source-conditioned tactile prediction, not an audible fidelity loss.
* Compare rendered isolated and mixed results with previous candidates and V2;
  include quiet same-side same-band effects and paired nuisance-only controls,
  nuisance attenuation, event onset, amplitude, and false activity.
* Production-training authorization is conditional on demonstrable learnability.
  A smaller prototype may fall short of production goals. Before seeing the new
  mixed results, use the following engineering decision criteria: suppression
  should improve materially (target +3 dB both nuisance categories on matched
  cases), physical normal/quiet isolated recall should not lose more than five
  percentage points on the common measurable cohort (target at least 90%),
  and paired mixed quiet retention must clearly outperform the prior learned
  model, including held-out same-side/same-frequency cases. Report strict
  event metrics and actual renderer outcomes, not pooled classification alone.
  No deployment based on these exploratory criteria.
* Check actual compute, storage, recovery and ability to resume while the
  owner is away. Cloud training is authorized if the prototype justifies it.
  Do not use deployment signing, production releases or protected sources.
* Keep checkpoints private, preserve the exact source manifests, commands,
  progress and objective results, push source and evidence only to the
  prototype branch.
