# Actual matched causal context test

The formerly tested six-dilation head had 131-frame receptive field, but
its isolated training only provided 121 feature frames from reset; no
frame had full history. This confounds interpreting the earlier no-overall-
benefit result. The present research diagnostic uses the existing width48
causal frequency U-Net, one 5184-parameter gated depthwise residual after
the short temporal block, identical inherited state and initialization,
dilation1 versus16. This tests wider tap spacing (t-16,t-32 vs t-1,t-2),
not any unbounded temporal context or full six-dilation architecture.

Actual genuine history extended from100ms to220ms by5760 samples (common
multiple of the 128-sample STFT and 240-sample actual renderer hop).
Reconstruct previous attenuation-only gains, exact unchanged scored200ms
sample bytes and STFT phase. Source-only rejection of 4 of32 old mixed
windows lacked genuine prefix, all8 family pairs retained. Identical96-update
plan per arm, same role replay, balanced family draws. Old Adam state
preserved at912 while new branch Adam begins at0; final shared1008, new96.
Independent full history and both milestone bytes verified, all18 model
tensors changed, zero clipped gradients. Initial inherited complete WOLA
bit-exact and streaming max8.94e-8; real first-step gate grads positive and
all branch tensors positive by second discarded-clone update. Final stream
chunks128/240/701 and exact future-prefix0; bounded 511-sample lookahead
(10.65ms at48k). Research CPU throughput is not a product deadline claim.

Actual train FX error at0/-6 dB mean parent .4155/.8646→d1 .3357/.6335,
d16 .3342/.6321. Both meet 3dB vs both trivial on 14/14 balanced, 3/14 at
−6. Actual reference renderer and optimizer-unseen reserve4 source pairs,
16 mixed cases, 16 same native isolated cases from frozen source geometry;
all candidate PCM valid, no model-guided selection. Prior candidate files
were decoded for source integrity but never used in training optimization.

| Physical digital gate | V2 input | Parent912 | Dilation1 | Dilation16 |
|---|---:|---:|---:|---:|
| Train strict |39/712|76/712|136/712|138/712|
| Train quiet |not qualification|23/195|29/195|31/195|
| Reserve strict |48/418|43/418|48/418|47/418|
| Reserve quiet |unchanged reference gate|21/117|15/117|14/117|
| Reserve onsets |actual baseline separately|9/31|10/31|10/31|
| Native isolated strict |221/221|12/221|37/221|36/221|
| Native isolated nuisance positive |not a retention metric|226/320|246/320|248/320|

Native isolated nuisance suppression12.66 dB→12.19/11.11, below original
15 dB threshold; reserve quiet regression substantial. Neither branch
qualifies and no wider-spacing advantage. No representative learning or
physical controller output qualification. Do not widen or rerun context
without new causal evidence; next actual privileged renderer-observation
objective tests whether the signed mask can better preserve actual
frequency/time envelope, after validated production analyzer parity.
No production model or release.

Private checkpoint bundle SHA1d6fe88e7b645783f94cc4ee3f6305dee40a7352b6cab713620b0306629648d5;
actual numeric renderer bundle SHA626325bb4bc50cd2722e44b29a7f082b9b5b29294d92892c28ccd6023cf659cb.

## Actual sequential one-thread stream service benchmark

Five measured epochs on the same verified real train source after one
warm-up, independent processes, 435 actual input pushes and 430 complete
renderer exchanges each; incomplete final 160 samples each epoch excluded
only from complete renderer IPC counts (neural stream conservation checked).
No invalid PCM. Parent/d1/d16 model push p50 2.67/2.99/4.50ms,
p95 5.79/6.50/10.85ms, p99 9.55/10.98/38.15ms; over5ms
34/43/172 of435. Renderer reference IPC p95 1.06/1.11/1.10ms.
Algorithmic WOLA lookahead 511 samples/10.65ms is separate. Actual process
peak RSS approximately365/367/367MiB after benchmarking (includes
runtime, checkpoint loading, source decode; not model-only allocation).
These are offline one-thread service measurements, not a paced
deadline or physical end-to-end guarantee. Dilation16 shows no quality
benefit and worse measured service; no promotion or latency threshold
change. See N1_CONTEXT_STREAM_RECEIPT.json.
