# Supplementary FSD50K speech expansion: first 54-source acquisition

## Result and boundaries

The first approved train-only tranche is complete. This expands actual source
availability; it is not a trained separator, a semantic role/purity guarantee,
an untouched development cohort, or the representative DnR v3 POC.

| Measure | Result |
|---|---:|
| Exact publisher original mono PCM16, 44.1 kHz WAVs | 54 / 54 |
| Exact source bytes | 8,438,438 |
| Total duration, including quarantine | 95.6261 s |
| Numerically eligible | 53 / 54 |
| Numerically eligible source duration | 87.9162 s |
| Native 10 ms support blocks | 8,767 |
| Native active blocks (RMS >= 1e-6, not speech VAD) | 8,658 |
| Native quiet blocks (-70 to -35 dBFS, among active blocks) | 3,538 |
| Eligible uploader families | 12 |
| Eligible uploader families with existing train FX recordings | 5 |
| Eligible exact prior train records | 27 |
| Eligible source licenses | 32 CC BY 3.0, 21 CC0 |
| Eligible duration min / median / max | 0.476 / 1.068 / 8.255 s |
| Eligible whole-source RMS min / median / max | -35.27 / -21.78 / -14.57 dBFS |

One exact waveform was quarantined prospectively using the unchanged numeric
QA threshold: source 174270 had 0.8447% full-scale clipping (threshold 0.5%).
It was not replaced. The 13 ambiguous-role recordings held out of the original
364-record plan remain held, including two with implausible source size.
No other change in prospective source selection was made.

Source-level direct speech evidence and license metadata were reviewed before
acquisition. All 54 exact FSD official train recordings are source-specific
retrievals pinned to the individual mirror revision and publisher size/SHA,
not a whole-dataset download. The uploader groups have prior exposure; no
part of this cohort may be called untouched evaluation. No held-out media,
protected music, separator optimizer update or active training-bank insertion
occurred. No HTTP 429 or provider failure was recorded; transient cloud
disconnections were recovered from locally verified and durable batch receipts.
The modest reviewed cap-4 benchmark improved per-record wall from roughly
13-15 seconds to 6.43 seconds (four exact records, 25.72 seconds). Subsequent
cap-4 batch network times were 20.14-31.90 seconds, with unchanged stop-on-429
behavior and no source or QA change.

## Evidence identifiers

- Frozen final plan SHA256: `792b6fbd71af6af128b3961329f2f26345668138bdbb2ed3fbe13e6f3068bf32`
- Original cap-2 acquisition wrapper SHA256: `634dfc7d88aaa0b0faf777d4227440b59a786bb237dfd1fe4e2e78e0da59ddff`
- Cap-4-only concurrency revision SHA256: `66fa17b57236a421739c417e4a2119d01b69efb4839ac5e028353e3e8b7a54c5`
- Aggregate receipt SHA256: `712ba618ca866f740b8b414121396a25f31d6c5eb86fbec6139f81b8495e5bab`
- Candidate index SHA256: `994c29ff8a8df708821719b2972fd5275187428f13a3f7a1ac9a6a591e4cad37`
- Acquisition summary SHA256: `533be5fba1b2622350a420ad2413827d4f78ae578be71b75d1c252b5557d0f8d`
- Private final exact-source/receipt archive SHA256: `d57da53b11cb399df2738bd5f1f1726ba068af6ae8f16b234c0a80af167e1052`

These are private recovery/evidence artifacts, not distributable recordings
or model weights. Their exact source metadata, original bytes, QA and twenty
immutable batch ledgers are retained outside Git.

## Next acquisition and prospective matched learning design

Remaining exact prospective queue 297 recordings, about 637 s estimated
native source duration, only six already represented uploader groups;
two dominate 257 of 297. Continue legitimate source acquisition with
individual exact publisher hash/QA and durable checkpoints. Do not
claim 297 new independent families. Prioritize less-represented groups
and longer source utterances prospectively without substituting waveform
results; independent reviewer also identified plausible additional
direct-original speech families outside the initial narrow source
screen, pending exact reviewed provenance.

A meaningful next training comparison must use matched-budget
**replacement**, not extra data only in candidate. Preserve identical
model, starting checkpoint/Adam, base objective, FX/music draws,
scene placement/gains/mastering, optimizer count, assessment schedule.
The current generator couples RNG to source geometry; merely swapping
an index row would not preserve this comparison. Candidate replace
only prospectively feasible speech windows preserving exact ordinary
control scene duration/history/tail/taper/gain/master. Require matched
family support and actual source/score active seconds, RMS/activity/
history strata without boost; candidate unsupported window uses
same original DX in both arms, record fallback. Freeze matched groups,
slots, source hashes and exposure budget before optimization. Cover
meaningful distinct source groups, multiple actual recordings/windows
and comparable effective family weights, not merely equal scene counts.
Compare unchanged native renderer family-macro physical/quiet,
nuisance suppression, timing, false output, retained music and
original acceptance criteria with recording/uploader grouped
uncertainty. If matching infeasible, call a combined data-expansion
effect, not a causal demonstration of a corpus shortcut. Prior
designated development monitoring is not fresh independent qualification;
all original representative DnR and production gates remain unchanged.

No training or experimental model decision made in this checkpoint.
