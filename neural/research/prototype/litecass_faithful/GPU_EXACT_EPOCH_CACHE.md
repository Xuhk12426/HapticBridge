# Optional exact private temporary epoch cache

The prior native 100-update timed interval measured 89.206s/120.690s in original
DataLoader next(), 21.687s in update/bookkeeping, 198 misses and two hits.
Perfect prefetch can hide at most about 18% of that measured whole wall time.
This cache instead removes repeated full-scene FLAC decoding and mastering.
User explicitly approved temporary caching. No training method, model, objective,
batch, augmentation, source order, validation, checkpoint or acceptance gate changes.

## Scope and safety

- Only authorized TRAIN scenes, unchanged original `decode_scene` and
  `make_stereo`, exact original full-scene FP32 mix and stems bytes. No partial
  seek, global gain approximation, normalization change or test decode.
- One private local D: cache root outside OneDrive or reparse/junction paths.
  Exclusive owned lock, one current epoch only. Maximum 60 × 92,160,000 =
  5,529,600,000 bytes (5.15 GiB) plus small private metadata. No persistent RAM
  bank; read-only mmap copies the original crop, then closes mapping. Require
  space for remaining whole epoch plus 3 GiB reserve; retain native host guard.
- Each scene stores one original exact binary plus hash/provenance manifest.
  Atomic write; exact source identities, original code, split/seed/epoch/spatial
  parameters, runtime, dtype and shape. Original full SHA/PCM24/optional alignment
  audit first; exact source and cache hashes once per scene/reuse invocation,
  stat guard and exact per-crop FP32 SHA every access. Fail closed on stale,
  unexpected, incomplete or modified material.
- No publication, transfer or permanent decoded copies. Prior owned epoch may
  be pruned only when exact reviewed original learner checkpoint/recovery has
  validated its next epoch boundary. Unknown files are never deleted. Cache lock
  after abnormal exit requires explicit verified recovery; do not auto-retry.

## Native bounded data-only audit, before first cache use

From the reviewed native isolated environment at a validated learner checkpoint,
with no active native training process:

```powershell
python audit_epoch_disk_cache.py --authorization <auth json> --authorization-sha256 <SHA> --source-checkpoint <exact validated learner current.pt> --source-sha256 <SHA> --root-flac <original private flac root> --manifest <V2 manifest> --netflix-metadata <pinned archive> --hf-metadata <pinned JSON> --review-evidence <pinned V3 review> --cache-root D:\<new-private-disposable-audit-directory> --output-receipt <new-private-audit-json> --scene-count 4
```

First four unique actual TRAIN scenes from original schedule, two consecutive
epochs, all eleven crops per scene in original deterministic order; check
exact raw FP32 hashes of both mix and stems in cold creation and warm reuse.
Report actual serial/cold/warm times, source indices, offsets, delays, cache
counters, host guard. No model inference or optimizer update. Audit uses separate
new temporary directory, deletes its generated decoded arrays after pass.
Parent independently assesses byte equality and real timing before selecting
cache use. If unavailable/fails, preserve any partial evidence and continue
the original approved path separately, not by automatic retry.

## Opt-in next approved interval after audit

Use the same existing timed learner continuation arguments and exact review,
but `cache_cuda_learner_interval.py` and additional flags:

```powershell
python cache_cuda_learner_interval.py --epoch-cache-root D:\<new-private-learner-cache> --cache-audit-receipt <actual-reviewed-audit-json> --cache-audit-receipt-sha256 <SHA> --timing-output <new private timing json> --continue-until-validation --authorization <auth json> --authorization-sha256 <SHA> --review <exact review json> --review-sha256 <SHA> --root-flac <same root> --manifest <same manifest> --netflix-metadata <same archive> --hf-metadata <same metadata> --review-evidence <same review> --output <learner directory> --resume-sha256 <exact current checkpoint SHA> --max-additional-updates <same exact remaining reviewed interval>
```

The wrapper verifies the actual successful native audit receipt and exact
initial audited checkpoint, original runtime/code, case-specific authorization,
then calls unchanged timing/learner/remote driver and original full data gate.
It substitutes only TRAIN dataset retrieval with the byte-exact owned cache.
No new optimizer steps or validation relaxations. Continue existing natural
pending DEV/review protocol unchanged. Across same-epoch intervals reuse only
the same owned cache rooted to the exact audit.

After the experiment ends or explicitly switches back, parent verifies the
recoverable learner checkpoint, no active native process, and exact cache owner
marker (authorization, source, cache audit receipt/code pins). To remove only
its generated decoded files, acquire `EpochCacheSession(cache_root, exact_owner)`
and call `clear_owned_epochs()`; this refuses unexpected entries/reparse paths
and leaves the tiny owner marker, not decoded copies. Do not use broad filesystem
deletion, clear unrelated directories, or erase original authorized FLACs.
