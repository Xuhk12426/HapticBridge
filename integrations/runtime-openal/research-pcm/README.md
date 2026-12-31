# Isolated OpenAL playback PCM, private research only

This separate Linux-only experiment supports an independently authorized
native-audio profiler comparison. It does not replace the real-time engine
renderer, change observation routes, add a default runtime, claim automatic
game compatibility, or record the master mix. Existing production
`RuntimeOpenALFeed.hpp` and `prepare_openal_soft.py` remain byte-identical.
No protected game binary, asset, save, private recording, or captured PCM
may be committed.

## Evidence boundary

Prepare on the pinned official OpenAL Soft 1.25.2 source. The research
preparation calls the unchanged ordinary preparation and adds a separate
header and read-only hook in the generated tree. The hook runs at the
existing isolated **resampled source playback** point, before spatial
mix or mix output. Only positively selected, static, non-looping,
non-callback mono/stereo voices with known buffer fingerprint are eligible.
The mixer source instance is the same identity used by the ordinary
producer, not inferred event names. It is *not* the ordinary persisted
local instance; the research-only copy of the ordinary worker records the
actual accepted local mapping, and host finalization independently checks
the persisted lifecycle, exact local IDs, phase/positive counts and
overlapping capture timeline. No new source identities or labels are fabricated. Sampled FNV identity
alone cannot authorize raw. The selected source must match full SHA-256,
rate, channels, frame count, internal buffer variant format index and byte
length at static source binding, off the mixer (OpenSSL Crypto dependency
for this research build only). A separately authorized hash-only grant may
return these digest/shape fields for up to two selected binding candidates
per opaque identity, but never allocates/permits PCM. The host must then
independently verify the selected source is eligible and nonmusical, or
already authorized local material, and obtain a new explicit raw grant.
There is no broad asset scan or automatic conversion of hash grant to raw.
OpenAL mutable subdata and persistent write mappings can compromise
source content identity; the research session fails closed on those APIs,
while ordinary audio behavior is unchanged. Streams, loops, ambisonics, decoded virtualization,
unsupported rates and ambiguous sources are not captured. These are
explicit research limits; the current adapter cannot promise all sources.

Record source-native rate, source sample length, fixed-point cursor and
resampler increment, device-rate captured PCM, channel count, and observed
device clock. No claim that resampled playback is unresampled native PCM:
that is true only for matching rates, unity increment and zero initial
fraction. Capture follows one playback instance, not an asset lookup. Trim
resampler padding at the static source boundary; check consecutive
fixed-point source positions, unchanged pitch/rate/format, block continuity
and device clock within two samples of integer timestamp rounding. No
concatenation across missing callbacks, seek, pause, source change,
unsupported block, or timing discontinuity. Label the reason explicitly.
A complete clip is a capture from position/fraction zero through actual
source end. Other windows are partial, including a bounded onset cap;
do not infer sustain/decay from position alone. A controlled fixture covers
3 s complete and 4 s bounded playback, including differing source/device
rates, but actual game completeness is **unverified until run**.

Bounded research memory: at most 8 windows, 2 repeats for each of up to 4
selected identities, 4 s each, at most 96 kHz and two channels (24,576,000
float bytes maximum). Buffers are preallocated at control initialization.
A single existing mixer producer owns each slot until sealed; the worker
consumes immutable slots, no reuse in a session, no mixer allocation/IO,
lock wait or separate realtime scheduling. Writer failures revoke and
unlink capture artifacts. The ordinary feed and underlying listening
buffers are not changed. Overflow does not fabricate a complete clip.
Writer receipt is independently validated offline; no raw file is deemed
durable/compliant before exact pairing, size, finite samples, source-boundary,
SHA-256, accepted ordinary snapshot and durable normal/settled exit checks.
Any writer/pump drop, rollover, overflow or contention rejects the raw
comparison (unknown/unsupported nonselected sources are counted separately).
The copied research worker produces a bounded mapping record only on
successful ordinary queue admission; host rechecks persisted frames and
closed lifecycles. A sealed completion inventory comes only after both
writers join; host separately proves normal supervised game exit. This does not qualify runtime latency or output transparency without
the actual OpenAL loopback comparison.

## Private authorization and lifecycle

Only for explicitly approved, legally accessible sources and the actual
selected runtime. First use ordinary observations to obtain stable
`openal.buffer.<hex fingerprint>` identities; this capture must never enable
unrestricted profiling by recording every game source. Host grants require
exact game executable SHA-256, build fingerprint, research runtime library
SHA-256, private directory, selected identities, independent capture and
retention expiration. The runtime additionally checks current
`/proc/self/exe` and loaded library device/inode, session token,
0600 grant and 0700 directory, steady-clock deadline, and an exclusive
one-use start marker. Runtime compares actual canonical grant bytes to
host-supplied expected bytes at open and continuously rechecks grant
identity/content and directory inode on its off-mixer worker. Replaying a grant cannot overwrite or delete retained
comparison evidence. The host refuses finalization while that PID remains
alive (conservatively also refusing PID reuse). A host
`verify` must run immediately before authorized launch; `finalize` checks
binary hashes/inodes again. Do not make the grant in a shared directory or
copy it into the repository. The runtime's file checks are not external
attestation or a replacement for host consent/rights review. No DRM,
anti-cheat bypass or protected process is involved.

Example prepare/build (separate research tree; never install globally):

```sh
python integrations/runtime-openal/research-pcm/prepare.py --source /private/pinned-openal --output /private/research-openal
cmake -S /private/research-openal -B /private/research-build -DCMAKE_BUILD_TYPE=Release
cmake --build /private/research-build --parallel 1
```

Host grant (select only independently authorized source fingerprints
already observed, exact actual runtime and app):

```sh
python integrations/runtime-openal/research-pcm/scope.py grant /private/new-run \
  --game-executable /private/game --game-sha256 <sha256> \
  --build-fingerprint <64-lowercase-hex> \
  --runtime-library /private/research-build/libopenal.so.1.25.2 --runtime-sha256 <sha256> \
  --source openal.buffer.<16-hex>:<full-sha256>:<source-rate>:<channels>:<frames>:<variant-index>:<byte-count> \
  --capture-seconds 300 --retain-seconds 3600 --authorized-selected-source-pcm
python integrations/runtime-openal/research-pcm/scope.py verify /private/new-run
```

The output supplies private environment values; an exact supervised launch
uses the verified private library directory, isolated ordinary feed and
research grant without modifying the original game binary. No ordinary
runtime adapter pin or package is changed. Use the host's separate
`grant-hash --identity openal.buffer.<16-hex> --authorized-selected-source-hash`
with the same exact binary scope to establish the selected digest/shape
without raw audio. For either scope the supervised controlled launch must
exit normally before finalization:

```sh
python integrations/runtime-openal/research-pcm/scope.py run --authorized-offline-launch /private/new-run -- <game arguments>
```

This launcher is for a dedicated, authorized offline copy, not an existing
user game session. A timeout revokes/discards and terminates only its child.
The ordinary feed and exit receipt are private too.

```sh
python integrations/runtime-openal/research-pcm/scope.py finalize /private/new-run
```

The resulting private `capture-integrity.json` links each exact raw float32
interleaved window and sidecar by SHA-256; the command emits only aggregate
counts. A decoder for comparison may read exact valid private windows while
retention is active; no normalization, repeated-sample interpolation or
collage across gaps. If the user revokes permission, wants cleanup, or
comparison finishes, call:

```sh
python integrations/runtime-openal/research-pcm/scope.py revoke /private/new-run
```

Capture authorization is limited to at most 30 minutes; retention can
continue independently up to 24 hours for the authorized comparison. During
the live game, the worker stops/deletes on revocation or retention expiry
(polling every 20 ms off the mixer). A separate private cleanup watcher starts with the host grant and remains
alive after normal game exit until retention expiry or revocation.
`verify`/`finalize` reject expired/revoked scopes and cleanup. If the
environment resets or watcher is killed, the caller must invoke cleanup
on recovery; we do not promise deletion across a powered-off computer.
Revocation uses an independent private-directory marker even when scope
metadata is missing or corrupted. Revocation
unlinks files, not guaranteed secure SSD erase, and must be repeated after
normal process exit. No raw capture can be pushed to GitHub or included in
a public receipt.

## Controlled regression design

```sh
c++ -std=c++20 -O2 -pthread -o /private/hb-pcm-worker-test \
  integrations/runtime-openal/research-pcm/worker-test.cpp -ldl -lcrypto
python integrations/runtime-openal/research-pcm/verify-worker.py /private/hb-pcm-worker-test
```

Tests exercise actual off-mixer file writer, selected ID restriction, grant
absence and wrong token, repeat cap, exact sample bytes, no source
boundary padding, continuity and seek rejection, non-observation, longer
native/resampled provenance, bounded windows, one-use grant, and explicit deletion. The
test creates and deletes only private temporary **nonmusical numeric
fixtures**; no game PCM. Separately execute existing ordinary/shared
OpenAL loopback test in ordinary and research builds with matching inputs,
including research grant disabled and authorized capture enabled. Compare
ordinary emitted field/sequence/lifecycle receipts excluding volatile
timestamps and byte-exact listening output, source/instance capture
correspondence, actual capture rate and timing, producer counters,
activation/expiry/revocation, and bounded sustained CPU. A result with
capture data but altered ordinary outputs is a failed gate. No actual
game/model classification or physical controller claim from these tests.
