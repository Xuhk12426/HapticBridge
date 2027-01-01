# DnR official selective acquisition — 2026-12-30, resumed cloud investigation

## Actual access and restriction

Official [publisher acquisition documentation](https://github.com/kwatcharasupat/divide-and-remaster-v3/wiki/Getting-the-Dataset), [licenses](https://github.com/kwatcharasupat/divide-and-remaster-v3/wiki/Licenses), and [Hugging Face dataset](https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual) were investigated. The pinned HF revision is `24b089134ed926a364e4d165c47938cc76afbbd1`. The file metadata request with blobs=true returned 85,801 entries including 46,800 FLACs, 209,778,852,149 total FLAC bytes. The exact metadata JSON digest is `02a8725dbbede1ce57088c0729e568fb879b1120adfbe0c23f0f6ae650511a3f`. Direct per-file requests returned complete official LFS objects with exact size and SHA-256. Dataset-viewer failure is not a direct download blocker.

The Netflix publisher metadata tar.gz returned 15,222,452 bytes and 39,000 CSVs, SHA-256 `777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05`. HEAD returned 200 and Accept-Ranges bytes for the split archives: train 161,641,244,970 bytes, val 15,528,824,206, test 31,856,031,976. A compressed tar range is not an indexed scene API; no official random scene index was established. Bulk retrieval would include protected musical recordings and exceed the approximately 45 GB available cloud disk for training alone. No bulk archive downloaded. The original Zenodo train archive is declared corrupted by the publisher. HF selective is the functional method.

The remaining **execution restriction** is retrieval of protected music, including it inside a mixture. This is not an assertion that CC BY/SA is noncommercial, that the released dataset is illegal, or that DnR has no accessible files. The previously accepted separate commercial/attribution strategy remains unchanged. Only independently evidenced eligible original/public-domain music recordings were included in the bounded four-scene technical test; other music or mixed files were not fetched. No gaming-profiler audio is used.

## Official complete scenes actually present in the cloud

24 stems, four complete scenes: two train, one val, one test. All six official FLACs per scene match publisher LFS SHA-256/length, decode independently as mono 48 kHz 24-bit 60 seconds, 2,880,000 frames. Technical integrity details: [receipt](DNR_FOUR_SCENE_RECEIPT.json). MIX − DX − MX − FX max2 PCM24 LSB, FX − FG − BG max1 for every scene.

| Split | Scene | Mix residual RMS, LSB24 | Scope |
|---|---|---:|---|
| train | 002919 | 0.71909 | previously separately audited original CC0 contest track |
| train | 004453 | 1.04661 | newly reviewed train scene |
| val | 000117 | 0.86271 | original/self-dedicated music, technical integrity only |
| test | 000311 | 1.01770 | original/self-dedicated music, technical integrity only |

For train004453 the exact historical FMA IDs are 41399, Victor Herbert Orchestra 1909 recording of Mendelssohn's Spring Song, documented Edison cylinder 10260 in [contemporary 1909 trade journal](https://www.worldradiohistory.com/Archive-Talking-Machine/00s/Talking-Machine-1909-11.pdf#page=15), [composition reference](https://www.loc.gov/collections/american-sheet-music-1820-to-1860/articles-and-essays/greatest-hits-1820-60-variety-music-cavalcade/1840-to-1849/) and [US Copyright Office pre-1972 date rules](https://www.copyright.gov/music-modernization/pre1972-soundrecordings/index.html); 141898, Street Mame by [creator Marsel Minga](https://freemusicarchive.org/music/Marsel_Minga/) with creator's public-domain dedication. Independent exact metadata review: seven permissive speech events, 25 distinct FX IDs (12 BY3, 13 CC0); FSD196104 title/tag ambiguity resolved from creator description recorded vinyl crackling, not music playback. Preserve appropriate underlying attribution, not a legal opinion for all jurisdictions.

Val000117: FMA144454 TRG Banks Father Green, historical CC0 and [LOC same-title/artist released work](https://citizen-dj.labs.loc.gov/items/loc-fma/fma-175116/) corroborates, not exact same master ID; FMA149063 Monplaisir [original CC0 track](https://freemusicarchive.org/music/Monplaisir/Lack_of_Feedback/Monplaisir_-_Lack_of_Feedback_-_09_Un_message_pour_toi/), [artist album authorship](https://chezmonplaisir.bandcamp.com/album/lack-of-feedback). Test000311: Komiku FMA153142 [LOC exact public-domain item](https://citizen-dj.labs.loc.gov/items/loc-fma/fma-153142/), FMA154818 [CC0 track](https://freemusicarchive.org/music/Komiku/A_Monplaisir_Best-Of__Lets_hear_that_crap/Komiku_-_A_Monplaisir_Best-of__Lets_here_that_crap_-_16_Decisive_battle_with_the_childhood_friend/), FMA155167 [CC0 track](https://freemusicarchive.org/music/Komiku/Its_time_for_adventure__vol_4/Komiku_-_Its_time_for_adventure_vol_4_-_06_Someday_Ill_like_you_but_before_let_me_rest_in_my_solitude_Lonely_characters_theme/). Monplaisir and Komiku are aliases of the same creator, so these val/test scenes are **not artist-independent**. The four complete scenes do not justify a representative learnability run; the 11 nominal PD-family scenes (4/6/1) cannot supply diversity, and their labels alone are not recording clearance.

## Representative POC acquisition floor, not a production claim

An independently proposed modest planning floor: 60 train, 12 dev, 30 final test one-minute official scenes = 102 scenes/102 minutes. Rationale: actual diverse independent train sources, distinct validation for decisions, at least 30 independent held-out clusters for initial event-level confidence. The count alone does not guarantee statistical validity or quiet-effect coverage. Expand if fewer than 30 independent quiet/physical clusters or inadequate overlapping speech/music, SNR, effect types and speech-language coverage. DnR mono does not prove spatial stereo; separate legitimate stereo evidence is required by the original gate. The planned subset is ~2.7 GB compressed (~3.53 GB for four PCM24 stems), manageable within the cloud and 200 GB local budget.

The metadata-only selector reads the official two exact metadata inputs and the existing audited source manifest. It preserves official train/val/test and excludes known cross-split artist aliases, albums, tracks, FX IDs and speech identifiers. It seeks diversity in known source corpora, artists, foreground event density and source level. The selected IDs are listed in [candidate list](DNR_102_CANDIDATE_SCENES.csv); exact per-file hashes are reproduced from pinned publisher metadata, not inferred from samples. It is a candidate list only: incomplete speaker/artist aliases, FSD recording families/near duplicates, underlying rights and actual quiet-effect coverage require independent validation before acceptance. Selection is not access authorization.

## Prospective panel correction and offline local resumption (no laptop execution)

The original 102 scenes remain frozen, but metadata-only source-component analysis found just 27 distinct foreground components in its 30 test scenes and a single combined nuisance component. Retain the original 30 as a descriptive secondary challenge; the prospective primary panel uses 27 of those plus official test scenes 000605, 000507, 000671, whose metadata foreground families are disjoint. The primary and secondary overlap in 27 scenes and are **not independent replications**. The exact [family audit](DNR_FAMILY_AUDIT.json) and original CSV remain reproducible. The corrected candidate is 60 train, 12 val and 33 test, 105 complete scenes/630 stems/2,798,710,864 compressed bytes (~2.607 GiB); the extra three scenes add 84,235,376 bytes. Known keys disjoint across splits are not proof of true recording-family independence. The previous four scenes are historical technical evidence, not a substitute: train002919 leaks known holdout families; train004453 is conditional additional train-only after true-family/rights checks; previously exposed val/test are additionally alias-linked and excluded here. No transfer-rate estimate without measured throughput. No production data acquisition, training or private recording copy occurred.

The 200 GB allocation remains viable for this candidate. Four decoded PCM24 stems would take approximately 3.629 GB if retained, but the validator checks one scene at a time without a decoded cache. Reserve 25 GB free and keep all datasets/checkpoints/evidence private; no proprietary audio or weights in Git. DnR remains primary; stereo references do not replace it. Actual single-source role occupancy and quiet effects under **both** separate unseen nuisance sources must be measured. No aggregate overlapping foreground is treated as a precise per-source target. No claim that 105 scenes alone establish adequate coverage.

Requires Python 3.11+, NumPy, FFmpeg/ffprobe, exact pinned metadata files, already available PyTorch runtime appropriate to the later device, and a built exact-source `tests/NeuralLab` renderer. The local input directory is the import boundary: recordings are read in place, never copied or downloaded by this tool. First produce the metadata-only private checklist, then independently obtain authorized official local files using the official publisher's selective method; the launcher never downloads audio. Owner-only official selective instructions are shown after independently reviewed source rights are supplied. `--root` is the `flac` directory; exact published layout is `<root>/<split>/<id>/<stem>.flac`. The same command resumes offline without reselecting a panel or requiring file-by-file manual validation. For the separate model-free import checklist, `dnr_subset_manifest.py status` with the plan manifest, both pinned metadata files, root and a new receipt output checks every already present file by exact hash, reporting only missing/mismatched paths. It never deletes or replaces files.

Retrieve the two **metadata-only** inputs independently, with these exact official URLs (no recorded sounds): [Netflix metadata archive](https://nflx-divideandremasterv3-public-dmz-prod-us-west-2.s3.us-west-2.amazonaws.com/dnr-v3-compressed/multi/dnr-v3-multi-metadata.tar.gz), [Hugging Face pinned file listing](https://huggingface.co/api/datasets/kwatcharasupat/dnr-v3-multilingual/revision/24b089134ed926a364e4d165c47938cc76afbbd1?blobs=true). The program checks the exact SHA-256 values above rather than accepting a mutable listing. Create the private metadata, recording and output directories on the allocated local drive; keep the `dnr/flac` and `poc` roots distinct.

```powershell
python neural/research/dnr_local_poc.py --workdir D:/HapticBridge-Neural-Data/poc --root D:/HapticBridge-Neural-Data/dnr/flac --netflix-metadata D:/HapticBridge-Neural-Data/metadata/multi-metadata.tar.gz --hf-metadata D:/HapticBridge-Neural-Data/metadata/hf-pinned-file-metadata.json --plan-only
```

Use the dedicated user-approved `D:/HapticBridge-Neural-Data` allocation for the local data and private output paths shown here. `--plan-only` produces the metadata checklist without decoding or training; `--validate-only` performs the full local evidence gate and writes its receipt without training. Only after independently verified complete data, source rights/review, development-derived cutoffs and genuinely separate authorized stereo sources pass the gate, and the user authorizes actual local prototype execution, build the existing renderer from the exact integrated source and supply its DLL plus the actual profile. The same launcher performs full offline digest/actual decode/role metrics/gate, then **only on complete gate PASS** invokes the bounded existing causal prototype trainer, preserves aligned private renderer input and calls the actual renderer. A renderer preflight failure never consumes the held-out panel. `--validate-only` writes the actual gate receipt without launching any trainer. The launcher checks selected compressed bytes plus existing private outputs, verified stereo review files, bounded new renderer evidence/checkpoints and 25 GB free reserve against the 200 GB allocation (it does not copy a dataset). Nothing here launches production training.

```powershell
dotnet build tests/NeuralLab/NeuralLab.csproj -c Release
python neural/research/dnr_local_poc.py --workdir D:/HapticBridge-Neural-Data/poc --root D:/HapticBridge-Neural-Data/dnr/flac --netflix-metadata D:/HapticBridge-Neural-Data/metadata/multi-metadata.tar.gz --hf-metadata D:/HapticBridge-Neural-Data/metadata/hf-pinned-file-metadata.json --review-evidence D:/HapticBridge-Neural-Data/review/review.json --renderer-dll tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll --renderer-profile tests/NeuralLab/static.json --device auto
```

If the bounded trainer was interrupted, re-run the same command with `--resume-run prototype-<id>` using the exact printed run ID and unchanged evidence, device and renderer configuration. This reuses the original gate/integrity receipts and recomputes the gate from official local bytes; the trainer verifies the saved configuration, checks checkpoint hashes, and continues only that exact run. A frozen result or another fresh trial in the same output directory is rejected. No held-out rerunning to tune the model.

The review evidence is deliberately not manufactured: `review.json` is an independent review scope (exact `scope`: `representative prototype only (no production)`, `manifest_sha256`, reviewer and review_reference), with three local SHA256-bound `artifacts`: `rights`, `quiet_overlap`, and `stereo`. These structured documents bind the source registry, recording and underlying-content license/provenance per actual source, independent canonical recording/near-duplicate/speaker/artist/album families, actual validation-only baseline renderer receipt and 20 ms acoustic thresholds, preregistered meaningful group minima and separate authorized aligned stereo mixture/source recordings. See the actual `rights_check`, `quiet_coverage`, `stereo_check` and `require_gate` contracts. Legal interpretation, source-family investigation and independent review cannot be replaced by a boolean. The gate-v2 reviewed individual physical family floor is 30, including measured quiet-under-both, not 30 scenes. Connected recording and near-duplicate aliases count once even within one primary scene. `minimum_nuisance_families` additionally predeclares positive independently justified counts for `quiet_joint_speech_reviewed_families`, `quiet_joint_music_recording_families` and `quiet_joint_music_artist_families`, besides the existing three panel-wide nuisance family minima. Quiet-joint nuisance counts are only attributable to a single speaker and single music source both spanning the same measured 20 ms bin; aggregate joint overlap is still reported separately. Unresolved rights, missing recordings, ambiguity, insufficient coverage, or absent stereo evidence produce explicit NO-GO. A matching digest or successful engineering smoke is not mixed-source learning evidence. Even if the representative gate passes, POC learning, actual renderer, pretrained alternatives and learned stereo/Network 3 qualification remain distinct and the current branch cannot activate production.

Cloud-specific engineering correction: the verified local default remains
200 GB allocation / 25 GB free reserve. On a deliberately selected smaller
managed cloud volume, the representative launcher and trainer share an explicit
`--storage-policy cloud-poc` argument that measures the volume and reserves at
least 2 GB or 10% of its allocation, whichever is larger. All representative
data and review gates are unchanged; this only removes a local-laptop disk
policy mismatch from an otherwise legitimate cloud prototype. Continue using
the default for the documented laptop command. No recordings are acquired by
either policy.

## 2027-01-01 — exact frozen candidate recovery from a changed metadata envelope

An actual fresh official HF revision API response at the exact pinned repo and
revision had SHA-256
`162f218f04bb42d69905936235fedac8894a0e52a833d3daf55d7ccfd7287f8f`,
not the historical `02a8725d...`. The official Netflix metadata archive
still matched `777202b3...`. The original raw HF check prevented metadata-only
recovery even though the API response envelope includes mutable fields
(downloads/likes etc.). No original recording hashes were assumed changed.

The selector now parses and hashes the same official snapshot bytes, verifies
exact repository/revision and unique file paths, reproduces the complete
deterministic plan and **requires the exact original serialized candidate
SHA-256 3205cc1a3f4811167a17f109288940f8b4a4b4372331aeef6fbfc77b67535298**.
The historical HF snapshot digest remains in the original manifest to preserve
all independent source-review bindings; observed fresh raw snapshot SHA and
frozen-plan verification are recorded separately in status/integrity receipts.
Any selected hash/size/path, metadata/revision, or frozen plan discrepancy
fails closed. This is not relaxation of audio rights, integrity, source-family,
representative coverage or training gates.

Actual fresh official snapshot produced the **byte-exact original candidate**:
60 train, 12 val, 33 test, 630 unique file paths, 2,798,710,864 compressed bytes.
Exact [metadata-only checklist](DNR_105_OFFICIAL_FILES.csv) SHA-256
fe06b676c39e51bb55b503e47e9c5ebd45ba6de20bb76492af6179ed7a87824c
(repository LF serialization; original generated CRLF checklist SHA
69064f0bb7ffb62662a9e8fda36c30b27da4b943d21a6fc5fb8dc699f81b08b8). All selected size/SHA values independently verified
against the fresh publisher file listing. Actual launcher `--plan-only`
runs with unchanged manifest; acquisition instructions remain withheld
without independent source-rights evidence. An actual tampered selected
publisher SHA failed the frozen digest check and created no output manifest.
Nine scoped tests pass, including duplicate/revision/repository and exact-
manifest-byte rejection. No new representative audio acquisition or training
was authorized by this metadata repair.

A lost partial source cache was not treated as a stop condition. All26 already
independently rights-reviewed official **nonmusic** speech/physical stems were
reacquired from exact pinned official file paths, all 88,911,903 bytes match
the prior receipt SHA and size. Independently rechecked 26 regular private
files across24 partial scenes (train6, validation6, test14), no unexpected
paths. They are stored privately in separate train and sealed validation/test
archives, no waveform inspection or training, no protected music or mixture
retrieval. Actual hash-only status now 26/630, 604 missing = 2,709,798,961
bytes, zero complete frozen-panel scenes. The new
[DNR_FROZEN_RECOVERY_20270101.json](DNR_FROZEN_RECOVERY_20270101.json)
records status and metadata restore provenance. This directly reduces the
remaining acquisition burden and preserves the frozen evaluation. Only
independently authorized complete official data, plus source-rights, family,
quiet/stereo coverage evidence, can pass the representative gate.
