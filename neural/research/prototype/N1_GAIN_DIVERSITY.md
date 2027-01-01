# Bounded, isolated N1 gain-diversity diagnostic (not a POC qualification)

This is a fresh width-48 signed ordered-frequency N1 only, using local,
independently reviewed data selected explicitly from the SHA-bound full
parent source manifest. The two arms share init, crop seeds, source-family
schedule, loss, optimizer, class-balanced microbatch2 accumulation, update
budget and evaluation. Native applies a common attenuation-stratum schedule
(0/-6/-12 dB, no gain). Matched uses the same schedule after attenuation to
the smallest measured central RMS within the training batch, alternating
one matched and one native replay update. Both use two DX and two non-DX
examples/update. One negative slot per eight updates is MX, alternating
replay parity between blocks, because one repeated music family must not
dominate other negatives or masquerade as independent evidence.

Only genuine 512-sample windows on the 128-sample lattice wholly inside
the scored 4800..14400 interval contribute gradients: indices 38..108
inclusive, 71 windows, first start 4864, last start 13824. No boundary
zero padding contributes to scoring. The model receives the same real
preceding context and suffix in both arms. Matched-mono conditions reduce
the source-role channel shortcut; no actual stereo qualification.

The approved selection JSON must be supplied independently of this trainer:

```json
{
  "schema": "HB-N1-GAIN-SELECTION-1",
  "parent_manifest_sha256": "<exact original manifest SHA256>",
  "review_receipt": "<independent authorized rights and family review identifier>",
  "train_ids": ["<reviewed training source ID>", "..."],
  "val_ids": ["<reviewed validation source ID>", "..."]
}
```

All parent metadata is validated, but only explicit train/val IDs are
opened. All six flagged train FX IDs are rejected before file access, with
individual source eligibility/relabeling reasons preserved in the selection
receipt. All
omitted development IDs and quarantine IDs are reported; no test file
is opened or hashed. A review receipt is provenance, not automatic proof
of rights or near-duplicate clearance.

After the independent review and exact data handoff, use the same seed,
updates, threads and selection for both runs. Each arm must use its own
new private output directory. These commands do not fetch data:

```bash
python -m unittest test_train_n1_gain_diversity
python train_n1_gain_diversity.py --root "$DATA" --manifest "$MANIFEST" --manifest-sha256 "$MANIFEST_SHA" --selection "$SELECTION" --selection-sha256 "$SELECTION_SHA" --seed 17021 --updates 120 --threads 4 --arm native --output "$NATIVE_RUN"
python train_n1_gain_diversity.py --root "$DATA" --manifest "$MANIFEST" --manifest-sha256 "$MANIFEST_SHA" --selection "$SELECTION" --selection-sha256 "$SELECTION_SHA" --seed 17021 --updates 120 --threads 4 --arm matched --output "$MATCHED_RUN"
```

Resume only the identical command plus `--resume --resume-checkpoint-sha256 <verified-current.pt-sha256>` before completion.
Run config binds source, manifest, selected decode hashes, plan, initial
model and training-only RMS quantiles. Atomic checkpoints preserve model,
Adam, update cursor, history and actual Python/Torch RNG. Initial and final
metrics score a fixed family-balanced training diagnostic subset and
every selected validation source. The evaluation attenuation cases and
train-q10 attainable-only absolute RMS condition are independent of
model predictions. Report per-role family macros, actual input levels,
quiet-level strata and explicit coverage, not pooled loud-bin accuracy.
N1 isolated error does not establish mixture separation, N2, actual renderer
retention, hardware timing or representative DnR v3 GO.
