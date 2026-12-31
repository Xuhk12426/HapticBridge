# Stock Daggerfall Unity 1.1.1 — contextual-source feasibility audit

This is a read-only **official version-tag source inspection**, not a new
gameplay or model test. No game audio/asset bytes, held-out identities, semantic
labels, or game changes are used. It does not establish that an arbitrary
installed build exactly matches the tag. Prior exact local stock assembly
proof remains in [the diagnostic receipt](unity-authored-direct-edge-static.md).
The independent typed consumer is
[be5955429dff23bd189cc61f0e0b65fbf1e0cb61](https://github.com/Xuhk12426/HapticBridge/commit/be5955429dff23bd189cc61f0e0b65fbf1e0cb61).

## Authored mixer/source inventory

Source reference: [DFU v1.1.1 tag, commit
0038a1e61999ad2c73fb1f33b706cae9a88ec66f](https://github.com/Interkarma/daggerfall-unity/tree/0038a1e61999ad2c73fb1f33b706cae9a88ec66f).

A metadata-only Git tree inspection and reads of tracked script and serialized
scene/prefab text yielded:

| Source inventory | Result |
|---|---:|
| Tracked C# files | 1,038 |
| Case-insensitive C# matches for `AudioMixer` | 0 |
| Tracked `.mixer` or `.mixer.meta` paths | 0 |
| Tracked scenes/prefabs | 46 |
| Explicit `OutputAudioMixerGroup:` declarations in those paths | 24 |
| Non-null declarations (anything other than `{fileID: 0}`) | 0 |
| Tracked WAV/OGG/FLAC/MP3 paths or corresponding `.meta` | 0 |

The null declarations include the stock player, doors, enemy, missile and song
player prefabs and main/startup scenes. Runtime-created or externally modified
objects and binary asset contents were not measured. An actual API observation
of the source's mixer assignment is still required before claiming runtime
coverage. Null is unavailable, not evidence of a particular role.

Reproduce without checking out or downloading game audio by using a local
metadata-only checkout of the official code at the exact tag (commands read
only C# and scene/prefab text, and tree path names):

```sh
test "$(git rev-parse HEAD)" = 0038a1e61999ad2c73fb1f33b706cae9a88ec66f
git ls-tree -r --name-only HEAD | grep -Ec '\.cs$'
git grep -in 'AudioMixer' HEAD -- '*.cs' # exit 1: no matches
git ls-tree -r --name-only HEAD | grep -icE '\.mixer(\.meta)?$' # 0
git ls-tree -r --name-only HEAD | grep -Ec '\.(unity|prefab)$'
git grep -n 'OutputAudioMixerGroup:' HEAD -- '*.unity' '*.prefab' | wc -l
git grep -n 'OutputAudioMixerGroup:' HEAD -- '*.unity' '*.prefab' | grep -vc '{fileID: 0}' # 0
git ls-tree -r --name-only HEAD | grep -icE '\.(wav|ogg|flac|mp3)(\.meta)?$' # 0
```

## Runtime relation vs numeric coincidence

Version-tag source confirms several importantly different paths:

* [SoundReader.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/SoundReader.cs):
  the main integer loader imports the sound bank and gives clips an opaque
  index/record-ID name, including substituted sound clips. A same-class typed
  enum wrapper forwards its argument to the integer loader; the UInt32 record
  ID wrapper uses a separate lookup. Seeing the integer underneath does not
  prove that a typed wrapper ran. The cached clip can play later without any
  active loader call.
* [PlayerFootsteps.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/Game/PlayerFootsteps.cs):
  ordinary movement reloads cached clip fields through explicit integer casts,
  then plays the actual cached objects. Observing only naturally invoked
  typed loader-return wrappers cannot be assumed to cover ordinary movement.
* [DaggerfallAudioSource.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/Internal/DaggerfallAudioSource.cs):
  typed playback wrappers exist and delegate to integer overloads. A legitimate
  typed playback argument could provide descriptor evidence if independently
  paired to exactly one actual emitted playing instance. Deferred loading and
  asynchronous callbacks must not be credited as synchronous joins.
* [SndFile.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/API/SndFile.cs)
  and [BsaFile.cs](https://github.com/Interkarma/daggerfall-unity/blob/0038a1e61999ad2c73fb1f33b706cae9a88ec66f/Assets/Scripts/API/BsaFile.cs):
  the main source bank is DAGGER.SND; numeric directories stringify record
  IDs rather than supply a second authored descriptive name. The installed bank
  directory has not been independently inspected in this source-only audit.
  Reverse mapping that record ID to the same enum label cannot become a second
  independent content-matched descriptive asset.

At the exact consumer revision above, Profiler chooses
`RuntimeAssetEvidence.FindOpenAlWavReferences` only for an OpenAL adapter;
Unity Generic receives an empty reference dictionary.
`DiscoveryEvidenceGate.HasCorroboratingContext` for typed evidence requires a
direct typed descriptor relation in a measured complete history and either
an actual specific mixer bus or independently content-matched descriptive
reference from that same history. Caller, owner, source-name coincidence and
shared stable identity cannot substitute.

**Disposition:** DFu may have genuine typed arguments and measured isolated
clips but the evidence gate's independently specific bus/asset opportunity is
not established. Tag-source evidence predicts a null mixer in stock DFu, not
a role. Even an exact managed call-edge diagnostic cannot manufacture the
missing corroboration. Next perform an actual native API mixer availability
census and, if legitimate, exact typed descriptor-return/playback
association. Do not activate an unqualified classifier or loosen the gate;
if stock DFu really lacks independently attributable context under this
contract, a genuinely different independently evidenced supervision method
(or a different existing game qualification candidate) needs independent
review and explicit separate measurement. No successful Qwen profile or
digital/provider output follows from this source audit.
