# Data acquisition, evidence and release boundary

The seed is for pipeline qualification. It cannot qualify a production model. No music is fetched, no game ownership implies training permission, and no publication of audio or resulting weights has been authorized. No durable cloud transfer service has been verified. Reacquire from the original hosts using the pinned, sequential recipes in `data.py` and [Meta file index](data_meta.sha256). A changed archive fails its SHA-256 check. Do not substitute an unreviewed release or silently regenerate the hashes.

## Reproduce

Linux cloud, Python 3.12, NumPy and SoundFile. Use an empty dedicated root outside the checkout. Windows runs through the local supervisor with the D-drive guard. Leave caches, audio, rights records, manifests and inventories there. They can contain private paths and game identifiers.

```sh
python neural/data_test.py
python neural/data.py prepare --root ../scratch/pilot
python neural/data_report.py ../scratch/pilot/manifest.jsonl > ../scratch/report.json
diff -u neural/data_pilot.json ../scratch/report.json
python neural/data_crosscheck.py ../scratch/pilot
python neural/data.py survey --root ../scratch/pilot --libri dev-clean
python neural/data_report.py ../scratch/pilot/survey/manifest.jsonl > ../scratch/survey.json
diff -u neural/data_survey.json ../scratch/survey.json
```

The cross-check needs ffprobe. For the optional decoder test, place the [vgmstream r2168](https://github.com/vgmstream/vgmstream/releases/tag/r2168) CLI on PATH. The tested Linux ZIP SHA-256 was `2dfdfddda68e0e36e62f20dc050a4e45f4bc3318c7efeadf8a063df646d57c84`. Five tests passed including generated PCM16 FSB5 and Wwise-compatible PCM RIFF, a multi-library Steam fixture, changed content, interrupted transfer simulation, gain duplicates, silence, clipping, corrupt audio, anti-phase narrowband audio and split/lock conflicts. Real proprietary banks, Steam installs and Windows file permissions remain unverified.

[The pilot](data_pilot.json) covers 3,489 files. [A separate expanded survey](data_survey.json) covers 6,442 files including the pilot. After screening it contains 5.75 h dialogue, 0.37 h effects and 0.25 h environment. These estimates may include residual near duplicates or ambiguous labels. The survey avoids materializing the LibriSpeech corpus during cloud auditing and omits paths, so it cannot be fed into training. [66 independent ffprobe checks](data_crosscheck.json) sampled pilot training and validation only. No declared rate, channel or vocabulary conflict was flagged. This does not establish semantic accuracy. Sample and listen independently before a campaign, especially for wet footsteps, room tone, equipment drones, footsteps under speech and possible music. Corrections affecting final scores require retiring that holdout.

Portable index digests are SHA-256 of all lowercase hex file hashes sorted and concatenated per shard, including quarantined files. The local manifest additionally binds absolute paths and analysis outputs for recovery. Library versions can affect decoded values. Keep public and private reports separate. Never upload a private manifest or bank.

## Sources, responsibilities and acquisition order

- [Minetest Game](https://github.com/luanti-org/minetest_game/tree/2617ea9081882955f16a98bb0298fab656e351eb/mods) supplies independent validation. Only specific CC0 sound paths in default, doors, tnt and env_sounds are selected from a 3.3 MB source snapshot. Mod README files identify original creators. Other licenses and unattributed effects are excluded.
- [Oculus Audio Pack](https://github.com/facebookincubator/Meta-open-sound/tree/a35af6ccc89efbb119778d41d12db03ecafb3889/corpora/oculus-audio-pack) supplies 274 SHA-pinned physical and environment Ogg previews selected from the upstream SHA256SUMS. “Oculus Audio Pack 01” by Oculus VR, LLC (https://developers.meta.com/vr/downloads/package/oculus-audio-pack-1/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Files renamed to the UCS naming convention, OGG previews transcoded from the original WAVs. The script preserves these files byte for byte. No stingers or instrument packs.
- OpenGameArt’s rubberduck supplied [effects](https://opengameart.org/content/100-cc0-sfx) and the extended [metal/wood](https://opengameart.org/content/100-cc0-metal-and-wood-sfx), [second effects](https://opengameart.org/content/100-cc0-sfx-2) and [sci-fi](https://opengameart.org/content/50-cc0-sci-fi-sfx) packs, all CC0 and kept together. [Footsteps](https://opengameart.org/content/footsteps-on-different-surfaces) by congusbongus are reserved for test under CC BY 3.0 with per-folder creator credits in the manifest.
- [Free Spoken Digit Dataset](https://github.com/Jakobovski/free-spoken-digit-dataset/tree/26eb9aaf76e81b692f806f9140c2d2777410d7a1) contributors, CC BY-SA 4.0. Six narrowband English speakers. We split by speaker for leakage control, so the scores cannot be compared to the official digit split. Review share-alike obligations before distribution.
- [LibriSpeech](https://openslr.org/12), Panayotov et al., CC BY 4.0. Audited dev-clean at 16 kHz. Production recipe instead selects train-clean-100 with a 6.6 GB archive cap, [published SHA-256](https://github.com/pytorch/audio/blob/main/src/torchaudio/datasets/librispeech.py) and bounded extraction of original FLACs. That full shard has not been downloaded here. Group by connected reader, project and book within the chosen edition. Do not combine editions without rechecking components. No claims against official ASR splits.
- [FSD50K](https://zenodo.org/records/4060432) returned HTTP 403 on its API during this run. Licensing varies per clip. [DnR](https://arxiv.org/abs/2407.07275) overlaps FSD50K and speech corpora and contains music. [MUSAN](https://www.openslr.org/17/) contains mixed-rights material. [BigSoundBank](https://bigsoundbank.com/) requires recording-level selection and credit checks. Those last three landing pages were reachable. Kenney returned 403 and the sampled SuperTux repository gave ambiguous per-file rights. Do not scrape blocked sources, ingest unverified freeware assets or fetch protected music. Higher priorities after this pilot are authentic broadband multilingual speech, music authorized from the user's own library, diverse sustained and quiet effects, native stereo, and previously unseen game families.

## Local ingestion

`prepare --root DIR --steam --production` uses the extended pack set and train-clean-100. The scanner traverses registry and conventional Steam roots, both library index formats, and installed app manifests. It reads source files directly without modifying installations. Format and filename hints in inventory.jsonl are discovery only. Unknown suffix counts and discovery errors are in discovery.json. Do not infer permission from an extension. Use a reviewed `rights.json` on the laptop. The shape below is illustrative and deliberately grants nothing.

```json
{
  "files": [{"path":"D:/Authorized/clip.wav","sha256":"exact file hash","source":"library",
    "training_allowed":false,"label":"music","group":"performer and track family",
    "split":"train","license":"reviewed terms","evidence":"local permission record"}],
  "splits": {"123":"external"},
  "steam": {"123":{"exact container hash":{"training_allowed":false,"unencrypted":false,
    "group":"franchise or reused pack","split":"external","license":"reviewed terms",
    "evidence":"local permission record","streams":{"1":"effect","4":"environment"}}}}
}
```

Only approved hash-bound files with affirmative evidence enter the manifest. Use label for loose files or explicitly reviewed one-based stream numbers for unencrypted banks. Steam games have a single enforced split. Assign the same group to shared families across games and files. Keep all alternate mixes together. Local grants are provided by the rights holder or established during a separate review, never invented by the scanner. Format support depends on libsndfile and vgmstream builds. Encrypted and unapproved containers are excluded. Wwise, FMOD, XACT and other recognized families are routed to the optional decoder with looping disabled, original sample format requested and output geometry checked. Decode one stream at a time with a timeout and byte cap. Do not claim universal codec coverage or bit-perfect lossy decoding.

## Controls and outstanding limits

Guarded partial downloads use HTTP Range and bounded retries. Windows preflight controls corpus locking. The local audit screens whole-file levels, measures spectral support above −50 dB relative to peak mean bin power over up to ten seconds, and fingerprints normalized time-frequency energy on the strongest channel. Audio-derived support is an estimate. It cannot establish genuine source bandwidth or independent recording provenance. Multichannel authenticity defaults to unverified. Fingerprint collisions quarantine the later file. Trimmed or remixed versions may evade detection. Check shared packs, speaker identities and groups independently. Public curation confidence values are heuristic, not calibrated probabilities.

Class and group sampling occurs in mix.py. The seed splits prioritize disjoint sources over exact duration fractions. They lack held-out environmental test material, music, multiple languages, adequate event diversity and a real external game corpus. A model can exploit the severe digit bandwidth shortcut. The production preflight must refuse missing coverage. File rotation beyond the current bounded recipe, exhaustive reuse detection and blind semantic verification remain open. Keep raw assets private, retain creator and modification notices, and independently clear any resulting weights for distribution.

## Successor reproduction and shortcut test

Fresh preparation at /workspace/scratch/data reproduced all 3,489 rows, pilot manifest SHA-256 3d36114b39c3b01a954b5aef90e8a4d4a5080cdb28bf84a3757989a09e93a1c9, portable shard digests and all 66 ffprobe cross-checks. The four selected Minetest mod README credit lists were checked again against the sound allowlist in the pinned ZIP. No new distribution rights are implied. Six intake tests include the actual vgmstream r2168 synthetic bank fixtures, whitespace-only grant rejection and mutation during decoding. Loose grants must identify an audio format. Supervised verification now rejects cross-partition parent containers.

Run `python neural/confounds.py ROOT` to reproduce evidence/replay/confounds.json. The simple rule that spectral support at or below 4 kHz predicts dialogue labels all 493 validation utterances correctly and mistakes only 3 of 34 validation physical/environment clips for speech. This is direct evidence of a shortcut available to every candidate. The pilot cannot establish learned semantic discrimination. Hold out broadband natural speech and independently sourced narrowband effects, use class-independent bandwidth augmentation and verify the resulting distribution before any architecture decision. No production corpus or transferable archive has been established.

### Permission changes and recovery

Every newly imported private row records the SHA-256 of the exact rights.json bytes parsed by the importer. Preflight and trainer startup, including restart, require that record, verify the original container for approved decoded streams, and hash each materialized asset. Worker guard polls check permission file identity, size and timestamp at most twice per second, with a content recheck on changes and at the first check after 30 seconds. A missing or changed record stops the worker. Detection is cooperative and can lag during long calls. This detects stale approvals. It cannot establish that the grant is truthful or replace licence review.

Stop the campaign before editing grants, even to reformat the file. Reaudit and reingest before lock. For a locked corpus, preserve the failure record and holdout marker and request independent review of affected data and checkpoints. Never reinstate withdrawn permissions to enable resume. Do not train, distribute or reuse outputs with unresolved rights. Older private manifests without this binding fail closed. Public-only pilot rows remain unchanged.

The Linux data suite includes generated local audio with revocation, deletion of permission metadata, a changed bank after mocked decode, and real vgmstream decoding of synthetic Wwise-compatible and FSB5 fixtures. No user Steam directory or private library was accessed.
