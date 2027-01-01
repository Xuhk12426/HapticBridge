# N1 conditional source transfer: actual frozen 80-pair diagnostic

**Research mechanism evidence only; no optimizer updates, no curriculum
advancement, no fresh independent qualification.** All 80 natural aligned
two-source TRAIN cases materialized and completed in 1,350.84 s on cloud CPU.
The frozen plan used 64 distinct physical-effect sources and 16 retained
music sources, 50% old/50% new-bank speech across 62 conservative
connected family clusters (54 for FX and 16 for MX, overlapping across
roles). The three saved signed-complex checkpoints were exact
retention parent `d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9`,
historical ordinary `eb61292f5514161845c2fc8b0d725b3cb3415555074ae292c5c243dbc09d536d`,
and expanded ordinary `40d714c7c9e4e4c9a62392e4bdeedbe53771abebcb131f04d692de66c5d55f04`.
Plan SHA `039fb56f21ab63a6c298cb4c67837d2d56e2238e8e5f52d703cfeb1fb2733288`;
aggregate `fd29020a6cf65acc9042080a784a2516a36fd2badac8c7cdeae20db690fc8a97`.
Source identity, exact stems, common mastering, context and timing held
fixed across silence, isolated dialogue d, retained p, d+p, and 1/.5/.25
retained-only doses. No clamp, boost, remaster or changed provider.
Actual full residual rendered separately from diagnostic incremental
waveform; subtracting nonlinear renderer outputs is not a valid
substitute. All full/isolated renderer evaluations valid. The fixed
analytic identity/zero/half/clean controls use the actual renderer.

| Actual signed retained-source projection (family macro) | Parent | Old ordinary | Expanded ordinary |
|---|---:|---:|---:|
| FX full unconditional R(p)-R(0) |.7826|.6938|.6629|
| FX full conditional R(d+p)-R(d) |.7825|.6645|.6320|
| FX quarter unconditional |.6796|.6735|.6590|
| FX quarter conditional |.6669|.6188|.6048|
| MX full unconditional |.8166|.6373|.6248|
| MX full conditional |.7797|.6107|.5976|

Independent paired cluster results: new minus parent FX unconditional
−.11968 [−.15956,−.07939], conditional −.15043 [−.18629,−.11537],
additional overlap penalty −.03075 [−.05182,−.01340]; new minus old
unconditional −.0309 [−.0432,−.0195], conditional −.0325
[−.0447,−.0214], extra penalty −.0016 [−.0052,+.0017].
At quarter FX dose unconditional new−parent −.0206 (interval crosses
zero), conditional −.0621 [−.0977,−.0271], additional conditional
penalty −.0414 [−.0649,−.0213]. Retained music broad unconditional
shrink also evident. This demonstrates ordinary data expansion
primarily worsened broad retained-role shrink, with distinct conditional
weak-effect loss relative to parent. It does not prove a unique model
mechanism.

| Actual unchanged digital renderer | Parent | Old ordinary | Expanded ordinary |
|---|---:|---:|---:|
| FX full mixture strict/2922 |1547|365|395|
| FX full mixture quiet/1084 |346|105|78|
| FX full isolated strict/2922 |1935|261|301|
| FX full isolated quiet/1084 |504|45|36|
| FX quarter mixture strict/1600 |767|57|68|
| FX quarter mixture quiet/1032 |326|39|26|
| MX full mixture strict/532 |289|35|13|
| MX full mixture quiet/111 |26|4|1|
| MX quarter mixture strict/373 |123|38|27|

FX speech unconditional normalized residual energy .305→.218→.206,
conditional .571→.380→.332. Pooled interaction energy relative to p
decreases .0282→.0119→.0101 at full dose, but median-row interaction
.0196→.0216→.0216 does not improve. Extreme full-relative errors
are dominated by near-silent p denominator; not primary evidence.
Reduced overall interaction or improved acoustic suppression is
insufficient if physical/music transfers shrink and actual quiet
renderer recall regresses.

## Next prospective corrective learning hypothesis

The independent review supports one bounded source-transfer mechanism
experiment, not promotion past failed isolated-stage gates: same
retention Adam920 parent, same broad fixed-source aligned pairs and
isolated d/p replay, exact reconstruction/intermediate objectives,
actual renderer evaluation, compare ordinary matched training to a
single additional scale-sensitive conditional residual supervision
R(d+p)-R(d)≈p, while isolated R(p)≈p and R(d)≈0 and full R(d+p)≈p
remain directly supervised. The latter terms are essential so generic
interaction minimization cannot achieve apparent success through silence.
Use no global boost, per-step monotonic gating, mono collapse or
unqualified fresh test. Existing strict gate unchanged. One
prospective broad training roster excluded all 80 diagnostic exact
source IDs, and contains 240 potential distinct speech and retained
draws, 46 DX and 200 retained conservative groups, 4:1 FX/MX,
50/50 old/new DX. Initial 200 successful updates per arm with exact
fixed attempt sequence; calibration on training-only predeclared
inputs, no model-output-selected source. No automatic extension
without observed joint benefit. New mechanism result must establish
joint retention, quiet recall and nuisance benefit on frozen designated
dev and then fresh independent confirmation before gate progression.

### Actual prospective prefit calibration, 14:01 Pacific

Final frozen learning plan `94e88f822fef1c77bddd042720498f700bbeadded15b40744320420333410839`,
12 predeclared calibration cases (8 FX/4 MX, balanced old/new dialogue
within role), all valid. Exact signed residual-transfer helper
`e838e48f4c201cd1f9c10aa48ee8687c1b753e5c961b96ee012e6f42234ee528`.
The base spectral/WOLA/PCM20 forward and all parameter gradients
match existing isolated/mixture arithmetic exactly for all three
aligned inputs (max absolute difference zero). Direct conditional
term uses mean signed waveform error divided by
max(clean-p power, .01×sum clean d and p powers, 10^-7):
finite 20-dB relative weight cap and existing absolute −70 dBFS
activity floor, not a gain/normalization applied to the sound. Both
residual branches receive finite nonzero gradients. Identity loss0,
suppress-all and 5ms delay controls nonzero. No optimizer update.

Actual fixed coefficient .24372989425005892, derived once on training
gradients. Scaled median auxiliary/base norm ratios FX .0620,
MX .25, old DX .02859, new DX .19237, overall .09657; maximum
individual ratio .53773. Actual input overlap 837 5ms blocks, quiet
retained overlap 582; one floor-active extreme low p case and one
additional case without absolute active overlap retained and disclosed.
Actual clean renderer: 227 active,24 quiet,22 onset,31 directional
blocks; 8 positive cases, 5 quiet-supported, four silent references.
This is adequate gradient engineering evidence, not a renderer
performance qualification. Independent actual receipt verification
passed. No further calibration/weight sweep. Calibration SHA
`49885741e2c0f1ce47d682d1f4a25dedd535f9725098042fa7f20e7e83a67368`.
