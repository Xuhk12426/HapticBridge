# Expanded indexed on-demand causal training generator

This is **preliminary** curriculum infrastructure, not representative DnR
qualification. Exact complete official DnR mixtures and all original gates
remain separate. No learned performance or hardware latency claim follows
from the tests here.

## Contract

Supply one or more JSON/JSONL indexes of independently reviewed eligible
local audio sources. Every row requires `id, role, split, families` (or
`family`), `path, sha256, sample_rate, samples, channels` and applicable
rights/provenance. Paths may be absolute or relative to the index. Native
`samples` counts the **whole file**, while optional
`source_start_sample/source_end_sample` specify an exclusive source range at
native sample rate. Crop first, then resample to 48 kHz. All bytes are hashed
before decode; ffprobe native channel/sample-rate and decoded sample count
must agree with index. Rights review and dataset acquisition occur upstream,
not by interpreting an arbitrary license tag in the generator. Decode uses
ffmpeg pipe-only protocol with a bounded memory LRU. No network, no sealed
evaluation decoding in training, and no raw media/checkpoints in Git.

Known older DnR speech aliases `corpus:speaker` / `corpus/speaker`, LibriSpeech
speaker IDs and FSD uploader prefixes canonicalize for partition checks.
Separate alias-only sampling families and conservative alias/asset
connected components: multiple genuinely exclusive speakers in one official
speech stem must not starve training exposure but remain correlated and
cannot leak across partitions. Census reports source rows, distinct
compressed assets, declared families, sampling families, conservative
connected components, native stereo and original nonduplicated interval
duration. It does not count generated mixtures as independent recordings.
Each family-cycle visits all available alias-only groups before repeats,
with a rotating utterance deck; simultaneous inputs may not reuse a
conservative shared-asset component. Failed source geometry retries retain
the same source identities, and explicit failure is recorded rather than
silently substituting an easier sample.

```python
from on_demand_curriculum import SourceBank, OnDemandGenerator, GeneratorConfig
bank = SourceBank.from_indexes(["speech.json", "effects.json", "music.json"])
gen = OnDemandGenerator(bank, seed=17021, config=GeneratorConfig())
sample = gen.sample(phase=1, split="train", index=0, roles=("speech",))
mixed = gen.sample(phase=2, split="train", index=0, roles=("speech","effects"))
print(sample.mixture.shape, sample.targets.shape, sample.score_start, sample.score_stop)
```

Output is float32 `mixture[2,T]`, `targets[speech/music/effects,2,T]` and
`non_dialogue=music+effects`. Values are never target-normalized for
inference. Loss slice `[...,score_start:score_stop]`; model receives **all**
of the mixture including real causal prefix and tail. Context and scored
duration vary on the existing 240-sample renderer clock; tail is >=511
samples (default720), covering verified maximum WOLA future dependency
without artificial flush within scored data. The renderer cadence and
underlying 512/128 WOLA architecture do not change. Integrated two-head
experiments can configure >=704 ms context.

Phase1 isolated. Phase2 exactly dialogue/FX or music/FX pair; individual crop
lengths, original positions and independent starts/ends vary around an
arbitrary scored anchor. Rejected geometry is explicit; actual jointly
active 5 ms blocks, not nominal timeline overlap alone, determine pair
eligibility. Comparable volume is established with attenuation-only
relative RMS gains over the measured shared support, symmetric random
ratio ±3 dB; no fixed semantic amplitude shortcut. Isolated per-source
attenuation distribution is identical across roles (default -24 to 0 dB).
Common final gain bounds the complete sum and every role without clipping
or altering target-to-mixture alignment. All applied gains, sample
intervals, source identities and exact resulting waveform hashes appear
in the ledger. Artificially truncated edges receive identical short taper
across roles, original uncut transients retained. True stereo is preserved;
native mono duplicates before any explicitly requested diagnostic static
pan. Metadata reports native versus spatialized stereo.

Phase3 is deliberately refused here: only exact representative official
DnR loader satisfies it. Explicit diagnostic controls in Phases4/5 permit
static independent mono pan, 2–8 source stationary scenes (pairwise partial overlap, independently placed additional sources) and a specified
quiet-effect ratio. These controls do not authorize advancing curriculum.
Continuous trajectories remain future Phase6 work. Test/reserve splits are
blocked unless explicitly authorized by the separate final evaluation path.
No optimizer-step or curriculum acceptance is imposed here; parent runner
must enforce aggregate checkpoint-level gates and independent development
generalization.

## Verified actual engineering evidence

- `python -m unittest -v test_on_demand_curriculum.py`: nine tests pass.
  Synthetic broadband noise fixtures verify exact sum, bounds, geometry,
  family deck coverage, same-parent distinct speaker sampling versus
  conservative leakage closure, canonical alias and split failures,
  hash rejection and explicit frozen-dev family selection. These are not
  actual learning tests.
- Actual expanded-authorized pipeline preflight generated **18/18** valid
  examples: 5 isolated speech train, 5 isolated FX train, 5 comparable
  simultaneous speech+FX train, 3 isolated speech development pipeline
  checks. Bank snapshot contained 1,428 train speech rows across 101
  declared/independent components, 204 train FX rows across155, and 803
  development speech rows across9 speakers. This snapshot is not the final
  acquisition population; later expansion is independently reported.
  Pair actual common activity 20–170 5 ms blocks. All examples had exact
  target sum, valid float range and enough unscored lookahead tail. Exact
  private result SHA256
  `3019b7ba399254614d50caee92c8c7a05603ec17ebac2656b2baed99e3b63b79`.
- Actual one-pair generated scene through existing **untrained** ordered
  signed-complex Q99 N1: 43,920 samples, `full_sequence` vs persistent
  `Stream` with 240-sample chunks and final flush maximum difference
  `5.587935447692871e-09`. Scored prefix with precisely 511 actual tail
  samples max difference versus whole sample exactly 0. This is numerical
  equivalence, not execution latency, learned output, or controller
  qualification. Exact private receipt SHA256
  `f57dada1a3f788eb62f2f0a160e0bb47e8bb20d8028437406f2310dc5a3003ac`.

To reproduce on the authorized current local indexes:

```sh
python preflight_on_demand_curriculum.py \
  --index /private/legacy-expanded-index.json \
  --index /private/libri_speech_index.json \
  --index /private/meta_index.json \
  --receipt /private/on-demand-preflight.json --check-stream
```

Default counts reproduce source geometry protocol on an identical frozen
bank; source census changes as newly eligible records are added. Preserve
index SHA, exact source hashes, generated sample receipts, model checkpoint/
optimizer state and actual independent renderer metrics. No need to
materialize every generated mixture or store raw audio in the repository.
