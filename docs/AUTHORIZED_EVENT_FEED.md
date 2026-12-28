# Authorized developer event feed (prototype v1)

This is a real file-to-production-renderer transport and reusable .NET and native C++ publishers for developer-authorized games or SDK samples. See [native source adapters and integration examples](../integrations/authorized-native/README.md). It is **not** automatic FMOD/Wwise support. A game's own plugin or source must supply its actual event instances and positions using documented SDK access. Detecting DLLs and bank files is inventory only. Never inject into protected games, intercept an unrelated process, bypass anti-cheat, or copy proprietary vendor SDK binaries into this repository.

## User workflow

1. Select a trusted private offline game in Game library. In Advanced select the correct event-log format: Luanti private development log, Authorized JSONL generic, FMOD Studio exporter, or Wwise exporter. Attach the producer's explicitly generated `.jsonl` file. The file is read-only to HapticBridge. Save Automatic or local spatial mode. Universal and legacy V1 do not need an adapter.
2. Start the producer before selecting the file; HapticBridge tails **new records only** and does not replay prior logs. After producer restart/rotation, explicitly reattach a fresh file. New events need a start, followed by fresh updates while active (suggested 20–50 ms cadence) and a stop. Receipts expire after 100 ms if updates stop. The receiver coalesces pending updates for the same instance while retaining an undelivered Start, and prioritizes lifecycle messages over excess updates in a bounded 64-record queue (32 drained per render). Up to 32 active event instances are tracked. Queue pressure or stale timeouts can still drop events; this is not a sample-accurate guaranteed-delivery protocol.
3. Route generic authorized Impact and Engine events through bounded default category routes. An explicit event ID route takes precedence. Dialogue/music/unknown are not default actionable metadata. Missing/uncertain direction remains neutral/low-confidence, not invented 3D. Ordinary stereo fallback remains available.
4. Developer labels are declarations, not authentication, vendor certification or proof of retail-game compatibility. Never attach an untrusted or shared log. Remove the feed by detaching it, stopping its producer and deleting only the developer-created log if desired; there is no automatic game modification. The existing reversible Luanti mod lifecycle remains separate.

## Versioned records

UTF-8 JSON Lines, each record at most 2048 characters, PascalCase keys and named enum values. Strict duplicate/unknown property rejection. Increasing positive `Sequence` within one attached file, positive `Instance`, bounded ASCII `Id` (64 characters; letters/digits/underscore/hyphen/period), `Phase` Start/Update/Stop, `Category` Impact/Engine/Ambient/Bright/Dig/Dialogue/Music/Unknown/Any. Author-declared level and confidence from 0–1. Provide either normalized listener-relative pan -1..1 **or** all three finite three-element vectors `Source`, `Listener`, `ListenerRight` in the same coordinate basis. The right axis must be approximately unit-length. For a coincident source use neutral pan. Raw coordinates are not retained in the renderer event or observation; pan is a horizontal projection, not source depth or elevation. The reader uses local receipt time to avoid trusting arbitrary producer clocks. No claim of hardware or SDK timestamp accuracy.

Example for a developer-owned FMOD sample, not evidence of an FMOD runtime installation:

```json
{"Version":1,"Adapter":"FmodStudio","Sequence":1,"Id":"footstep","Instance":10,"Phase":"Start","Category":"Impact","Level":0.4,"Confidence":1,"Source":[2,0,0],"Listener":[0,0,0],"ListenerRight":[1,0,0]}
{"Version":1,"Adapter":"FmodStudio","Sequence":2,"Id":"footstep","Instance":10,"Phase":"Update","Category":"Impact","Level":0.35,"Confidence":1,"Pan":-1}
{"Version":1,"Adapter":"FmodStudio","Sequence":3,"Id":"footstep","Instance":10,"Phase":"Stop","Category":"Impact","Level":0,"Confidence":1,"Pan":-1}
```

An Update or Stop without a matching Start/ID is ignored. A writer must allocate unique instance IDs for concurrently active events. Independent exact-ID mappings remain scoped by the selected game/build.

## Developer SDK boundary

`AuthorizedEventPublisher` in HapticBridge.Core accepts typed explicit event callbacks and writes a new log on a bounded worker queue. A callback only enqueues data, with no synchronous file writes or vendor calls. It rejects invalid numeric inputs, boundedly drops overflow, does not overwrite any existing file, and caps output at 8 MB by default (1 KiB–64 MB configurable). Observe Dropped, Full and Completion, stop/recreate a fresh log when full, dispose on shutdown. Data is a developer-controlled local log; do not store sensitive game text, filenames or player identities. Do not retain or distribute logs unnecessarily. A game does not need to reference .NET 10: any authorized producer can write the documented JSONL protocol. The direct .NET publisher is a convenience for compatible developer samples.

```csharp
await using var output = new AuthorizedEventPublisher(
    newLog, EventAdapter.FmodStudio);
// Called by your own sample's authorized game event ownership code:
output.TryPublish("footstep", 10, Phase.Start, Sound.Impact, .4, 1,
    source: new(2, 0, 0), listener: Vector3.Zero, listenerRight: Vector3.UnitX);
output.TryPublish("footstep", 10, Phase.Update, Sound.Impact, .35, 1, pan: -1);
output.TryPublish("footstep", 10, Phase.Stop, Sound.Impact, 0, 1, pan: -1);
```

### FMOD Studio integration wiring (requires licensed SDK and authorized source access)

- The game's own event creation/management code has the instance handle. Use documented [EventInstance callbacks and 3D attributes](https://www.fmod.com/docs/2.04/api/studio-api-eventinstance.html), [Studio System listener APIs](https://www.fmod.com/docs/2.04/api/studio-api-system.html) and [3D events](https://www.fmod.com/docs/2.04/api/studio-api-3d-events.html).
- At the game's successful Start callback or equivalent authored lifecycle transition, allocate a stable local integer and map the authored event to a harmless semantic identifier and Impact/Engine/etc. Take the event position from the owning instance's get3DAttributes and listener from the correct Studio System listener (do not assume listener zero if multiple listeners are active). Derive a normalized right axis from the game's coordinate convention, verify left/right in sample. Publish updates from the game update thread, and Stop from the owned instance's actual stopped transition. Avoid SDK calls or blocking writes inside audio callbacks; dispatch to the game's safe owning thread as required by SDK documentation. Treat volume/attenuation mapping as a calibrated author decision; an FMOD property is not a physical actuator level.
- The source adapter in `integrations/authorized-native/FmodStudio.hpp` now polls an owned event instance, playback state, pause, selected listener and actual 3D attributes. The generic native exporter is compiled and replayed through the production decoder and renderer; the FMOD-specific header still needs a matching licensed SDK build and actual sample integration. No foreign-process hook is present.

### Wwise integration wiring (requires licensed SDK and authorized source access)

- Use the game's own `AK::SoundEngine::PostEvent`/playing ID, registered game object positions and listener positions/orientation, with the sample's end-of-event callback. [Audiokinetic integration overview](https://www.audiokinetic.com/download/documents/TheWwiseApproach.pdf#page=1). The game must track the listener association and game-object transforms it passes to the SDK. Do not assume a bank or event name reveals a runtime voice's audible position.
- Publish Start keyed to the valid playing ID, periodic Update using the actual source/listener transforms and declared attenuation/level, and Stop when the playing ID ends. Use the correct coordinate basis; stereo sign and independent concurrent IDs must be checked against the sample's known motion. If the API does not expose a required field, omit it or mark it uncertain; do not reconstruct unavailable metadata.
- The source adapter in `integrations/authorized-native/Wwise.hpp` posts through the actual SDK API and registers a minimal end-of-event atomic callback; game-owned transforms and stable callback cookie lifetime are explicit. This header is source-level only until compiled against a matched SDK. No proprietary SDK, bank decoding or generic Wwise hook is shipped. Local qualification requires an authorized sample then a permitted real game separately.

## Test evidence

`dotnet run --project tests/SpatialLab -c Release` includes AuthorizedFeedTests: strict validation, wrong adapter and duplicate/oversized rejection, coordinate projection, stale/orphan lifecycle, no unwanted dialogue/unknown output, actual file publisher → consumer → production SpatialEngine, bounded publisher/file checks, and distinct event snapshot identities. The fixtures are authored test producers, **not a real FMOD/Wwise SDK or retail game**. Local Windows must compile the authorized vendor sample, compare real received event IDs/lifecycle/positions against the game's own ground truth, test output and removal, and measure WASAPI and end-to-end latency. Existing Luanti and OpenAL evidence retain their previous partial classifications.

Native producer interop: run `tools/test-native-event-feed.sh` on a host with C++17 and .NET 10. It exclusively creates both source-labelled files, checks concurrent instance IDs, updates, reused event names, invalid inputs, caps and unknown direction, then tests them through the actual .NET decoder and renderer. It is not a vendor SDK test.

## Corrective transport and hybrid rendering

The follower opens the current pathname on a bounded worker poll, verifies a short consumed-byte checkpoint and watches filename replacement. It does not replay historical contents on first attachment; a newly created replacement resets the decoder, discards queued old records, and establishes a new local generation. Old emitters are invalidated on a new generation and otherwise expire after 100 ms. Missing Start records remain ignored; when a producer is restarted or rotates after reaching its quota, it must re-emit Start for each live instance. The clock retains up to eight real capture blocks during synthetic rendering; overflow and excessively stale blocks are counted rather than silently substituted with silence. Game Library displays feed and capture counters.

A metadata route no longer disables unrelated stereo fallback. Same-class/same-side target budgets are conservatively deduplicated while other acoustic effects remain. This cannot distinguish an independent acoustic cue overlapping the metadata's exact class and direction. Producer-supplied source identity does not provide per-source PCM.

### OpenAL 1.1 authorized runtime adapter

The new `integrations/authorized-native/OpenAL.hpp` polls an actual developer-owned AL source on the owning context thread, after the game's normal AL error handling. It reads playing state, source position, source-relative flag, listener position and orientation. For a world-space source, right = normalized cross(forward, up); for listener-relative sources, use the listener's +X. The caller must identify a genuinely spatialized mono voice and provide semantic category and normalized authored level; stereo/nonspatial voices have uncertain direction. Pause/stop and released sources terminate their local voice. Do not call from another game's process, arbitrary context or audio callback. See the [OpenAL 1.1 specification](https://www.openal.org/documentation/openal-1.1-specification.pdf), sections 4.3–4.4.

Select the OpenAL exporter label in the Game Library. The actual C++ SDK test, unlike previous source-label-only tests, creates a controlled OpenAL Soft null-output context and real AL source, changes its position and listener orientation, pauses/resumes and stops; export travels through the production decoder and renderer. Run `tools/test-openal-event-feed.sh` with OpenAL public development headers and runtime. Optional `OPENAL_INCLUDE` / `OPENAL_LIB` point to explicit local installed paths. It does not establish compatibility with an arbitrary installed OpenAL game.

Native `Voice::tick` and .NET `AuthorizedEventPublisher.CreateVoice` repeat authoritative Start for the same playback instance approximately every 80 ms while active. The consumer still rejects orphan Updates; a late attach can now recover at the next live Start without historical replay. Stop or producer loss expires by the bounded 100 ms freshness rule plus release. Use one shared publisher per selected file and one Voice per owned simultaneous playback; do not mix manually allocated IDs and automatic Voice IDs. Multiple processes or unrelated producers must not append to an explicitly selected log. Independent producer multiplexing is not claimed.

An explicit profile event route with `Suppress=true`, a bounded EventId and optional EventProvenance suppresses matching **metadata** even if a generic category route would render it. It does not assert the corresponding acoustic waveform is removable from stereo; unrelated acoustics remain eligible. The current renderer still cannot uniquely separate independent identical-direction/class overlapping signals.

### Other developer-owned middleware routes

- **Unity**: the documented [AudioSource](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/AudioSource.html), [isPlaying](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/AudioSource-isPlaying.html) and [spatialBlend](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/AudioSource-spatialBlend.html) APIs expose component playback and 2D/3D blend, not individual overlapping one-shot identities or proprietary mix events. A game author must assign its own per-playback ID/listener transform, category and level; export the generic JSONL protocol. Unity's runtime may not load a .NET 10 assembly, so use its supported plugin/PInvoke or game-owned writer rather than assuming compatibility. No Unity project or runtime compiled here.
- **Unreal**: [UAudioComponent::GetPlayState](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/Components/UAudioComponent/GetPlayState?application_version=5.5) and [FAudioDevice::GetListenerPosition](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/FAudioDevice/GetListenerPosition?application_version=5.5) can be called from an authorized game's own compatible engine integration. Component playback state may encompass multiple sounds; use the game's explicit playback ownership and listener selection. Do not infer individual source identity from a component name. No Unreal runtime support asserted.
- **XAudio2/X3DAudio**: [Microsoft's documented integration](https://learn.microsoft.com/en-us/windows/win32/xaudio2/how-to--integrate-x3daudio-with-xaudio2) has game-owned X3DAUDIO_LISTENER/EMITTER before the calculation and source voice [GetState](https://learn.microsoft.com/en-us/windows/win32/api/xaudio2/nf-xaudio2-ixaudio2sourcevoice-getstate) for queued samples. Querying XAudio2 alone does not reconstruct missing world transforms, and callbacks must not do file I/O. An authorized game can call the generic C++ writer from its owning update thread. Windows compile/sample required, not a functional adapter claim.
