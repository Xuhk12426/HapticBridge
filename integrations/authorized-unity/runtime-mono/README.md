# Existing Unity Mono players • experimental source discovery

Only use a clean private copy of an offline game whose developer permits this loader and observation. No protected games, online sessions, anti-cheat workarounds or IL2CPP. The plugin has no title assembly reference. It leaves game files and listening controls alone and adds no audio filters. BepInEx and Harmony changes to running managed methods last only for that process.

## Install and remove

1. Close the game. Use the matching official [BepInEx 5.4.23.6 x64 distribution](https://github.com/BepInEx/BepInEx/releases/tag/v5.4.23.6) in the private copy. Verify that the stock loader can start and exit. Keep existing mods/settings separate. The test hosts used a fresh loader.
2. From this folder run the commands below with Python 3.9+ and Mono mcs (or pass an equivalent compiler path with `--compiler`). The first command checks layout only. The second compiles against the selected player's Unity libraries and loader and creates two new files exclusively, with a distinct reusable runtime declaration (not developer exporter). It refuses an existing descriptor/plugin. A detected layout says nothing about permission or runtime success.
3. On Windows use the authorized direct executable entry in HapticBridge, enable the game and engine route, select Generic and enable automatic exporter launch. Launch from HapticBridge. The existing authorized-feed launch infrastructure sets `HB_GENERIC_EVENT_FEED` to a fresh private file. Windows and the desktop UI remain untested here.
4. To disable, exit and omit that variable. To uninstall, close the game and remove only the newly created `BepInEx/plugins/HapticBridge.Mono.dll` and `hapticbridge.effects.json`. Restore any test loader configuration or discard the whole private copy. Never delete the user's loader, saves or unrelated plugins.

```sh
python3 setup.py "$player"
python3 setup.py "$player" --install-authorized-offline
```

For a Linux qualification launch, use an absolute executable path in `player`. Run from this folder. Use a fresh file each run. With the SDK installed, start the optional production reader in another terminal first with `dotnet run --project tests/Check.csproj -- watch "$trace"` and wait for Armed. The amended partial-coverage checker must not see an ownership heartbeat.

```sh
root=$(dirname "$player")
trace=$(mktemp -d)/effects.jsonl
(cd "$root" && HB_GENERIC_EVENT_FEED="$trace" ./run_bepinex.sh "$player")
dotnet run --project tests/Check.csproj -- "$root" "$trace" capture
```

## What is measured

* [BepInEx plugin lifecycle](https://docs.bepinex.dev/articles/dev_guide/plugin_tutorial/2_plugin_start.html) and [HarmonyX](https://docs.bepinex.dev/articles/dev_guide/runtime_patching.html) run in the authorized player. Only Unity Mono 2019.4.40f1 and 2022.3.5f1 are enabled. Missing feed path, unsupported managed overload or failed setup leaves the observer inactive.
* At most every 20 ms on the main thread, discover playing [AudioSources](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AudioSource.html) with one active listener. Dedicated sources use [output history](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AudioSource.GetOutputData.html) for RMS and [spectrum](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AudioSource.GetSpectrumData.html) at the output sample rate for 14 normalized bands. A [filter callback](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/MonoBehaviour.OnAudioFilterRead.html) would insert DSP work on the audio thread. No such callback or listener mix is used.
* [PlayOneShot can overlap](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AudioSource.PlayOneShot.html). The postfix on the managed two-argument overload records each call's actual AudioClip and gain, including calls via the default overload. Its emitter ID is excluded from source polling for the rest of the process, even if clip access fails. Only loaded DecompressOnLoad clips use per-call [GetData](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/AudioClip.GetData.html) PCM, pitch-adjusted DSP cursor and gain-scaled FFT/RMS. No fallback to shared output. Call timing and clip end are estimates. Unity exposes no independent post-mixer voice handle here. Voice stealing, per-voice mute, internal/native calls outside this managed path, preexisting playback, variable mixer effects and precise attenuation cannot be certified. Use only on the observed managed playback paths.
* Full 3D voices follow the source, listener and listener-right vector. Dedicated sources also support blended pan. Other one-shots use authored stereo pan when available. No inferred positions. Clip metadata yields a discovery key that may collide for identical names and formats. Each playback gets a distinct instance. Names can be omitted by metadata validation. All categories stay Unknown. No physical allowlist, complete coverage or actuator output is asserted.
* At most 32 voices, 4096 shared IDs before shutdown, 128 queued records, 8 MB rolling feed. Registry scans allocate Unity's scene-sized result arrays. Frame stalls can miss short sounds, restarts or updates. Pause, observed non-loop rewind, listener/clip change, destruction and stop retire affected voices. Writer freshness and receipt timing use the existing Generic protocol. No idle heartbeat. The parent independently reviewed this as a partial adapter: positive measurements no longer publish exclusive ownership markers. Unknown sources are retained for profiling without suppressing unrelated fallback. The trace has no sample timestamps and cannot reconstruct exact spacing offline.

## Reproduction and results

Linux x64 native players, isolated Xvfb display, software GL, PulseAudio null sink, BepInEx archive SHA256 `f8ac87a97fb1ef85451c04ace1fddb7dd7eb0b079c179b989d6bc462c98bd365`. Both original Assembly-CSharp hashes matched before and after. No game rebuild, source edits, title plugin, input code or test tones in gameplay runs. Use ordinary mouse/keyboard input.

* [Don't Fall v1.1](https://github.com/MohammadGhaderi0/Don-t-fall/releases/tag/v1.1), [pinned hashes](../../../docs/3.0.0_UNITY_GAME_QUALIFICATION.md). Play from the menu, observe Wave 1 and collision. Menu idle produced only the epoch. Click1 and Normal hit were distinct non-positional instances. A separate FollowNew live run received two initial records and observed ownership expire while still connected, zero reader rejections or drops. The window was closed externally, so no plugin shutdown counter for this game.
* [Daggerfall Unity v1.1.1-cve-2025](https://github.com/Interkarma/daggerfall-unity/releases/tag/v1.1.1-cve-2025), [pinned player and original freeware data](../daggerfall/README.md). Stock loader manager was destroyed on scene startup. This private offline copy used the BepInEx manager lifetime setting `HideManagerGameObject = true` in BepInEx/config/BepInEx.cfg. No game-specific plugin code. Set the game files directory, disable music for the test, choose New Game, create a character, skip the intro, decline tutorial and walk in the starting dungeon. Report includes menu, creation and gameplay. During a four-second movement interval the trace grew from 222 to 250 lines including markers. 775 and 979 sample clips observed. Zero writer drops or skipped calls at exit.

For independent test signals only, compile tests/ToneFixture.cs as a separate DLL with the same references as setup.py. Put it in the test copy's BepInEx/plugins, set `HB_MONO_TEST_TONES=1` for the run, then create the empty file `$trace.go` at the stable menu (setup screen on 2019). The fixture plays tones and exits. Remove its DLL before gameplay. Use `fixture` instead of `capture` in the check command. Tests verify the production descriptor/parser, Unknown labels, lifecycle, historical measured ownership markers (the updated checker disallows any), overlapping 540 and 3400 Hz calls at different gains on one emitter, absence of its assigned unplayed 9000 Hz clip, an opposite 220 Hz loop with pause/resume and a 979-sample 1300 Hz shot. Both fixtures reported zero skipped calls and writer drops.

| Final capture | Decoded | Measured | Positioned | Instances | Peak live | Left open |
|---|---:|---:|---:|---:|---:|---:|
| 2022.3.5f1 gameplay session | 5 | 3 | 0 | 2 | 1 | 0 |
| 2019.4.40f1 gameplay session | 179 | 157 | 107 | 20 | 2 | 0 |
| 2022.3.5f1 fixture | 15 | 10 | 10 | 5 | 3 | 0 |
| 2019.4.40f1 fixture | 39 | 34 | 34 | 5 | 3 | 0 |

Private JSONL SHA256 in table order, omitted from Git along with game files, third-party binaries and logs.

```
8ea86eebb7027c4b4bb1866097b769bd569812ec4e1b9b8d0d30aa4dc214b2c1
c9890d09400903820e2d626e3887413706c7d6d56909c75f684c5d69f1cbec5a
fb41271756db2c9dea2ce0a4d9096fd9effbedfd5111a80a1e18cd1df4ef157b
2702ea5aa8e0bc715bc1df414337a11887a69959490ce014df3a8d718659aa9b
```

Separate setup checks rejected an IL2CPP marker, Unity 2022.3.6f1 and duplicate installation. No bit-exact listening comparison, physical controller, Windows, IL2CPP or other player/version qualification.

Parent review correction: The earlier Astra run used positive-measurement ownership markers on a partial-coverage adapter. That behavior is superseded, so original reported heartbeat tests are historical and must be rerun with partial semantics. The setup tool now marks the runtime descriptor separately. Native Windows package/activation, stable clip collision protection and full actual profile workflow remain incomplete.

Parent follow-up: bounded decoded PCM windows now supplement clip-name/format
fingerprints so common same-name assets cannot automatically share a mapping.
Unreadable or too-short clip content uses a session-only identity, retained
for discovery but rejected for persistent certain routing. This is still a
bounded fingerprint, not a collision-free authored ID. The weak cache does
not pin clip assets and is capped at 4096 entries. Exact 2019.4.40f1 and
2022.3.5f1 stock managed references both compiled the amended plugin using
the locally available Roslyn compiler; actual independent gameplay recheck
remains required.

The installer now writes an exclusive checksum receipt for the adapter DLL
and its descriptor, validates scoped paths against symlinks/reparse points,
and supports `--remove-authorized-offline`. With the game closed it removes
only receipt-matching owned files, refuses altered targets, and can finish
an interrupted removal without deleting unrelated plugins. A missing/corrupt
receipt or interrupted first install fails closed and requires inspection.
