# Actual existing OpenRA 1.23.1 observation-only gameplay

Independent existing title: OpenRA Red Alert release-20250330, official Linux
x64 portable distribution. The previous untouched stock baseline used the
bundled OpenAL Soft 1.23.1 and completed normal local skirmish play. That
baseline played Nine Lives; the adapter run's actual default map was
Ridges. No matched event/workload or listening waveform comparison is
inferred between separate game sessions.

## Exact runtime and original file preservation

- Stock app-local `soft_oal.so` SHA-256:
  `8f284ef74e7f2dce92d35401d90c4f69b94753e5f88fc3613cc4fb790731ef83`.
- Controlled-qualified private replacement OpenAL Soft 1.23.1 SHA-256:
  `3d8b1b2a4c15038b370b957162c72bd47a1c2292d798421eeed292b654752197`.
- Original OpenRA ELF x64 SHA-256:
  `130bb1bd6e66e6ffc6a1cb13c2acff635c56663f7727468f805ac16759ce147c`.
- Original full 1,350-file manifest, before/after SHA-256:
  `1cde5b51ca1a358cc68673c7e6882d6ffa96377250e3aaf60322993d80b5be3e`.
- 1,311-file private candidate-copy manifest, before/after SHA-256:
  `f47bc57f4bb6e33a8b20db96e4fa108e61660b8b899f48489745ef225280f7d7`.
- All relative path sets matched between original extracted software and
  private copy, with the **sole expected difference** being
  `usr/lib/openra/soft_oal.so` in the private copy. All 1,311 private files
  remained unchanged during play.
- Private copied 39-file content manifest SHA-256:
  `c99a0ddbd69746ec21034907aac294192acb41ec986cd956c9fc33cd7e468a81`;
  all 39 checked.
- Actual game child mapped only the exact private app-local candidate path;
  map evidence SHA-256
  `65647c1e443c5c17c058a1705b166a3a942169d640051806ace627163148612b`.
  No system replacement, original game modification, developer-authored
  game exporter, title-specific event allowlist or protected-process
  modification.

## Actual interaction

Fresh private support, home and XDG directories, private authenticated
Xvfb 1280x800, 1024x768 window, software GL, null paced audio sink.
No raw listening or source recordings. Launch through private-copy AppRun
with `HB_OPENAL_RUNTIME_FEED` only and ordinary game settings:

```sh
ALSOFT_DRIVERS=null LIBGL_ALWAYS_SOFTWARE=1 \
HB_OPENAL_RUNTIME_FEED=/private/session/live.hbevent \
/private/copy/AppRun Engine.SupportDir=/private/session/Support \
 Graphics.Mode=Windowed Graphics.WindowedSize=1024,768 Graphics.CapFramerate=True Graphics.MaxFramerate=30 \
 Sound.MusicVolume=0 Sound.VideoVolume=0 Sound.MuteBackgroundMusic=True \
 Game.FetchNews=False Game.AllowDownloading=False Game.EnableDiscordService=False
```

Onboarding continued, system-information consent unchecked, persisted False.
No account connection or network match. Singleplayer → Skirmish →
Ridges, local human and Rush AI. Actual match started; visible selected
vehicle moved from initial position and revealed more terrain, elapsed game
clock 00:01 to 00:11. Private screenshot evidence hashes (screenshots not
committed):

- Start: `9abab953f9b61aeba410d7c91522741a7f4e14f99617f3caf2fb565cedb70`
- Moved: `355136618597f04d478d1bc7582f9d8c8e42e8a483bbd263307898655536760d`

Normal in-game Escape → Abort Mission → Leave → lobby Back → Singleplayer
Back → Quit. Process exited **0**, observer settled, original and candidate
files unchanged. No forced stop or timeout. Container systemd unavailable
messages did not prevent successful normal exit. Persisted settings:
MusicVolume=0, VideoVolume=0, MuteBackgroundMusic=True, AllowDownloading=False,
FetchNews=False, EnableDiscordService=False, SendSystemInformation=False.

Actual final runtime diagnostic:

```
HapticBridge OpenAL runtime: blocks=6710 published=315 dropped=0 unsupported=0 overflow=0 contention=0 partial-coverage-only
```

## Independent ordinary packet evidence

Exact private feed SHA-256:
`c1d365fdff5ef41e1bf3334a1245008126d1b956767418742fa5890ef2c37aa4`.

Reproduction on the actual ordinary metadata feed using the existing
shared production packet decoder (no fabricated game or pinned 1.25.2
runtime claim, no model or profile):

```sh
dotnet build tests/Oal123ObservationAudit/Oal123ObservationAudit.csproj -c Release -m:1
dotnet tests/Oal123ObservationAudit/bin/Release/net10.0/Oal123ObservationAudit.dll /private/session/live.hbevent
```

Build exit 0, no warnings/errors; actual decoder exited 0. Sanitized output:

| Measure | Result |
|---|---:|
| Accepted wire records | 332 |
| Starts / updates / stops | 77 / 238 / 17 |
| Refresh starts | 60 |
| Positive measured records | 315 |
| Positive records with populated position fields | 315 |
| Nonzero source coordinates / nonzero listener-relative displacement | **0 / 0** |
| Static opaque identities | 6 |
| Distinct instances | 17 |
| Closed positive instances | 17 |
| Maximum concurrent observed instances | 2 |
| Decode rejects / sequence gaps / orphans | 0 / 0 / 0 |
| Complete-feed heartbeats | 0 |

The extra 17 Stop records explain why total wire records exceed producer
published positive observations. Every observation has Unknown category.
Independent metadata check of all 315 populated coordinate records found
**every Source and Listener vector exactly (0,0,0)**: one unique pair,
zero nonzero source positions and zero nonzero listener-relative
displacements. The shared decoder's `positioned` count means a populated
field only, not measured noncentral direction or actual spatial movement.
Actual gameplay vehicle motion does not establish an audio source
position; zero may reflect unpositioned/2D audio. Actual-game spatial
qualification is therefore **NOT established**. The controlled opposing
position fixture is a separate capability test, not evidence about
OpenRA's game source coordinates. IDs are version-specific sampled opaque
fingerprints, not authored semantic identification nor full-buffer hash
authorization.

**Scope:** first actual stock existing-game observation through the
separately compiled 1.23.1 research adapter, with controlled ABI/listening/
lifecycle compatibility and a complete ordinary decoded gameplay run.
This is not automatic detection/activation, complete source coverage,
semantic/profile qualification, actual-game spatial direction, exclusive engine ownership, actual
controller-provider output, physical fidelity, sustained latency or
real-game listening byte comparison. The ordinary v3 observations retain
spectral features only. No raw capture or hash-only permission protocol
exists in this version, and no game audio was made available to a model.
No production catalog, runtime pin, stable/release branch or game assets
changed.
