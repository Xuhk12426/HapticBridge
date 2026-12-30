# Reusable FMOD Studio Mono observer (experimental)

This is an optional, narrowly scoped source-acquisition component for an
**existing authorized/offline Unity Mono game with already permitted BepInEx
loading and public FMODUnity RuntimeManager**. It is not a generic native FMOD
injector, IL2CPP adapter, or proof that arbitrary retail games expose the
runtime. It does not require edits or a rebuild of game code. The plugin
must be compiled against the game's own managed FMOD types, not a bundled
copy of a vendor binding. No FMOD or BepInEx binary is distributed here.

## Acquisition and limits

- The plugin searches only already loaded assemblies for the public
  FMODUnity.RuntimeManager type, confirms its public IsInitialized property,
  and requests StudioSystem only after initialization. It rejects mismatched
  managed type identity and exact native FMOD version/binding number. It
  never initializes, updates or releases the game's Studio system.
- The scoped observer samples actual active EventInstances discovered with
  documented bank/event/instance enumeration. It preserves stable 16-byte
  event GUIDs, available authored paths, a separate runtime instance identity
  and start/update/stop activity. Classification is Unknown, not guessed
  from source names. Snapshot events are excluded as mixer controls, not
  classified physical sounds.
- It attaches FMOD's built-in pass-through FFT node at the individual event
  channel-group tail, enables output RMS metering **only on its own DSP** and
  emits measured channel-energy RMS plus normalized relative spectral power
  in the shared 14 analysis bands. There is no raw PCM recording or gain,
  mute, channel-matrix, playback or source-volume modification.
- Positional output requires a single verified listener, the event's actual
  3D attributes, a matching listener mask and an independently confirmed
  coordinate convention. Use HB_FMOD_STUDIO_COORDINATES=LH or RH only after
  verification of that game's runtime configuration; absent/unknown means
  no claimed direction. The math deliberately does not infer handedness.
- Polling runs on the game update thread, at most once per 20 ms. Inventory
  is refreshed every 5 s and at most eight event descriptions are inspected
  per poll; caps are 64 banks, 512 descriptions, 64 playing instances per
  event and 32 tracked active instances. These bounds and the 2048-sample FFT
  (~43 ms at 48 kHz) mean short events may be missed. Post-event DSP spectral
  power may include instruments or layered sounds mixed within one event;
  it does not establish per-instrument isolation. Low frequencies below
  the first true FFT bin cannot be resolved separately. Polling is not a
  5 ms playback timing guarantee. Actual metering/FFT availability may
  vary even while an event is running.
- The producer **never advertises exclusive rendering ownership**. Optional
  nonce-bound measured runtime health is separate from ownership. It stops
  reporting paused, virtualized, invalid, disconnected or stopped instances;
  it stops publishing when the runtime disappears. Output expiration in the
  consumer remains necessary. The owned DSP is detached and released when
  possible, without invoking stale native handles after runtime shutdown.
  Source-group lifecycle and handle reuse can still occur between polls.
  Restart after a destroyed runtime requires a fresh session.
- This adapter is unsuitable for protected multiplayer/anti-cheat, games
  whose mod policy disallows extensions, native-only or stripped/inaccessible
  runtime wrappers, incompatible bindings, IL2CPP, and unverified audio
  graph layouts. A successful file scan or compile is not integration.

## Local installation (candidate only)

Only use this on a private authorized offline game copy and an independently
approved existing BepInEx installation. The helper uses the project's
existing Unity Mono inspection and reparse-point/path checks (currently
2019.4.40f1 and 2022.3.5f1 layouts). Use the installed player's FMOD managed
binding DLL name(s), not vendor downloads; a compiler must target the
player's managed profile. It refuses existing adapter/descriptor conflicts,
creates only its plugin and incomplete descriptor, and records hashes.
The host's exact reuse/authorization/activation policy still needs runtime
identity qualification for this new adapter family. This candidate manifest
does not grant exclusive rendering or constitute a supported-game claim.

```sh
python integrations/runtime-fmodstudio/setup.py /path/to/player.x86_64 \
    --install-authorized-offline --compiler /path/to/csc-wrapper \
    --binding FMODUnity.dll
# Use --fft-203 only for matching 2.03 bindings.
# Some games compile FMOD into another managed assembly: specify the actual one.
# Launch via the authorized loader using a new absolute HB_EVENT_FEED path.
# Optionally supply a valid HB_RUNTIME_FEED_SESSION nonce.
python integrations/runtime-fmodstudio/setup.py /path/to/player.x86_64 \
    --remove-authorized-offline
```

## Verification evidence and reproduction

Compile checks (cloud, actual Unity 2019.4 Mono/BepInEx 5.4 player references):
public managed FMOD wrapper revisions **2.01.23**, **2.02.05**, **2.03.15**.
The 2.03 wrapper itself requires C# 8; observer/plugin compiles with C# 7.3
and HB_FMOD_203_PLUS. Older wrappers compile without that define. Compiling
against wrapper sources in these checks does not qualify a stock game.
For actual installation use the game's own compiled assembly.

Create a local fixture build using matching authorized FMOD 2.02.18
bindings and native binaries already available in a private Celeste64
game/runtime copy. No game assets or binary dependencies live here.

```sh
dotnet build tests/FmodRuntimeStudio/Fixture.csproj \
  -p:FmodBindings=/path/to/game/Source/Audio/FMOD -o /tmp/hb-fmod-fixture
dotnet /tmp/hb-fmod-fixture/Fixture.dll
python tests/FmodRuntimeStudio/test_setup.py
# From separate empty private working directories for each invocation:
LD_LIBRARY_PATH=/path/to/game/runtime dotnet /tmp/hb-fmod-fixture/Fixture.dll \
  transparent baseline
LD_LIBRARY_PATH=/path/to/game/runtime dotnet /tmp/hb-fmod-fixture/Fixture.dll \
  transparent observe
# Compare fmodoutput.wav in both directories (no exported game audio needed).
LD_LIBRARY_PATH=/path/to/game/runtime dotnet /tmp/hb-fmod-fixture/Fixture.dll \
  /path/to/game/Content/Audio event:/sfx/general/bubble_travel_loop observe
```

Observed results on actual Linux x64 FMOD 2.02.18 runtime:
- Math fixture passed: .3/.4 channel RMS -> .5 joint level; LH/RH right
  vectors with +Z forward, unknown convention has no direction, low/high
  band mapping. Actual physical direction and controller fidelity not tested.
- Deterministic original synthetic tone fixture through actual FMOD Core
  mixer and the production CreateAnalysisNode helper: 94 nonzero output RMS
  reads, 120 FFT data reads; baseline and observer WAV files had identical
  SHA-256 `9d7e2254a63621963472f34ad6aab16c7afc90ef7e6560547cdf66f1b9e2cfbd`.
  This is a one-signal digital transparency check, not all DSP configurations.
- Existing game sound-effect bank fixture (not gameplay): discovered
  `event:/sfx/general/bubble_travel_loop` without a classification allowlist,
  30 measured spectrum frames, 8 refreshed Start records, 23 Updates,
  1 Stop, 105 unavailable polls, correct Unknown/FmodStudio provenance,
  zero exclusive ownership markers. The measured effect was not verified
  as a positioned 3D instance. Do not report this as complete source coverage.
- Three installer unit tests passed: conflict refusal, hash-checked removal,
  and no owned files after compile failure. Fixture/mock only, not actual
  installer qualification.

Outstanding: identify and obtain independently authorized stock FMODUnity
Mono games with each exact runtime version, verify loaded wrapper/module
identity, launch actual gameplay through the permitted mod loader, compare
source-instance coverage against a separate truth panel, verify transient
and layered-source handling, 3D movement/listener coordinates, sustained
overhead, fresh-runtime recovery, gameplay audio transparency, native
priority, and physical controller output. Two independent stock games
(using the same unchanged adapter) remain unqualified. Native-only FMOD
Studio/other versions require a separately authorized interface. No
license purchase or prohibited game modification is implied.

Official references: [RuntimeManager public API](https://www.fmod.com/docs/unity/api-runtimemanager.html),
[Studio system lifecycle](https://www.fmod.com/docs/api/studio-api-system.html),
[event description](https://www.fmod.com/docs/api/studio-api-eventdescription.html),
[channel-group API](https://www.fmod.com/docs/api/core-api-channelgroup.html),
[DSP API](https://www.fmod.com/docs/api/core-api-dsp.html).

For an authorized existing host that exposes a public live EventInstance but
not the initialized Studio system itself, see [public EventInstance bootstrap](PUBLIC_EVENT_HOST.md).
FMOD added this getter in 2.03.00; the exact available Celeste64 runtime
2.02.18 does not have it. This source-level bridge is gated by actual native
version and same-Core-system identity before returning an initialized handle.
It does not itself obtain a live event, qualify an existing game, or change
automatic integration status.
