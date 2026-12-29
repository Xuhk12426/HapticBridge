# Fixed-pair neural tactile fit

**The teacher matched the bounded oracle on the same nine measurable training
events. Reversing PCM polarity reduced strict retention to zero. A two-pass
correction restored the same nine passes under both signs.** These results
establish training fit only. No independent transfer was measured.
No student, campaign, runtime, calibration, guard or scoring changes.

## Panel and results

This separate 12-pair training panel uses 12 effects, 12 speech recordings
and three CC0 tracks. Every source was checked against the reviewed
`evidence/teacher/corpus.jsonl.gz` and its SHA-256 before decoding. Each
0.8 s left-only 48 kHz mixture has a matched speech-plus-music control.
The effect lasts 300 ms at a randomized position. Half the cases are quiet
and half are filtered to a common 250–2500 Hz band. One gain applies to
mixture, effect and control before PCM16 quantization. All targets are
observations of isolated effect PCM through Release NeuralLab. No model
predictions supply labels.

This is a fresh panel, distinct from the old fit12 and the 16-case kernel
diagnostic. It uses the original training split and excludes the reserved
groups in teacher_curriculum.py. Four effects use wildfire-0ad, which the
concurrent teacher_basic_fit.py experiment separately reserves for dev.
Do not use that dev split for an independent test of these weights.
Two quiet cases (powerhum and dsmetal) have no measurable clean event under
the unchanged scorer. Both remain in training and in the physical fit check.
All scores below use final_mixture_eval.assess and predicted controls.

| Render | Strict | Strict quiet | Relaxed | Control attenuation |
| --- | ---: | ---: | ---: | ---: |
| V2 | 0/10 | 0/4 | 2/10 | 0 dB |
| Bounded clean oracle | 9/10 | 3/4 | 10/10 | Digital silence |
| Magnitude, 400 steps | 0/10 | 0/4 | 0/10 | 32.73 dB |
| Waveform, 400 steps | 4/10 | 1/4 | 8/10 | 26.26 dB |
| Complex, 400 steps | 4/10 | 1/4 | 9/10 | 24.38 dB |
| Complex plus physical correction | 6/10 | 2/4 | 9/10 | 24.18 dB |
| Frozen physical model plus learned suppression | 9/10 | 3/4 | 10/10 | Digital silence |
| Same checkpoint, inverted polarity | 0/10 | 0/4 | 0/10 | 35.56 dB |
| Two-pass correction, either polarity | 9/10 | 3/4 | 10/10 | 35.56 dB |

The single-pass model and oracle miss the identical quiet case (effect digest
prefix e9f5635e, amplitude ratio 0.85901, lag 0 ms). Both have zero summed
rendered control energy on scored events. The scorer's 263.37 dB is a
numerical floor. Model outputs before rendering are not identically zero.
The single-pass median paired amplitude ratio is 0.99136 and all ten onset lags
are zero.

## What changed and why

1. Full-batch Adam with cosine decay, no weight decay, dropout, role loss
   or negative examples in the physical fit. First regress square roots of
   bounded level and rise separately with squared error divided by the
   target energy in each transformed bank per case. Supervise raw outputs
   before rectification so a missed target still has a gradient. Rise can
   exceed observed rise and stays within supported level.
2. Compare 5 ms waveform, log FFT magnitude and log magnitude times complex
   unit phase with the same ±10 ms context and 400 updates. The input
   widths differ (240, 121, 242). Complex had the best relaxed score and
   worst-case field error, so only that arm continued. Magnitude failure
   here does not establish information loss or generalization superiority.
3. Small errors can cross discrete routing thresholds. On the 270,244
   parameter complex base, low/body predictions disagreed with the bounded
   target on 22 level tests at .008 and one rise test at .012. For example,
   case 4, frame 72, body rise was .011970 against .012181 (zero-based).
   Worst field error was 17.56%, worst rendered envelope error 52.50%.
   Additional exploratory direct amplitude optimization and residual heads
   on latent features still missed the envelope check. A separate 512-unit
   sine-activation head trained for 320 updates on signed complex inputs
   fits the remaining square-root error relative to each case peak. It
   uses the base model's own predicted support (peak above 0.000049 in
   native units), including at inference. Both layers of the correction
   are trained by backpropagation. No lookup, timestamps or source IDs.
4. Before suppression, require every case to have at most 10% relative L2
   error in both bounded fields and positive 5 ms rendered RMS envelope
   against the bounded oracle. For exact oracle silence use at most 0.1
   PCM unit RMS error. These additional diagnostics never alter paired
   scores. The corrected model reached maxima of 2.44% and 5.89%, with
   one level and zero rise decision mismatches. Matched control field
   norms still reached 1.050 times the target norm, explaining why a good
   positive fit alone did not suffice.
5. Freeze physical estimates. Pool mixture features weighted by predicted
   level norm, then learn one whole-clip gain with control classification,
   positive retention and target-relative control energy for 300 updates.
   The worst control norm ratio fell to 0.000586. The total model has
   444,361 parameters. Single-clip vs batched field predictions differed by
   at most 3.2e-12. The gate sees neither other clips nor pair metadata.

The polarity check reobserves the negated clean and mixture PCM in C# and
requires identical numeric tactile observations before rerendering.
The failure despite that equality exposes sensitivity to the absolute
sign of the acoustic input.

The subsequent two-pass experiment uses the same frozen weights under both
signs. For each clip independently, retain the prediction with greater
squared field norm and average exact ties. Swapping signs leaves this rule
unchanged. It needs no labels and retains relative phase within each input.
NeuralLab returned identical PCM hashes under both signs and passed the
same nine events. This costs two inferences and increases nuisance output
from numerical silence to 35.56 dB attenuation. It addresses polarity only.
The present fit is offline, one-sided, and unsuitable for deployment.

## Reproduce

Use Linux Python 3.12.14, CPU Torch 2.7.1, NumPy 2.5.5, SciPy 1.18.1,
soundfile 0.14.0 and .NET SDK 10.0.405. Run from repository root with
`HB_DOTNET` pointing at dotnet if needed. DATA is the existing restored
corpus directory (digest filenames from teacher_restore_corpus.py or
original paths relative to DATA). The sources command lists just the 27
required records. Use fresh output directories.

```sh
dotnet build tests/NeuralLab -c Release -m:1
python neural/teacher_fit_astra.py sources > selected.jsonl
python neural/teacher_fit_astra.py freeze DATA PANEL
python neural/teacher_fit_astra.py fit PANEL MAG --mode magnitude --base-only
python neural/teacher_fit_astra.py fit PANEL WAVE --mode wave --base-only
python neural/teacher_fit_astra.py fit PANEL COMPLEX --mode complex
python neural/teacher_fit_astra.py replay PANEL COMPLEX/paired.pt REPLAY --check-polarity
python -m unittest discover -s neural -p 'teacher*test.py' -v
```

For the private archive, substitute its extracted `complex/paired.pt` at
replay. Checkpoints store inference weights, mode, stage, fixture hashes
and rendered PCM hash. They do not contain optimizer state or source audio.
The optional `freeze OLD_FIT12 OTHER_PANEL --original` accepts only the
two original PCM hashes and regenerates C# observations. Those original
bytes were unavailable here. Its rejection path was tested.

[Per-case scores, fixture and checkpoint digests](evidence/teacher-fit-astra.json.gz)
include both replay and inversion results. Twenty-one teacher tests passed.
Panel digest `0a3d76506dad287e7dc10743bf51cde5318891061dc9b44bd180b42285d37aa1`.
Single-pass PCM digest `baaa609485536c4738e64228733342e22b99256014c1d89f2a94df957e9dc550`.
Two-pass PCM digest `28a1da7942320b30d52ce8ce49a684d95b8c2ccf195c6ea899e0f82c4ebedba3`.
Private archive `HapticBridge-fit12-phase-checkpoints.zip` SHA-256
`1d9b7d28421dacabb9ae638ab108d2004d1b0a4e7216f147bb3f10db77240792`.
