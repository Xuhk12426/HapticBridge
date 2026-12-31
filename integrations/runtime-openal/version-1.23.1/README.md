# OpenAL Soft 1.23.1 / Linux source observer — candidate, not enabled

This is a separate version-specific, observation-only experiment for the
unmodified existing OpenRA Red Alert release-20250330. The previous 1.25.2
runtime preparer and pins remain unchanged. Prior Marathon 2 qualification
of 1.17.2, 1.19.1, 1.24.2 and 1.25.2 was the authorized source-exporter
path, not justification for reusing a 1.25.2 source hook or substituting a
different runtime into this game.

## Inputs and exact scope

Official OpenAL Soft 1.23.1 source commit
[d3875f333fb6abe2f39d82caca329414871ae53b](https://github.com/kcat/openal-soft/tree/d3875f333fb6abe2f39d82caca329414871ae53b).
A clean pinned source checkout is mandatory. Prepare copies tracked code
into a separate fresh source directory and rejects ambiguous edit patterns.
The exact upstream C++14 compilation remains unchanged; a separate
C++20 object target wraps the existing observer using a C++14-compatible
pointer interface. No new public API is intended.

The source-level changes attach a bounded **version-specific** fingerprint
to immutable static owned mono/stereo u8/s16/f32 PCM at the original
buffer-lock protected assignment. No cross-version identity equivalence,
authored labels or content-match is inferred. Nonowned/aliased data,
persistent mappings, callbacks, compressed or multichannel/decoder
inputs, queued/streamed instances are not observed on this narrower
candidate. A referenced buffer can still be mutated through
`alBufferSubDataSOFT`: the adapter increments a revision before the
original write, and refuses its now-stale fingerprint rather than
rehashing or relabeling live PCM. This is a fail-closed information loss,
not a claim of coverage. A later reattachment can establish a new observed
identity. Loops retain separate voice instance identity and are ordinary
spectral windows, not full-clip captures.

The mixer observes already resampled isolated samples (before decoder,
panning and shared mixer), effective dry gain and measured listener-relative
mono positions. It trims static non-loop end padding according to the
actual fixed-point cursor and uses only the shared bounded worker for
spectrum/lifecycle. No raw PCM is retained on disk. Unknown is the only
classification. No complete-feed heartbeat, ownership change, live model,
game-specific allowlist or arbitrary source IDs. The shared transport
only preserves bounded spectral window observations, not every sound
sample, and short/unsupported/mutable sources can be missed.

A separately completed portable acquisition used official
[release-20250330](https://github.com/OpenRA/OpenRA/releases/tag/release-20250330)
AppImage (44,026,360 bytes; zsync-published SHA1
`8b20afa42a991cedd3f2bf33b6876f4010748f04`; measured SHA256
`3cb71c7428188c8526dd8916993fc16fa17ba5f28a35968a8267f3db9f2186fe`)
and the normal publisher Quick Install package (13,502,031 bytes; exact
[manifest](https://github.com/OpenRA/OpenRA/blob/release-20250330/mods/ra-content/installer/downloads.yaml)
SHA1 `44241f68e69db9511db82cf83c174737ccda300b`, measured SHA256
`335d41af51d6db48cbbb2af2df8ec69f0387e5b4308e4fc1641d43950450af44`).
All 39 data files matched the manifest. Optional music and cinematics
were not downloaded. Game assets remain outside Git and are used for
authorized private game compatibility only; engine GPLv3 does not license
those assets for redistribution or model training. See
[OpenRA license/asset notice](https://www.openra.net/download/) and
[EA franchise guidelines](https://www.ea.com/games/command-and-conquer/news/modding-faq).

AppImage extraction-only is
[documented](https://docs.appimage.org/user-guide/troubleshooting/fuse.html)
when FUSE is unavailable. The unmodified extracted software has a stock
AppRun forwarding arguments to the Red Alert launcher. Its managed
OpenAL-CS direct P/Invoke uses `soft_oal`; the app-local Linux x86-64
`usr/lib/openra/soft_oal.so` is SONAME `libopenal.so.1`, version string
`1.1 ALSOFT 1.23.1`, measured SHA256
`8f284ef74e7f2dce92d35401d90c4f69b94753e5f88fc3613cc4fb790731ef83`.
Stock OpenRA.Game.dll / Platforms.Default.dll SHA256 respectively
`a5e387dac3abe182c78cf02615362fda9d4e05429d3c76fee1d38988bb027fd0`
and `f096902d85f9006bc97400a311fad0f3cb1c192a2cb4c433d88c3732ef298b9c`.
Exact source versions do not prove identical compiler/feature flags.

## Reproducible controlled gates

Run only after coordination; do not use the candidate on a game first.
Both exact source builds use the same normal CMake options/compiler and
private output directories. No system installation.

```sh
python3 integrations/runtime-openal/version-1.23.1/prepare.py \
  --source /private/openal-soft-1.23.1 --output /private/oal123-observer-src
cmake -S /private/openal-soft-1.23.1 -B /private/oal123-reference-build \
  -DCMAKE_BUILD_TYPE=Release -DALSOFT_UTILS=OFF -DALSOFT_EXAMPLES=OFF
cmake -S /private/oal123-observer-src -B /private/oal123-observer-build \
  -DCMAKE_BUILD_TYPE=Release -DALSOFT_UTILS=OFF -DALSOFT_EXAMPLES=OFF
cmake --build /private/oal123-reference-build --target OpenAL --parallel 1
cmake --build /private/oal123-observer-build --target OpenAL --parallel 1
# Compile unchanged public API fixtures with the exact pinned public headers.
for name in openal-runtime-123-static openal-runtime-device-close openal-runtime-stress; do
  c++ -std=c++20 -O2 -pthread -I/private/openal-soft-1.23.1/include \
    tests/NativeEventFeed/${name}.cpp -L/private/oal123-reference-build -lopenal \
    -o /private/${name}
done
python3 tests/NativeEventFeed/openal-runtime-123-verify.py \
  --stock /private/stock/squashfs-root/usr/lib/openra/soft_oal.so \
  --reference /private/oal123-reference-build/libopenal.so.1.23.1 \
  --candidate /private/oal123-observer-build/libopenal.so.1.23.1 \
  --fixture /private/openal-runtime-123-static \
  --device-close /private/openal-runtime-device-close \
  --stress /private/openal-runtime-stress
```

Required: public export shape compatible with stock and identical across
exact source builds, same listening output and extension metadata in a
public loopback fixture, measured only the two expected static identities,
no mutable/queued false identity, distinct simultaneous/restarted instances,
opposing positions, valid spectra, final teardown, no ownership flag,
device-close/reopen/asynchronous stress. If stock feature flags differ,
investigate exact cause; do not weaken the gate or assume ABI/version
compatibility. Additional independent adversarial review, negative controls
and actual performance measurement required.

## Actual game progression (scoped observation passed)

Baseline first: use the untouched AppImage extraction preserved privately
and official nonmusic content path, isolated user settings, no network
play, no recordings, normal skirmish:

```sh
/private/stock/squashfs-root/AppRun Engine.SupportDir=/private/stock/Support
```

Only after controlled gates and independent authorization, make a dedicated
private copy of the extracted software, preserve the original exact
library, and place the reviewed *same upstream version* shared candidate
under its expected `soft_oal.so` filename in that copy. No modified stock
executable/managed assembly, no security bypass, no system library
replacement, no changes to the unmodified baseline. App-local P/Invoke
resolution makes LD_LIBRARY_PATH alone insufficient evidence. Verify
actual loaded image path, device/inode and hash via process maps; abort
if ambiguous/multiple OpenAL libraries or unsupported runtime version.
Use a fresh exact process-only HB_OPENAL_RUNTIME_FEED, partial-only
observation, model unloaded. Compare ordinary and adapter runs, inspect
independently decoded source lifecycles, separate identity and positive
spectra/positions, normal exit and final silence, input/ordinary audio
unchanged. Actual full integration/profile/digital provider qualification
remains separate. No raw PCM capture is authorized by this candidate.

## Current truthful status

Source preparation executed successfully against the exact clean pinned
upstream source; first ambiguous close pattern failed closed, then the
correct exact close-site pattern generated a fresh source tree. Independently
rehashing the original and generated edits and copied headers matched
8/8, 8/8 and 6/6 against the preparation receipt respectively. The upstream
checkout and game original remained untouched.

**Actual controlled gate PASS, not stock adapter gameplay qualification.**
Both exact upstream 1.23.1 and generated observer Linux x64 Release builds
completed, using CMake 3.31.6 and GCC 14.2.0, parallelism 1. Public exported
OpenAL/ALC symbol sets were 175 each for stock/reference/candidate. The
actual public API loopback fixture produced byte-identical listening PCM
(SHA-256 `22561313ba2d39888b10eafa1c0d029f251b38b8b18fab636053b96b6fb68ec6`)
and identical AL version/renderer/extensions metadata across all three.
Candidate observed exactly 2 expected static identities, 10/10 distinct
closed instances, 164 records, valid positive spectrum and opposing source
positions, no complete-feed heartbeat. Mutated pre-play and queued sources
did not introduce false identities.

Independent audit found the original lifecycle script invoked the stress
executable with `simultaneous` whereas its actual multi-device argument is
`multi`; fixed and also added `early` exit. Three repeats each of ordinary
device closure, allocated/no playback, process exit without explicit
closure, stress, actual multi-device and early process termination passed:
18/18 normal exits with partial observer teardown summaries. This does not
prove every concurrent mutation schedule or all future game workloads.
Buffer mutation revision is a conservative provenance boundary, not
proof of exact content identity at every possible concurrent write; raw
PCM capture is not part of this adapter.

See [controlled receipt](controlled-receipt.txt) for exact measured hashes,
stdout and scope. A discovery-only .NET shared-decoder audit under
`tests/Oal123ObservationAudit` builds with 0 warnings/errors. It deliberately
does not use `RuntimeSourceIdentity.OpenALQualification`, which is pinned to
1.25.2; no incorrect version claim or production default is introduced.

**Actual candidate OpenRA gameplay observation PASS** on the private copy:
normal existing-game local skirmish play and exit, exact mapped candidate
runtime and unchanged original files, 332 actual decoded packets, 315
positive observations with populated position fields (all source and
listener vectors exactly zero; **actual-game spatial qualification not
established**), 6 static opaque identities and 17/17
closed measured distinct instances; no packet rejections/gaps/orphans,
producer drops or ownership heartbeat. See the [actual game observation
receipt](game-observation-receipt.md). This is explicitly observation-only;
no raw/hash-only PCM research protocol, model, physical hardware, automatic
activation or production package claim for this version.

**Targeted actual-game world-position follow-up PASS (acquisition only):**
same unchanged candidate and source files, separate stock skirmish with
normal placement of two Power Plants on opposite sides of a fixed camera.
Actual game exit 0; 1650 decoded / 1430 positive / 220 closed positive
instances; 403 noncentral positioned records, no drops or ownership.
Two same opaque source IDs, 35 + 88 positive observations on each side,
exact mirrored horizontal coordinates −3584 / +3584 with identical
other dimensions; independent screenshot/metadata verification agreed.
See [world-position receipt](world-position-receipt.md) for predeclared
stock source rationale, host-arrival bounds, and exact hashes. The earlier
all-zero positional run remains valid evidence of insufficient world
events, not a generic incompatibility. No moving-source, semantic, timing,
renderer output, physical device or automatic activation qualification.

A separate [exact private-copy provisioning mechanism](../PRIVATE_APP_LOCAL_STAGE.md) is research-only and restricted to the independently controlled-qualified corrected candidate. A fresh repeat of the prior numeric fixture exposed a device-base identity mismatch; distinct preallocated handles deterministically reproduced the loss. The version-specific close cast corrected it in three measured numeric trials and the full existing controlled regression. The independent fresh compile and rerun reproduced the exact results, permitting only the corrected candidate research pin; see the controlled receipt. The stock offscreen client progressed an actual survival mission in the cloud, but timed out rather than exiting normally; no observer, source capture, semantics or provider output was tested in that fresh stock run. Production activation remains unavailable.

**Fresh cloud actual corrected ObserveOnly stock-client mission:** exact private
corrected candidate mapped, real stock survival map progressed 420 positive
network frames; 16,553 native measured observations published and zero
reported producer losses, original/stage unchanged. The documented benchmark
normal GameOver exit did not occur within90s (forced143). The bounded log
rolled; actual retained epoch2 shared decoder accepts829 packets for
research diagnostic only, 799 positive spectra/positions,11 opaque source
IDs,745 noncentral rightward,30 terminal groups with at least9 carry-in.
21 Start-marker→Stop groups do not prove original onsets because Start also
refreshes. Strict whole-session gate rejects. See controlled receipt. No
raw capture, semantic classification, profile qualification or product
activation. Existing prior normal interactive measurements remain separate.

**Fresh distinct stock allies-01 mission (ordinary complete observation
file, not normal game close):** exact corrected observer mapped, native
3,946 measured observations with zero reported losses; strict shared
decoder exit0 confirms 4,064 contiguous records,14 opaque source IDs,
118/118 observed terminal generations, no rolling or carry-in. 3,946
positive 14-bin measured spectra/positions,3,676 noncentral rightward.
Real mission progressed742 unique positive network frames. The official
GameOver/Benchmark normal exit was not reached within120s, forced143; no
raw grant, model, profile, deterministic output or automatic integration
claim. See controlled receipt; no further same no-input mission retry.
