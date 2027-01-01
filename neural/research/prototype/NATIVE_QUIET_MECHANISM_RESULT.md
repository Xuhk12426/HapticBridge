# Native quiet-effect sensitivity: two bounded train-only diagnostics

This is neither representative DnR qualification nor a production GO. The pinned existing
renderer, reference strength 0.35, and untouched evaluation thresholds were used.
The private result archives contain source/receipts, not committed audio or weights.

## N1: range feasibility versus quiet-observation objective

The exact q99 fixed eight-case train cohort reproduced 188/198 strict active blocks,
32/37 quiet blocks and 13/13 onsets from the analytical initial mask. Two matched
96-step projected optimization arms, acoustic-only and targeted quiet renderer
observations, both reached **194/198 strict, 33/37 quiet, 13/13 onsets** (97.98% and
89.19%, respectively; quiet remains below 90%). Both produced legal PCM on all
eight cases. Family macro quiet was 92.68%, but one family contributes 20/37 blocks;
report both rather than replacing the pooled gate with the more favorable macro.
The observation objective improved its continuous errors, not digital retention,
and increased inactive excess (86.33 vs 65.12). Nonzero projected gradient remains
at both endpoints; no claim of global optimum or inherent architecture limit.
The independent reviewer did not justify another learned quiet objective based on
these results alone. No trainable model or held-out data was touched.

See N1_PRIVILEGED_Q99_QUIET_RECEIPT.json and n1_privileged_q99_quiet.py.

## N2: actual threshold crossing in native quiet waveform

The actual original Adam200 N2 baseline augmented with zero-init q99 correction
preserved all 9 strict native-FX anchor blocks and onset 1/1. A real full mixed clone
step lost all nine, and a quiet identity replay did not recover them. This follow-up
uses only parameter interpolation along the exact observed update, not another
optimizer step. Actual all-band/time observer data shows low-band direct-weighted
energy on full hop 23 (scored hop 3) changed from 0.00815829 to 0.00775866, crossing
the existing Universal 0.008 route threshold. Directness stayed near one, Engine
class remained unchanged, tonal count zero. This establishes a concrete local
failure, not a claim that all quiet losses have the same cause.

In the selected four mixed cases (69 strict / 15 quiet reference blocks), the parent
had 6/69 strict and 1/15 quiet. Joint alpha 0.125 had 8/69 and 1/15, retained all nine
anchor blocks plus onset and had anchor energy ratio 0.9874. Alpha 0.03125 achieved
9/69 and 2/15 with ratio 0.9966. Branch-only full interpolation retained 9/9 anchor
and 7/69 strict. These observations justify a bounded actual Adam backtracking
diagnostic with all eight frozen mixed cases and seventeen isolated guard cases;
they do not justify altering renderer thresholds or blanket amplification. The
two teacher/identity clone arms were almost identical in this mechanism.

See N2_NATIVE_QUIET_STEP_MECHANISM_RECEIPT.json and n2_native_quiet_step_mechanism.py.
Independent reviewer challenged the route attribution and proposed exact optimizer
rollback and per-case protection. No validation/test source read or production
activation; retained prior checkpoint unchanged.

## N2 bounded actual Adam trust-region and discarded branch-only probes

The exact original N2 Adam200 shared history and zero correction branch were
recovered. The actual frozen eight mixed cases (165 strict / 49 quiet reference
blocks) and seventeen isolated guards (eight music, nine physical including the
native quiet anchor) were evaluated for eight predeclared draws. Each candidate
was a real cloned Adam update with LR = base times 1, 1/2, 1/4, 1/8, 1/16,
1/32 or 1/64; the unchanged calibrated identity loss was used for isolated
draws. Shared and branch optimizer state never advanced on rejection. This
is a deliberately conservative fixed training guard, not the production gate.

Initial and final actual mixed results: 12/165 strict, 5/49 quiet, 4/15 onset,
mean direct loss 1.5045675635. All **56** candidate updates rejected. At 1/64
every draw still increased at least one isolated music signal's unwanted
digital energy; even small mixed-source progress often lost a quiet reference
block. Independent verifier rebuilt all guard decisions from recorded
measurements, checked all fourteen shared tensors, their fourteen exact
Adam200 states, two zero-init branch tensors/no branch moments and unchanged
RNG. Final checkpoint is bit-equivalent in those respects to the exact
original ancestor. Actual one-thread runtime; no dev/test or hidden selection.

The reviewer identified a distinct possible correction (freeze all shared
weights/state after calculating and clipping the exact full gradient). Two
discarded real branch-only Adam probes, one mixed and one isolated, both
improved mixed strict to 13/165, quiet remained 5/49, onset4/15, anchor9/9;
direct loss 1.4781876 / 1.4785868. Both failed the unchanged isolated guards:
mixed increased music7 and inactive excess, lost isolated physical11;
isolated lost physical11 and increased inactive excess in case10.
All fourteen shared parameters and their Adam states remained exact, the
branch step advanced only in discarded clones. No added optimizer steps
retained. The specific finite LR grid and strict per-case monotonicity did
not work; this is not a proof that every constrained learning algorithm
or the architecture is infeasible. No further same-panel branch retries.

Exact sanitized receipt: N2_QUIET_TRUST_REGION_RECEIPT.json. Raw trust result
8158895620fe8f83d8e34235d6e15042074087b4f27cc23f28b67e973733512a;
checkpoint 1345a17c8abbf233ad91ca199670970269b68f1c2ffde80edb8a2e036ee4cf59;
discarded probe f7ea7ced23da17557ac38452163f9dbc383ae847323b81de56deb1a12401cd9f.
