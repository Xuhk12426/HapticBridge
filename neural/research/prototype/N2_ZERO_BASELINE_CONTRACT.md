# Exact original N2 zero-local-update rollback contract

**Validation only; no training command exists in this helper.** The original
positive-evaluated continuation contract stays unchanged and continues to reject
a local step of zero. The actual original N2 baseline was preserved before
expanded learning, with a real stored independent Phase-1 evaluation at local
step zero. It is not a fabricated positive checkpoint and **failed** Phase-1
qualification. Retain the +200 and +400 failed research checkpoints separately.

`verify_n2_zero_baseline.py` binds the exact recovered baseline
`ea85edd9ed3eb248e3edc2548ee8ee9b3c8c4f32e222084fc7df63c09213ab0a`,
the exact original N2 Adam200 ancestor
`5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e`,
and the exact original frozen N2 dev-plan hash
`ab11429c964102aff504f081de86b61d2be44e6305bce66b3729fc57db460f5a`.
It requires local step/attempt zero, empty history, exactly one actual stored
zero-step evaluation with frozen panel rows/gate receipt, unchanged original
model/loss/renderer/generator code, exact original five ordered indexes,
strict model and optimizer states, and unchanged original Adam step 200.
Every tensor is compared by exact dtype, shape and bytes including signed
zero; optimizer parameter groups, scalar values and every moment/step tensor
must equal the original ancestor. Runtime strict head/Adam initialization and
state reload are verified, with no forward or optimizer update.

Actual validation of the recovered files and reviewed expanded train-only
extensions succeeded: 14 N2 model tensors, 42 Adam state tensors across 14
parameter states, all global Adam steps 200; 128 actual evaluated dev rows,
zero missing. The sanitized exact metadata receipt is
`N2_ZERO_BASELINE_CONTRACT_RECEIPT.json`. Its scope is rollback lineage only,
not successful model performance, production activation or representative
DnR qualification.

## Validation command (no model forward or training)

From `neural/research/prototype` in the original Python environment:

```bash
PYTHON=python
BANK=/path/to/frozen-expanded-first
BASELINE=/path/to/preserved-actual-zero-baseline.pt
ANCESTOR=/path/to/original-N2-Adam200-cascade-checkpoint.pt
DEV_PLAN=/path/to/original-N2-dev-plan.json
RENDERER_DLL=/path/to/original/NeuralLab.dll
RENDERER_PROFILE=/path/to/original/static.json

"$PYTHON" verify_n2_zero_baseline.py \
  --allow-zero-baseline-research \
  --baseline "$BASELINE" \
  --baseline-sha256 ea85edd9ed3eb248e3edc2548ee8ee9b3c8c4f32e222084fc7df63c09213ab0a \
  --ancestor "$ANCESTOR" \
  --ancestor-sha256 5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e \
  --parent-dev-plan "$DEV_PLAN" \
  --base-index "$BANK/dnr-speech.json" \
  --base-index "$BANK/effects.json" \
  --base-index "$BANK/legacy.json" \
  --base-index "$BANK/libri.json" \
  --base-index "$BANK/music.json" \
  --train-index /path/to/reviewed-dnr-speech-train-extension.json \
  --train-index /path/to/reviewed-effects-train-extension.json \
  --train-index /path/to/reviewed-ragtime-train-extension.json \
  --renderer-dll "$RENDERER_DLL" \
  --renderer-profile "$RENDERER_PROFILE" \
  --out /path/to/verified-rollback-receipt.json
```

Optional additive indexes must be training-only. The helper independently
verifies raw/family/original-recording split closure and exact originating
metadata. It reads metadata, not held-out media. Its returned
`VerifiedN2Rollback` may be consumed by a new independently reviewed, explicitly
zero-baseline research runner only after the actual N2 QA census and symmetric
level/occupancy plan pass their investigation gate. Such a runner must
restore the verified model, Adam200, RNG states, zero local attempt/step
and original baseline receipt; unchanged dev-bank generator, original gates
and parent lineage remain mandatory. Do not rewrite a zero step as a positive
one or use this helper as authorization to start training.

`python -m unittest test_verify_n2_zero_baseline -v` performs six lightweight
metadata/state regression tests; it does not perform optimization or forward
passes.
