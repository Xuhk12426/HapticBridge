# Exact OpenAL Soft 1.23.1 research-only controlled gate

The checked and separately compiled research variant is **not** the
qualified observation-only runtime or a production package. No stock
game, game audio, real source hash grant, model or physical hardware was
used in these tests. Controlled procedural numeric inputs only. The
separate stock game hash-only preflight is still pending authorization.

## Exact inputs and artifacts

- Legacy port source/checks remote `f0e598f1ddff561769b0705a3301934e8baa2ae7`.
- Ordinary candidate remote `f51e4e0073347d101037c000badfb449a567dfc4` unchanged.
- Verified shared 1.25.2 source-capture worker/protocol remote
  `8c0b5d5ace5a35a84f91c18b645b92749e1f6473` unchanged.
- Official pinned 1.23.1 upstream `d3875f333fb6abe2f39d82caca329414871ae53b`.
- Generated preparation receipt SHA-256
  `b364d41a48cfc2aa84cf30569666db31a44c1a90f430909f3bc54add8e4c0d7a`.
- Research shared Linux x64 binary SHA-256
  `bc726d54b89bc2b85970f0371b5ebad9d2ff7f3f7523631b8de9714d0cfd28e9`.
- Controlled native fixture executable SHA-256
  `3a7167ed9bee30eac8aa7455594952b18e8e55cd6510b833b1cf1b3aa5819aa8`.
- Standalone actual worker fixture executable SHA-256
  `33d135fed4cd8ba718ce47d8db9e5a90f8b9970a98ddbe487d8005ab715c43d3`.
- Exact native test stdout SHA-256
  `b82ac6bfc929875aa7938a6f3fbe77eae1fdd74cc504678b4cea59ab19e27375`.
- Exact worker test stdout SHA-256
  `1ccc0589b26c84e6e4585c4dce4f77b95919ed67433c70bd5fbffd05e66f5b5e`.
- Exact ordinary observation/lifecycle test stdout SHA-256
  `a19df4e7fbf0b46ec943a5fc46d1e3f2ddcf54d5e3892a3c2d42354e18f061de`.

GCC 14.2, CMake 3.31.6, Release `-j1` with `ALSOFT_EXAMPLES=OFF`,
`ALSOFT_UTILS=OFF`, `ALSOFT_EAX=OFF`, OpenSSL Crypto 3.5.10. Incremental
build paused for an unrelated model timing window at 36%, resumed and
completed final link exit **0**. Two warnings, no error. No recording
through a game was performed. Original ordinary binary still SHA-256
`3d8b1b2a4c15038b370b957162c72bd47a1c2292d798421eeed292b654752197`.

## Controlled native actual OpenAL loopback (exit 0)

The stock bundle, official exact source reference, previously qualified
ordinary observer, and new research lib all report **175** compatible
public exports (same exact reference/ordinary/research export set), same
AL version/renderer/extensions metadata (SHA-256
`9cd01aaf591acfe14d7d30a1e28a41c57c4cda659bf43cc35e474a029c3aa575`), and
byte-identical listening output SHA-256
`3b4608255d55c446a6e10f17eec87156c96a51658b90c37e51d83ea336a56634`.
The ordinary observer and research no-grant arms both report
650 blocks, 1200 published, zero drops/unsupported/overflow/contention,
partial coverage only. Every scoped arm with same listening bytes and AL
metadata: hash-only one digest row and no PCM; actual controlled selected
3 s mono S16 source **144000 frames complete**, exact device-rate float32
source bytes, unselected concurrent source excluded, actual persisted
ordinary local instance join and normal supervised exit. Fresh private
wrong SHA and wrong shape grants each correctly have no qualified output
and fail finalization, leaving no raw. Successful identical-byte SubData
and write-map of a different/unselected buffer both revoke the session
(`revoked=1`), reject finalization and leave no raw. Normal authorized hash
and raw fixture scopes revoked and purged after verification.

This establishes narrowly the controlled legacy mono S16 path. Additional
raw format/stereo, runtime timing and stock-game source selection
qualification are separate; no general game or hardware claim.

## Actual worker with generated header (exit 0)

Exact prior worker fixture source copied to fresh artifact directory to
include *generated legacy* `IsolatedPcm.hpp` rather than its original
sibling. Its ordinary metadata is explicitly synthetic, not game evidence.
6 windows, 3 complete, 3 >2s; hash-only 8 digest rows/no PCM; exact bytes,
repeats, fixed-position continuity, bounded cap, discontinuity, unused
source, normal/settled supervision, grant denial/tamper, scoped revoke,
expiry retention, nonzero child and malformed finalization cleanup,
unexpected symlink residual isolation all pass. No stale raw retained.
The native fixture above separately proves actual mapping/settled join.

## Existing ordinary observation gate on research binary (exit 0)

Same existing 1.23.1 stock/reference/candidate static/queued/mutable-buffer
fixture: exact original controlled listening bytes
`22561313ba2d39888b10eafa1c0d029f251b38b8b18fab636053b96b6fb68ec6`,
175 exports each, 2 static identities / 10 distinct closed instances / 164
records, no wrong queued or stale mutated identity. Eighteen normal
lifecycle teardown repetitions (three each for ordinary device close,
allocated/not played, exit, stress, actual multiple devices, early exit)
passed. All remained partial observation; no ownership promotion.

## Reproduction

From the exact port source, generate research tree as in `README.md`.
Use exact private upstream, reference, stock and ordinary artifacts, not
arbitrary installed libraries. Build generated tree with the options
above. Compile `loopback-test.cpp` using both pinned upstream root and
`include/` and reference `-L... -lopenal -pthread`:

```
c++ -std=c++17 -O2 -I<upstream> -I<upstream>/include loopback-test.cpp \
  -L<reference-library-directory> -lopenal -pthread -o <private>/loopback
python verify.py <verified-1.25.2-research-dir> <private>/loopback \
  <stock-library> <reference-library> <ordinary-library> <research-library>
cp <verified-1.25.2-research-dir>/worker-test.cpp <private>/worker.cpp
c++ -std=c++20 -O2 -pthread -I<generated-tree>/core/hb-runtime123 \
  <private>/worker.cpp -ldl -lcrypto -o <private>/worker
python <verified-1.25.2-research-dir>/verify-worker.py <private>/worker
```

Rerun existing `tests/NativeEventFeed/openal-runtime-123-verify.py` with
prior exact fixture, device-close and stress executable paths and this
research binary. Preserve scoped execution and no contested model timing.
This control pass does not activate the production route or authorize
actual source audio collection. Independent rerun is pending.

## Fresh cloud corrected lifecycle qualification (controlled only)

The ordinary 1.23.1 observer previously passed intermittently because its
ProcessContexts callback stores `DeviceBase*` but `alcCloseDevice` used the
complete `ALCdevice*`. Actual compiler conversion offset is 16 bytes. Two
preallocated distinct device handles deterministically reproduced half the
expected blocks and generations. The ordinary exact fix is d6f4ad5168a6380cd2df49aeaafc046a0b11978c
on its separate research branch. This PCM variant generator reuses the same
ordinary preparer; apply exactly the same cast before research hooks, no
change to authorization or worker. Use only independently corrected ordinary
baseline SHA256 a12031c9f55d4f2881f78f49f3a73ef74a6ef16a494e47b6a23a4ee6e6d67935.
Fresh generated receipt SHA256 1ff83ad8082f00a6c96ad293476b16993fad5c734f56e6e9258c8187bb527ea0;
corrected separate research binary SHA256 2b5bf22f16f9412cc936e7f0d1bb76051a256dbae13229aa9b781c0b0587859d.
Exact pinned upstream d3875f333fb6abe2f39d82caca329414871ae53b, verified
shared source dependency hashes unchanged. CMake3.31.6, GCC14.2, Release
`-j1`, Crypto3.5.10; actual build exit0. Build log SHA256
496d2e9ec0a8ef3ce74d494225940c3c9e54c0474ab8b56230b70d6507ffc52e.
Existing controlled loopback fixture SHA256 3a7167ed9bee30eac8aa7455594952b18e8e55cd6510b833b1cf1b3aa5819aa8;
actual generated-worker fixture SHA256 51f58e200a6116be595113227a34b423b375ffe86c64cf48691341629818a446.
New ordinary public distinct preallocated fixture SHA256 ebbd3135219a4156b6095194897327910b10357c04d7adfb1c8ed66af774885d.
Actual corrected research no-grant 3/3 distinct-device reopen and unrelated
third device closure during active first device PASS. Each produces exactly
10 distinct logical generations, 164 packets, 296 mixer blocks /154
published/0 dropped/122 correctly unsupported/0 overflow/0 contention,
no ownership heartbeat, one terminal Stop per generation and no reuse.
Same numeric stock/reference bytes SHA22561313ba2d39888b10eafa1c0d029f251b38b8b18fab636053b96b6fb68ec6.
Reopen stdout SHA256 fd23bdf27ae4f3540e5fd642517a82b95950bfc2589f920cdf4a522a88cc88fe.
Actual original synthetic scope verifier PASS (same prior log SHA256
b82ac6bfc929875aa7938a6f3fbe77eae1fdd74cc504678b4cea59ab19e27375):
175 exports each stock/reference/ordinary/research; all actual listener
bytes and AL metadata identical; no grant and hash-only no PCM; exact
selected original synthetic numeric 144000-frame/3s mono S16 isolated
source rendered float32 exact; ordinary join, wrong SHA/shape rejected,
SubData and mapped writes revoke, failed scope and retention purge.
Existing generated worker control PASS, identical log SHA256
1ccc0589b26c84e6e4585c4dce4f77b95919ed67433c70bd5fbffd05e66f5b5e.
Existing full public ordinary observation parity PASS, log SHA256
a19df4e7fbf0b46ec943a5fc46d1e3f2ddcf54d5e3892a3c2d42354e18f061de,
175 exports each,2 IDs/10 complete/164 records,18/18 teardown/stress normal
exits, no ownership. Independent fresh verification now PASS for the exact candidate; no actual
real-game launch or grant without fresh explicit selected authorization. No actual audio, real game hash/PCM
scope, inference, profile or production activation.

Independent fresh controlled pass3 actual: exact corrected research candidate
2b5bf22f16f9412cc936e7f0d1bb76051a256dbae13229aa9b781c0b0587859d,
fresh compiled public loopback SHA3a7167ed9bee30eac8aa7455594952b18e8e55cd6510b833b1cf1b3aa5819aa8,
independent generated header worker SHA0406675dcccb93f767c09af488407f5a0d951b53e8be3d741b69de078b49718d,
fresh distinct fixture exact ebbd3135219a4156b6095194897327910b10357c04d7adfb1c8ed66af774885d.
Independent original scope, generated worker,3/3 distinct-device and full
175-export/18-exit listening controls produced identical log hashes
b82ac6bfc929875aa7938a6f3fbe77eae1fdd74cc504678b4cea59ab19e27375,
1ccc0589b26c84e6e4585c4dce4f77b95919ed67433c70bd5fbffd05e66f5b5e,
fd23bdf27ae4f3540e5fd642517a82b95950bfc2589f920cdf4a522a88cc88fe,
and a19df4e7fbf0b46ec943a5fc46d1e3f2ddcf54d5e3892a3c2d42354e18f061de.
Exact corrected candidate is approved only as a future isolated research
runtime pin after separately authorized source selection and actual native
proof; it is not ordinary observer, not production activation and does
not authorize a real game launch or source acquisition. Existing real game
normal-settlement, cryptographic proof, consent, source eligibility and
retention requirements remain unchanged. No actual game raw capture occurred.
