# Trained analysis-window comparison

The [receipt](WINDOW_QUALITY_RECEIPT.json) compares the signed 171,120-parameter
width-48 cascade at 512/128, 1024/256 and 2048/512. Each arm used the same 12
training crops, nine held-out crops, seed, optimizer and 100 updates. The
512-sample arm matches the 400-update capacity run through step 100.

At step 100, training retention was .925, 1.0 and .95 for the three windows.
Held-out retention was .867, .667 and .5. Held-out waveform error was .191,
.296 and .245. Dialogue leakage was .354, .464 and .477. All windows failed
the .20 isolated dialogue-leak criterion. The longer windows did not improve
held-out quality in this experiment.

The receipt includes measured whole-batch WOLA inference time, normalized by
the aggregate duration of all 12 crops. This is offline batched throughput on
the shared CPU. It does not predict stateful single-stream or renderer
deadlines. The measured aggregate costs were about 186, 225 and 223 ms per
second of audio for 512, 1024 and 2048 frames. Training arm duration was 262,
280 and 287 seconds. The measurement shows larger windows costing more on this
CPU without solving held-out leakage.

Reproduce from the repository root.

```bash
export PYTHONPATH=/tmp/hbdeps OMP_NUM_THREADS=1
python neural/research/prototype/window_quality.py /tmp/panel /tmp/panel/panel.json /tmp/window-quality.json --steps 100
```
