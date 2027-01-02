# User-approved provisional RTX2080 research continuation

This is one separate, bounded research experiment. Original strict device parity
and 25-step prospective equivalence both **failed** and remain failed. No canonical
migration, adoption, production training, activation, release, alternate objective,
architecture, or test access is authorized. Preserve the exact original validated
CPU checkpoint at update 1200 and the matched CPU control; GPU candidate remains
private and separate even if all provisional numerical margins pass.

## Before launch

- Verify exact original validated CPU cp1200 SHA, and generate first TRAIN batch
  JSON/NPZ with untouched `prepare_cloud_batch_reference.py --expected-cursor 1200`.
  Use original role hashes, code, data, sample order, 48 kHz, batch2 and fixed schedule.
- Independently review this wrapper, original failed strict/trajectory and DEV
  diagnostic receipts, actual device environment, and matched CPU control plan.
- The parent must create the explicit private authorization file only after exact
  source/reference hashes and user-approved scope are independently verified. This
  is an approval artifact, not an automated grant of authority. From the same
  verified checkout / original CPU environment:

```python
from train_cuda_provisional import PROTOCOL
from train import atomic_json
from pathlib import Path
atomic_json(Path("provisional-authorization.private.json"), {
    **PROTOCOL,
    "source_checkpoint_sha256": "<exact validated cp1200 SHA>",
    "cloud_first_batch_receipt_sha256": "<exact new cp1200 reference JSON SHA>",
    "cloud_first_batch_npz_sha256": "<exact new cp1200 reference NPZ SHA>",
    "user_approved_provisional_only": True,
})
```

Transfer this exact authorization and source/checkpoint references privately.
Keep source cp1200 unchanged and preserve original CPU rollback. Native
device/environment must be identical to earlier diagnostic RTX2080 FP32 run,
including no AMP/TF32, deterministic CUDA, scalar nonforeach/nonfused Adam,
and the verified 128 MiB operational cache. First native B2 must reproduce the
existing cloud reference within the original pre-registered preprocessing limits.

## Native provisional initialization, no updates

From the reviewed checkout on the authorized native environment:

```powershell
python train_cuda_provisional.py --start-provisional --authorization <auth json> --authorization-sha256 <auth SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --source-checkpoint <original cp1200> --source-sha256 <exact SHA> --prior-strict-receipt <original failed receipt> --prior-trajectory-receipt <failed 25 receipt> --prior-dev-receipt <failed 25 CPU DEV diagnostic> --cloud-batch-receipt <cp1200 reference JSON> --cloud-batch-npz <cp1200 reference NPZ> --output <new provisional-only directory>
```

The output `current.pt` must still have 1200 updates, unchanged original model,
Adam numerical state, CPU RNG, history, existing complete validation, exact
data/config with only reviewed execution-specific deltas. It is never canonical.
Independently verify the written checkpoint and `provisional-start.json`.

## Exactly 120 further updates, and no more

```powershell
python train_cuda_provisional.py --continue-until-validation --authorization <auth json> --authorization-sha256 <auth SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --output <provisional-only directory> --resume-sha256 <actual current.pt SHA> --max-additional-updates 120
```

The wrapper uses unchanged `train_cuda_remote.continue_run`. Same K8 model,
waveform objective, 512 STFT frames, exact source/target order, original Adam
moments/LR, seed, no mixed precision, no additional gradient gate. It stops at
the original natural epoch endpoint 1320 (no extra validation at 1300 under
the already-approved original schedule). Checkpoints every 25 or pending
validation preserve recoverability. The narrow wrapper durability hook checks all
model parameters, floating BN buffers and Adam moments/counters for finite values
before each bounded checkpoint persists; a failed guard preserves the prior
checkpoint and terminates the provisional run, rather than changing the objective. On a recoverable interruption, only
exact remaining count `1320-current_cursor` may be authorized; if a host stop
leaves an earlier pending-validation checkpoint, preserve it and stop/rollback
rather than skip validation or extend this experiment. Endpoint must be pending
complete CPU validation; no further training at or beyond 1320.

## Matched CPU control and complete original CPU DEV

Run the unchanged original CPU trainer from exact cp1200 to validated cp1320,
same 120 optimizer updates (separate device trajectory; no claim bit-equivalent).
The parent independently verifies actual invocation, source SHA, endpoint and
exposures before comparing. No held-out test; no production activation.

Privately transfer exact pending GPU cp1320. On the same original CPU runtime,
run the new endpoint evaluator, which evaluates both exact model endpoints
sequentially with the original `train.validate`, PESQ/STOI and per-scene capture.
Original CPU validation record is preserved; matched comparison collects
complete paired 12-scene/132-segment evidence for both arms.

```sh
python train_cuda_provisional.py --evaluate-endpoint --authorization <auth json> --authorization-sha256 <auth SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --source-checkpoint <original cp1200> --source-sha256 <exact SHA> --cpu-control <validated CPU cp1320> --cpu-control-sha256 <exact SHA> --gpu-endpoint <pending GPU cp1320> --gpu-endpoint-sha256 <exact SHA> --receipt <new GPU validation json> --comparison-receipt <new matched comparison json>
```

Prospective useful-quality comparison is one-sided, not a changed equivalence
gate. GPU waveform loss may not exceed CPU by max(0.5%,1e-5); SDR/SI-SDR/SI-SDRi
no worse than 0.1 dB for every role, aggregate and scene-macro; ILD error no
worse than 0.1 dB; ITD error no worse than 20.8 us; ICC error no worse than .005;
PESQ no worse than .01; STOI no worse than .002. Exact supports incl individual
scenes. Report original two-sided comparison and every per-scene adverse change.
Do not infer quiet-effect retention or tactile/renderer qualification from
acoustic metrics. The endpoint receipt includes the original complete CPU cp1200 validation
record for before/after comparison (not a matched-device control). Mandatory
independent review of every per-scene adverse change and separate quiet/renderer
evidence remains pending even when aggregate one-sided margins pass. Keep the
CPU rollback, resolve meaningful regressions, and do not continue automatically;
these margins never authorize adoption by themselves.

Optional exact validation receipt import into the provisional endpoint (even
if numerical quality gate failed, for evidence preservation only):

```powershell
python train_cuda_provisional.py --apply-validated-receipt --authorization <auth json> --authorization-sha256 <auth SHA> --output <provisional-only directory> --resume-sha256 <pending GPU cp1320 SHA> --receipt <exact GPU validation json> --receipt-sha256 <SHA> --comparison-receipt <exact comparison json> --comparison-receipt-sha256 <SHA>
```

This reuses the existing remote receipt binding and protects model/Adam/RNG,
history, cursor and scientific config; appends validation only. Leaves explicit
provisional endpoint receipt, rollback recommendation if one-sided gate fails,
and no further update/adoption authorization. A numerical fail explicitly
recommends rollback; a numerical pass still has rollback decision pending
independent per-scene and renderer review. Do not invoke the generic remote
driver directly for this provisional candidate; its strict migration path stays
unchanged and does not establish this new experiment's approval.
