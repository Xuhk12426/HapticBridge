# Expanded Phase-1 continuation (research only)

Continue **only** from an already evaluated original N1 or N2 Phase-1 checkpoint.
The separate continuation runner verifies the exact parent checkpoint SHA-256,
the original ordered index bytes, original trainer/model/generator code, renderer
DLL/core/profile hashes, frozen development-plan bytes, evaluation rows and gate
results, Adam lineage and RNG state. Existing loss, architecture, score geometry,
role cadence, and evaluation gates are unchanged. It does not advance curriculum
stages, authorize production training, or qualify the mandatory representative DnR panel.

## Run and recover

Run from `neural/research/prototype`, in the original Python/Torch environment.
Set these shell variables to your private verified files; the parent checkpoint
hash must come from the independently verified evaluated-parent receipt.

```bash
PYTHON=python
STAGE=n1                         # or n2
BANK=/path/to/frozen-expanded-first
PARENT=/path/to/original/evaluated-000200.pt
PARENT_SHA=REPLACE_WITH_VERIFIED_PARENT_SHA256
PARENT_DEV_PLAN=/path/to/original/dev-plan.json
OUT=/path/to/new-private-continuation
RENDERER_DLL=/path/to/NeuralLab.dll
RENDERER_PROFILE=/path/to/original-renderer-profile
DOTNET=dotnet

args=(
  --stage "$STAGE" --parent "$PARENT" --parent-sha256 "$PARENT_SHA"
  --parent-dev-plan "$PARENT_DEV_PLAN"
  --base-index "$BANK/dnr-speech.json"
  --base-index "$BANK/effects.json"
  --base-index "$BANK/legacy.json"
  --base-index "$BANK/libri.json"
  --base-index "$BANK/music.json"
  --output "$OUT" --updates 800 --check-every 200
  --renderer-dll "$RENDERER_DLL" --renderer-profile "$RENDERER_PROFILE"
  --dotnet "$DOTNET"
)
# Optional reviewed, verified, TRAIN-ONLY additional sources:
# args+=(--train-index /path/to/new-train-only-index.json)
"$PYTHON" continue_expanded_curriculum.py "${args[@]}" --validate-only
"$PYTHON" continue_expanded_curriculum.py "${args[@]}"

# Resume using the exact verified current continuation checkpoint receipt.
RESUME_SHA=REPLACE_WITH_VERIFIED_CURRENT_SHA256
"$PYTHON" continue_expanded_curriculum.py "${args[@]}" --resume-sha256 "$RESUME_SHA" --validate-only
"$PYTHON" continue_expanded_curriculum.py "${args[@]}" --resume-sha256 "$RESUME_SHA"
```

Do not reorder base indexes or alter the old development plan, budget, model,
or optimizer on resume. New training indexes must contain no development, test,
or reserve rows and must pass global raw/family/original-recording split checks.
Fresh unseen-corpus development scoring is a **separate** evaluation, not an
opportunity to tune this frozen panel.

At an evaluation boundary (including a nonmultiple final update), the
checkpoint is the authority. Current and evaluated snapshot are published
atomically and must have the exact same SHA. If interrupted after the evaluated
current state is committed but before its snapshot or metrics publication,
resume from that verified current digest. The runner recovers a missing or
mismatched same-step snapshot and regenerates metrics and exposure receipts from
the verified state. It does not repeat an already recorded evaluation. An
unevaluated state at an evaluation boundary still requires actual evaluation.
A wrong checkpoint digest or inconsistent parent/configuration fails closed.

## Exposure and evidence

Only isolated training uses the alternating family/recording deck; original
development/explicit family sampling is unchanged. Prior exposure IDs/families
are immutable inputs. The recording deck uses reviewed original recording
identity (not crop count) and retains all raw/family leakage guards. At 800
nominal per-role draws the exact frozen bank simulation increased speech
recording keys from 425 to 661, while covering all 310 sampling families;
effects went from 448 to 507 recording keys, covering all 368 sampling
families. These are **schedule** estimates, not successful training coverage.

Actual N1 read-only checkpoint at update 150
(SHA-256 `d95df6aea4b2314e5532dcba0f609541ce067e33303d3788aaff58de6de3ed6e`)
was separately audited without inference. Its first 100 successful updates are
a history prefix, not an independently evaluated step-100 checkpoint.

| History | Role | Successful draws | Original recording keys | Scored scene seconds | Total crop seconds | Unique indexed/raw seconds |
|---|---|---:|---:|---:|---:|---:|
| First 100 | Speech | 100 | 100 | 104.160 | 95.312 | 95.312 |
| First 100 | Effects | 100 | 100 | 104.835 | 85.833 | 85.833 |
| First 100 | Music | 25 | 16 | 28.585 | 23.644 | 22.999 |
| All 150 | Speech | 150 | 150 | 154.750 | 143.943 | 143.943 |
| All 150 | Effects | 150 | 150 | 150.545 | 122.805 | 122.805 |
| All 150 | Music | 38 | 18 | 41.170 | 36.898 | 36.253 |

First 100: publisher-original verified mapping covers 5.068 s speech,
52.406 s effects and 22.999 s music; 73.151 s speech and 13.118 s effects
are separately mapped DnR upstream annotated coordinates. Nineteen speech
and twenty-six effect recording identities are unresolved/mixed-coordinate;
they are not silently added to publisher-original union.

`exposure.json` distinguishes successful draw counts; scored scene duration;
crop duration including context/tail; geometric crop overlap with score;
interval-unioned index/raw native time; separately verified publisher/upstream
original coordinates; and conservative connected source components. Unmapped
or incomparable coordinate systems cannot inflate known original exposure.
Multiple intervals, recordings or scenes are not interchangeable counts of
independent families. These exposure audits are not evidence of learned quality.

## Lightweight checks

```bash
"$PYTHON" -m unittest test_recording_deck_curriculum test_continue_expanded_curriculum -v
```

The engineering fixtures test exact parent/config/optimizer contracts, split
constraints, schedule parity, interval-union accounting, crash-window recovery,
corrupt snapshot repair, idempotence, and nonmultiple final evaluation.
No neural training or renderer inference is launched by these tests.
