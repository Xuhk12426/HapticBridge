# N3 cross-source research checkpoint

Scope: CPU/cloud exploratory proxy experiments only. No device/controller calibration, no released model, no production training, no evaluation of sealed recordings. See `RESEARCH_SUMMARY.md` and sanitized JSON receipts. The physical mechanism and material family, not window count, is the independent unit.

## Prerequisites and data

Python 3.12, NumPy, PyTorch CPU 2.14.1, h5py 3.16, FFmpeg/ffprobe; .NET SDK 10.0.405 used in the experiment. From repository root, set a private writable data root that is **outside Git**:

```bash
export HB_N3_DATA_ROOT=/absolute/private/data
export HB_N3_DOTNET=dotnet
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p -m 700 "$HB_N3_DATA_ROOT"
N3=neural/research/prototype/n3_cross_source
dotnet build tests/NeuralLab/NeuralLab.csproj -c Release
dotnet build tests/NeuralN3Lab/NeuralN3Lab.csproj -c Release
# Independently licensed publisher acquisitions only; no bypass or alternate unauthorized mirrors.
python "$N3/acquire_zema.py" 3 5 7
python "$N3/acquire_printer.py"
python "$N3/acquire_offis.py"
```

ZeMA selective official HTTP ranges are exact four measured sensor slabs, pinned headers, source size and raw SHA; publisher full-file MD5 is not claimed for partial slabs. Printer official archive complete publisher MD5 and ZIP CRC verified; only Teensy pairs extracted by physical unit. OFFIS author-created recordings and their paired generated NPY verified against pinned Git blobs; ratings CSV is sealed, must not be committed or read for user demographics. Its digest allows later independent authorized rating access; it is not bundled in public research artifacts. Sealed split files are hash-verified only and never used in training. Use the source acquisition receipt JSONs to recreate the split layout.

## Exact baseline and experimental reproduction

```bash
# Write only fresh receipts in the external data root.
python "$N3/audit_printer_timing.py"
python "$N3/zema_transfer.py"
python "$N3/clean_renderer_baseline.py"
mkdir -p -m 700 "$HB_N3_DATA_ROOT/n3-learning"
python "$N3/cross_source.py" preflight --output "$HB_N3_DATA_ROOT/n3-learning/preflight"
# The reviewed preflight must match exact script, source and renderer hashes.
# Historical training only: route controllability failure is established,
# so DO NOT repeat optimizer runs as a proposed remedy.
PRE="$HB_N3_DATA_ROOT/n3-learning/preflight/preflight.json"
# python "$N3/cross_source.py" train --output "$HB_N3_DATA_ROOT/n3-learning/train-96" --preflight "$PRE" --preflight-sha "$(sha256sum "$PRE" | cut -d' ' -f1)"
python "$N3/route_reachability.py" --output "$HB_N3_DATA_ROOT/n3-learning/route-preflight"
```

These scripts are relocatable source-only reproductions of the private original checkpoint scripts. The historic sanitized receipt retains the original script and artifact hashes (do not change them). A fresh run regenerates the preflight for these relocatable scripts; old optimizer state is replayable with its exact original private script and preflight, not against a silently changed code hash.

The separate `continue_cross_source.py` implements exact private optimizer-state restoration with checkpoint hash, original preflight hash, audited source/renderer identity and step history. It must **not** be run on the failed fine-only branch simply to increase iterations.

## Evidence and next decision

96 true optimizer updates, all 30 parameter tensors changed, stateful/whole gain parity <=1.19e-7. 24-step training loss means 0.02909 / 0.02712 / 0.02383 / 0.02302. Independent OFFIS Felt/Stone texture proxy error 0.09968 identity -> 0.08202 TCN (fixed 0.09841). Despite this, actual deterministic digital PCM was byte-identical across all 17 train/development clips. **No actual tactile enhancement.** Fine controls 4–7 were used by the ordinary renderer only for opposing spatially resolved sectors, not centered broad Low/Body routes; the dedicated high-detail layer starts at 820 Hz, independently confirmed by actual intervention.

The subsequent privileged train-only actual renderer Jacobian on three printer sessions and three materials directly verified broad Low/Body control. Printer target shape gains were negligible or negative and activity changed near thresholds. Ceramic modestly improved 0.32542 -> 0.31893 without new/missed active hops and no direction reversal, but per-hop energy fidelity changed. Leather 0.19032 -> 0.18292 with 18 newly active hops. Denim had no native digital output; +10% Low perturbation introduced 14 active hops. Its target is normalized and cannot adjudicate physical sensation. No safe, material cross-source result or calibrated target; no further proxy-only optimizer work justified. Neither synthetic windows, correlated sessions, nor raw sensor spectral agreement may be counted as physical/controller qualification.
