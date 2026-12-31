# Preliminary CPU curriculum (separate from representative DnR gate)

User-directed research continuation; no shipping activation, model export, or
production training. The independently reviewed representative DnR launcher
and gate at 762544f are untouched. This entry point accepts a bounded, separate
preliminary panel of authorized local PCM/FLAC sources. It is not a means of
declaring the representative gate passed.

## Actual behavior

- Verify local source bytes and explicit provenance, reject duplicate source
  IDs, byte-identical files, duplicate decoded PCM and declared recording
  families crossing train/development/test. Declared metadata is not proof of
  unknown alias independence or legal authorization. Real rights/family review
  is still required outside the script.
- Decode PCM/FLAC from local bytes via ffmpeg, preserve mono/stereo and original
  rate provenance. Resample to 48 kHz without per-source gain normalization.
  Apply random scalar gain and one shared headroom factor across all stems;
  no clipping or independent channel normalization. Native resampler
  overshoot is preserved before common headroom scaling.
- Deterministic on-demand isolated, speech+FX / music+FX, then triple
  combinations, retaining earlier mixtures. Some overlaps deliberately reduce
  physical effects below nuisance. Only the input sum reaches the model.
- Matched-mono condition is an explicit preliminary control for channel
  shortcuts, NOT a production or native-stereo model requirement. The separate
  controlled synthetic stereo evaluation applies the same pan distribution
  across all roles. Native condition exists for genuinely independent native
  stereo files. Synthetic music domain and source recording bandwidth may
  remain shortcuts even in matched mono.
- Reuse causal Cascade, Direct and BoundedComplex and exact WOLA/GRU streaming
  implementations. Each source crop has 100 ms actual preceding context,
  200 ms scored interval, and 640 real suffix samples. Crop-reset RNN history
  is not equivalent to indefinite real gameplay state. The actual trained
  model is checked against 5 ms and irregular Stream chunks and fixed future
  perturbation beyond the 511-sample bound.
- Active role loss normalizes inside objective with source-sensitive floors.
  Absent roles use shared mixture scale instead of an unrelated tiny
  denominator. Report output gradients by role, finite parameter gradients,
  actual parameter update, and actual optimizer recovery.
- Atomic checkpoint+hash pointer, source/input/model configuration identity;
  immutable cursor filenames keep previous checkpoint until new pointer is
  installed. Explicit stop/resume supported, test starts only after final
  checkpoint freeze. Failure during frozen test does not permit another
  unfrozen 'fresh' test run. All weights, local audio and detailed receipts
  remain private.
- Heldout reports separated isolated, pairs, full; diagnostic 20 ms
  envelope retention, actual quiet denominator, true target-absent nuisance
  attenuation and scale-sensitive waveform errors vs unmodified audio,
  silence and seeded untrained network. Each clip contributes independently
  scheduled crops, but correlated bins are **not independent observations**.
  Exact actual deterministic NeuralLab reference renderer optional for digital
  5 ms amplitude, direction and visible onset comparisons. These limited
  crop-level data do not prove tactile event recall, independent hardware
  response or real game generalization.

## Reproduction

Use a private source root with a JSON manifest `{"schema":
"HB-PRELIMINARY-CURRICULUM-1","sources":[...]}`. Each source record includes
`id`, `role` (dx/mx/fx), `family` or `families`, `split` (train/val/test),
relative local `path`, SHA256 `sha256`, and `provenance` describing the
actual original source and authorization. No remote acquisition is performed.

```sh
python -m unittest discover -s neural/research/prototype -p test_train_preliminary.py -v
python neural/research/prototype/train_preliminary.py \
  --root PRIVATE_SOURCES --manifest PRIVATE_MANIFEST.json \
  --output PRIVATE_RUN --model cascade --steps-per-stage 90 --threads 2 \
  --batch 2 --eval-repeats 6 --channel-mode matched_mono \
  --renderer-dll tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll \
  --renderer-profile tests/NeuralLab/static.json
# Exact same arguments plus --stop-after N to checkpoint, --resume to continue.
```

A small original procedural score helper generates original synthetic music
for diagnostics only; no third-party music recording or composition enters it.
This music generator is **not** a representative nuisance dataset, and
composition-specific split names do not eliminate shared synth-family/domain
shortcuts. Actual heldout results from this panel may motivate engineering
but must never substitute for the official representative DnR pilot.

The representative source-family, rights, quiet-overlap and native-stereo
qualification requirements, and the existing separate local resumption
launcher, remain unchanged.

## Measured initial failure and targeted development ablation

The exact source manifest is preserved as metadata only in
`PRELIMINARY_SOURCE_MANIFEST.json` (no audio). Original author-reviewed
manifest hash and derived schema envelope are recorded in the sanitized
`PRELIMINARY_DIAGNOSTIC_RECEIPT.json`.

A separately executed interrupted/restarted CLI numerical smoke completed six
actual optimization updates, showed trained chunk parity within 1.49e-8,
unchanged future prefix and identical next Adam update on restore. It was not
a semantic learning experiment. The subsequent real-source/synthetic-original
music panel ran 187 Adam updates; isolated physical development retention was
0/120 bins at step 90, with .74213 mean relative envelope error (pass-through
0). Quiet full-mixture development relative envelope error after pairs was
1.9324, worse than silence's 1.0. The run was interrupted at a valid
checkpoint before any test evaluation, rather than interpreting nuisance
attenuation alone as success.

The checkpoint-187 dev-only probe found N1 dialogue input-dependent
projection mean absolute values of .000176/.000414/.001233 for speech/music/FX
versus .045426 mean absolute bias. Mean isolated output ratios are in the
receipt. This supports an input-conditioning hypothesis; it does not prove
that conditioning solves generalization. A second analytical problem is that
the prior loss's FX2 weighting created a constant-output allocation penalty
that favored suppressing FX even when no source discrimination was available.
The regression test now directly rejects that bias in equally balanced
isolated examples.

The narrowly scoped alternatives retain the exact stream architecture:
signed fixed `asinh(256*x)` features (invertible, no waveform gain), optional
additional log magnitude (phase-invariant spectral evidence) and balanced
active/absent role objective. The original loss remains selectable for
development comparison only. Stage checkpoint files are retained immutably
for diagnosis. Keep test data frozen; use explicit `--stop-after 90` on a
90-step-per-stage configuration for isolated-development ablations.
