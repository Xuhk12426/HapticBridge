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

## Required controlled gates (not yet executed)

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

## Actual game progression (not yet executed)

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
correct exact close-site pattern generated a fresh source tree. Generated
receipt hashes each edited upstream file and shared header; upstream
checkout untouched. Python syntax checks passed. The code, C++ builds,
public API tests, game launch and runtime observation have **not** yet
been executed. No model, physical hardware, or product activation claim.
