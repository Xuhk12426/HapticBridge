# DnR v3 acquisition gate — measured official selective access, no complete mixed-scene qualification

Stage 1B/1C, 2026-12-30. Separate research branch. No training, model acquisition, activation, or protected music acquisition. A single approved nonprotected CC0-based official training scene has subsequently been decoded in full; other music/mixtures remain unacquired. A legally compatible local dataset path is plausible; the current execution restriction on protected music is separate from the underlying license. Companion: [licensing reassessment](DNR_LICENSE_REASSESSMENT.md). Do not use this as commercial legal clearance.

## Official provenance and availability

Primary publication: [DnR v3 paper](https://arxiv.org/html/2407.07275v2), [getting dataset](https://github.com/kwatcharasupat/divide-and-remaster-v3/wiki/Getting-the-Dataset), [licenses](https://github.com/kwatcharasupat/divide-and-remaster-v3/wiki/Licenses), [pinned generator](https://github.com/kwatcharasupat/divide-and-remaster-v3/tree/548ed67df39cac7fcd221e97233d1ee3ee7c1887). Official Zenodo record 12713709 warns the multilingual training archives have corrupt/missing parts. Do not rely on those archives. Netflix's metadata-only archive is intact and official Hugging Face pinned direct individual files are accessible; viewer CSV-cast errors do not imply the actual files are missing.

Metadata artifacts (not retained in Git):

- [Netflix metadata-only archive](https://nflx-divideandremasterv3-public-dmz-prod-us-west-2.s3.us-west-2.amazonaws.com/dnr-v3-compressed/multi/dnr-v3-multi-metadata.tar.gz), 15,222,452 B, SHA256 777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05. Independently parsed 31,200 stem event CSV and 7,800 audio metadata CSV; no audio entries.
- [Historical FMA tracks metadata](https://huggingface.co/datasets/philgzl/fma-medium/resolve/722e2168553fa0505770d80819713fba96a9ddba/metadata/tracks.csv), 260,414,445 B, SHA256 f73260fd112b8cd42bcd4f7c8918fc66b19d9d4c7b97f4faedce524b59e95d6b. [Raw exact license/track metadata](https://huggingface.co/datasets/philgzl/fma-medium/resolve/722e2168553fa0505770d80819713fba96a9ddba/metadata/raw_tracks.csv), 122,246,181 B, SHA256 b025dc407ed663c10a0e3fd03b7b98154674bab043dff3ed8883f255010f7147. All 8459 original track IDs matched both. Neither source contains recordings.
- Official HF revision 24b089134ed926a364e4d165c47938cc76afbbd1. [Pinned scene CSV example](https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual/raw/24b089134ed926a364e4d165c47938cc76afbbd1/manifest/train/000000/music.csv) SHA256 2b2c362a20ebed4594261b84afdd996f07b538ee9c0d08ece9f71df8e5659732 matches official Netflix CSV. Pinned HF API revision list with blobs=true, SHA256 02a8725dbbede1ce57088c0729e568fb879b1120adfbe0c23f0f6ae650511a3f. Per-file hashes and sizes, not presumed archive sizes.
- FSD50K official [Zenodo metadata](https://zenodo.org/records/4060432), original archive request returned HTTP429; independently matching metadata-only HF mirrors (philgzl/fsd50k and fhrozen/FSD50K) used instead. Dev JSON SHA256 b31a2eb130aea6d545d4b48511b24dfd0120420567a8d1066c52d54968bb3735, eval SHA256 ced921d00c4f7ace86b92c259689a1a40a8452808e93235021165ad2d8b77e6c. Exact FSD per-source label and uploader overlaps in DNR_SOURCE_MANIFEST.fsd-summary.json. Official FSD annotations and individual work licenses are distinct; source labels are not a warranty.

Reproduce metadata-only manifest (Python 3.11+; exact pin check before parsing, refuses other tar members, no network calls):

```sh
python neural/research/DNR_SOURCE_MANIFEST.py multi-metadata.tar.gz fma-tracks.csv fma-raw-tracks.csv --out /tmp/dnr-audit
```

Machine-readable exact output: summary JSON, deterministic gzip scene and track CSV, speech group/source CSV, FSD summary, partial decode JSON. No raw recordings or source archive in Git. A declared license/category match does not prove original composition/master rights or all-stem scene eligibility.

## Actual nonmusic selective decode

A bounded authorized direct-file probe selected train002919, val000117, test000311, each with exact all-MX CC0 source labels and declared nonmusic-only speech/FSD FX metadata. This is not clearance of their music; the music and mixture were not requested. Official filters reject speech/music-category FSD sources and remove detected activity; manually checked candidate event tags, not a content guarantee for arbitrary clips.

12 direct FLAC files (speech, foreground effects, background effects, combined effects) matched their pinned official LFS SHA256 and byte sizes, FLAC magic and decoder metadata. Every file is mono 48kHz 24-bit, 60s, exactly 2,880,000 PCM samples. Two independent decoder calls produced byte-identical samples. Combined FX vs foreground+background error max 1 PCM24 LSB in each case:

| Split | Scene | RMS PCM24 LSB | fraction exact | fraction within 1 |
|---|---|---:|---:|---:|
| train | 002919 | .613365 | .62378 | 1.0 |
| val | 000117 | .613806 | .62324 | 1.0 |
| test | 000311 | .629088 | .60425 | 1.0 |

Exact per-file URLs, SHA256, decoded PCM hashes, frame counts and peaks in DNR_SOURCE_MANIFEST.partial-decode.json. Individual downloads only; no bulk archives/shards. These initial probes proved actual official selective nonmusic decoding, not pure stem semantics, speech isolation, stereo coherence or complete DnR eligibility. No source audio copied into repository. A later single complete scene technical sample follows.

## Complete single official training scene technical probe

User subsequently directed proportionate review rather than endless rights analysis. Exact FMA115127 source `Clatterwall` is an original-creation microSong Challenge entry with historical CC0 metadata; contemporaneous [Creative Commons contest announcement](https://creativecommons.org/2015/01/30/fifteen-seconds-of-fame-free-music-archive-launches-microsong-challenge/) required all submissions CC0 and judged originality. The selected DnR train002919 has exactly one mechanically trimmed/gain-adjusted 10.655708 s music event; no known contrary source grant. On that basis a bounded one-scene nonprotected technical probe was authorized. This is not a general legal or all-recordings clearance; val/test candidate rights chains remain unresolved.

Direct pinned official MX (867,333 B) and MIX (5,349,628 B) downloaded only for this one scene and paired with four verified files. All six file SHA256 and sizes match official LFS metadata; 48k mono24bit, 60s, 2,880,000 frames; repeat S24LE identical. Actual numeric MIX−DX−MX−FX max2 PCM24 LSB / RMS .719094, all samples ≤2; MIX−DX−MX−FG−BG max3 / RMS1.069866; FX−FG−BG max1. Recorded 50 nonzero samples outside nominal single event (edge tails about 28 samples each side, maximum3685 LSB ~−67.1dBFS), not hidden or attributed to an unverified mastering mechanism. Exact [numerical receipt](DNR_SOURCE_MANIFEST.train-002919-decode.json). Independent reviewer rehashed all six local files, read FLAC STREAMINFO directly and reconciled residual histograms and alignment. No playback or audio outputs, no other music or mixture acquisition, no media in Git.

Complete official single-train-scene acquisition and alignment confirmed. This is not representative training or heldout data.

## Source composition and independence

Full official multilingual manifest: 6000 train, 600 val, 1200 test. There are 25 actual speech data group prefixes across 47 constituent lines documented in DNR_SOURCE_MANIFEST.sources.csv; this is grounded in the actual manifest paths and pinned generator config, not the paper's approximate dataset count. Portuguese Edresson source appears in actual config/manifest despite omission in some prose; Spanish Chilean path has alias, and Arabic paper/source license version discrepancy is recorded. Malaya groups contain mirrors where complete per-recording grants remain unresolved. Upstream licensing filtering and all exact FMA/FSD label matches are strong evidence but not blanket legal clearance. Speech raw paths exactly disjoint; recording/speaker/book lineage independence not yet proven. Music exact IDs and artist IDs disjoint across splits (6,622/876/961 unique original music IDs), album IDs overlap 21 train/val, 21 train/test, 12 val/test. Effects IDs 9991/1830/4499 exact disjoint; 439 FSD uploader identities cross train/val. Split by lineage, not path alone. Do not evaluate additional language variants as independent music/effect content; verified exact identical music/FG/BG CSV across eng/deu/cmn/multi test000311, consistent with paper.

Official release is mono. Stereo haptic validation needs separate, independent stereo evidence; artificial panning cannot establish native spatial ground truth.

## Storage and dataset loader design (not implemented or qualified)

Pinned LFS manifest 46,800 FLACs = 209,778,852,149 B; all six exceed 175GB working ceiling. Four essential mix/speech/music/combined FX files = 146,023,107,163 B, including full holdout 33,291,173,821 B. Four essential decoded S24 = 269.568 GB. Even compressed four-file cache would leave only 28,976,892,837 B for original corpora, temp, checkpoints and models; not a practical full concurrent cache. Use fixed heldout reproducible hash-pinned FLAC, train batches fetched selectively into bounded LRU shards, never duplicate decoded datasets; reserve model/temp/checkpoint capacity before each write, atomic downloads with exact hash and byte count, audit manifest and permit-list before any acquisition, guard concurrent writes by lease, throttle and evict only eligible training artifacts, preserve checkpoint and validation families. 175GB working cap inclusive all assets, >=25GB actually free inside the user's 200GB allocation. Do not fetch an opaque archive if it contains unverified sources. Cache and actual disk measurements must be verified before production.

## Gate disposition

The official primary dataset exists and selective acquisition works. Exact underlying rights labels suggest a commercially compatible path with separate data/weight obligations and quarantine of unresolved sources; non-PD is not inherently disqualified by copyright law. Execution cannot fetch protected music even when a license allows it. CC0/PD/PDM tags alone are not verified original recording and composition rights. Nominal CC0-only music scene coverage 1 train, 6 val, 1 test (8), too narrow and correlated to demonstrate representative full dataset learning; PD-family 4/6/1 also inadequate. Single approved full train scene technical decode and alignment passed, but complete **representative** MIX and all-stem decoding (including independent val/test) remains open; full source rights/split validation remain incomplete. No substitute primary dataset, no training and no production work justified yet. If complete official local data becomes authorized/available, resume exact source-rights manifest, frozen independent panel and mix/stem decoding checks rather than rerunning earlier failed models.
