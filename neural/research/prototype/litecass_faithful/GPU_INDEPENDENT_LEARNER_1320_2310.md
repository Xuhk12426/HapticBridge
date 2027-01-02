# Independent provisional RTX2080 learning branch (1320–2310)

User approved prioritizing longer GPU learning, **not** adopting GPU as canonical.
The original strict, prospective 25-step and matched 120-update gates remain
failed; previous GPU candidate terminated. Preserve exact original validated
canonical CPU1320 checkpoint SHA
`0c2e136971d1916e4520145be9c1de51985ebc2dac1a462820f2e85a36f878a6`
as rollback. The independent canonical CPU branch is separate; do not interrupt it.

This new experiment permits exactly 990 original-method updates through epoch 7
(cursor 2310), with no change to architecture, objective, data, B2, Adam, original
LR/augmentation/order, FP32 deterministic RTX2080 execution, validation or product
acceptance. No need to match an evolving CPU trajectory samplewise; the existing
failed gates remain recorded. No canonical adoption, production-scale training,
deployment, held test, or release. All audio/checkpoints/receipts remain private.

## Authorized scope and source preparation

Verify original CPU1320 checkpoint hash, regenerate exact next TRAIN batch with
the reviewed `prepare_cloud_batch_reference.py --expected-cursor 1320`, and record
both reference hashes. Parent creates the explicit private authorization only
after the user's independent learner approval and independent protocol review:

```python
from train_cuda_learner import PROTOCOL
from train import atomic_json
from pathlib import Path
atomic_json(Path("learner-authorization.private.json"), {
    **PROTOCOL,
    "cloud_first_batch_receipt_sha256": "<exact cp1320 reference JSON SHA>",
    "cloud_first_batch_npz_sha256": "<exact cp1320 reference NPZ SHA>",
    "user_approved_provisional_only": True,
})
```

This is an authorization artifact, not automatic authority.

## Native initialization, no updates

```powershell
python train_cuda_learner.py --start-learner --authorization <auth json> --authorization-sha256 <SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --source-checkpoint <original validated cp1320> --source-sha256 0c2e136971d1916e4520145be9c1de51985ebc2dac1a462820f2e85a36f878a6 --prior-strict-receipt <original failed strict receipt> --prior-trajectory-receipt <failed 25 receipt> --prior-dev-receipt <failed 25 DEV diagnostic> --prior-matched-receipt <failed 120 matched comparison> --cloud-batch-receipt <cp1320 reference JSON> --cloud-batch-npz <cp1320 reference NPZ> --output <new independent learner directory>
```

It verifies exact original numerical model/Adam/history/CPU RNG and prior
validation, exact previous native RTX2080 deterministic environment, pinned data,
explicit device-only deltas, and exact first-B2 preprocessing. No previous
provisional candidate weights become its source. Result `current.pt` must still
have 1320 actual updates; independently verify its SHA and `learner-start.json`.

## Review every original natural DEV interval

Original due boundaries are **1400, 1500, 1650, 1700, 1800, 1900, 1980,
2000, 2100, 2200, 2310**. Original near-boundary skip rules remain unchanged.
Parent reviews exact current validation, source and prior best, and all role,
spatial and spectral metrics. At each whole epoch (1650/1980/2310), evaluate
sustained learning, per-scene concentration where feasible, and separate actual
quiet/renderer evidence. Stop on technical/host failure, catastrophic or
persistent material physical/spatial/quiet regressions, or two consecutive
whole-epoch boundaries with flat/worse loss plus broad degradation. Do not stop
merely because a single metric wobbles or a prior parity margin is exceeded.
Never infer product qualification from acoustic DEV alone.

For each approved continuation the parent creates a new private review binding
to the **exact validated checkpoint SHA**. The helper below produces only its
identity fields; the reviewer supplies the actual finding and explicit decision.
Do not forge the review flags or claim unavailable evidence. A stop decision
never authorizes a continuation command.

```python
from train_cuda_learner import review_binding
from gpu_migration import read_checkpoint
from train import atomic_json
from pathlib import Path
cp_sha = "<exact validated current.pt SHA>"
auth_sha = "<exact authorization SHA>"
old = read_checkpoint(Path("<exact current.pt>"), cp_sha)
binding = review_binding(old, cp_sha, auth_sha)
atomic_json(Path("interval-review.private.json"), {
    **binding,
    "parent_reviewed": True,
    "decision": "continue",
    "technical_failure": False,
    "catastrophic_or_persistent_regression": False,
    "two_epoch_stop_condition": False,
    "review_notes": "<actual independent parent comparison, findings and rationale>",
    "quiet_renderer_evidence": "<actual separate finding or explicit unavailable scope>",
    "per_scene_inspection_status": "<actual evidence/limitation; whole-epoch review as appropriate>",
    "canonical_adoption_authorized": False,
})
```

Then run only the exact remaining updates to the review's `next_cursor`:

```powershell
python train_cuda_learner.py --continue-until-validation --authorization <auth json> --authorization-sha256 <SHA> --review <exact review json> --review-sha256 <SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --output <learner directory> --resume-sha256 <current.pt SHA> --max-additional-updates <exact remaining updates>
```

The adapter invokes unchanged `train_cuda_remote.continue_run`, checking finite
model/BN/Adam states before every bounded checkpoint persistence. The archived
exact review and unchanged history/validation prefix permit interrupted recovery
only inside that reviewed interval, using the exact recovery checkpoint SHA;
never skip pending validation. On host pressure/technical failure preserve the
last recoverable checkpoint, stop for review, and retain rollback. An off-grid
validated checkpoint after a host/technical stop may import validation only for
evidence; it cannot restart training. A monitored host-guard stop even at a
natural boundary remains a technical stop and must not receive further review approval.

## Complete original remote CPU DEV and import

On each pending checkpoint, transfer exact private `current.pt` and validate
with the original pinned CPU runtime, same full frozen DEV and PESQ/STOI:

```sh
python train_cuda_learner.py --evaluate-cloud --authorization <auth json> --authorization-sha256 <SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --source-checkpoint <pending learner checkpoint> --source-sha256 <exact SHA> --receipt <new exact CPU DEV json>
```

Import its exact receipt on the native learner:

```powershell
python train_cuda_learner.py --apply-validated-receipt --authorization <auth json> --authorization-sha256 <SHA> --output <learner directory> --resume-sha256 <pending current.pt SHA> --receipt <exact CPU DEV json> --receipt-sha256 <SHA>
```

The existing original proof imports only validation, with model, optimizer,
history, RNG, cursor and scientific config protected. The wrapper preserves
each exact DEV receipt and writes `learner-review-input-<cursor>.private.json`
containing source, prior best loss, latest and whole-epoch validation records.
It authorizes **no subsequent interval**: parent must review this new exact
checkpoint and create its next review artifact separately.

Optional whole-epoch per-scene inspection, on the exact **validated** learner
checkpoint in the same pinned CPU environment:

```sh
python train_cuda_learner.py --inspect-epoch-dev --authorization <auth json> --authorization-sha256 <SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --source-checkpoint <validated whole-epoch learner checkpoint> --source-sha256 <SHA> --receipt <new diagnostic per-scene json>
```

This reuses the existing per-scene capture, but is a separately labelled
read-only diagnostic, never a replacement for the original exact validation
(PESQ repeatability/capture limitation noted in previous report). No optimizer,
held test or model activation.

At 2310 stop regardless of results; no further updates authorized. Preserve
all exact receipts/checkpoints and compare learning against source and own best
with independent review and unchanged actual product gates. Even satisfying
the provisional learning objectives does not authorize canonical adoption.
