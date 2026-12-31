# Intentional menu feedback: scoped digital route contract

User clarified that intentional menu feedback should not be excluded merely
because its source is UI. Music, dialogue, irrelevant UI and unknown sources
remain excluded. An emitter owner named `UI` is not evidence of an intentional
menu cue: stock Daggerfall Unity uses its UI audio source for player death
vocalizations as well.

## Implementation

The existing `Sound.Ui` enum/wire value remains unchanged. `Route` has an
optional `IntentionalUiEvidence` SHA-256 value; absent/null remains the old
behavior and is omitted from serialized legacy profiles. This is an explicit
selection of an independently reviewed certain UI classification, **not**
a semantic conclusion from a model's `Ui` label. The marker must match the
exact classification Evidence hash, exact event ID and authorized provider
provenance. It cannot attach to category defaults/wildcards, suppress routes,
stereo bands, mixed-stereo profiles, or legacy hybrid profiles. One selected
intentional route per exact source only. Changed classification evidence
requires renewed independent selection, not automatic transfer of authority.

Actual playback must match the validated source identity/context. Scoped
reusable runtimes require their exact typed runtime binding and live lease;
legacy sources require corroborating role metadata and current matching name/
bus/hint rather than a generic owner name. Positive UI cues require the
actual source's finite normalized spectrum. Measured native amplitude,
existing thresholds, envelopes, gain, projection, full-spectrum remapping,
common limiter and provider safety remain unchanged. There is no artificial
vibration floor or amplitude increase. Unpositioned trusted UI feedback can
remain centered; a genuine directional measurement retains existing steering.
Mute, explicit suppression, missing/contradictory metadata, unbound context,
stale events and revocation cannot create menu output. A previously accepted
cue's exact UI route and spectral envelope are cleared on subsequent authority
loss (including receipt revocation without any new packet). An ordinary valid
Stop retains its normal bounded release while the lease remains valid, but
a later revocation also cancels that release tail; physical routes are not reset. At bounded active
voice capacity, physical activity can reclaim the oldest UI voice; the
reverse cannot occur. Existing exclusive engine/fallback ownership and
native-authoritative paths are unchanged.

`HasPlayableRoute` includes this narrow rendering exception; runtime
physical ownership preflight and measurement exclude UI even when it has a
valid intentional route. A UI-only profile cannot activate partial ownership,
and an exact qualified UI cue cannot acquire or replace a physical lease.
Generic `Sound.Ui`, `Sound.Unknown`, music and dialogue do not grant ownership.
The cue may render when a legitimate physical engine path is already selected.
This avoids silencing deterministic fallback on the basis of isolated menu
feedback alone. Offline profile validation protects already
selected intentional UI cues; a local model can tune an existing validated
cue, but cannot create the marker merely by classifying `Ui` or choosing a
route. No new automatic semantic selector or UI selection workflow is
claimed. A source may remain unresolved; game-specific automatic
classification and actual menu qualification still require independent
source evidence and review.

## Controlled verification

```sh
dotnet build tests/SpatialLab/SpatialLab.csproj -c Release -m:1
dotnet tests/SpatialLab/bin/Release/net10.0/SpatialLab.dll intentional-ui-cue
dotnet tests/SpatialLab/bin/Release/net10.0/SpatialLab.dll nuisance-capacity
```

The fixtures exercise the actual deterministic renderer: quiet centered
positive cue, naturally stronger impact at equal route gain, directional
output, old legacy/wildcard UI silence, unrelated/contrary/missing metadata,
missing spectrum, zero, stale and below-threshold events, exact evidence and
scope, explicit suppression, serialized profile round-trip, distinct grip
activity under overlap, physical slot recovery under UI pressure, stop
release, active cached cue revocation on the next hop, contradictory metadata,
exclusive fallback, UI-only preflight and lease rejection, preserved V2 fallback
from actual audio, and positive scoped typed physical packet/lease ownership
with supplemental UI feedback.
An independent read-only review of the initial implementation identified
two gaps: cached UI envelope authority loss and UI-only partial ownership.
The targeted corrections and new regressions above address those cases.
These are controlled digital tests, not actual menu gameplay, independent
semantic model qualification, provider hardware or physical controller
measurements. The previously requested native-priority and mixed path behavior
are not redesigned.

## Corrective candidate targeted verification

Portable Linux, .NET SDK 10.0.405, Release, serial MSBuild (`-m:1`).
An initial build caught a test-only named argument typo (`ContextEvidence=`
instead of `ContextEvidence:`); corrected before final execution. Build and
both independent entry points then exited 0:

```
Build succeeded.
    0 Warning(s)
    0 Error(s)
PASS intentional UI cue digital weak/strong, scope, legacy, suppression, overlap, capacity, stop, exclusive fallback and runtime binding (controlled only)
PASS unrouted ambient voice capacity, explicit ambient mapping, stale nuisance ordering
```

This exact corrected suite checks that both active and stopped-but-releasing
UI cues stop on the next hop when the lease is revoked, without removing
an opposite-grip physical effect. It checks that contradictory legacy
metadata invalidates an already active UI route, ordinary Stop with a valid
lease releases normally, a UI-only profile cannot activate partial physical
ownership, exact measured UI alone leaves the actual V2 fallback PCM unchanged,
a separate typed physical event establishes ownership, and a later UI lease
cannot replace or revoke that physical ownership. No new independent gameplay
classification, physical controller test, or application activation follows
from this narrowly scoped test pass.
