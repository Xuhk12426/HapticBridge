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
allowance. No sustained recording. Source acquisition refusal cannot alter
the original event or listening PCM. The normal shutdown signals the
background worker without a gameplay-thread join; host must wait for
game/producer teardown before validating actual files (no .part, exact
length and header, expected scope, payload SHA-256, actual decoded complete
written source lifecycle with corresponding stable ID/instance). An abrupt
process termination can leave no/partial receipt and does not qualify.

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
grant cancellation/modification/expiry cleanup, four-slot cap refusal, and
8MiB retained/reserved quota. This is the collector/writer contract exercised,
not proof of actual Harmony runtime authorization or source reading. Exact
Unity-version compile, real game control/consent, independent full feed join
and prospective overview of coverage/performance are still required.
