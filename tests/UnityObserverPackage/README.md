# Prebuilt Generic Unity Mono package acceptance (digital, Linux)

The app-callable installer is `UnityObserverPackage` in HapticBridge.Core.
It imports a locally supplied prebuilt observer ZIP, not the game's code,
an SDK, loader, or arbitrary external executable. The archive has exactly
two files: `manifest.json` and `HapticBridge.Mono.dll`. Tool/packager:
`integrations/authorized-unity/runtime-mono/create-prebuilt-package.py`.

- `Install(game, archive, expectedArchiveSha256)` validates the registered
  current build, exact Mono version/platform candidate layout, SHA-256,
  package and managed metadata, and already present BepInEx loader layout.
  Never overwrite an existing plugin, descriptor or receipt. The candidate
  descriptor is incomplete (no ownership claim and no supplied effect labels).
- `VerifyInstalledCandidate(game, expectedArchiveSha256, expectedPluginSha256)`
  checks both independently approved pins (or neither for structural
  inspection only), receipt, actual file contents, managed metadata,
  registered current build, exact loader configuration and a loader
  fingerprint including the BepInEx preloader.
- `InspectState(game)` returns Absent, InstalledCandidate, Interrupted, or
  ConflictOrModified; no state is a runtime/gameplay qualification.
- `Remove(game)` removes only receipt-hash-validated owned files, including
  an interrupted publication or unique non-loadable staging files. An
  incomplete, malformed pre-publication journal or modified final file is
  intentionally not deleted; preserve it for explicit manual inspection.
  Rescan after installation/removal (the descriptor changes build identity).

Only use after explicit authorization for the specific offline game and
existing mod loader. Hashes and PE metadata establish integrity/shape, not
publisher signatures or permission to execute. The approved archive and
plugin digest should be pinned outside the game root (e.g. trusted app
package catalog); a game-local receipt alone is not a trust anchor. Windows
loader support is a conservative structural candidate only. The local
directory must not be writable by an untrusted concurrent process while
installing/removing: checked scoped-open handles, non-reparse directories,
create-new and no-overwrite moves reject static links and normal cooperating
races, but are not a general hostile-filesystem sandbox.

## Reproduction

With the correct already authorized Mono/BepInEx reference assemblies,
compile the current project observer and legacy feed sources to the exact
assembly basename `HapticBridge.Mono.dll` (C# 7.3, `-deterministic+`,
the player's Mono references rather than an additional SDK). Then:

```sh
python integrations/authorized-unity/runtime-mono/create-prebuilt-package.py \
  /private/build/HapticBridge.Mono.dll /private/package.zip \
  --unity 2019.4.40f1 --architecture 'ELF x64'
dotnet run --project tests/UnityObserverPackage -- \
  /private/game/DaggerfallUnity.x86_64 /private/package.zip
```

Repeat with Unity 2022.3.5f1 and Don't Fall. The fixture copies only
bounded required layout files from the actual authorized stock players
into a new temporary directory; it never modifies the originals or launches
a game. Full native runtime/physical verification is separate.

Observed core build: 0 errors, 0 warnings. Final packages compiled from the
same source after the final metadata/health correction. Both independent
Unity stock layouts' package fixtures passed wrong archive/approved-pin
checks, unexpected/duplicate/traversal/symlink ZIP entries, wrong target,
wrong PE identity, existing and symlinked destinations, modified loader,
changed plugin removal refusal, unrelated-file preservation, interrupted
publishing, partial staged write cleanup, and staged receipt recovery.
No game launch, AI profiling, Windows execution or physical-controller claim
is inferred from these acceptance tests.

Private prebuilt package artifacts from the final local source (not
committed, signed, or published; Linux installer tests only):

| Target | Archive SHA-256 | Plugin SHA-256 |
|---|---|---|
| 2019.4.40f1 ELF x64 | `28E9341B38527AF5582977C590A0DA3E3718E006424104E95BF3709FB4D4BFFC` | `B7A79722B1F826D47F89AB71F431DB28DD6A4AB7B9C45FA5A602A0CC47F4B59B` |
| 2019.4.40f1 Windows x64 (unqualified) | `C80E2B4B1ED667A775A27BB624543750294D11BC0787CD234F726E09175B1B4D` | `B7A79722B1F826D47F89AB71F431DB28DD6A4AB7B9C45FA5A602A0CC47F4B59B` |
| 2022.3.5f1 ELF x64 | `2BE10F7C9257F2BC9150370D76B9EB260A4F7E26DCC7F9703F2ABED11D4798B6` | `E587E2C6FD1CDB178329C41D9B4543D1BA685DB38A9FC729C5F26CC89E3F82E6` |
| 2022.3.5f1 Windows x64 (unqualified) | `F195FBD8304C4DC4FBD42770E88D38DA9944E4A87B4BA04793B9E20599215A46` | `E587E2C6FD1CDB178329C41D9B4543D1BA685DB38A9FC729C5F26CC89E3F82E6` |

Reproducible package creation uses deterministic compiler output, a
fixed ZIP entry order/date/mode and compression level, and no vendor binaries.
Hashes are specific to the actual compiler, inputs and emitted bytes; rebuilding
with different assembly references/versions must use a new independently
approved digest.

### Recovered corrected 2019.4.40f1 Linux qualification candidate (Dec 30)

The cloud reset lost the original private binaries. After re-acquiring the exact
official stock game and BepInEx 5.4.23.6, compiled the current HapticBridge-owned
direct observer source with .NET SDK 10.0.405 Roslyn C# 7.3, deterministic output,
exact shipped Mono references, and no experimental next-launch flag. Two independent
builds and ZIPs were byte-identical. Only manifest + HapticBridge.Mono.dll are present.
Archive SHA256 `8C0679D293D0B36AF0F59D545FC37BD5B059FF1F3C28AA1C9219496FD54367F6`;
plugin SHA256 `B37659A3E63FF033BED4D632A19C317329AAE870A0519B26D6AEDFBA15ED562B`.
The independent exact-stock-fixture reversible installation and invalid archive,
modified receipt/loader, wrong architecture, interruption and rollback controls
passed; original game untouched. Pin updated **only** for Linux ELF x64 2019.4.40f1.
The old Linux package is historical and cannot silently authorize the new build.
The earlier Windows candidate pins and experimental next-launch pins are unchanged.
This is package integrity and installation qualification, not gameplay, model
classification, provider-output or physical hardware qualification; each is separate.
