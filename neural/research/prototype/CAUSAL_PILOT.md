# Causal separation pilot • NO-GO

## Scope and provenance

Base `eef6f80ca58521dd792832d78ecea37887ac4c3a` descended from
`762544f07f733ab5d3d0a2868c15e6e5e0c75d9f`. Initial implementation
`f2dbce2`. Research branch `dev/3.0.0-neural-causal-continuation`.
No transferred private weights, optimizer, recordings or .NET installation
were found. Fresh CPU runs used Python 3.12.14, NumPy 2.3.5, PyTorch
2.8.0+cpu, .NET SDK 10.0.405, FFmpeg and FFprobe. Two CPU quota cores,
8 GiB RAM, under 8 GiB initial writable space, no GPU identified. Tools
reported an active goal. No model override or subagent. The cloud runtime,
multiagent capability guide and local DnR preflight were consulted. No
specialized ML skill was installed.

The metadata-only audit rechecked the published generator, early return at
723, exact local patch, and 31,200 manifests. License guard tests passed
14/14. The separate recovery used previously reviewed nonmusic objects.
[The existing receipt](../DNR_FROZEN_PARTIAL_ACQUISITION.json) pins the
26 reacquired files. SHA-256 and FFprobe checks confirmed 48 kHz mono
PCM24 FLAC, 2,880,000 samples each. 604 objects still missing, zero complete
scenes. All 105 contain music without independently cleared unprotected
recordings and compositions. No protected music or mixtures requested.
No rights extension is implied by an accessible URL or model license.

[Expanded source manifest](PRELIMINARY_EXPANDED_SOURCE_MANIFEST.json) plus
[dialogue](PRELIMINARY_DIALOGUE_MANIFEST.json) produced 90 verified inputs.
The existing original procedural helper regenerated the nine diagnostic
scores. Original provenance, author credits, license references, crop offsets
and SHA-256 remain in those manifests. No test PCM was decoded by the trainer.
Recovery verifies files and reconstructs specified exact source crops. Whole
stems containing other families never enter the training bank. No exact
optimizer continuation from the previous cloud was possible.

## Protocol

The four initial arms use seed 17021, width 16, one thread, a fresh Adam
optimizer at .003, 120 steps of three examples, same role order, independently
drawn gain and controlled pan, half of training batches augmented with the
same role-independent target-level distribution. First check twelve updates
on three fixed real crops and next-step Adam parity, then restart from seed.
This verifies a loss decrease, not successful memorization. The main objective
is balanced waveform/envelope error plus equal-weight isolated spectral
role cross entropy. Its coefficient is exploratory, not optimized. The
post-failure context arm uses the same protocol. Corresponding examples
across arms are paired, but parameters and compute differ.

The predeclared [gate](curriculum.py) requires at least 70% of active 20 ms
FX bins within 10% RMS, mean FX relative waveform error at most .35 and
mean isolated FX leakage no greater than .20 for each nuisance. The 36
development crops cover 12 FX, six dialogue and two score families.
Neither repeated crops nor adjacent windows are independent trials. The
small score family and common synthesizer leave domain shortcuts. The
measure is an acoustic screen. A pass permits only comparable-level pairs
(within 3 dB, replay isolation, at least 50% strict FX and at most .60
waveform error overall and per nuisance, recheck all isolated criteria).
No part of this controller can authorize representative training. A finite
trial is a diagnostic budget, not a convergence claim.

Renderer probe uses actual NeuralLab Universal reference settings with
static.json strength .35 and separate fresh streams for candidate, raw and
clean. Same development indices 0,1,2,5,8,11 per arm, 100 ms context and
200 ms scoring. Only four FX crops. Strict 5 ms comparison uses
`clean_threshold_active_blocks`, not every nonzero sample. On isolated
effects raw equals clean. This is a preservation check, never a claim
of separation benefit under interference. No hardware observations.

## Reproduction

From repo root, with the dependencies above, SciPy 1.17.0, safetensors
0.8.0 and PyArrow 27.0.0. Use fresh private output paths. In this instance
prepend /tmp/dotnet to PATH and /tmp/hbdeps to PYTHONPATH and use
DOTNET_CLI_HOME=/tmp/hbhome. Source recovery is opt-in and networked.

```bash
dotnet build tests/NeuralLab -c Release
python -m unittest discover -s neural/research/dnr_license_guard
python -m unittest discover -s neural/research/prototype
cd neural/research/prototype
export OMP_NUM_THREADS=1
mkdir -m 700 /tmp/panel
python preliminary_original_music.py /tmp/panel /tmp/scores.json
python recover_panel.py /tmp/panel
lab=../../../tests/NeuralLab
dll=$lab/bin/Release/net10.0/NeuralLab.dll
python matched.py /tmp/panel /tmp/panel/panel.json /tmp/matched "$dll" "$lab/static.json"
python matched.py /tmp/panel /tmp/panel/panel.json /tmp/context "$dll" "$lab/static.json" --models subband_context
python subband_latency.py
python paced_replay.py /tmp/matched
cd ../cluster_texture_pilot
python prepare_texture_subset.py /tmp/texture --fetch
python texture_dynamics.py /tmp/texture
```

The run used /tmp/all.json, byte-identical to /tmp/panel/panel.json.
The acquisition bootstrap used curl and a temporary hash cache. The checked-in
recovery utility revalidated every local object and rebuilt that manifest.
Cold network reproduction of the utility is unverified. The 26 frozen files
reside in /tmp/panel/flac, never in the source manifest. No private artifacts
are guaranteed beyond this environment. SHA-bound final Adam/model states
live under /tmp/matched and /tmp/context with each model name plus .pt.
The CLI stop/resume smoke used the last row per split and role from the
combined manifest, saved as /tmp/mini.json. Its run at /tmp/mini stopped at
1, resumed to 2, rejected isolation, left both checkpoints and initial.pt,
and did not create test-started.json. To repeat from the prototype directory
with fresh destinations use the same command twice, first with --stop-after
1 then with --resume.

```bash
python train_preliminary.py --root /tmp/panel --manifest /tmp/mini.json --output /tmp/mini --model subband --steps-per-stage 2 --batch 3 --threads 1 --eval-repeats 1 --stop-after 1
```

## Network 3

The authorized [Cluster trial split](../cluster_texture_pilot/README.md)
was preserved. Recovered 36/36 published audio and acceleration objects
(6,509,700 bytes). Each completed 100 ms mono audio window predicts
next-window log acceleration power in 20–80, 80–200 and 200–400 Hz.
Use timestamp interpolation at 8 kHz, three-axis summed power, per-window
DC removal and a Hann window. Fit level and first-difference error on
four materials. Compare to ordinary least squares with identical features.
[Receipt](../cluster_texture_pilot/texture_dynamics_receipt.json) repeated
byte-for-byte, including ±100 ms sensitivity. Nominal mean band/trial RMSE
fell from 1.801 to 1.549 on glass and 2.467 to 1.974 on velvet. Change
RMSE fell from 1.271 to .960 and 1.585 to 1.174 respectively. The same
two previously examined holdout materials are exploratory evidence only.
These targets cannot justify 5 ms onset accuracy, spatial grip signals,
a drive calibration, or enhancement over deterministic rendering. No joint
training. [Sound2Hap](https://huggingface.co/datasets/yinanli1215/Sound2Hap)
declares CC BY-NC 4.0. No suitable commercial training and distribution
grant established for [Haptic Composer](https://github.com/WyvrnOfficial/HapticComposer).
Neither was used.

## Offline comparator provenance

The [TIGER-DnR card](https://huggingface.co/JusperLee/TIGER-DnR)
lists Apache-2.0. This isolated probe uses official safetensors revision
`b7a59560bbca10febbcd46fb01600f868e587f57`, SHA-256
`dd1c696e72f6adea0085ef1af640882a8260519ad666422835e387a5b4abdd2a`.
No model redistribution, adaptation for production or training on its
outputs. [MIT code](https://github.com/JusperLee/TIGER/tree/9f18d4a10a7137e1ce8052cfb62215179f1287b6)
was kept outside Git. For a reviewed private copy in /tmp/tiger_ref, use
look2hear/layers/{activations,normalizations}.py and look2hear/models/tiger_dnr.py.
Verify the source files in that order against these SHA-256 values before
applying the import-only adaptation below.

```text
bc3707fd81e8783007b1dfe7fd23f9cdde5fc5c087028a62e7c1415e70d3cfc1
5d8305d3b45afde0ff635fd7ebd3fa31a92ff6047ed610a19b9090896cba73b9
89605593bdfc05669e70f2b8647514077197f9870d32b5dd745913f6e03b50e0
```

```bash
sed -i '/from .base_model/d;s/from ..layers import/import/;s/TIGERDNR(BaseModel)/TIGERDNR(nn.Module)/;s/super(TIGERDNR, self).__init__(sample_rate=sample_rate)/super(TIGERDNR, self).__init__()/' /tmp/tiger_ref/tiger_dnr.py
PYTHONPATH=/tmp/hbdeps:/tmp/tiger_ref python tiger_probe.py /tmp/panel /tmp/panel/panel.json /tmp/tiger.safetensors
```

This uses independent channels and the effect subnetwork's second output
after 48→44.1→48 kHz polyphase resampling. The short crop and absence of
the released long-window wrapper limit the comparison. It cannot validate
stereo coherence or interactive operation. [DBS-TIGER](https://huggingface.co/JusperLee/DBS-TIGER-DnR)
also lists Apache-2.0. No DBS execution or weight transfer.

## Latency and ownership

[Timing samples summarized by window](SUBBAND_LATENCY.json) cover 1,000
paced hops per arm, single thread alongside training. The microbenchmark
uses random weights, normal 75% overlap, synthetic input and steady-state
overlap normalization. It measures execution shape and cold scheduling,
not trained quality at alternate resolutions. With 512, 1024 and 2048
samples, worst future dependencies were 511, 1023 and 2047 samples.
First usable hop arrived around 12.56, 23.48 and 44.51 ms. Compute RTF
was .358, .622 and .510. Completion exceeded one hop 379, 756 and 423
times respectively, including accumulated wake lag. No model selection
by average RTF.

[Contended replay](PACED_CONTENDED.json) used the actual trained 512 graph,
2,000 five-ms input ticks, a three-block worker queue, reset at the midpoint
and a separate three-block delay. 1,994 ordered outputs, six deliberately
discarded tail blocks and 1,987 raw fallbacks. No transport or product
threads ran. Raw here means aligned input to deterministic rendering.
Worker saturation and scheduling jitter make this run unsuitable for
deployment. The 15 ms delay is an experiment, not a product acceptance
limit. NeuralLab reference output was computed separately offline. A
combined digital latency or physical controller figure cannot be inferred.

## Results and decision

All five runs failed the same isolated development screen. No transition to
pairs, no final test evaluation, and no ordinary-versus-curriculum conclusion
since only isolation ran. The context arm was exploratory after seeing the
complex arm. A 120-update comparison is insufficient evidence to reject the
architecture or conclude convergence.

| Arm | Parameters | Dominant role before → after /36 | FX waveform error | Speech leakage | Score leakage | Strict renderer /72 |
|---|---:|---:|---:|---:|---:|---:|
| Conditioned GRU | 70,116 | 12 → 21 | .587 | .255 | .143 | 0 |
| Direct complex | 11,024 | 15 → 21 | .585 | .324 | .205 | 0 |
| Real cascade | 20,688 | 12 → 19 | .567 | .347 | .229 | 0 |
| Complex cascade | 20,960 | 12 → 19 | .663 | .290 | .223 | 0 |
| Complex with context | 28,866 | 12 → 19 | .445 | .524 | .155 | 5 |

All five retained **0/120** strict acoustic bins. The two raw nuisance
examples are insufficient to estimate tactile suppression. On the four FX
examples the raw renderer reproduced all 72 eligible blocks. Lower acoustic
error with context came at the cost of substantially greater speech leakage.
The complex branch reduced speech leakage vs real masks but worsened FX
error. None of these isolated results tests same-bin interference or proves
the phase path can learn the earlier oracle advantage.

[Raw numerical receipts](causal_receipts/) contain loss, training parity,
model/config hashes, per-class and individual renderer summaries. Trained
irregular versus full max error ≤1.12e-8 on the checked clip and future
perturbation error zero. Seeded next-step Adam equivalence was measured on
the small-fit branch. The separate reloader checked each final model, all
Adam step counters, finite update/gradient norms and recomputed the four
aggregate gate metrics from a second evaluator. Run from prototype with
the original private output directories.

```bash
python verify_matched.py /tmp/matched/*.json /tmp/context/*.json
```

50 prototype tests and 14 guard tests passed. NeuralLab built with zero
warnings/errors. No signed builds, emulator, laptop, controller, game or
production experiments. Self-checks do not supply independent reviewer
approval.

## Remaining acceptance work

1. Recheck crop-level failures against genuinely new speaker, music and
   physical families before tuning. The context branch supports testing
   cross-band recognition separately from source gain. Compare a larger
   multiscale model with equalized compute, a fixed-data overfit check and
   validation curves. Monitor both attenuation and false retention.
2. Require the acoustic and tactile checks before any stage claim. Compare
   replay against ordinary sampling with identical sources and compute
   when pair training is justified. Longer variable scenes, 1–8 timed
   sources, room/distance transforms and trajectories remain unimplemented
   in the preliminary crop generator.
3. Keep the pinned, reviewed representative launcher separate. A complete
   eligible source panel, independent source-family review and coverage are
   still required. No representative gain, quiet overlap, moving stereo,
   full pipeline timing, preference or physical evidence exists here.
4. The texture study cannot authorize a controller target. Obtain calibrated
   source-specific timing, spatial and preference evidence before supervised
   enhancement or fine-tuning. Preserve native/game ownership and fallback.
5. Retain the master production floors of 90% physical retention, 90% quiet
   recall and 15 dB suppression each for music and dialogue, plus all spatial,
   timing and reliability gates. No production workflow or activation.

## Offline result

[Verified TIGER effect core](causal_receipts/tiger.json) retained 10/120
acoustic bins, relative waveform error .889 and dialogue/music leakage
.401/.242. It failed all four checks on the same 36 crops. Resampling plus
effect inference took 323.96 s in aggregate under contention. This does not
measure the original long-window wrapper or its intended offline quality.
No distillation or integration. Upstream constructor diagnostics were
separated from the JSON receipt.

## Scheduling counterexample

After all training and offline inference completed, [repeat timing](SUBBAND_NO_TRAINING.json)
missed 318/1000, 61/1000 and 8/1000 hop deadlines at 512/1024/2048.
Longer hops create scheduling slack but also increase first-output delay.
The [trained 15 ms repeat](PACED_15MS.json) required 1,015 fallbacks over
1,994 outputs, with 118 dropped inputs. This includes structural starvation.
At tick i+d the consumer polls before offering that tick's input. Worker
availability is at most (i+d)×240 samples. Complete block i requires
384 + 128×ceil((i+1)×240/128) samples. For d=3 the allowance above
the end of the block is 480 samples but the requirement cycles from 384
to 496. One alignment in eight therefore fails even at zero compute time.
The 20 ms arm changes the fixed delay to four ticks to isolate this issue.
Queue limits, source, weights, transition and deadline policy stay fixed.

Run `python paced_replay.py /tmp/matched --delay 4` to repeat the
[20 ms probe](PACED_20MS.json). 558/1,992 outputs fell back, 83 inputs
were dropped and worker P99 was 12.84 ms. The observed improvement still
leaves an unacceptable interruption rate. Scheduling varied between runs,
so do not attribute the entire difference to alignment. The next engineering
comparison should use a compiled stateful worker, identical recorded input
arrival times and a separate live renderer-timing measurement. No adoption
of a new product latency limit.
