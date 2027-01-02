# Observational timing of one existing learner interval

Optional, after exact prior pending DEV has been imported and independently
reviewed. Use the same authorized learner interval and exact existing review;
do not schedule an extra training run. The original learner and remote-driver
hashes are checked, and their source files/training method are unchanged.

Use the existing `train_cuda_learner.py --continue-until-validation` command
with exactly the same arguments, changing only the script name and adding the
private timing output path:

```powershell
python time_cuda_learner_interval.py --timing-output <new private timing JSON> --continue-until-validation --authorization <auth json> --authorization-sha256 <SHA> --review <exact review json> --review-sha256 <SHA> --root-flac <same root> --manifest <V2 manifest> --netflix-metadata <same pinned archive> --hf-metadata <same pinned metadata> --review-evidence <same V3 review> --output <learner directory> --resume-sha256 <validated current.pt SHA> --max-additional-updates <exact remaining reviewed interval>
```

Use the existing native host/GPU monitor unchanged. No additional CUDA
synchronization, prefetch, model/optimizer/augmentation/seed/batch/order changes,
or waveform reads. Wrapper passes through exact original batch objects; reads
existing cache counters only. Included wall-time fields: startup before first
batch, original DataLoader `next()` (preparation/decoding/collation), time from
yielded batch until next request or interval return (transfer, training, finite
checks, bookkeeping and any checkpoint), separately observed CPU snapshot and
checkpoint atomic persistence, plus cache hits/misses/evictions and total
invocation. Timing excludes subsequent diagnostic checkpoint read/receipt write.
The remainder is not isolated GPU kernel timing. The final remainder includes
interval return/log overhead. A host guard may receive one batch without
performing its optimizer update, separately marked by actual persisted cursor.

If the exact remote contract is wrong, refuse before another update. If
observational cache counters are unavailable, preserve the normal run and mark
the timing receipt incomplete (exit 2 after the checkpoint is preserved);
do not treat that as a training failure or rerun merely for instrumentation.
Honor all original pending DEV, user-approved endpoint and rollback conditions.
No canonical adoption or additional update authority is implied.
