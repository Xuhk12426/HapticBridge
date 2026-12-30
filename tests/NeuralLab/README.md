# Core-only neural research diagnostics

This CLI cannot load, install or activate a neural model. It retains the shared deterministic renderer's private signed PCM reference, rich tactile observation/replay/guard and provider diagnostics. It is not listening audio processing or physical-controller qualification.

## Cleanup parity gate (actual build/run pending)

Use two independent clean detached worktrees from the exact baseline and candidate commits. The initial Stage 0 baseline immediately before Core mask removal is local commit 4922dfab936696d8d2d8d163029e7b5e7e89bdb2; the candidate Core source is local commit 2633b144d5205bd190337591553ee314191bd384. If repository recovery created equivalent remote commits, verify their tree identities independently and pass those exact full commit IDs instead. Do not use the ongoing stock-game worktree. The script lives in the subsequent provenance/test-only checkpoint; use that script to rebuild both specified source trees.

    python tests/NeuralLab/verify_renderer_parity.py --before-tree /path/to/clean-baseline --before-commit 4922dfab936696d8d2d8d163029e7b5e7e89bdb2 --after-tree /path/to/clean-candidate --after-commit 2633b144d5205bd190337591553ee314191bd384

Set HB_DOTNET to an actual installed .NET 10 SDK dotnet executable if not in PATH. Run only in an authorized resource window. Script checks exact Git commit and clean tree before and after independent builds, validates distinct adjacent HapticBridge.Core.dll hashes in addition to distinct CLI assembly hashes, prints commit/tree/build command and all hashes, then compares full reference/clip/semantic output bytes, rich evidence and direct replay bytes, per-band/bank/adjacent bound outputs using over-budget fixture predictions, and executes candidate model-free reset, event ownership and native priority tests. Failure stops with nonzero exit; do not certify Stage 0 unless independent review and appropriate broader existing regressions pass. No source recordings, music, models or remote changes required. Run the script from the latest committed research worktree while the two tested trees are clean and independent.

Lightweight provenance fixture (no build/inference):

    PYTHONDONTWRITEBYTECODE=1 python tests/NeuralLab/test_renderer_parity_provenance.py

The fixture uses dummy assembly bytes only to prevent false passes based on CLI differences with identical Core, and local temporary Git metadata to test exact-source gate. It is not a runtime parity result.
