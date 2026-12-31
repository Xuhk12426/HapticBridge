# Actual independent paired audio/mechanics data (Network 3)

Official author [Cluster Haptic Texture Dataset](https://huggingface.co/datasets/tamago117/cluster-haptic-texture-dataset), pinned revision `b7c2fb70ed2d68219389478660f35c2cd49c69fb`, declared Apache-2.0. [Research paper](https://arxiv.org/abs/2407.16206) describes the sensor arrangement and measured texture interactions. Author-linked Figshare record corroborates provenance; no separate Figshare files (license unspecified) acquired. This is nonmusical real texture/contact sensor data, an independent possible supervision source, not a substitute DnR dataset.

Actual cloud acquisition and independent digest recheck: 92 files, 12,729,937 bytes, all official timestamps/records and exact LFS SHA-256 or Git blob SHA-1. 18 complete trials/70.521 seconds. Each group has three recordings (two 20 mm/s, 0.5 N same angle repeats and one 60 mm/s, 1 N alternate angle). Material IDs and independently verified workbook labels:

| Split | Material |
|---|---|
| development | 0 Nyatoh wood, 38 Granite, 49 HDPE, 65 Stainless steel |
| holdout | 74 Float glass, 102 Velvet |

Complete clean mono 44.1 kHz FLAC and corresponding raw 2-channel microphone files decode with exact equal sample counts. Raw channels are contact-plus-noise microphone and machine-noise reference; **not left/right spatial stereo**. Accelerometer, force, position parquet timestamps strictly increase; accel and force records have identical timestamps. Observed accelerometer/force row rates 8618.96–8713.74 Hz; max recorded gap 1.632 ms. Do not treat as uniform 6 kHz hardware sampling. Force ADC nominal 80 Hz; only 3–50 distinct value transitions per trial, no inference of high-rate force. Position 99.944–100.030 Hz. Audio-to-accelerometer tail discrepancy ranges -17.107 to +27.532 ms; position tail -22.530 to +18.186 ms. 20 ms energy correlation preferred offsets range -80 to +100 ms, a diagnostic only, not clock calibration.

Candidate for longer-window material texture/energy supervision with real timestamps and held-out materials. Does *not* establish independent 5 ms targets, controller grip direction, perceptual fidelity, physical controller waveform ground truth, game-source semantics or trained enhancement quality. Use separately from DnR separation; preserve checkpoint provenance. No learning, production activation or physical claims.

Reproduction (private separate scratch, Python+NumPy+PyArrow+ffmpeg/ffprobe): copy acquire.py and verify.py into scratch; run acquire.py for pinned author-hosted nonmusical sensor files, then verify.py. The official exact manifest and observed decoded summary are included compressed; decompress with gzip -dc to inspect. Do not commit source recordings. No download or installation on laptop performed.

## Actual bounded coarse texture experiment (2026-12-31)

The later maintainer instruction authorizes preliminary learning independently
of the final representative DnR gate. The original 18 trial material partition
is preserved. Selectively reacquired all **36/36** needed audio and acceleration
files (6,509,700 bytes), exact pinned publisher length and SHA. No raw
microphone, position or force file needed for this narrow experiment.
No extra training recording or weight is in Git.

Fixed 250 ms windows (not 5 ms labels); the preceding completed audio window
provides constant-scale RMS and seven full-band power features. Target is
the following window's timestamp-weighted local AC acceleration variance,
not controller drive or physically calibrated intensity. No optimized temporal
offset: nominal alignment is trained; ±100 ms shift sensitivity is separately
reported. The input signals are actual native 44.1 kHz mono, not stereo
controller direction evidence. Development: 12 trials from four material
families; 172 valid windows. Heldout: six trials from exactly two previously
reserved materials, Float glass and Velvet. Those windows and repeats are
correlated, not independent observations.

Fixed seed 41, 16-hidden tanh MLP, 100 actual PyTorch Adam optimizer updates,
CPU torch 2.14.1+cpu. All trainable parameter tensors changed, each gradient
finite, final gradient norm 0.0485544. Standardized development MSE
**0.673106 → 0.144772**. Against the development-only calibrated log-RMS
linear baseline, nominal heldout trial-correlation medians are glass
**-0.576 → 0.487** and cloth **0.307 → 0.574**. Nevertheless absolute
log-energy RMSE worsens on four of six trials, and clock-shift sensitivity
shows weaker or reversed effects. This is **not** robust texture learning.
No further tuning used these heldout labels.

The candidate isolated-source control links both channels, takes the
ratio of predicted energy versus the RMS baseline (limits gain to ≤1),
applies it only to the *next* block and ramps over 20 ms. It is a bounded
research falsifier, not an adopted enhancement parameter or production
architecture. The input remains unchanged and the actual baseline and
candidate each use the same existing NeuralLab reference, 0.35 strength,
same Universal profile and no clipping/amplification. All six holdout files
produce **zero active 5 ms output blocks with either arm**. Native-scale
48 kHz resampled PCM RMS 0.0001348–0.0005296; actual observation CLI
max coarse-band RMS 0.0000978–0.0006678 (observer resets every 100 hops,
not a continuous-state playback equivalence). Universal default route
threshold 0.008 exceeds even these measured maxima. Thus silent output is
a measured low-level support limitation, not evidence of a missing decode or
successful nuisance rejection. No arbitrary level boost or renderer threshold
lowering. Renderer correlations are undefined (N/A) without nonzero/varying
digital output. The first run exposed tiny spurious floating-roundoff
correlations from constant log-floor values; the corrected scorer returns
N/A. The second execution uses exactly the same optimizer configuration,
training loss, predictions, gain minima and target metrics; only measurement
and output-support reporting changed. Zero haptics cannot pass.

The separate research-only prototype/n3_source_supervision.py objective
compares aligned full and leave-one-source-out **PCM** targets, normalizes
error per source (quiet source cannot be swamped by louder source), and
measures direction per supported source/time window rather than imposing
aggregate input pan. The targets and source annotations are supervision
only. Full/omit predictions must share the model and timeline but use fresh
equivalent state. The nonlinear actual renderer's marginal difference is
*not* an additive recovered source. Four CPU PyTorch tests passed, including
35 real SGD updates on numerical controlled gains, quiet loss/silence,
wrong direction/timing and invalid shape/numerics. No model/production
claim. The original per-band guard remains unchanged as baseline.

Three focused texture method tests passed (constant silence correlation,
timestamp-weighted irregular sensor values, partial support/gap rejection).
Actual measured receipt: [texture_experiment_receipt.json](texture_experiment_receipt.json).
Code was executed from the 762544f exact base with isolated changes; actual
renderer binary built from 762544f in this cloud. No laptop, deployment or
production training. Retain unchanged deterministic renderer. A learned N3
spatial correction still requires independently justified aligned physical
source targets, non-silent rendering support, and actual unseen stereo
mixed-output qualification. The mono texture auxiliary model cannot supply
those missing targets. The next supervision design needs an independently
grounded actuator/target scale, not an arbitrary normalization to make
contact microphone recordings activate the renderer.

Reproduce in a private cloud data location (existing pinned torch, NumPy,
PyArrow, ffmpeg and .NET; no production installation):

    python neural/research/cluster_texture_pilot/prepare_texture_subset.py PRIVATE_DATA --fetch
    python neural/research/cluster_texture_pilot/texture_experiment.py --data PRIVATE_DATA --output PRIVATE_NEW_OUTPUT --renderer tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll --profile tests/NeuralLab/static.json --dotnet dotnet
    (cd neural/research/cluster_texture_pilot && python -m unittest -v test_texture_experiment)
    (cd neural/research/prototype && python -m unittest -v test_n3_source_supervision)
