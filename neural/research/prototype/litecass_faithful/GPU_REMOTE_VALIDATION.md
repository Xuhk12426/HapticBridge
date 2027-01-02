# Canonical RTX2080 POC with exact cloud CPU metric validation

**Do not use before the native parity pass and maintainer's explicit canonical migration approval.** This is a research-only continuation, not production training, activation or a different LiteCASS architecture. The existing CPU code and the reviewed benchmark files at `e54dbe32e57a1019085a41398ff9bd11ea5efe0f` are byte-identical. The independent `train_cuda_remote.py` driver addresses a specific environment defect: the Windows CUDA host has the exact scientific packages but cannot compile PESQ0.0.4 without unapproved global MSVC setup. No metric is disabled or silently replaced.

## Protocol

1. Stop the active CPU branch **only** at the latest valid durable checkpoint, with complete validation and optimizer state. Preserve its exact private SHA and receipt. Do not roll back to a benchmark-only earlier checkpoint. Do not maintain two advancing trajectories as though one.
2. Run the reviewed disposable benchmark on that exact source checkpoint; all 3–5 actual batch identities and numerical limits must pass, including cross-host first-batch identity/tolerance and memory guard. The source checkpoint and its cloud first-batch receipt/NPZ should be verified separately. No canonical updates occur in the benchmark.
3. Migrate once using the exact passed benchmark receipt, a new private destination, and the independent external-validation driver. It regenerates every benchmark input identity from the gated actual data, exactly copies model/Adam state, CPU RNG, history, validation, cursor, and metadata, creates a specific seeded CUDA RNG, and records the external validation backend. No optimizer step happens during migration. The scientific `config` retains the benchmark fingerprint; `remote_validation` separately pins the independent validation protocol and driver bytes. Local PESQ is not required solely because validation will be executed on the exact cloud CPU reference model, with original required metrics.

   ```powershell
   python train_cuda_remote.py --migrate-device --root-flac <exact flac root> --manifest <v2 manifest> --netflix-metadata <pinned archive> --hf-metadata <pinned metadata> --review-evidence <exact approved review> --source-checkpoint <latest validated immutable CPU cp> --source-sha256 <exact cp hash> --parity-receipt <exact passed benchmark receipt> --parity-receipt-sha256 <receipt hash> --output <new private destination>
   ```

4. Continue using **only** the exact migrated/current GPU checkpoint SHA, bounded number of additional updates, and same pinned data. Original validation cadence is unchanged, including an explicit pending validation at bounded end. Stop at the first due/bounded validation; the process writes current checkpoint atomically, sets `pending_validation:true`, emits exact SHA, and exits. Every 25 updates retain recovery opportunity as before. Host memory checked before setup, after setup, before/after every update. At insufficient memory, checkpoint at the last completed optimizer step (if advanced), stop and require validation, without forced process exit. If no completed new update, source remains unchanged. A crash/OOM during a step is not a valid checkpoint; use the last durable verified state. No automatic CPU fallback, no production.

   ```powershell
   python train_cuda_remote.py --continue-until-validation --root-flac <...> --manifest <...> --netflix-metadata <...> --hf-metadata <...> --review-evidence <...> --output <private destination> --resume-sha256 <current checkpoint hash> --max-additional-updates <approved bounded count>
   ```

5. Upload the exact pending checkpoint privately to authorized storage. Cloud evaluator uses the **same** pinned model/data/original `train.validate` and full existing development set, CPU Torch release base, exact NumPy/soundfile and required PESQ/STOI versions. No optimizer is constructed, no training or test decode, no checkpoint mutation. Model state is compared exactly before/after evaluation. It writes only a new validation receipt bound to the exact pending file hash, cursor, config, source pins, previous validation/receipt ledger, and independent model/Adam/RNG/history digests. It checks full val segment/scene counts, original per-role and macro metrics and support, exact speech-score support accounting, and required metric availability.

   ```sh
   python train_cuda_remote.py --evaluate-cloud --root-flac <cloud exact flac root> --manifest <...> --netflix-metadata <...> --hf-metadata <...> --review-evidence <...> --source-checkpoint <read-only uploaded pending cp> --source-sha256 <exact pending cp hash> --receipt <new private receipt path>
   ```

6. Import the exact verified cloud receipt and its SHA into the pending local checkpoint. No CUDA, optimizer, data decode, or training is needed for receipt import. It rejects mismatched checkpoint/model/optimizer/RNG/history/source/config/cursor/metric support, duplicate or missing required validations, partial/altered receipt and changed pending checkpoint. It appends the original validation record and receipt provenance, clears pending, atomically writes a new current checkpoint, reloads it and checks all protected state digests and tensor content exactly. Upload/retain the source pending checkpoint and cloud receipt for recovery. No other state changes. Proceed only with exact resulting SHA after review.

   ```powershell
   python train_cuda_remote.py --apply-validated-receipt --output <private destination> --resume-sha256 <exact pending cp hash> --receipt <cloud validation receipt> --receipt-sha256 <verified receipt hash>
   ```

Fail-closed: any missing, invalid, unsupported or misbound required validation pauses continuation. No new source/model/loss/batch/sampling/optimizer/schedule/held-out change. Never use prior metrics from a different checkpoint as new validation. The validation device remains cloud CPU as in the original POC, rather than substituting unvalidated approximate GPU metrics.

Verification: source-only model-free regression tests; actual GPU migration and cloud validation of a genuine pending CUDA checkpoint remain pending. Synthetic receipt tests establish transaction invariants, not neural quality. Do not claim actual performance until verified on the native host and actual held dev set.
