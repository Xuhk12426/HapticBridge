# Frozen DnR partial acquisition and preliminary curriculum source checkpoint

The representative gate is distinct from early curriculum training. This
checkpoint never authorizes production training or relaxes the representative
DnR qualification. No audio, model weights, credentials, or private game audio
are committed.

## Actual authorized acquisitions

- Frozen 105-scene candidate: 630 expected official FLAC files. 18 speech-only
  stems (3 train, 5 validation, 10 test) have been acquired and publisher SHA-256
  verified, totaling 67,749,142 bytes. Every authored source in these stems is
  from the previously documented Google TTS, AISHELL-3, LibriSpeech HQ or HUI
  source corpus.
- Eight independently hand-reviewed FX-only stems have been acquired and
  publisher SHA-256 verified, totaling 21,162,761 bytes. The official FSD50K
  developer descriptions, titles, tags, labels and source licenses for all
  50 distinct source recordings supported nonmusic physical/environmental
  content; incidental unidentified field ambience remains possible. The
  publisher FSD50K metadata and ground-truth ZIP MD5s and prior exact
  dev/eval metadata SHA-256s matched. All source license labels are CC BY 3.0
  or CC0. This does not make aggregate FX stems individual-effect references.
- Total frozen files: **26/630**, **88,911,903** compressed bytes,
  **0 complete scenes**. All are the exact official 60-second 48-kHz mono
  PCM24 FLAC format. Frozen validation/test material stays outside earlier
  curriculum training and was checked only for file integrity and format.
  Independent fresh path/size/SHA-256 and ffprobe verification reproduced
  all 26 objects, 88,911,903 bytes, 2,880,000 frames per object with
  time_base 1/48000, zero unexpected files, and zero complete scenes.
  Actual full scene/stem alignment remains impossible until all required
  references are legitimately supplied.

The 105 frozen music manifests contain no scene whose music events all bear
PD/PDM/CC0 labels. Every scene includes one or more CC BY/CC BY-SA-labelled
music sources not independently established as unprotected recordings and
compositions or true dedications. This is not a commercial-use prohibition
under CC BY/CC BY-SA; it is the current acquisition boundary. No protected
music, mixed recordings or combined FX stems have been retrieved here.

## Earlier curriculum input (separate, not representative)

The exact hash-bound [preliminary source receipt](prototype/PRELIMINARY_SOURCE_RECEIPT.json)
contains 62 original or authorized nonmusic/diagnostic sources (47,848,897
bytes). It was frozen before actual training. Train/validation/test counts
are dialogue 6/6/5, effects 12/12/12, music 4/2/3. Actual clean dialogue
comes from the official DnR dialogue-only stem of train004453 (previously
verified, no known frozen validation/test speaker-family overlap) and 16
isolated single annotated dialogue event crops from three other dialogue-only
stems; the selected crop families have no known frozen 105 overlap. Actual
ESC-10 CC BY physical recordings reference exact original Freesound recording
IDs and pinned publisher Git blobs. The replacement clock file 150363
avoids the original val 142593 overlap with the frozen DnR test panel.
Recording ID and known speaker family separation are established; unknown
aliases and near duplicates still limit stronger claims.

Dialogue durations (train/validation/test): 88.009/30.414/27.838 seconds.
Effect durations: 60/60/60 seconds. The nine original procedural music
arrangements contribute 36/18/27 seconds, respectively. This music is
synthetic diagnostic material, not evidence of representative music
generalization. Source speech and effects are mono; derived stereo is
controlled synthetic stereo, not native game spatial supervision. A dense
48-kHz PCM24 speech crop retains exact original sample bytes with no
normalization; ESC-10 native files are 44.1-kHz PCM16. The source manifest
identifies crop interval, provenance, split, relative file path and SHA-256
for reproducibility.

[Optional music-only receipt](prototype/OPTIONAL_PD_MUSIC_SOURCE_RECEIPT.json):
the separately restored exact train004453 music-only stem contains the
previously reviewed Marsel Minga creator-dedicated public-domain recording
and Victor Herbert Orchestra 1909 recording of public-domain Mendelssohn
Spring Song. Exact publisher SHA-256 and 48-kHz mono PCM24 format verified.
The known frozen music-family intersection is train only. It was **not**
added to the frozen 62-source earlier curriculum manifest and does not count
towards the 105-scene panel.

## Resume after independently authorized input is supplied

Keep the private authorized files in the existing official relative
`flac/train/SCENE/STEM.flac`, `flac/val/...` and `flac/test/...`
structure. Preserve the 26 recovered files and import only source-rights
reviewed, independently supplied missing recordings with publisher hashes.
No download of protected music is performed by these commands. The existing
selector/validator resumes against its exact fixed metadata and checks
all 630 publisher files, stem alignment, source families and representative
coverage. From the pinned repository checkout, with the private data/cache
paths provided by the operator:

```sh
python neural/research/dnr_local_poc.py \
  --workdir "$PRIVATE_WORKDIR" \
  --root "$PRIVATE_DATA_ROOT/flac" \
  --netflix-metadata "$NETFLIX_METADATA" \
  --hf-metadata "$HF_PINNED_METADATA" \
  --review-evidence "$REVIEW_EVIDENCE_JSON" \
  --validate-only
```

Without the exact complete authorized scene data, independent source-rights and
family evidence, quiet-overlap coverage and native stereo evidence the
representative POC remains NO-GO. See
[DNR_SELECTIVE_ACQUISITION_CHECKPOINT.md](DNR_SELECTIVE_ACQUISITION_CHECKPOINT.md)
for exact metadata sources/hashes and the separate bounded trainer invocation.
