# Native SDK-side event exporter (developer integration source)

This optional C++17 source is for **authorized game and SDK-sample source**, not
arbitrary installed games. It only exports semantic event IDs, local instance IDs,
normalized horizontal pan, declared strength and phase. It neither injects into
other processes nor imports vendor code. The game continues owning all audio.

- `Feed.hpp`: generic exporter, bounded worker/file, exclusive creation,
  coordinate projection and per-playback lifecycle. Compiled and tested without
  an SDK using `tools/test-native-event-feed.sh` (C++ → actual .NET decoder/renderer).
- `FmodStudio.hpp`: source adapter for the FMOD Studio 2.04 native API. It polls
  real owned event playback state, pause state, listener selection and event/listener
  position from the SDK on the update thread.
- `Wwise.hpp`: source adapter for the SoundEngine API's PostEvent playing ID and
  end-of-event callback, using transforms the game itself submits to the sound
  engine. A successful post is acceptance, not proof of an audible voice; the
  game must publish calibrated audible level and correct listener association.

Version-specific qualification is tracked in the engine compatibility matrix.
FMOD 2.02.18 managed integration runs in actual Celeste 64; OpenAL has actual
Marathon 2 qualification. Wwise source interfaces compile against the exact
2016.1/2017.1/2017.2 public SDK headers, but no Wwise vendor runtime or game
has been qualified. Unreal/XAudio2 remain source-level boundaries with scoped
fixture/header tests. Build with a separately licensed matching SDK supplied
locally by its owner. No vendor binaries, models or banks are included. No
generic retail-game compatibility is claimed.

## FMOD sample usage

In the game's own event lifecycle/update code, keep the event instance valid until
you stop tracking. A one-shot that starts and ends between polling intervals can
be missed; use the game's own actual playback-start transition if its existing
callback system already supplies it, and keep the instance owned until the stop.
Do not invoke the exporter on the mixer thread.

```cpp
#include "FmodStudio.hpp"
// Game initialization, in a trusted developer-owned local directory:
hb::Writer writer(newPrivateLogPath, hb::Adapter::FmodStudio, 8000000, true); // rolling, dedicated live log
hb::Voice cue(writer, "vehicle.engine", hb::Category::Engine);
// After the game owns an event and starts playback, on its update thread:
// listenerRight is the game's normalized right vector in the same SDK basis.
// level is authored, normalized to 0..1, not a guess based on firmware output.
hb::pollFmod(cue, *ownedEvent, *ownedStudio, selectedListener,
             listenerRight, level, confidence);
// Before the game releases/reuses the old SDK handle:
cue.end();
```

Use only a listener the event actually targets. Recompute the right vector as
the listener rotates. FMOD's coordinate conventions must be checked in the
actual sample, not assumed. Poll at 20–50 ms; the receiver expires stale voices.

## Wwise sample usage

Use the game's registered object and authorized authored event ID. The cookie
must remain valid until the sound engine has delivered its end callback or
has been shut down with callbacks quiescent. Keep **one stable cookie per
PostEvent**, not one reused cookie per sound name. If your game already has an
end callback, set the matching `WwiseEndSignal.ended` flag within that callback using its own cookie design
rather than replacing callbacks needed by the game. Never call the writer
from the callback. The callback sets only an atomic completion flag.

```cpp
#include "Wwise.hpp"
hb::Writer writer(newPrivateLogPath, hb::Adapter::Wwise, 8000000, true); // rolling, dedicated live log
hb::Voice cue(writer, "footstep", hb::Category::Impact);
hb::WwiseEndSignal signal; // lifetime controlled by game, no moving/reuse
AkPlayingID playing = hb::postWwise(authoredEventId, registeredObject, signal);
// In the game update loop, use its actual source and associated listener
// coordinates from the same SetPosition/SetListeners calls:
hb::pollWwise(cue, playing, signal, level, confidence,
              hb::Spatial{source, listener, listenerRight});
// Before exporter shutdown:
cue.end();
// Keep signal alive until callbacks have completed. Do not stop game audio
// solely to remove HapticBridge.
```

Multiple instances need separate Voice and callback state. No position or
confidence? Pass `std::nullopt`; confidence is capped and no direction is invented.
Do not keep the adapter active in unintended competitive/online games. Stop all
exporter update calls, end voices, and close the writer when removing the feed.
The writer never edits game files; use a new log on reattach. The game can run
normally without this optional exporter.

The worker uses bounded buffered records, rejects invalid numeric inputs,
does not truncate a preexisting file and reports overflow via dropped/full/failed. With the optional fourth constructor argument `rolling=true`, the worker rewrites only its own exclusively created file handle at capacity, retains no old segment, emits a monotonically increasing JSONL epoch marker, and reports rollovers(). For long sessions use this mode with the authoritative Start heartbeat; default false preserves the original halt-at-capacity behavior. Do not use rolling mode for archival or shared logs.
Queue pressure preferentially sheds updates for a lifecycle record, but transport
is not lossless; missing Stop expires after 100 ms. A long filesystem stall can
delay close while the background worker drains; never call close on an audio
callback. Windows exclusive-create/reader-sharing code must be checked in the
actual Windows SDK sample.

Official API references: [FMOD Studio EventInstance](https://www.fmod.com/docs/2.04/api/studio-api-eventinstance.html),
[Studio System](https://www.fmod.com/docs/2.04/api/studio-api-system.html),
[Audiokinetic integration overview](https://www.audiokinetic.com/download/documents/TheWwiseApproach.pdf).
See [the receiving protocol](../../docs/AUTHORIZED_EVENT_FEED.md).

### Actual SDK header support (overnight corrective milestone)

WwiseSourceEffect.hpp implements the actual in-place effect interface for the
tested 2016.1.0.5775, 2017.1.0.6302 and 2017.2.0.6500 header versions. The
game developer supplies a registry and an approved node resolver at its own
plugin factory. Compile against the exact licensed SDK; use the owner's
allocated plugin and registered company/plugin IDs, then author it on the
isolated physical sound nodes, never a mixed bus. No registration ID is
appropriated or guessed. The 2017+ implementation cross-checks the actual SDK
node ID; older headers require the game-owned node declaration. TimeSkip,
Reset, final buffer and Term preserve lifecycle without changing listening
PCM. The game update thread drains the registry and publishes the authorized
event identity, source/listener relationship and appropriate normalized gain.

tools/test-wwise-sdk-headers.sh /path/to/matching/SDK/include compiles and
exercises the real SDK data/interface types with fixture contexts, then runs
the actual HapticBridge renderer. It does not execute the Wwise sound engine.
The exact three tested versions pass; the developer-specific registered
runtime, authoring plugin/banks, actual playable game and physical controller
remain separate requirements. No proprietary SDK file is in HapticBridge.

## FMOD Ex legacy version

FmodExSnapshotPump.hpp is a separate read-only FMOD Ex C API acquisition boundary using actual isolated channel wave data, audibility and authored pan; the bounded spectrum/instance publisher is shared in SourceSnapshotPump.hpp with OpenAL. The developer-source Galaxy Forces V2 1.85 adapter has actual 4.44.27 native game qualification through the production renderer (two gameplay runs). See galaxy-fmodex/README.md for exact authorized source provenance, build flags and local verification. This is not FMOD Studio and is not an arbitrary retail injection mechanism. No proprietary SDK runtime is distributed by HapticBridge.

### Wwise owner-side source publisher

WwiseSourcePublisher.hpp connects the existing transparent WwiseSourceEffect /
WwiseVoiceTapRegistry to the shared native JSONL writer and normal HapticBridge
renderer. Register the source effect in the licensed exact SDK and author it
on **individual game-owned source voices**, never an audio bus. In a single
non-mixer owner worker, call publisher.poll(resolver) with a resolver for the
exact SDK playing ID, game object ID, sound node ID and plugin-instance serial.
It returns separately validated game-owned context: optional authored ID,
category (Unknown by default), optional source metadata, measured effective
linear gain or explicitly already-applied gain, and the actual selected
listener/source transform if available. Missing gain or invalid spatial
metadata is rejected, not guessed. Opaque SDK node IDs are preserved for
offline discovery. Different voice instances under one playing ID remain
separate. The observer never alters listening output. Unknown events remain
silent until validated engine-path profiling. A healthy producer heartbeat
starts only after a real nonzero measured source spectrum, never from file
detection or an empty callback. A polling worker without actual fresh
source evidence must not repeatedly renew ownership. Pass the optional
second parameter `freshEngineHealth=true` only when the game owner has
fresh, authoritative SDK update/acquisition health (including a genuine
quiet/idle game). Default false is safe; it expires the lease after
stalled source callbacks. An established active voice with no new valid
window for 100ms is stopped and counted in the stalled diagnostic; a
subsequent measured source can re-establish ownership. Never supply this
flag just because the poll function is running. Stop the SDK callbacks before closing its
owner/publisher. The non-mixer worker's short queue mutex does not enclose disk
I/O; no locks, allocation, I/O or inference are added to the audio callback.

Important version detail: the shipped public 2016.1 header describes
GetDownstreamGain for a voice as including effective dry-path gain/attenuation,
while the checked 2017.1 and 2017.2 headers document returning unity for an
actor-mixer voice because it can feed multiple mix chains. This is not a
portable measured voice-gain API across versions. In those generations the
developer must supply an applicable measured/authored effective gain, or
explicitly establish that the observed buffer already includes it. Do not
silently use a unity placeholder. If listener assignment is ambiguous, omit
coordinates. The source owner is responsible for representing any separately
authored sends or multiple listeners without duplicating source effects.

Reproduce the source/interface qualification against each licensed SDK include
root: compile tests/NativeEventFeed/wwise-source-publisher.cpp with C++17,
pthread on Linux, and the exact headers; run it on a new JSONL filename; run
SpatialLab's wwise-source-publisher command on that trace. Actual public
vendor header generations 2016.1.0.5775, 2017.1.0.6302 and 2017.2.0.6500
passed the two-concurrent-voice fixture, separate opaque/known identities,
exact half amplitude when an effective gain halves, missing-gain rejection,
silence, Stop, and production decoder/renderer. This verifies the code and
wire against real SDK **headers** and controlled source buffers. It is not a
linked AkSoundEngine runtime or actual playable-game qualification.
