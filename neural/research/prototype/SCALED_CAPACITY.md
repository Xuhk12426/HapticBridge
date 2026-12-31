# Scaled subband capacity experiment

The [receipt](SCALED_CAPACITY_RECEIPT.json) records four matched 512/128
experiments. Each arm used the same 12 fixed training crops, nine separate
validation crops, deterministic controlled-stereo mixing, seed, optimizer and
400 updates. Width 16 has 20,960 parameters with the current constrained mask
and 21,232 with signed real and imaginary corrections. Width 48 has 170,336
and 171,120 parameters respectively. The wider candidate is about 8.1 times
the baseline model size.

All four models fit their fixed training crops at step 400. Training retention
was 1.0 and waveform error ranged from .009 to .015. The held-out results
remained materially worse. The current width-16 arm reached .633 retention,
.260 waveform error and .394 dialogue leakage. The signed width-16 arm reached
.800 retention and .165 waveform error, with .361 dialogue leakage. At width
48, the constrained arm reached .633 retention, .255 waveform error and .367
dialogue leakage. The signed arm reached .733 retention, .184 waveform error
and .378 dialogue leakage. Each failed the isolated dialogue-leak criterion
of .20. No arm passed a progression gate.

Measured full training times were 371 seconds for constrained width 16, 420
seconds for signed width 16, 874 seconds for constrained width 48 and 971
seconds for signed width 48 on this shared CPU environment. The larger model
improved training fit and some held-out metrics, but did not resolve held-out
dialogue leakage. This evidence separates the earlier undersized 120-update
pilot from a 400-update fixed-set fit. It does not establish architectural
infeasibility or adequate generalization.

The validation panel contains only nine isolated crops. Its two procedural
music examples reuse the same source, and it does not measure renderer tactile
retention or paired nuisance rejection. DnR remains required for representative
qualification. These preliminary crops cannot establish that qualification.

Reproduce from the repository root with the original local panel and the CPU
environment used for the experiment.

```bash
export PYTHONPATH=/tmp/hbdeps OMP_NUM_THREADS=1
python neural/research/prototype/scaled_capacity.py /tmp/panel /tmp/panel/panel.json /tmp/scaled-capacity.json --steps 400
```
