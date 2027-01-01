# Newly acquired synchronized measured N3 source

## Actual source and acquisition
Chen, Z., He, S., Badoux, A., Rickenmann, D. (2025), *Acoustic Data from the
PMA Bedload Monitoring System*, [EnviDat DOI 10.16904/envidat.711](https://doi.org/10.16904/envidat.711),
CC BY 4.0, [associated experiment](https://esurf.copernicus.org/articles/13/1181/2025/esurf-13-1181-2025.html).
The official CKAN resource advertised 999,512 bytes and CC BY 4.0. Actual
ZIP retrieved twice, identical SHA-256
17934316316ab7c0966ff460d9fb945efc64d8116c793425e9c56fa889ebd29b;
MD5 242884828e14221d84a355564af90e65 equals server ETag; CRC and both archive
members verified. CSV Time s, Mic01 Pa, Acc-Vert g, exact 220,001 finite rows
time0 through22s at 10kHz, 24-bit common hardware sampling as documented by
authors. Source pressure peak9.646029Pa, acceleration peak4.28785g. This is
actual paired nonmusic mechanical impact measurements, not an authored
game effect or human controller target. The authors' microphone sensitivity
11.2mV/Pa and acceleration sensitivity50mV/g do not imply the original
recording's ADC range or actuator playback gain. All repeats use the same
apparatus/impact family; no independent source-family generalization.

## Actual renderer preflight
Frozen explicit engineering voltage references 1V and10V divide actual
microphone sensor voltage (pressure×.0112V/Pa), same factor for the entire
22s trace; neither chosen after observing results. No event normalization,
clamping, shifting, or arbitrary product gain. Double mono copy; not stereo
evidence. FFmpeg7.1.6 resamples10→48kHz with fixed impulse peak at the exact
expected sample; offline resampling result is not deployment latency.
Common hardware sample time does not erase physical propagation/response
delay. Using the actual existing continuous Universal renderer and
NeuralN3Lab observer/render, strength.35, both reference scales produced
legal PCM and bit-identical observe→render output.

| Diagnostic | 1V reference | 10V sensitivity control |
|---|---:|---:|
| Input peak FS | .110804 | .0110804 |
| Active 5ms digital hops /4400 | 173 | 76 |
| Active paired acceleration+digital 50ms shape windows /60 descriptive acceleration-active | 31 | 15 |
| Acceleration-active missing digital shape | 29 | 45 |
| Digital-only relative to descriptive acceleration activity | 0 | 0 |
| Conditional relative 20–400Hz spectral shape L1 (range0–2) | 1.67337 | 1.57879 |

The descriptive acceleration-active threshold .033031g uses initial .5s
noise median/MAD; it is not a physical acceptance criterion. All60 have
20–400Hz acceleration support, and conditional spectral errors exclude
missing outputs, explicitly counted. The mismatch is grounds for a
descriptor/renderer feasibility investigation, not proof that pressure and
acceleration should have the same actuator spectrum or a reason to force
gain. No training took place for this preflight.

## Independent complementary candidate
Sehri and Dumond, [UOttawa bearing data v4](https://data.mendeley.com/datasets/y2px5tg92h/4),
CC BY4, [paper](https://doi.org/10.1016/j.dib.2023.109327). Actual
public UI reached individual CSV listings of four fault mechanisms. Raw
columns acceleration m/s², microphone V, speed RPM, load N, temperature,
420,000 rows at42kHz per10s, exact hardware multiplex skew not separately
established. Metadata-only preselected specimens I1/O6/B11/C16 train and
I3/O8/B13/C18 sealed, same rig (specimen-disjoint, not diverse game effects).
Official selective URL for I_1_1 returned HTTP403 in cloud command; actual
public browser download for C_16_1 timed out on both supported attempts,
then cloud URL protocol policy refused further observation. No selected
CSV bytes obtained. Do not count available data or bypass these controls.
Author GitHub contains README only, no alternate raw files. The separate
PMA acquisition is verified and unaffected. Neither data source offers
calibrated grip acceleration/direction ground truth.

Exact numeric preflight: prototype/N3_PMA_SYNCHRONIZED_PREFLIGHT_RECEIPT.json;
reproduction script: prototype/n3_pma_synchronized_preflight.py.

## Actual bounded training-prefix renderer reachability

Independent reviewer identified that ordinary mono uses actual broad Low/Body/
Presence routes with fixed carriers, and actual detail only uses fine indices
10–17; previous texture fine indices4–8 often cannot affect delivered output.
A materially distinct limited reachability test used all continuous causal
history in a prefix containing the first six chronological events. Exact
acceleration-only criterion and300ms closure yield ten events; last four
were not individually rendered/scored for this experiment. The earlier
whole-stream descriptive aggregate was exposed, so even those four would
only be repeated-event diagnostic evidence, not a blind independent family.

At both fixed voltage references, evaluate the same predeclared uniform
attenuation control, one-at-a-time Low, Body, Presence, Air, and actual
detail groups, gains.95/.90. No evidence amplification, no per-event gain or
time shifting. Actual output must retain all baseline-positive prefix hops,
per-event exact onset, RMS and peak between90–100% of baseline, no
new outside-event activity or increased non-acceleration windows. Every
50ms measured acceleration-active shape window with no digital output
is penalized L1=2 (rather than hidden). No event shape regression and a
minimum .01 macro improvement at both scales required to justify a
subsequent learning trial; this is a predeclared experiment decision rule,
not a new production gate.

| Actual training-prefix result | 1V | 10V |
|---|---:|---:|
| Baseline penalized relative shape L1, six-event macro | 1.83365 | 1.88256 |
| Baseline active 5ms hops | 98 | 44 |
| Acceleration target windows | 36 | 36 |
| Largest nominal shape improvement (Body .95 at1V) | .03890 | -.00315 |

All twelve candidate settings rejected at both voltage scales; no shared
candidate selected. Body .95 improves conditional shape at1V but fails
multiple intensity/onset/activity/individual-event criteria and degrades at
10V. Presence/Air are identity/no actual benefit; detail often loses
baseline activity. This demonstrates a scoped limitation of the current
renderer/relative target and bounded one-group intervention, not that all
N3 models are impossible. No trained enhancement, no reserved individual
event evaluations, no arbitrary amplification, no physical direction or
calibrated controller claim. The representative N3 supervision/actual
benefit gate remains NO-GO; another TCN trained to this unsupported target
would not be justified by the actual oracle.

Raw numeric evidence (no audio) SHA
994688f4c8673ca157f28d981d70a41862744cf01e7d665a99a4bdf3e61c87e8,
`prototype/N3_PMA_RENDERER_REACHABILITY_RECEIPT.json`, exact
`prototype/n3_pma_renderer_reachability.py`.

### Final distinct joint-control reachability challenge

A separate normal ChatGPT consultation recommended at most one joint output-
space feasibility test if materially distinct; independent internal reviewer
found actual Body .95 attenuation **increases** per-event RMS by3.2–5.8%
and4.4–10.3% at1/10V due nonlinear detail budget. Joint Body/detail or
current-observation gating is a distinct mechanism, not another loss sweep.

Frozen 48 global settings: 20 new jointly attenuated Low/Body/actual-detail
combinations from gains1,.95,.90, and 28 conditional policies from seven
nonempty group subsets × .95/.90 × impact-flux/other current hop. Gate uses
original unchanged broad aggregate flux >.012, a coarse actual renderer
heuristic only; no acceleration, future or event identity in policy.
All six existing train events and both voltage references, exact same
renderer and guards, no reserved individual scoring. Prior script and
group identities pinned, prior projected hashes reconstructed from exact
baseline/transform rather than claimed to be originally recorded.

Actual 48 decisions at each reference; 1V 48 new unique renders,10V 20 new
renders and28 byte-identical projection reuses (14 identity, 8 this search,
6 prior static grid). Flux gates12/2310 and0/2310 hops. All96 candidate
decisions rejected, zero at either reference met all gates. Best worst-
reference macro improvement0. Best single1V conditional Body .95 improves
.03827 macro but worst event regresses.03297 and all six RMS/one peak
guards fail. No previously preserved active or intensity gate reduced.
Independent review reproduced all96 guard decisions and dedup equivalence
from receipts. No optimizer updates, no new active model.

NO-GO further same-family PMA learning or bounded-gain search. The result
does **not** prove N3 generally impossible: it demonstrates that this
single-mechanism pressure/plate response relative target is not supported
as a useful learned haptic target by these actual tested policies. Further
work requires new calibrated/aligned independent tactile supervision and
demonstrable actual renderer reachability, not artificial amplification.
Exact raw result SHA7bbe34d5d5643f882a8b40f09e31828354bf7e4e2b93412a9c93b37eecf173c0
(private), sanitized `prototype/N3_PMA_JOINT_REACHABILITY_RECEIPT.json`.
