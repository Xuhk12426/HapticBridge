# N3 unpaired acoustic descriptor representation (separate lineage)

Not tactile supervision or enhancement. A training-only decoder on the
existing gated multiscale causal residual TCN (width20, 128 actual
observer evidence fields at 5ms, 126 frames of true causal history)
reconstructs 90 current absolute independent L/R band level/rise and
aggregate rise fields plus 90 fixed trailing-20ms strictly past
descriptor targets (level mean, rise maximum). Fixed legal field scales
2 or 3; no per-recording standardization, gain, stereo pooling, future
input, or runtime decoder. Original enhancement gain head frozen at exact
identity (zero weights/bias and explicit zero log-gain bounds).
The existing renderer and controller provider are not modified.

Verified source-only prospective commercial-compatible TRAIN roster
`7588ecbc96cb57682b1b0dff9e8c08328675557b6ccd9b17149f828b5e033ba8`:
250 existing exact original physical-effect recordings across 241
conservative groups, 215 FSD/35 Oculus. Fit200/192 groups and
internal-monitor50/49 groups with zero identity/raw/group overlap.
Explicit rights 130 CC0,85 BY3,35 BY4 (attribution retained).
No noncommercial data or project development/heldout access.
True native duration 512.245 s, fixed contiguous scored354.745 s
plus real126-frame warm-up. Only eight stereo originals (7 fit/1
monitor); cannot establish spatial generalization. Any PCM-invalid
source logged, no clamp or replacement. Actual observer evidence must
render byte-identically to exact unchanged native reference for every
eligible source. Crop-start reset is not proof of full-lifetime
renderer history equivalence.

Temporary decoder and same-frame linear baseline see identical valid
training examples and update budgets, with same-init untrained TCN as
third reference. Train two family-round-robin passes over verified fit
originals; fixed first-pass/final monitor. Legal-range-scaled L1
training objective, absolute per-field current/history/quiet/side level
errors and family/corpus support reported. Current descriptors are
already available to the simple linear baseline; history improvement,
not trivial current-field copying, is the primary representation
question. Two controlled tests verify exact prior-frame indexing,
independent sides, runtime trunk hook, state/prefix causality, gradient
and zero-gain identity. Source code and recovery corrections reviewed
independently. Actual extraction and fitting remain distinct from
synthetic fixture results.

No inference-time auxiliary or added head. A positive acoustic result
only warrants a separate prospective paired-transfer test: matched
scratch versus clean commercial-compatible pretraining on identical
qualified paired examples, fresh optimizer, actual renderer and
independent tactile metrics. NC fine-tuning is a separately identified
copy; never merge derived NC weights back into clean branch/source
application license. Sound2Hap algorithmic preference/normalized
vibration and SENS3 unresolved clock/physical sensor measures are
complementary modalities, not interchangeable controller ground truth.
