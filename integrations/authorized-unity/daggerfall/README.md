# Daggerfall Unity 1.1.1 — Unity 2019.4.40f1

This optional developer-source adapter targets the actual released Daggerfall
Unity player for Bethesda's original complete playable Daggerfall game, not an
SDK sound demo. The official Linux 64-bit release's Unity globalgamemanagers
reports 2019.4.40f1. Download exact player from the developer's
[v1.1.1-cve-2025 release](https://github.com/Interkarma/daggerfall-unity/releases/tag/v1.1.1-cve-2025)
and the original game data using the developer's documented
[cross-platform install instructions](https://github.com/Interkarma/daggerfall-unity/wiki/Installing-Daggerfall-Unity-Cross-Platform).
Bethesda also offers the original game [free through Steam](https://elderscrolls.bethesda.net/en-US/daggerfall).
These game files, Unity runtime and vendor libraries are not distributed by
HapticBridge. The adapter modifies only the exact MIT-licensed developer
managed assembly in a private copy; no external game process injection,
vendor engine modification, DRM bypass or bank extraction.

Pinned observed Linux release ZIP SHA256:
be3c476ae92972f42448757719266ad82c04868eb7b6f3a3c90fcfcf1490849a
Original assembly SHA256:
7c322122d03c149079ee0d4451c9805331ae92ec9566ef6d7953bf96464daee8
Developer source tree at tag v1.1.1:
0038a1e61999ad2c73fb1f33b706cae9a88ec66f
Game-file archive as privately downloaded from the developer's documented
link: 8be67a4ebb76ed684968f49d29cbbe57b0c10dc4554d111d64356a2355be5083.
Check hashes and license of the supplied copy locally, never distribute
the original game assets.

Compile DaggerfallHooks.cs, ../UnityClipFeed.cs and ../LegacyEffectFeed.cs
against the actual shipped Unity 2019 managed reference set and the original
developer Assembly-CSharp.dll/Assembly-CSharp-firstpass.dll, including
mscorlib, System, System.Core, UnityEngine, CoreModule and AudioModule.
Place the output HapticBridge.Daggerfall.dll beside the private exact developer
assembly. Build tools/UnityDaggerfallPatch and run its patch command with the
two paths. It refuses any other source hash, verifies exact original
callsite signatures/counts, retains a reversible Assembly-CSharp.dll.hb-original,
and never patches vendor code. Restore this precise backup only in the
private patched game copy and remove the adapter to uninstall.

Set the normal developer authorized environment HB_GENERIC_EVENT_FEED to
a fresh log path. With no feed environment the original game audio and input
calls execute unchanged. The adapter observes actual Daggerfall sound
record IDs from SoundReader, not a master mix; source enums provide contextual
names when present. Original PlayerFootsteps one-shot callsites are explicitly
physical; other exact sound records remain Unknown for offline profiling.
Original one-shot volumeScale is now passed into the shared Unity isolated
clip renderer, so a source's explicit per-instance gain is not ignored or
double-applied. The renderer uses the actual source transform only when
authored positional; player-centered footsteps remain centered.

For private qualification only, set HB_DFU_GAMEPLAY_SECONDS to 10–90 and
HB_DFU_TEST_INPUT=1. Uses the game's original default-character/NewCharacter
flow and original action/force APIs; never plays synthetic sound. Actual
startup may require normal supported settings in PortableAppdata/settings.ini:
valid original GameFiles path, windowed resolution and ShowOptionsAtStart=False
after the supported setup stage. Initial cloud qualification used native
x86_64 game with llvmpipe/Xvfb (no emulator), an actual dungeon scene,
normal game movement, original physical footstep and actual decoded clip
spectrum. Original new-game tutorial can pause movement until dismissed
normally. The first real source acquisition had one quiet footstep and
zero old-renderer blocks; measured level was below the old .008 default
authorized category threshold. Independent replay of the exact captured
event records improved from peak 0 to peak 83 signed PCM counts at the same
strength after the isolated-event default gate became .002. Existing
above-gate waveforms and mixed audio routes were unchanged. This is not a
claim physical actuator feedback is felt, and additional real-time gameplay
repeats, other event categories, source spatial movement and local devices
remain required.
