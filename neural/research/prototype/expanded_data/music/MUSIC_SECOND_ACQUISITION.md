# Second supplemental music acquisition

This is **not** official DnR representative qualification. No model was scored or trained by this acquisition. The first active bank and frozen development plan were not changed.

The Library of Congress [National Jukebox Data Package](https://data.labs.loc.gov/jukebox/) identifies recordings in its 1900–1922 collection as public domain under the US Music Modernization Act based on item metadata. We selected 11 non-classical instrumental originals with separately identified dated historical published scores or institutional original-composition records. Each item has exact publisher metadata, named composer/performers, matrix and MD5/byte count in `RAGTIME_SECOND_PLAN.json`. The recording and composition rights are distinct; no modern performances or adaptations were fetched. The linked dated scores are evidence of the historical works, not modern sheet-music editions used for synthesis.

All 11 exact media files passed publisher MD5 and byte-length verification, local SHA-256, and strict complete seekless native FFmpeg decode. Eight train records from distinct known composer/performer clusters = 1,388.81 seconds, 16,644,038 raw bytes. Three separately held development records = 534.02 seconds, 11,219,228 bytes. Named contributor/matrix and known DnR artist aliases were screened. Historic two-channel encodes do not establish native spatial stereo. The dataset is one historical collection/transfer domain; unknown alias/personnel relationships cannot be excluded.

Two new directly creator-dedicated Wikimedia Commons CC0 originals also passed the metadata rights screen; both official media requests returned HTTP 429. Neither was acquired. `COMMONS_SECOND_PLAN.json` preserves the reviewed source URLs and rights evidence. No bypass or cooldown retry was made. The current source-only reproduction script stops after publisher 429/403 and defaults to verifying existing media without network access.

An independent metadata-only audit of the exact first five ordered indexes and train-only additive music index confirmed unchanged existing nontraining rows, groups, sources and leakage identities. Music train records 61→69, known conservative groups 12→20, original indexed duration 12,633.69→14,022.50s. The three new development recordings remain separate, with no model score; they would increase supplemental dev groups 11→14 without changing the frozen first panel. Exact private original indexes and separate train/dev archive hashes are preserved in `MUSIC_SECOND_ACQUISITION_RECEIPT.json`. Raw media are not committed.

## Portable reproduction

Install curl and FFmpeg/FFprobe; choose a new private output directory outside the source tree. The exact plans are hash pinned and include only specifically reviewed public-domain recordings or directly creator-dedicated CC0 originals.

```sh
# Verify pre-existing or restored exact bytes. No network access.
python acquire_second_music_bank.py --plan historical --split train --output /your/private/train
# Explicit replacement acquisition of reviewed historical rows, once authorized.
python acquire_second_music_bank.py --plan historical --split train --output /your/private/new-train --fetch
# Independently restore/verify the dev partition, never put it into training.
python acquire_second_music_bank.py --plan historical --split dev --output /your/private/dev
```

Generated indexes use paths relative to their index directory. Historical publisher dates and primary score sources are in the immutable plan and receipt. Before using a regenerated train index, rerun the exact base-bank source family closure and confirm frozen development metadata unchanged. Modern acquisition requires both `--fetch` and `--modern-cooldown-cleared`, and must not be retried while host limits persist.
