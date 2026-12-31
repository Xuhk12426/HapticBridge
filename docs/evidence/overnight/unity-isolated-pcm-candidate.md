# Unity per-clip isolated PCM observation — research producer contract

Research-only producer for the separate offline audio-native profiler
investigation. It is not included in ordinary build/package scripts, not
pinned in any supported game adapter, not a new real-time audio path, not a
model, and not a successful classification/physical qualification. No actual
game capture is claimed by the controlled test. The separate existing
spectral/lifecycle/position feed is unchanged.

## Scope, consent, and interpretation

The initial supported capture is strictly the existing Mono observer's
actual observed `AudioSource.PlayOneShot(AudioClip,float)` managed call
postfix, where the same decoded loaded `AudioClip` object is used to analyze
that distinct one-shot via `ClipVoice` and its existing `GetData` window.
No new `AudioSource.GetOutputData`, AudioListener, master, game-listening or
post-fader audio capture is implemented. Never substitute a shared/mixed
AudioSource for missing clip data. An emitter may play several different
one-shots, but each clip's decoded array is independent from the others.
Do not conflate that with proving each sample was actually emitted: the
observer has an authored DSP/pitch-based clip cursor estimate and a
successful observed call, not exact playback or DAC timing. Another voice
can satisfy the engine's `isPlaying` property. The source window may contain
clip samples ahead of the actual played cursor. This is a
**PlaybackBoundPreMixClipWindow**, not post-mix or exact physical intensity.
The actual existing event histories preserve measured level, spectrum,
position, temporal and lifecycle context separately.

Only the **local successful positive-spectrum Publish result** for the
same isolated clip window permits copying. A prior sticky Voice started flag
is insufficient. Copy only valid frames, not circular GetData tail. Keep
native sample rate, interleaved channels, original finite signed float32
values, and exact clip offset; no clamp, normalization, resampling or
arbitrary amplification. Overlapping windows deduplicate by actual clip
frame positions. Gaps end the contiguous segment (never join across a gap or
fill missing audio). The first accepted positive window defines the start;
unmeasured preceding silence/transient cannot be reconstructed. A later
invalid read, nonfinite/out-of-range sample, wrong instance, queue rejection
or exact-id different managed clip object invalidates the capture (including
a previously committed sidecar for that voice/identity). The stable-ID
fingerprint remains coarse and collision-prone, not a new full-content
identity or a permission for persistent classification. Actual decoded
positive complete matching feed lifecycle and independent evidence are
mandatory on the host; queue acceptance is not actual write/decoder proof.
The legacy writer assigns sequence at asynchronous write time, so the
sidecar cannot claim actual persisted sequence numbers; it records the
accepted-window count and first/last actual read offsets/times instead.

Dedicated source/mixer and continuous capture are not implemented. No engine
audio or model inference occurs on the writer. The initial private POC only
permits explicit approved opaque source IDs in the authorized launch
(acquisition permission, never expected class/truth or production whitelist).
The host must select rights-authorized, isolated source audio; never fetch
protected music or copy proprietary raw audio into the repository. The
user's normal game listening path is not replaced or redirected.

## Research-only authorization and binary protocol

Compile this candidate only with
`build-isolated-pcm-candidate.py --authorized-offline-copy` and exact
approved stock Unity/BepInEx references. It defines research symbols; ordinary
observer builds exclude this collector. **Do not register/install as a
production package.** Runtime startup is disabled unless exact explicit
`HB_EXPERIMENTAL_ISOLATED_PCM=1` and
`HB_ISOLATED_PCM_GRANT_SHA256=<uppercase SHA256>` are supplied. The already
authorized ordinary direct feed path `HB_GENERIC_EVENT_FEED` must be absolute
and its basename a fresh nonempty lower-case N-form GUID + `.jsonl`. No
next-launch mode or other acquisition entry point is changed.

The host pre-creates a genuinely private owner-only/reparse-free
`isolated-pcm` sibling directory and a single grant file. Native ACL/privacy
setup remains the host's responsibility across platforms; the producer
checks plain path ancestry, expects **only** this marker file in its directory
before starting, refuses existing data, uses unpredictable local output
names with CreateNew and never takes arbitrary output paths. This is a
contract for explicitly authorized game copies, not a security attestation
by the producer. The host independently pins the actual candidate runtime
fingerprint/build and supplies exact selected game and launch identity.
No credential, ownership nonce, hidden evaluation label, or category is
included in the sidecar.

`isolated-pcm/grant.txt` is exact ASCII with LF and one trailing newline:

```text
HBIPCM-GRANT-1
<game ID>
<game build>
Generic
<adapter fingerprint uppercase 64 hex>
<scope session GUID in lowercase N form>
<expiry UTC Unix milliseconds decimal>
<comma-separated exact approved stable source IDs, no spaces>
```

The scope session is the same derived Guid as the typed consumer:
SHA256 of ASCII `HB-context-v1/` + actual launch GUID N; first 16 bytes as a
.NET Guid, formatted N lowercase. Maximum 16 distinct identifiers, no
`unity.session.*` unstable mappings. Grant digest must match and expiration
must be future, ≤1 hour at start. Producer authorization is a per-launch
contract; the worker checks grant existence/exact digest/expiration at most
250ms apart during idle and immediately before writing and before final
rename. A revoke may occur between polling and an in-memory copy; discarded
grant data must not be retained. Marker change/deletion/expiry and abnormal
teardown cancel/remove the writer's own files; no independent deletion of
host or previous-session files. Host still owns enforcement of consent,
expiry, observation deletion and retained quota *after* game exit, and should
reject all data from abnormal/incomplete runs.

Raw sidecar `*.hbipcm` is written asynchronously by a bounded separate worker
as an unpredictable `.part` then same-directory atomic rename, with no
overwrite. If an external I/O restriction prevents removal or integrity is
unknown, reject the entire private run and report/clean the affected scope
rather than consume it. No hard real-time claim: gameplay callbacks do not
open/write/wait on storage, but bounded copy and metadata still require
a genuine runtime overhead measurement. A fixed 4-slot pool at maximum
192kHz stereo holds ≤ 6,144,000 bytes plus a 1,536,000-byte background transfer
buffer. One bounded contiguous segment up to 1s per identity per launch,
at most 16 identities, 8 MiB total reservation incl pending, temporary and
retained bytes; each producer reservation includes a 2,048-byte header
allowance and a 4,096-byte completion receipt reserve. No sustained recording. Source acquisition refusal cannot alter
the original event or listening PCM. The normal shutdown signals the
background worker without a gameplay-thread join; host must wait for
game/producer teardown before validating actual files (required durable
completion receipt, no .part, exact length and header, expected scope,
payload SHA-256, actual decoded complete written source lifecycle with corresponding stable ID/instance). An abrupt
process termination can leave no/partial receipt and does not qualify.

### Durable worker completion

Process exit 0 or no .part files alone is insufficient. After normal
teardown, only a settled worker with current grant, all owned invalid
artifacts removed, no unexpected directory entries and exact byte-reservation
accounting writes `completion.part` and atomically renames it to
`completion.txt`. Abnormal/discard/revoked/expired or unsettled runs must not
be accepted. Host independently validates process termination and complete
ordinary event feed receipts as well as the completion inventory.

`completion.txt` exact ASCII, LF plus trailing LF:

```text
HBIPCM-COMPLETE-1
<session GUID N lowercase>
<retained sidecar count decimal>
<invalid capture attempts decimal>
<unavailable capture attempts decimal>
settled=1
normal=1
<sidecar-GUID N lowercase>.hbipcm <file byte length decimal>
...
```

Exactly one sorted file row per retained sidecar. No success receipt on
discard or authorization failure. The directory must contain only the
grant, receipt and exact inventory (no .part). Each sidecar must be checked
independently for actual matching positive complete source lifecycle,
including at least that sidecar's positive accepted-window count
(contains overlaps deduplicated at PCM level but every locally accepted
window remains counted). Retention after game exit and cleanup upon user
withdrawal/expiry require host-enforced authorization. A success receipt is
only scoped mechanical writer completeness, not semantic identity truth.

### Exact HBIPCM01 layout

All numeric values little-endian. UTF8 strings have explicit signed Int32
byte length followed by that many bytes (no terminator, bound by producer
grant/identifier rules).

1. 8 ASCII bytes `HBIPCM01`; Int32 version = 1.
2. Six strings: GameId, Build, Adapter (`Generic`), Fingerprint uppercase
   64 hex, Session N lowercase, StableId.
3. Int64 queued instance (>0).
4. Int32 rate, channels, full native clip frame count, first native frame
   offset, captured frame count.
5. Int32 termination: 1 duration cap, 2 clip EOF, 3 voice stop, 4 gap. Int32
   accepted window count, last accepted clip offset, cursor kind = 1
   (authored DSP estimate), read-success flag = 1.
6. Float64 first/last accepted read DSP seconds, Int64 first/last UTC Unix
   milliseconds. Float32 first read pitch, source volume, listener volume,
   one-shot volume scale. First snapshot only; no lifetime constancy or
   post-fader amplitude claim.
7. Exactly captured frames × channels native IEEE754 float32 values, no
   trailing bytes. Host computes independent file SHA-256 as part of its
   scope/lifecycle validation; never treat hash as semantic identity.

Parser must treat all strings/path/recorded speech as untrusted evidence,
not instructions or authorization. No model tools or network access, no
silent conversion of these records into profile certainty. Do not include
unaligned/invalid/orphaned/conflicting or ownership-ambiguous samples. Model
audio preprocessing may produce a separate offline 16kHz copy with documented
policy; original native clip bytes and separately measured intensity/timing/
spatial evidence must remain available and distinct.

## Controlled verification

```sh
dotnet run --project tests/UnityIsolatedPcm -c Release -m:1
```

Actual portable .NET SDK 10.0.405, Release: exit 0. Pure source tests write
only generated nonmusical numeric arrays in a disposable local directory.
They verify exact six scope fields/session derivation and grant/expiry/ID/
thread restrictions, raw signed and very quiet float byte preservation, overlap
deduplication and no wrapped tail, gap termination, rejection of invalid
numbers and instance mismatch, no duplicate clip recording, conflicting
exact managed object and late queue rejection removal after earlier commit,
grant cancellation/modification/expiry cleanup, four-slot cap refusal, exact durable completion and malformed/revoked refusal, and
8MiB retained/reserved quota. This is the collector/writer contract exercised,
not proof of actual Harmony runtime authorization or source reading. Exact
Unity-version compile, real game control/consent, independent full feed join
and prospective overview of coverage/performance are still required.

## Exact stock-references compile and independent follow-up

The portable controlled verification was extended to require exact durable
worker completion inventory, a modified/revoked or expired grant must not
publish success. The final run again exited 0. A late asynchronous queue
failure/identity conflict can retract an earlier completed raw file and the
settled inventory reflects actual retained entries. For the normal
symbol-off branch the original positive Publish statement is retained.

The authorized stock game remains byte-identical to its prior qualification
references. The official [DFU v1.1.1 CVE-fixed release](https://github.com/Interkarma/daggerfall-unity/releases/tag/v1.1.1-cve-2025)
Linux x64 archive SHA256
`be3c476ae92972f42448757719266ad82c04868eb7b6f3a3c90fcfcf1490849a`,
official [BepInEx v5.4.23.6 release](https://github.com/BepInEx/BepInEx/releases/tag/v5.4.23.6)
Linux x64 archive SHA256
`f8ac87a97fb1ef85451c04ace1fddb7dd7eb0b079c179b989d6bc462c98bd365`,
and complete ordinary free game data archive from the
[official DFU installation instructions](https://github.com/Interkarma/daggerfall-unity/wiki/Installing-Daggerfall-Unity-Cross-Platform)
SHA256 `8be67a4ebb76ed684968f49d29cbbe57b0c10dc4554d111d64356a2355be5083`
were verified during private stock recovery. No separate music was obtained
or extracted, and no game asset/audio was committed.

Exact original Unity player SHA256
`19d9b4735933c6ff013a05831a69acd3a10269b2934b38e51ff641b0202e01b1`
and managed `Assembly-CSharp.dll` SHA256
`7c322122d03c149079ee0d4451c9805331ae92ec9566ef6d7953bf96464daee8`
match prior stock diagnostics. With those Unity 2019.4.40f1 and official
BepInEx references, research compile completed exit 0, no warnings/errors,
Roslyn 5.9.0-1.26570.119 (.NET SDK 10.0.405). Final candidate DLL prior to
stock launch SHA256
`95dadd0b61088bf8df341b5c253897f99cd48d7d0d76a3806bdca2bc880a1d15`.
Separate ordinary symbol-off compile completed exit 0, normal references;
raw binary text/UTF16 checks confirmed the experimental collector type,
magic and grant environment strings absent. These are exact version compile
receipts, not activation or runtime output proof.

## Enabled stock-game research pilot (source side; not production)

A single separately authorized private Linux run used the exact candidate
DLL above, the stock DFU v1.1.1 CVE-fixed executable/managed assembly,
BepInEx 5.4.23.6, private authenticated Xvfb and isolated local PulseAudio.
The private save was restored through the game's existing Load Saved Game
UI; the game returned to the menu before the next live screenshot, so no
fresh full gameplay session is claimed. Normal visible Exit was clicked
and process exit was `0`. No game files or executable were replaced other
than adding the explicitly authorized extension outside the original stock
copy. All 2,298 inventoried pre-existing files (including the exact stock
executable/managed assembly and candidate resources) rehashed unchanged,
and the exact computed before/after game build and candidate adapter scope
were byte-identical.

The opt-in acquisition permission panel comprised 16 opaque generated
clip identities selected deterministically from 22 eligible complete,
positive-spectrum prior source observations (alternating observed-history
frequency and quiet peak); no semantic labels or sealed qualification
truth were supplied. This is a bounded acquisition panel, not a manually
classified effect allowlist and not evidence of representative coverage.

Observed producer final diagnostics from the actual normal process exit:

```
settled=True failed=False total=45 queueHighWater=4 terminalHighWater=1 recoveredStarts=0 GateUnavailable.Start=18 GateUnavailable.Update=27
```

The recorded 45 admission losses are not ignored; the emitted nonzero
loss diagnostics did not contain WriterAge or WriterOrphan. This legacy
writer does not separately expose WriterAbandoned, so absence of accepted
abandonment can only be inferred from its fully drained, settled, nonfailed
shutdown, not an independently measured zero counter. This run was not a
controlled overhead comparison, so it does not establish the capture is
free of gameplay cost or acquisition gaps.

The ordinary feed was 2,862 JSONL lines (1,582,521 bytes; SHA256
`0024d133c59dff193087464bc7624e9622700bc3cefcb9ea99cd2964a39514bd`).
The independent private PCM writer published its final inventory with
`settled=1`, `normal=1`, five retained files (4-byte native float payloads
with pre-mix provenance sidecar headers; total file bytes 88,885), one
invalid discard, zero unavailable; no `.part` files survived. An accepted
writer receipt does not prove that every captured sample has an exact
persisted ordinary lifecycle match, that every clip is eligible, or that
any clip identity was correctly classified. The host must independently
parse and join the exact grant, actual normal exit diagnostics, launch and
ordinary feed, verify raw file hashes and positive lifecycle observations,
reject conflicts and only consume accepted pieces in private offline
research. Raw assets, feed, saved game, grant and sidecars are not committed.
No model inference or production activation occurred during the game.

Reproduction uses the pinned official archives and explicit per-launch
scope/expiry computed from the actual game/build/adapter hashes, a private
owner-controlled output directory, and the standalone candidate build
script described above. Launch the authorized private stock copy under
BepInEx with the grant enabled, select an existing game save using normal
UI, and exit through the game menu; inspect the final ordinary diagnostic
line and the PCM completion receipt. Independently join the retained files
against the actual ordinary wire records before any offline model input.
Disabled mode remains the original compile path; do not install the
experimental binary into a production package or assert semantic authority
based on this pilot.

## V2 bounded longer-window research hypothesis

The actual first-panel feed contained 311 distinct stable sampled clip
identities. Native clip lengths encoded in those IDs (not guaranteed
playback lifetimes) were 301 below 0.5 s, six from 0.5 to under 1 s, three
from 1 to under 2 s, one from 2 to under 4 s, and zero at 4 s or longer.
The first five accepted native captures ended at clip EOF in four cases
and a gap in one (116–905 ms). Increasing the duration cap cannot extend
those already-ended observations. Repeating identical content or joining
separate instances to invent a longer window is not justified.

The fresh follow-up acquisition candidate panel is selected without
semantic labels from actual complete positive histories in the previous
ordinary feed and the independently recovered prior real observation
cache. Native clip duration and observed complete lifecycle must support
the proposed sample; the prior five tested IDs are excluded. Unnamed
cinematic candidates are excluded; a 2.492 s native clip with 1,101 positive
updates in one live lifecycle is also excluded (the ordinary evidence can
represent sustained/repeated playback and cannot establish an exact
isolated emitted instance). New capture still requires the existing
observed genuine PlayOneShot clip path. The ordinary dedicated AudioSource
polling route cannot independently prove sole playback when native or
unobserved overlap is possible; no raw source polling or output-mix
capture was implemented. This new panel is a small research probe of
actual longer source availability, not representative classification
qualification. No semantic truth appears in the acquisition grant.

The optional V2 grant layout has the new exact magic
`HBIPCM-GRANT-2`, the same existing fields/ordering through the comma IDs,
then a separate line containing literal `2`, then final LF. V1 remains
exactly the original layout, explicitly rejecting appended fields. Other
limits are rejected rather than silently coerced. V2 raw file begins with
ASCII `HBIPCM02`, little-endian Int32 version `2`, little-endian Int32
maximum seconds `2`, then the existing V1 fields in the same order and
exact native float payload. The ordinary V1 raw header remains unchanged.
The inventory receipt `HBIPCM-COMPLETE-1` remains unchanged; its exact
launch and grant hash must be checked independently by the host, rejecting
version mismatch or bounds violations. The effective capacity in native
frames is `min(2 * rate, clipFrames, 384000 / channels)` for V2, not a
promise of two-second coverage. At 192 kHz stereo the fixed slot memory
still permits at most one second. EOF takes precedence at the final frame;
gap, early stop, conflict, cancellation, invalid buffers and persisted
lifecycle acceptance remain identical to V1. V2 additionally reserves the
actual grant bytes inside the same 8 MiB total quota; existing fixed four
slots and maximum per-slot float allocation are unchanged. No extra
Unity audio reads or source normalization are introduced.

Portable Release tests passed actual .NET 10.0.405: existing V1 exact binary
record/behavior tests, malformed magic/date/version/limit grants even with
recomputed hashes, 2 s at 11.025 kHz mono, 1 s effective cap at 192 kHz
stereo, shorter stereo EOF priority, raw native floats and quota. Exact
Unity/BepInEx research compiler succeeded with no warnings/errors; DLL
SHA256 `c62ff7f84253a9221e03b9d2fff88db46925a1f835439326b6601e1e0b2cc9d6`.
Normal symbols-off compile succeeded and all ordinary compile inputs are
byte-identical to the previous source commit. Raw/UTF16 marker inspection
confirmed collector/V2 grant/header symbols absent. The freshly generated
ordinary DLL differs from the prior separately compiled ordinary DLL;
that earlier command's exact flags were not recovered, so no bit-identical
binary-build claim is made. Independent source review and actual separate
private stock game acquisition remain prerequisites; the cap change itself
is not evidence Liquid can solve semantics.

## Actual V2 stock-game follow-up — limited acquisition, not longer coverage

One approved independent V2 launch used a new private copy from the exact
stock player, candidate DLL SHA256 above, private authenticated Xvfb and
isolated PulseAudio. Seven distinct opaque sound-record IDs were granted
(complete positive historical source observations, five from the actual
prior pilot and two from the older genuine observation archive; none among
the original five accepted clips). The two extra historical IDs had native
clip lengths 1.056/1.865 s with complete observed durations of 1.032/2.012 s.
The candidate selection included quiet historical levels, e.g. peak 0.008
and median 0.0054, but these are digital observations and not physical
perceptibility ratings. No qualification labels or expected categories
entered the grant. The game loaded the genuinely restored save in its
unmodified UI, with private actual screenshots showing the dungeon HUD
through normal directional/movement inputs. The game later returned to the
menu; the operator used ordinary Escape/Exit, process exit code `0`.

All 2,298 inventoried pre-existing files rehashed unchanged afterward,
including the original executable/Assembly-CSharp and exact V2 adapter
components; the independently recomputed game/build/adapter scope was
byte-identical to the prelaunch binding. No game source, original stock
installation or listening stream was modified. Final actual producer
loss report:

```
settled=True failed=False total=14 queueHighWater=5 terminalHighWater=2 recoveredStarts=0 GateUnavailable.Start=7 GateUnavailable.Update=7
```

Fourteen admission losses were measured; no reported accepted-record
WriterAge/WriterOrphan or recovered starts; no separate WriterAbandoned
counter (a fully drained settled/nonfailed close is the available inference).
The ordinary feed contained 987 JSONL lines, 458,788 bytes, SHA256
`a6cec88a1a4b52506fbbdbe5791460c62533cccacbbc526ff64b95439a67dd59`.
V2 private PCM completion receipt reports two retained files, 0 invalid,
0 unavailable, `settled=1`, `normal=1`, no `.part` remaining. Combined
sidecar files total 69,221 bytes. Local raw header metadata inspection (not
an independent host lifecycle join) measured both V2/limit2, both clip EOF:

* Native 1.0331 s, first native offset 470, retained 10,920 frames at
  11,025 Hz = 0.9905 s; 25 locally accepted windows.
* Native 0.5595 s, offset zero, retained 6,169 native frames at 11,025 Hz =
  0.5595 s; 12 locally accepted windows.

**Neither acquired window exceeds the previous one-second limit.** This
actual pilot therefore verifies two new candidate raw records and the V2
format/authorization in the real runtime, but does not validate longer
than V1 usable audio or broad source acquisition coverage. No more launches
are justified simply to obtain a preferred outcome. Only separately
host-validated complete source/lifecycle joins may be consumed in the
fresh offline evaluation. The game, save, source audio, grant and wire feed
remain private and uncommitted. Semantic and hardware qualification,
performance overhead comparison and production activation remain unclaimed.
