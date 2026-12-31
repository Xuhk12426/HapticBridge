# Managed source reference: bounded advisory capability

Base `1336b31d3ab0dfdeca1322100a50d6b7624ed045`. This is an explicit
research-only interpretation helper, not a generic automatic source
qualification, runtime adapter change, a catalog of expected labels, or an
activation mechanism. Current production calls do not supply the optional
`ManagedReferenceRequest`, so production prompts and routing remain unchanged.

## Why a numerical catalog alone is inadequate

Stock Daggerfall Unity v1.1.1 (`0038a1e61999ad2c73fb1f33b706cae9a88ec66f`)
[SoundReader.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/SoundReader.cs#L59-L105)
constructs clip labels with an integer source **index** and distinct bank
record ID. Its separate UInt32 overload converts a bank ID to an index; the
Int32 enum wrapper forwards the enum's value to the same loader. Thus matching
the record ID to enum constants would silently misidentify sources. A sound
replacement can receive exactly the same opaque clip label; a stock binary,
source slot name, or clip fingerprint alone does not prove it is unreplaced.

[PlayerFootsteps.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/Game/PlayerFootsteps.cs#L210-L218)
uses cached clips loaded through integer casts, so observing only enum calls
misses ordinary movement. [PlayerDeath.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/Game/PlayerDeath.cs#L164-L184)
uses the UI audio source for player-death sound playback. An owner named UI
is not sufficient evidence of menu interaction or haptic intent.

## Explicit contract

The host may opt into `ManagedReferenceRequest` only after independently
proving the exact normalized clip name format and loader relationship for
the exact selected immutable game/assembly. `ManagedReferencePin` has current
game ID/build, Generic runtime fingerprint, a safe scoped managed assembly
path, complete SHA-256 and MVID, exact enum name, enum-wrapper and integer-loader
method definition tokens and IL SHA-256, name-format prefix, upstream source
commit and path, and the format/loader relation proof hash. It is not read from
an arbitrary model tool request or automatically assembled from titles. The
lookup parses bounded managed PE metadata without loading/executing game code.
It checks the direct same-receiver enum→Int32 wrapper's exact accepted IL
shape, method signatures and enum underlying type. It does not independently
infer arbitrary loader-format semantics; that proof is a prerequisite pinned
by the known loader body digest. The format is explicitly bounded to normalized
`<prefix> Index <decimal> ID <decimal>` observations. Other formats, APIs, code
shapes and assembly versions remain unsupported, not guessed.

Each exact retained complete positive measured instance requires a separate
host-verified original-source receipt matching capture/session/instance/
generation, game/build/runtime/assembly, stable ID, observed name, index and
record ID. `OriginalUnreplaced` is a requirement for such a receipt, not a
fact inferred by this resolver. It must come from independent actual source
acquisition verification. No ordinary Unity feed currently supplies that
receipt; in particular ordinary Daggerfall clip names do not establish it.
The host must establish this provenance before passing the request. A digest
field identifies the corresponding proof but is not authentication by itself.
Unknown/replaced/aliased/conflicting/incomplete/out-of-scope data is withheld.
For multiple histories of one stable source, each must consistently verify;
no majority vote across conflicting or unverified histories. The work is
bounded to 64 MiB assembly, 4096 enum values, and 128 histories/receipts; no
external audio, model browsing, network access or additional dependencies.

The output `ManagedReferenceSymbol` provides source symbol, slot, record ID,
reference commit/path, assembly and proof digests, and a fixed limitation
statement. It contains no category or suggested tactile parameters. An
explicit optional research Profiler constructor request can expose this
record under **referenceSymbol**, including bounded current source summaries,
requested detail and independent review; `referenceAsset` remains exclusively
an actual OpenAL content-reference lookup. The absence of an approved
reference preserves the ordinary prompt serialization exactly. Its provenance
is part of the source evidence digest, not a second role clue. The existing
`DiscoveryEvidenceGate` and renderer activation paths are intentionally
unchanged; an opaque name plus this symbolic reference still cannot authorize
certainty. The tool uses neither previous sealed qualification labels nor
handwritten categories. No automatic stock Daggerfall profile follows.

A genuinely separate runtime-confirmed playback-use relation (actual exact
call edge, original source, instance, current scope, positive complete measured
history, independently pinned code role) may later supply corroboration.
Existing typed runtime/owner diagnostics cannot be rebranded as that proof.
A separate independent gate design and real held-out qualification would be
required; if it remains unavailable choose a genuine game with stronger
source-level context instead of weakening certainty.

## Verification scope

Controlled test command after an approved build:

```sh
dotnet build tests/SpatialLab/SpatialLab.csproj -c Release -m:1
dotnet tests/SpatialLab/bin/Release/net10.0/SpatialLab.dll managed-source-reference
```

The synthetic managed fixture exercises metadata proof scope, exact index vs
record ID, alias, unverified replacement, missing/duplicate and stale receipts,
assembly/hash/path mismatch, competing history and unchanged certainty gate.
No data from real game audio, private evaluation panels, or a semantic model
is used. Actual gap: no qualifying original-source receipt from the current
Unity adapter, no stock-game integration or learned classification claim.

Actual controlled verification on .NET SDK 10.0.405, Release, single MSBuild
job: initial compile succeeded and the targeted test passed; a nullable
warning was corrected and nested-enum rejection made explicit. Final clean
incremental build: **0 warnings, 0 errors** (10.04s); actual targeted test exit
0, `PASS managed source reference metadata-only index and original exact
scope; aliases, replacements, conflicts, mismatches and no certainty
(controlled only)`. No real-game receipt or model inference was performed.

### Follow-up independent review: advisory prompt and mutable evidence

The retained cache is a bounded, representative selection (at most 128
histories), not a complete inventory of all source lifetimes. An advisory
only describes the retained histories for which receipts were independently
established; an unretained or newly observed conflict may remain unknown. A
production caller cannot treat this evidence as whole-game semantic proof.

For this offline research helper the caller must hold a controlled immutable
installation snapshot. The full assembly SHA-256 is now rechecked at the end
of reference resolution and before/after each worker response whenever a
reference exists, rather than relying on the sampled game build stamp. The
bounded retained reference map is independently recomputed before profile
commit; changing or evicting any referenced retained evidence rejects that
attempt. These checks detect mutation at these boundaries, not arbitrary
concurrent replacement/restoration between checks. No installation lock or
runtime attestation is claimed.

The actual `Profiler.Run` path was tested with a scripted worker and three
identical controlled version-4 history fixtures, comparing no request,
invalid request, and valid advisory. No-request and invalid-request model
prompt, tool-schema and role byte sequences were identical. A valid advisory
appeared in the actual model-visible classification prompt, while the
classification schema and role stayed identical; an opaque source could
not request `inspect-discovery` or assert Impact/other unsupported certain
classifications. An initial fixture tried to inspect that opaque identity;
the real schema correctly rejected the request, so the regression now
explicitly requires the exclusion. The worker's Unknown/uncertain selection
remained non-rendering in actual digital replay. Appending bytes to the
otherwise pinned assembly during a worker response rejected the job,
disposed the worker and did not commit any profile. The first execution
needed a private writable HOME/XDG_RUNTIME_DIR for named mutex setup; no
application change was made for that sandbox-only error.

Final Release build (one MSBuild job): 0 warnings, 0 errors, 7.00 s.
Targeted executable exited 0 with both PASS markers. This is controlled
functional coverage, not actual local LLM inference, verified live original
slot provenance, physical haptics, or stock-game semantic qualification.
