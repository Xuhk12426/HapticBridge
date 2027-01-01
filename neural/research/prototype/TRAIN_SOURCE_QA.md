# Train-only natural-level census utility

`train_source_qa.py` is a research-only data measurement tool for deciding
whether a symmetric natural-level/relative-activity sampler is warranted after
the severe N2 isolated retention regression. It does not train, infer, render,
change gains, select by model/held-out results, or replace DnR.

It checks global split closure from input indexes but decodes **training media
only**. For each exact indexed interval it measures the verified SourceBank
48 kHz decoded waveform RMS/peak and 5 ms relative-activity occupancy. Eight
deterministic candidate windows by default use the original isolated
OnDemandGenerator with a fixed-source view and unchanged causal scene/crop/
placement/gain geometry. Reports distinguish full interval, pre-gain scored
window, post-gain scored window, and geometric activity support. Pre-gain
peak is a scalar inverse-scale estimate, not amplified audio. Window
failures remain explicit; neither recordings nor windows are counted as
independent families.

## Bounded execution

From `neural/research/prototype`, in the original Python environment:

```bash
PYTHON=python
BANK=/path/to/frozen-expanded-first
DB=/path/to/private-level-census.sqlite
OUT=/path/to/private-level-census-summary.json

args=(
  --index "$BANK/dnr-speech.json"
  --index "$BANK/effects.json"
  --index "$BANK/legacy.json"
  --index "$BANK/libri.json"
  --index "$BANK/music.json"
  --index /path/to/reviewed-dnr-speech-train-extension.json
  --index /path/to/reviewed-effects-train-extension.json
  --index /path/to/reviewed-ragtime-train-extension.json
  --db "$DB" --summary "$OUT"
  --fast-native
)
# Tiny smoke invocation: at most two newly measured records per role.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 nice -n 19 "$PYTHON" train_source_qa.py "${args[@]}" --max-new-per-role 2

# After latency-sensitive work finishes: N2-specific census only.
# Same DB/config resumes committed rows. Do not start a full scan during
# active model training/inference. Omit invocation cap only when authorized.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 nice -n 19 "$PYTHON" train_source_qa.py "${args[@]}" --role effects --role music
```

The optional `--role` and `--max-new-per-role` control only this invocation,
not eligibility or level thresholds. SQLite commits one result per source,
binds exact ordered source index hashes and generator/decoder code/seed/window
configuration, and refuses changed-config resume. Private DB contains source
identities and geometry and must not be committed. Summary is aggregate
role/corpus coverage, costs, recording medians and actual candidate-window
strata. Missing/invalid geometry must not silently enter a level deck.

The default decode is unchanged SourceBank. For original native-48-kHz assets
with three or more declared distinct intervals, full-asset slices are reused
only after direct original interval bit-parity succeeds on that asset; no
resample-before-crop. Identical verified path/hash/interval can reuse an exact
waveform. Different upstream recordings inside one DnR stem remain separate
exposure records but not independent raw assets.

## Actual scoped smoke and faster decode evidence

The original-decoder nice-19 real six-record smoke (two per role) ran on the
exact expanded 9.12381-hour bank; 48/48 deterministic windows succeeded.
Wall 21.48 s while other work active: 19.52 s decode, 0.51 s interval
statistics, 1.34 s geometry. This proves scoped operation, not population
representativeness. Native scored RMS per-recording median in this tiny smoke:
speech -26.82, effects -34.87, music -19.18 dBFS. No full census ran.

Separate real train-only integer-PCM decoding probe used five deterministic
assets; SHA/geometry checked and exact original FFmpeg/crop-before-resample
comparison performed. All five decoded float32 arrays and SHA-256 hashes
matched bit-for-bit, max absolute error zero.

| Format | Rate/channels | Original decode | SoundFile decode |
|---|---|---:|---:|
| FLAC PCM16 | 16 kHz / mono | 0.306 s | 0.039 s |
| FLAC PCM24 DnR 2.222-s interval of 60-s stem | 48 kHz / mono | 0.979 s | 0.032 s |
| WAV PCM16 | 44.1 kHz / mono | 0.772 s | 0.008 s |
| WAV PCM16 | 48 kHz / mono | 0.703 s | 0.009 s |
| WAV PCM16 | 48 kHz / stereo | 1.277 s | 0.042 s |
| Total | | 4.038 s | 0.130 s |

Decode-only sampled speedup ~31x, not a guarantee of whole-census wall time.
All 954 expanded effects intervals are WAV; music has 63 MP3, five Ogg, one
WAV. Speech has 1,600 FLAC, 85 WAV. That supports an opt-in faster WAV/FLAC
integer-PCM path: exact file bytes and native geometry (including declared
interval) verified, SoundFile PCM seek/decode, same crop-before-resample,
same mono duplication. First actual source of each format/subtype/rate/channel
group independently compares exact original SourceBank decode and SHA; mismatch
falls back for that group. Subsequent sources retain byte and geometry checks.
MP3/Ogg, unsupported formats and unavailable/mismatched native parsing retain
original decoder. Fast path is **QA research only**, not evidence of blanket
all-file parity or a runtime change.

Do not reuse the earlier original-decoder smoke DB with a different code or
decoder configuration; retain that scoped result and create a fresh final
census DB. The stage's first fast-path runtime parity receipt is generated
during actual census, in addition to the independent five-source probe.

Test: `python -m unittest test_train_source_qa -v`. Fixtures cover exact
native 48 kHz asset-slice parity, 16 kHz crop-before-resample, native PCM
first-group parity/reuse and fallback, raw-hash mismatch, deterministic
geometry, held-out decode rejection, interval/recording dedup and resume.
