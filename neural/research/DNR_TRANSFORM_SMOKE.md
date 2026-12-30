# DnR v3 — one-scene local transform feasibility (not POC qualification)

This narrowly scoped numerical test follows the already-reviewed rights guard and
the separate exact-file decoding receipts. It does **not** acquire any audio,
replace the author generator, prepare a training workflow, train a model, write
audio to disk, or produce anything listenable. It cannot widen the metadata
guard's acquisition permission. Only a fixed local set of independently
authorized, hash-verified files is accepted. There is no network or arbitrary
scene argument.

## Reference and scope

Author [paper](https://arxiv.org/html/2407.07275v2), [pinned generate.py](https://github.com/kwatcharasupat/divide-and-remaster-v3/blob/548ed67df39cac7fcd221e97233d1ee3ee7c1887/dnr-v3/src/dnr/generate.py),
[pinned event configuration](https://github.com/kwatcharasupat/divide-and-remaster-v3/blob/548ed67df39cac7fcd221e97233d1ee3ee7c1887/dnr-v3/config/events/dnr-v3.yaml),
[pinned loudness configuration](https://github.com/kwatcharasupat/divide-and-remaster-v3/blob/548ed67df39cac7fcd221e97233d1ee3ee7c1887/dnr-v3/config/loudness/dnr-v3.yaml).
Existing source text has generate.py SHA256 0168137a7a87ff22659f107782a4fdcd6bf950346907b2f6fa304b44326dba1c; manifest.py SHA256 17c065f153beb09eb8d28362ca401ea2391f86c90039c0acc9bd5293d6b40904.

The author generator samples source segments and event positions using a
NumPy random generator, constructs submixes, adjusts their loudness, sums them,
applies final mastering, and sums component targets. Published source event
CSV carries exact original source pathname, start, length, source offset and
loudness. Our **limited smoke test** retains the already-mastered official
scene's exact relative signed PCM level and published event placements. It
uses the same seeded crop across all included stems, preserves original source
offsets, and sums at signed-sample precision. It does not regenerate raw source
events, imitate the original random distribution, apply another independent
loudness normalization, or rerun the nonlinear mastering stage. Those operations
would require exact raw source recordings, source manifests, audio dependencies,
activity detection and mastering implementation/configuration, compatible
licenses and complete source-family acceptance evidence. This particular
source refactor also has the separately audited FMA early-return issue; its
metadata-only correction is not a working full generator.

The smoke runs exclusively on official multilingual train scene **002919** at
Hugging Face revision 24b089134ed926a364e4d165c47938cc76afbbd1. Existing
[DNR_SOURCE_MANIFEST.partial-decode.json](DNR_SOURCE_MANIFEST.partial-decode.json)
independently verifies the three nonmusic stems, including sample count,
format and decoded hashes. The subsequently authorized full-scene mode
requires the exact additional bytes of the one independently reviewed
CC0 music source (FMA track 115127, exact published single event
start 16,117 / length 511,474 samples; provenance in
[DNR_SOURCE_MANIFEST.summary.json](DNR_SOURCE_MANIFEST.summary.json)),
and the exact official mixture and combined effects reference already verified in
[DNR_SOURCE_MANIFEST.train-002919-decode.json](DNR_SOURCE_MANIFEST.train-002919-decode.json).
That limited verification is not blanket permission for other copyrighted
music or all source data. There is no music acquisition. The program decodes
only after exact byte-count/SHA-256 allowlist checks, refuses file symlinks and
reads the same verified bytes through local pipes with external protocols
disabled. It matches the independently recorded PCM hash for each decode
(signed 32-bit carrier of 24-bit samples for default three stems; signed packed
24-bit for the three extra files). The exact metadata tar hash is verified
and only the intended stem manifest members are read in memory.
No other source audio or protected music is used.

## Reproduction (only when those exact local authorized files already exist)

Linux, Python 3.12, NumPy 2.3.5, FFmpeg/ffprobe 7.1.6-0+deb13u1.
From repository root, point the two arguments at the existing authorized
file directory and exact previously acquired official metadata tar. The test
does not retrieve them if absent.

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s neural/research -p 'test_dnr_nonmusic_transform_smoke.py' -v
PYTHONDONTWRITEBYTECODE=1 python neural/research/dnr_nonmusic_transform_smoke.py LOCAL_STEM_DIRECTORY LOCAL_METADATA_ARCHIVE
PYTHONDONTWRITEBYTECODE=1 python neural/research/dnr_nonmusic_transform_smoke.py LOCAL_STEM_DIRECTORY LOCAL_METADATA_ARCHIVE --full-scene-002919
```

The second command is default/nonmusic numeric sum only. The third is a
separately scoped exact one-scene numerical comparison with official references;
it does not fetch anything and rejects nonallowlisted bytes. Both report
metadata identity/timing digests, SHA-256 digests of numerical targets (not
audio), RMS, sample count, gain, peak and additive error. Signed PCM24 stays
uncompressed in int64 for exact summing; conversion to float64 divides by
2^23. Gain never exceeds unity: all input component, combined-effect and final
sum peaks share the same attenuation only if the explicit peak cap would
otherwise be violated, so there is no clipping, weak-effect boost or
per-stem normalization. There is no source switching between scenes.

## Actual observed results (one scene; no output audio)

| Metric | Default nonmusic | Full scene, unity | Full scene, reserved headroom |
|---|---:|---:|---:|
| Random seed (PCG64) | 17021 | 17021 | 17021 |
| Crop start, samples | 645187 | 82462 | 82462 |
| Crop frames, 48 kHz mono | 240000 | 240000 | 240000 |
| Overlapping published events DX/MX/FG/BG | 1/—/3/2 | 1/1/1/1 | 1/1/1/1 |
| Common gain | 1.0 | 1.0 | 0.35342925396778585 |
| Peak cap, full scale | 1.0 | 1.0 | 0.25 |
| Numeric sum peak, full scale | 0.3375159502 | 0.7073551416 | 0.25 |
| Max additive/reference-linear error (float64 FS) | 0 | 0 | 2.7755575615628914e-17 |
| Official MIX vs DX+MX+FG+BG max PCM24 LSB | — | 3 | 3 (before gain) |
| Official FX vs FG+BG max PCM24 LSB | — | 1 | 1 (before gain) |
| Official MIX vs DX+MX+FX max PCM24 LSB | — | 2 | 2 (before gain) |
| Scaled official MIX error, full scale | — | 3.5762786865e-7 | 1.2639615082e-7 |
| Deterministic repeat | identical | identical | identical |

The full-scene interval is intentionally selected inside the known music
event to exercise all four concurrent sources; it is not a random
representative evaluation sample. Source identity/time digests remain identical
under common attenuation. Full-scene FG RMS at unity is 0.0007062073 FS
and remains proportional to 0.0002495943 after common attenuation; DX RMS
0.0505513305 -> 0.0178663190. Nothing infers or boosts quiet effects. The
alternative seed 17022 yields sample 1731855 in nonmusic mode and 194206
in full-scene mode, confirming deterministic but nontrivially varying crop
selection. Official reference discrepancies are at independent 24-bit
quantization levels; zero error in our internal recombination is not falsely
represented as a byte-identical original mastered scene.

Commands executed successfully, unit test count **4** (exact file authorization,
no unauthorized roles; synchronized crop/offset; unity and attenuation including
cancellation; full-reference LSB failure). Actual final default run 4.03 s wall
and full scene 6.58 s wall with final headroom/reference checks,
both exit 0. Initial external timing utility unavailable (exit 127), so
subsequent measurements used shell `time`. No GPU or physical device tested.

**Decision boundary:** this is a genuine small local-input, on-demand
crop-and-additivity mechanism, but the input stems are already prepared by
the authors. It does not demonstrate raw on-the-fly DnR source generation,
the full official training/validation/test coverage, rights-complete source
pools, stereo/spatial supervision, learning or production feasibility.
Representative Stage 1 data qualification remains open; no substitute dataset
or expensive prototype/training approved by this result.
