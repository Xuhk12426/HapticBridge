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
