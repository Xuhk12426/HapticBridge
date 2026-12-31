# DnR v3 acquisition review

## Findings

The technical route is available. Direct pinned Hugging Face `resolve` URLs
respond successfully. A HEAD request to the official train speech stem for
scene 004453 returned HTTP 200, `audio/x-flac`, and a 3,996,665-byte object.
This matches the previously verified selective acquisition mechanism. The
official Hub viewer currently fails because metadata CSV files have different
schemas. That viewer error does not block direct file access. The Hub page
reports 210 GB total dataset size.

The official DnR v3 repository describes the generated dataset as CC BY-SA 4.0
and says its effects source pool was limited to CC0 and CC BY. Other
constituent sources and music tracks have source-specific licenses. The local
scene/license audit deliberately labels the full scene uncleared until source
rights and files are validated. It contains 7,800 scene rows and shows zero
scenes without music events in train, validation, or test.

## Retrieval boundary

Protected music is ineligible for external retrieval in this environment,
including audio inside a DnR mixture. Consequently no full official scene
mixture can be fetched here. Downloading speech and effects stems alone cannot
provide the mixture target needed for representative supervised DnR training.
No alternate official route removes the music from those mixtures. The
Spanish Zenodo route is validation and test material and includes audio
archives, so it does not resolve this constraint.

The workspace had 5.5 GB free during this review, far below the official
210 GB corpus size. This is a separate storage limit. It does not explain the
previous selective-fetch failures, and it is not the decisive blocker for
full-mixture POC training. The decisive boundary is the music retrieval rule.

## Next input needed

The smallest input that would unblock representative training is a user-uploaded
or user-provided local, license-cleared DnR training subset containing mixture,
speech, music, and effects stems with its source metadata. User-provided audio
can be used under the authorized local-data workflow. Keep test scenes out of
training. Until such a subset is available, continue only speech/effects
diagnostics and infrastructure work, and keep DnR as the required primary
qualification dataset.

## Sources and local evidence

- [Official DnR v3 dataset](https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual)
- [Official DnR v3 repository and license description](https://github.com/kwatcharasupat/divide-and-remaster-v3/blob/main/dnr-v3/README.md)
- [Official DnR v3 Spanish validation/test Zenodo record](https://zenodo.org/records/12659840)
- Pinned revision `24b089134ed926a364e4d165c47938cc76afbbd1`
- Local music-source audit in `DNR_SOURCE_MANIFEST.scenes.csv.gz` and
  `DNR_SOURCE_MANIFEST.summary.json`. The CSV classifies declared music
  licenses, not full-scene legal clearance.
- Prior direct selective stem verification in
  `DNR_SOURCE_MANIFEST.partial-decode.json`.
