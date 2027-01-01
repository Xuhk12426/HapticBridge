# Actual matched learned bounded signed-range comparison

Actual train-only analytic prior source-derived q99 correction range
2.7870792758924776 allowed 95.26% strict /94.84% quiet oracle retention
(all PCM legal), while legacy .353553 box allowed only54.36%/54.93%.
q97.5 micro passes but family-macro quiet89.99%, hence q99 chosen once
prospectively for conservative cluster-aware margin. This is a research
design choice, not a revised original product threshold. No unbounded
runtime mask or gain amplification.

Exact diverse912 short-context width48 parent; both arms add same
196-parameter, four-output 1x1 decoder correction, zero initialized; q99
and legacy differ in range and intrinsic saturation/conditioning. Extra
argument scaled by old/new radius, so initial step size approximately
matched rather than multiplying inherited correction. Actual preflight
initial complex mask and WOLA output bit-identical, independent shared
gradients14/14 bit-identical, nonzero four branch row gradients. Initial
discarded-clone maximum mask delta .13403/.13340. Real correction initial
gradient wider .522/.536 vs legacy .140/.136; don't attribute all learning
differences to bound alone. Original DC/tied Nyquist, causal state, exact
96 same source schedule (48 isolated,48 mixed), existing true-stem
clean-mean spectral/WOLA and PCM rail loss preserved. Shared Adam1008
and new branch96, exact named history and checkpoint verification,
196/196 added parameters changed, all four row grads nonzero each step,
zero gradient clips. All 64 actual candidate cases per model PCM valid;
no injected audio gain, no test access.

Fresh supplemental four ESC-10 FX and four previously unused LibriSpeech
reader/project/book sources, official raw bytes and source family
integrity verified. Exact source selection before acquisition, protocol
b1dc71f7637d23e791e3faa7ffc93cd0167239ed91f9c5327b6b8c1bf49f8cb1
before training. Full official DnR 16,320 FX and331 Libri reader IDs
checked, no match. Raw/decoded duplicates and historical normalized
family aliases checked. Both final candidates frozen before any new
waveform decode, no replacements. Actual16 mixed cases (four independent
pair families, not16 independent trials) and16 native isolated cases,
all64 actual clean renderer oracles. One loud family dominates pooled
digital energy (~97.99%), hence report family macro and all-case counts.

| Actual renderer | Parent912 | Legacy1008 | Expanded1008 |
|---|---:|---:|---:|
| Train strict |85/802|107/802|90/802|
| Train quiet |19/213|25/213|22/213|
| Fresh strict |49/434|33/434|36/434|
| Fresh quiet |19/137|9/137|11/137|
| Fresh onset |13/22|8/22|10/22|
| Fresh native isolated strict |65/184|81/184|66/184|
| Fresh dialogue-only attenuation |14.74dB|14.38dB|13.12dB|

Actual learned wider range was **never exercised**, zero outside-legacy
bins across1,875,072 train mask bins at initial/48/96, and zero outside
on fresh actual all cases. Max final required correction .22604 widened
vs .19428 legacy. Both improved pooled true fixed acoustic errors but
fresh quiet and physical output regress. Final batch/chunk parity
(128/240/701 samples) max1.2e-7, exact future-prefix0, bounded lookup511
samples, no final paced latency or physical hardware claim.

**NO-GO learned fidelity.** The privileged representational result is
valid, but the current objective does not learn to use the wider region.
Do not widen again or select either as production. The next distinct
diagnostic tests true repeated fixed-set learnability and direct reachable
complex mask supervision weighted by true clean source power rather than
mixture power alone, calibrated using actual train-only gradients.
Preserve isolated replay, waveform/PCM, source-family/exposure separation
and original acceptance thresholds. No representative DnR qualification,
production training, activation or release.
