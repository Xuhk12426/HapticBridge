# Separate 1.23.1 selective source PCM research variant (pending build and controls)

Do not replace the qualified ordinary 1.23.1 candidate or enable this in
product/runtime selection. This isolated compatibility experiment reuses
the independently verified 1.25.2 private source capture worker and host
protocol (remote checkpoint `8c0b5d5ace5a35a84f91c18b645b92749e1f6473`,
the source-only predecessor `6e855dfda2b5b55e3ed88985b0ab99233803b73b`).
It contains no raw audio, game assets, grant or model input. No cloud
training or profile activation. An independent reviewer found the pinned
old source sufficient for a narrow controlled engineering trial, not an
actual capture authorization.

## Why reuse is technically possible

Exact upstream OpenAL Soft 1.23.1 `d3875f333fb6abe2f39d82caca329414871ae53b`:

- `al/source.cpp` static buffer binding holds original `BufferLock` and
  one buffer reference. The already-qualified ordinary generated observer
  verifies immutable owned storage, absence of callback/mapped/persistent
  buffer, mono/stereo U8/S16/F32, exact bytes and invalidation revision. The
  new generated variant authorizes only exact selected digest and shape
  on that *existing control path*, not a mixer callback or file scan.
- Unlike 1.25.2 `SampleVariant`, 1.23.1 stores source PCM as a contiguous
  byte span. The new C++20 bridge accepts a bounded exact `std::byte` span,
  validates `frames*channels*bytesPerSample`, and adapts digest input to
  the same worker. Explicit old format tags 0=u8, 1=s16, 2=f32 are bound
  to the exact runtime SHA and not described as a newer variant index.
- `core/voice.cpp` `Voice::mix` initializes `DataPosInt`, `DataPosFrac`,
  and `increment` before mixing. It computes actual delayed start
  `OutPos`, copies/resamples the source channels into `MixingSamples`,
  and only then decodes/pans/mixes. At the unchanged ordinary observation
  point, sample admission now returns a bool; capture may run only if
  that *same* isolated ordinary sample was admitted, the static buffer
  was independently authorized, its revision still matches, and the
  original `mLoopBuffer` is null. The initial local `BufferLoopItem` may
  be cleared by native code when beyond loop end; that is not permission
  to capture a looping source. Position uses original fixed-point cursor,
  native `voice.mFrequency`, actual device frequency and device time plus
  `OutPos`, before native cursor advance. Non-finite samples and any
  discontinuity fail the shared worker's window rules.
- `al/buffer.cpp` declares successful SubData and write-map paths.
  The new generated scope revokes the entire research grant before a
  mutation is possible. A separate revision check prevents a stale
  ordinary fingerprint on later blocks. All ordinary audio control
  behavior remains as before. No persistent writable mapping, externally
  aliased buffer, loop, stream, callback or decoded/ambisonic source is
  accepted for raw. Control bridge pins lifetime while authorizing or
  invalidating. No full SHA on mixer; no new realtime allocation or IO.
- The version-neutral observer and ordinary source-to-local-instance
  mapping hooks reuse literal edits from the verified 1.25.2 generator.
  Its acceptance/transport/settlement and durable host join are unchanged;
  no raw identity is guessed from a fingerprint alone. Actual C++14
  OpenAL source only calls the simple C++14-compatible bridge; worker
  remains C++20 with research-only Crypto dependency.

The generated tree is a separate artifact: ordinary source, bridge,
shared writer, and deployed candidate are not edited. The generator checks
exact SHA-256 of the verified 1.25.2 header, generator and unchanged
`scope.py`; extracts only the two exact common literal header edits (no
execution of the other generator); binds generated source diff and header
hashes in the local preparation receipt. The full legacy byte-format
shape is checked before digest. The verified host scope checks exact game
ELF and research library SHA/device/inode, private one-use grant/expiry,
writer completion and actual persisted ordinary lifecycle mapping. Raw
selection requires full source SHA and shape, independently verified
source eligibility, fresh authorization, and normal scoped retention.
Hash-only cannot emit PCM. Any loss/rollover/overflow/contention or failed
verification is a rejection, not a recovered capture. A final source tail
below the ordinary 16-frame admission minimum is necessarily not raw
admissible; a complete-clip claim must not be made for such a truncated
capture. No guarantee that arbitrary game events can be fully captured.

## Source-only preparation (actual completed)

Use exact clean upstream checkout and separate 1.25.2 verified research
folder with only code files, not its retained private game scopes:

```
python prepare.py --source /private/openal-soft-1.23.1 \
  --output /private/fresh-1.23.1-pcm-tree \
  --verified-research /private/verified-1.25.2/integrations/runtime-openal/research-pcm
```

Generated exact source successfully with all pinned hook patterns matched.
This is not a compilation result. Build and privacy controls are pending.

## Required next controls before any actual stock source hash preflight

- Build generated exact Linux x64 shared Release 1.23.1 using original
  upstream configuration and `-j1`/bounded resources when cleared.
- Compare exported ELF symbols and the actual AL device version/renderer/
  extension receipt against stock, ordinary exact candidate, unmodified
  reference. Stock bundled library is named `soft_oal.so`; stage exact
  copy in disposable folder with matching SONAME symlinks for controlled
  fixture. Hash each exact library before use, no system install.
- Compile `loopback-test.cpp` against exact 1.23.1 headers/library. This
  is the prior synthetic nonmusical numeric 3-second controlled fixture
  plus successful identical-byte SubData and persistent write-map revocation modes; no game clips.
  Use the upstream include root as well as `include/` for the exact old
  experimental mapping declarations in `alc/inprogext.h`.
- Run `verify.py` with exact verified 1.25.2 `research-pcm` path, fixture,
  stock staged binary, clean reference, ordinary observer, new research
  binary. It verifies actual old-version fingerprint, source full digest
  and 3-second isolated source bytes, separate listener-mix parity across
  stock/reference/ordinary/research/no grant/hash/selected capture; rejects
  wrong digest, wrong frame shape, and successful mutation; actual ordinary
  persisted join and normal lifecycle; no hash-only raw; scoped cleanup.
  Existing verified worker tests should additionally run against generated
  `IsolatedPcm.hpp` for expiry/revoke/grant-tamper/retention/failure cleanup,
  independent-review gate before actual data.
- Preserve exact library SHA, control receipts and independent source
  review. Do not claim all-source integration or realtime performance.

## Actual game protocol after successful independent controls only

Use previously observed exact selected IDs with `scope.py grant-hash`,
maximum four, and no raw. The prior actual stock OpenRA world test has two
matching noncentral physical candidate identities, but that alone does
not prove source rights or complete source length. Voice-like events are
not independently semantic evidence. Do not broadly scan game assets,
copy unapproved recordings, or fetch external music/audio; optional media
remains disabled. If actual hash-only authorized session supplies digest
and shape, separately review exact source provenance and seek independent
source-specific permission before any raw grant. Retain private artifacts
only through approved matched evaluation, then revoke/purge.

AppImage `AppRun` itself is a shell launcher; the verified supervisor
must bind actual ELF `usr/lib/openra/OpenRA`, not its launcher. The stock
`usr/bin/openra-ra` script changes cwd to that directory and launches
`./OpenRA Game.Mod=ra Engine.LaunchPath=<launcher> ...` with window class.
A direct stock-equivalent invocation of the exact ELF in the same cwd
can keep the host supervisor's one-process normal-exit receipt and exact
mapped app-local runtime inode checks. Verify all immutable game/content
manifest bytes and actual source/build fingerprint; do not change or
rebuild source/executable. Use private scope, game directory and external
UI controls no unsupported process inspection. This is only a proposed
launch path; actual runtime and normal exit have not yet been tested with
the research grant. No actual game, hash-only or raw launch has occurred
in this port.

Actual controlled build and all three targeted suites now passed; see
[controlled receipt](controlled-receipt.md). Independent rerun and
actual stock hash-only source-discovery authorization remain separate.

A subsequent separate authorized stock hash-only run passed ordinary gameplay,
exact runtime binding, settled selected full-digest preflight and no-PCM gate;
see [stock hash-only receipt](stock-hash-only-receipt.md). The three selected
source families were all <2s; a longer actual evidence panel remains absent.
No raw scope, model or inference launched.

Fresh cloud correction: the reused 1.23.1 ordinary preparer now passes the
actual `DeviceBase*` subobject on device close (the C++ multiple-inheritance
layout otherwise prevents retirement on distinct allocations). `verify.py`
pins the corrected independently verified ordinary baseline only. Actual
controlled numeric no-grant distinct-device, original scoped/privacy worker
and full listening/teardown controls pass on the newly generated research
binary. See corrected controlled receipt; independent fresh controlled qualification reproduced exact results, permitting
only the corrected research runtime pin `2b5bf22f16f9412cc936e7f0d1bb76051a256dbae13229aa9b781c0b0587859d`
for a future separately authorized real-game scope meeting every original gate. No
actual game raw access or production activation is implied.
