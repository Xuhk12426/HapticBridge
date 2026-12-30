# Public event-instance bootstrap, FMOD 2.03+

This optional source-level bridge is for an existing, explicitly authorized mod host that **already exposes** a live public FMOD Studio EventInstance. It is not an automatic existing-game adapter and installs no hooks. The host still needs its own documented event exposure, pooled handle lifetime, update-thread and shutdown contracts. The bridge never creates a new Studio system or acquires an event by private reflection.

FMOD's [2.03 migration notes](https://www.fmod.com/docs/api/welcome-whats-new-203.html) and [revision history](https://www.fmod.com/docs/api/welcome-revision-history.html) specify that the public EventInstance-to-Studio-System getter was added in **2.03.00**. The [EventInstance API](https://www.fmod.com/docs/2.04/api/studio-api-eventinstance.html) documents the retrieval. Older wrappers/runtimes cannot safely use this feature. Compile `PublicEventHostBridge.cs` alongside the reusable RuntimeObserver against the actual game's managed FMOD binding; define HB_FMOD_203_PLUS only for an exact matching modern binding. Use the existing game host's own live event object and call on its normal update thread:

```csharp
// The host supplies an existing public live EventInstance and keeps the
// underlying FMOD system valid until its documented shutdown notification.
var result = PublicEventHostBridge.TryGetInitializedSystem(hostEvent, out var studio);
if (result == PublicEventHostStatus.Ready)
    observer = new RuntimeObserver(studio, newAbsoluteFeedPath,
        CoordinateConvention.Unknown);
```

The helper obtains the observed event channel group's Core system first, checks actual version against the exact compiled binding, then invokes the 2.03-specific getter and verifies both returned systems agree on the underlying Core handle. A starting/virtual event without a channel group is not proof of a usable runtime; retry only through the authorized host's bounded update schedule. A missing entry point, mismatched runtime, invalid event or unavailable system must result in deterministic fallback. Do not read stale event handles or invoke this helper in a mixer callback. Continue using RuntimeObserver's nonexclusive partial acquisition policy, independent version checks and explicit observer-disposal coordination. No raw audio capture or externally guessed position is added.

## Why the previously acquired Celeste 64 build does not qualify

The pinned Celeste 64 v1.1.1 game source, commit `bfc7a3ba6f35d25bd11b4c4bad749398f70034e2`, has a private Studio system and public event creation/play/description APIs, not public Studio-system access. The previously tested runtime copies contain the developer-export adaptation with .NET 10 and FMOD Studio **2.02.18**. Independent static inspection of the actually present native library shows no EventInstance-to-Studio-System entry point; the similarly named CommandReplay getter is unrelated:

```sh
nm -D /path/to/existing/celeste-runtime/libfmodstudio.so.13.18 | grep GetSystem
# FMOD_Studio_CommandReplay_GetSystem
```

The [Fuji mod loader's official site](https://fujiapi.github.io/) explicitly describes its separate replacement client, not a plug-in loader added to the unchanged stock game. Its [public Audio interface](https://github.com/FujiAPI/Fuji/blob/dev/Source/Audio/Audio.cs) retains a private Studio system, exposes event creation/description methods, and adds separate Core sound/music paths. Publicly documented [Fuji mod DLL support](https://github.com/FujiAPI/Fuji) is not equivalent to a native FMOD adapter or access to every Studio/Core sound. There is no local Fuji build; no new acquisition or game launch was performed. We do not qualify game-derived live PCM by reading public source alone. Existing permission for noncommercial mods is not a reason to use undocumented field access or replace an existing authorized audio runtime.

## Reproducible scoped evidence

Use already available authorized managed binding files. No SDK or game assets are included:

```sh
dotnet run --project tests/FmodPublicEventHost/FmodPublicEventHost.csproj -c Release \
    -p:FmodBindings=/path/to/existing/actual/2.02.18/bindings
dotnet run --project tests/FmodPublicEventHost/FmodPublicEventHost.csproj -c Release \
    -p:FmodBindings=/path/to/existing/public/2.03.15/bindings -p:DefineConstants=HB_FMOD_203_PLUS
dotnet run --project tests/FmodPublicEventHost/FmodPublicEventHost.csproj -c Release \
    -p:UseModelFixture=true '-p:DefineConstants=HB_FMOD_203_PLUS%3BHB_FMOD_MODEL'
```

Executed on cloud .NET 10.0.405:

- Exact existing Celeste managed 2.02.18 wrapper: compiled and ran, PASS `UnsupportedVersion`. No native call.
- Existing previously acquired official managed 2.03.15 wrapper: compiled and ran, PASS `InvalidEvent` for default/empty event. No native call.
- Behavioral model using the exact production bridge source: PASS older reported native version cannot invoke modern getter, unready event group, mismatched Core identity, missing entry point, and matching-model success. This checks control flow only; the stub does not qualify a modern native runtime.
- Actual local 2.02.18 ELF export table: System getters and CommandReplay getter present, EventInstance getter absent. No modern matching native runtime was available and no download was attempted.

The positive live-system path is not yet runtime verified. A separately permitted existing 2.03+ title with a supported public mod interface exposing an actual live EventInstance must validate version mismatch, startup without a channel group, duplicate/reused instances, exact returned Studio/Core identity, source observation, listening transparency, emitter retirement and independent held-out gameplay. This does not change automatic game support status.
