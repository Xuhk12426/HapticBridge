# Neural proof-of-concept status

**Decision: no POC GO.** The original isolated mask experiment demonstrates
fixed-set learning, but it does not demonstrate representative held-out
separation or an integrated renderer benefit. Do not advance to production or
local training, activate a learned model, or relax any original acceptance
threshold.

The original [master prompt](NEURAL_MASTER_PROMPT.md), its
[correction addendum](NEURAL_MASTER_PROMPT_CORRECTIONS.md), historical
[SPEC](SPEC.md), and [final architecture](NEURAL_ARCHITECTURE.md) remain
authoritative. The present report adds measured POC status only.

The following sections record the historical Luna POC4 handoff. The updated
Dot continuation and current qualification gate appear at the end of this file;
where the old handoff says a diagnostic had not run, that is a historical
statement, not the present status.

## Architecture and experiment

The selected direction remains causal joint-stereo frequency U-Nets for N1
and N2, followed by a gated multiscale causal residual TCN for N3. N2 receives
N1's actual residual in the cascade. The deterministic renderer retains
ownership of tactile synthesis and device adaptation.

POC4 directly trained the signed complex N1/N2 heads to select isolated 0/1
source masks. The objective was class-balanced, per-example
energy-normalized complex STFT reconstruction error. It compared the ordered
frequency width-48 baseline (82,086 parameters/head) with a width-40
multiscale temporal variant (84,126 parameters/head), using 200 updates per
variant on the same panel and optimizer budget. The exact source hashes,
seeds, run commands, panel manifests, learning curves and checkpoints are
preserved in a private transfer artifact; they are not committed to the
repository. No raw audio is in that artifact.

## Results

Family-macro complex output error, train to validation:

| Variant | N1 DX | N1 FX | N1 MX | N2 FX | N2 MX |
|---|---:|---:|---:|---:|---:|
| Baseline | 0.1252 → 0.3235 | 0.0697 → 0.2104 | 0.0166 → 0.2053 | 0.0028 → 0.1104 | 0.0070 → 0.1920 |
| Multiscale | 0.1162 → 0.3918 | 0.0372 → 0.1322 | 0.0067 → 0.2073 | 0.0005 → 0.2262 | 0.0029 → 0.2711 |

The baseline validation energy-weighted bin accuracies were 0.4362 for N1
DX, 0.7187 for N1 FX, 0.7601 for N1 MX, 0.8622 for N2 FX and 0.7596 for N2
MX. The multiscale values were 0.4317, 0.8712, 0.7643, 0.7667 and 0.6591.
The multiscale arm improves N1 FX but worsens N1 DX/MX and both N2 groups.
The apparently lower pooled N1 validation error is not a family-balanced
architecture win.

The training panel had 12 train DX families, 12 train FX families, six
validation families for each and one MX family per split. An independent
standard-library audit checked all 41 panel file hashes and found no family
or source-hash overlap among train, validation and exploratory test rows. The
exploratory test rows are not the official DnR v3 test partition. Validation
diversity, particularly for music, remains too small to support generalization
claims.

The two full runs took 675.4 seconds (baseline) and 1,273.9 seconds
(multiscale), including scheduled evaluation and checkpoint I/O. The Cloud
guest exposes three CPU slots with a two-CPU cgroup quota. A sequential
training-step sweep found one intra-op thread, one inter-op thread and
class-balanced microbatch-2 gradient accumulation fastest at 0.3387 paired
updates/s for baseline and 0.2832/s for multiscale. This CPU training result
does not establish streaming or renderer latency.

## Gates not demonstrated at original Luna handoff

- No independently representative official DnR v3 qualification.
- No integrated mixed-scene N1→N2 separation score or frozen official
  validation/test result.
- No renderer-backed tactile retention, nuisance rejection, timing, spatial
  or physical output acceptance.
- No trained N3 quality result or independent physical-effect supervision.
- No compiled inference, deterministic deadline replay or deployment latency
  qualification.
- No independent reviewer signoff on the final POC4 comparison. The separate
  split parser is not reviewer signoff.

## Historical next experiment plan

Follow the ordered plan in [NEURAL_CLOUD_HANDOFF.md](NEURAL_CLOUD_HANDOFF.md):
verify private artifacts and authorized data access; expand eligible DnR
source-family diversity; diagnose N2 on clean residuals and actual N1
residuals; then continue gated isolated recognition and comparable-volume
separation, followed by actual cascade and renderer scoring. Continue N3 and
streaming investigations independently under the same frozen acceptance
rules. Do not increase parameter counts or optimizer budgets without measured
evidence. Work is paused for Dot Cloud; this POC is not complete.

## Current cloud evidence: 2027-01-01

The ordered maintainer-approved research scope remains independent causal joint-stereo
frequency U-Nets N1 and N2, followed by the gated multiscale causal residual TCN N3
and the actual deterministic spatial renderer. These are bounded CPU research
experiments, not production training. No product code selects or activates a new
model. Older paused/untested entries above are historical.

| Requirement / result | Measured evidence | Current qualification |
|---|---|---|
| Actual optimizer, causal training/inference, checkpoint transfer | Restored exact Luna source/checkpoint hashes and original model/Adam; actual completed matched 200-update models, later bounded forks, exact state continuity, real gradient updates, fresh source tests, streaming/prefix/compiled parity and real renderer diagnostics. | Scoped engineering passes; model quality not qualified. |
| Isolated recognition and natural physical rails | Actual ordinary720 scoped 86/151 strict vs prior 13/151, legal PCM, real nuisance suppression. Other forks over-suppress physical quiet effects or introduce output errors. | Isolated learning established; physical-retention requirement not met. |
| N1 mixed and held-out transfer | True overlapping stem training and clean-energy normalization measured on actual source families. Signed q99 mask privileged 764/802 strict and 202/213 quiet (capacity only); matched learned widened branch fresh 36/434 strict, 11/137 quiet. Best same fixed teacher arm 37/198, 3/37 quiet; improved true FX error .5513→.3085. | NO-GO; no trained N1 meets independent mixed/quiet gate. |
| N1 renderer-targeted quiet loss | Both matched privileged q99 arms reached 194/198 strict, 33/37 quiet, 13/13 onset, legal PCM. Quiet 89.19% below90; continuous objective improvement yielded no extra digital retention. Not globally optimized. | Scoped representation evidence only; no justification for another learned loss based on this experiment. |
| N2 clean and actual N1 residual | Original cascade assessed separately with exact clean music privilege and actual N1 estimated residual; no substitution. New fixed N2 reached21.52dB music attenuation but lost native quiet9/9→0/9; source-specific expanded mask oracle321/328 strict,96/99 quiet. Fresh trained N2 expanded7/389 strict and3/127 quiet, music attenuation7.84dB. | NO-GO; independent actual-residual quality insufficient. |
| N2 quiet failure diagnosis | Exact real renderer: full hop23 Low direct-weighted energy .00815829→.00775866 crosses existing .008 route. Same class/direction. Smaller interpolated steps sometimes preserve all nine native anchor blocks. Actual constrained Adam tested separately. | Root cause scoped, no quality/production claim. |
| Network 3 | Actual TCN 64-step learned independent measured relative texture proxy L1 .274 vs fixed .351 and identity .535; active digital reference116/116 strict,83/83 direction unchanged, but physical-contact source captures produce zero digital output and no measured enhancement reaches current provider. | Scoped learnability, no active paired enhancement or independent calibration GO. |
| Runtime and renderer | Actual joint-stereo causal engine and renderer tests, measured one-thread context service p95 5.79/6.50/10.85 ms parent/d1/d16; fixed lookahead511 samples (~10.65ms at48k), separate from execution latency. Existing controller path retained. | Scoped cloud parity/runtime evidence; no real controller physical validation or full deployed deadline GO. |
| Official DnR representative data | Two old full training scenes, correlated/shared speaker and family; one previously exposed official validation scene; prior held-out scene not used in training. New verified nonmusic DnR speech crops, ESC/LibriSpeech and genuinely public-domain source audio serve supplementary diagnostics. Current official panel 105 proposed scenes/630 files and approximately2.8GB compressed, not a validated sample floor. | NO-GO. Official full-scene primary dataset plus provenance/split/quiet/stereo coverage unavailable at required scale. |
| Full POC and production readiness | No representative official family-disjoint integrated test meets original physical/quiet≥90% plus ≥15dB dialogue and music attenuation and timing/intensity/direction/enhancement. No cloud-only claim of physical feel. | **NO-GO.** No production preparation or training activation authorized. |

Reference exact receipts:
[actual direct mixture](research/prototype/N1_DIRECT_MIXTURE_RESULT.md),
[moderate fixed](research/prototype/N1_MODERATE_DIVERSITY_RESULT.md),
[context](research/prototype/N1_CONTEXT_TAP_SPACING_RESULT.md),
[N1 fixed teacher](research/prototype/N1_FIXED_TEACHER96_RESULT.md),
[N1 signed learned range](research/prototype/N1_SIGNED_RANGE_LEARNED_RECEIPT.json),
[N2 signed learned range](research/prototype/N2_SIGNED_RANGE_LEARNED_RECEIPT.json),
[quiet mechanism](research/prototype/NATIVE_QUIET_MECHANISM_RESULT.md),
[N3 measured relative](research/N3_MEASURED_RELATIVE_TEXTURE_RECEIPT.json),
[dataset expansion](research/DATA_EXPANSION_20270101.md),
[official DnR panel](research/DNR_SELECTIVE_ACQUISITION_CHECKPOINT.md).
Raw scores and exact model/optimizer states remain private; no raw proprietary
recordings, credentials or weights committed to Git.

No gate was reduced. The representative DnR and tactile supervision
restrictions are distinct from unsuccessful limited-panel learning; acquisition
success would enable scientifically meaningful next experiments, not guarantee
that model quality is solved.

### Independent acquisition counterexample check (2027-01-01)

A fresh independent reviewer joined the official Library of Congress Citizen DJ
[creator-dedicated FMA inventory](https://raw.githubusercontent.com/LibraryOfCongress/citizen-dj/master/_data/loc-fma.json)
(132 exact FMA track IDs) to the pinned official DnR v3 music metadata. 34 exact
track identities intersected; all 34 were already labeled CC0. No new complete
official scene or BY/BY-SA exception was demonstrated. All six nominal CC0
official validation scenes use Monplaisir, alias-linked to the sole nominal CC0
test artist Komiku; they cannot independently establish nuisance-family
generalization. This is a real additional metadata cross-check, not a new
copyright inference or a blanket commercialization prohibition.

The frozen partial-acquisition receipt records 26 previously verified official
files (18 speech, 8 FX, 88,911,903 bytes, zero complete frozen-panel scenes):
604 additional official files would be needed if that exact private cache is
recovered and verified. The 105-scene target is provisional; actual family
independence and quiet overlap determine the gate. The two recovered complete
train scenes are outside that frozen panel and cannot be counted as its
held-out qualification. Rights and availability of user-provided authorized
official recordings remain a material dependency; the project must not fetch
external protected music or pretend isolated nonmusic stems constitute whole
official scenes.

### Actual quiet-preserving Adam follow-up

All eight exact train-only N2 trial draws × seven real Adam LR candidates were
evaluated, 56 rejected, 0 retained, confirmed independently against original
Adam200 state. Final original guard panel unchanged 12/165 strict, 5/49 quiet,
4/15 onsets. Two further discarded actual branch-only updates protected native
anchor9/9 and shared Adam but both lost isolated physical11 strict (5→4),
one increased isolated inactive excess20%; neither improved quiet. No more
same-panel optimizer retry justified without new data or a materially distinct
measured mechanism. See [actual renderer quiet mechanism and constrained probes](research/prototype/NATIVE_QUIET_MECHANISM_RESULT.md).

### Network 3 newly acquired aligned physical measurements

The prior texture-contact records were not the end of acquisition. Independently
sourced CC BY 4.0 official synchronized PMA raw pressure/vertical acceleration
data were obtained, decoded and verified (22s common 10kHz time grid, exact
publisher size/ETag/two retrieval hashes, single ten-impact mechanism). Actual
existing renderer active on 173 or 76 hops depending two predeclared voltage
reference conventions, versus 31/60 or 15/60 measured acceleration-active
50ms windows, identity parity exact. This improves timing and target evidence,
but original ADC scale and calibrated controller response are unknown. No
learned advantage established yet. Complementary UOttawa bearing metadata
and individual raw files identified, but explicit direct 403, browser download
timeouts and URL policy denial prevented actual retrieval. Not a reason to
ignore PMA. See [new synchronized source and measured preflight](research/N3_SYNCHRONIZED_PMA_SOURCE.md).

The actual synchronized PMA six-event train-prefix reachability oracle
tested 12 fixed conservative settings at each of both locked voltage
references through the actual renderer. All rejected: best nominal
shape improvement .03890 at1V (Body .95) worsened 10V (.00315 L1 increase)
and failed tactile preservation criteria. These data establish real
aligned/acquired physical signal and real active rendering, not a
credible learned enhancement target. Four reserved individual events
not scored; no new optimizer updates.

The additional independent normal ChatGPT consultation advised stopping
further same-panel training and challenging whether coordinated output
changes might be reachable rather than merely one-band changes. Internal
review confirmed a specific nonlinear actual renderer mechanism (Body
attenuation can unlock greater detail amplitude). Final 48 common
static/current-hop flux joint policies on both fixed references, 68 new
actual renders plus28 exact projection reuses, all96 decisions rejected;
best cross-reference improvement zero. This is evidence against the
tested PMA supervision/policy family, not proof that N3 is infeasible.
No further same-family learning or optimizer search is justified at this
checkpoint; representative calibrated independent supervision is needed.

### Exact DnR manifest resumption repaired

A fresh official pinned HF API snapshot had changed raw envelope digest;
the old selector failed before reading any recordings. Corrected by binding
to the exact original full serialized candidate SHA3205cc1a… as well as
official repo/revision, exact Netflix/source metadata and unique selected
paths/sizes/LFS SHA values. Actual fresh snapshot reproduced the original
105-scene/630-file/2,798,710,864-byte plan exactly; independent audit compared
all630 publisher file hashes and sizes. Actual plan-only works and tampered
selected hash fails closed. No gate relaxed. The original rights-evidence
review hash stays valid. Exact
[checksum checklist](research/DNR_105_OFFICIAL_FILES.csv) and
[resumption guide](research/DNR_SELECTIVE_ACQUISITION_CHECKPOINT.md)
are ready for independently authorized user-supplied official recordings.

The actual previously approved partial source cache was also fully restored:
26 exact verified official nonmusic files, 88,911,903 bytes across 24 partial
scenes; six train, six validation, fourteen sealed test. Independent hash-
only review and the existing actual status command agree. The current
frozen-panel balance is **604 files / 2,709,798,961 bytes missing, 0/105 complete**.
Private train and sealed validation/test artifacts are separate to prevent
accidental reuse. No waveform inspection or optimizer update in this
recovery. This is the remaining material DnR authorization/data dependency,
not missing metadata or inability to resume infrastructure.

### Data-driven continuation: actual source and N3 checkpoints (2027-01-01)

The revised maintainer execution order is in progress. The existing
architectural, representative DnR and production gates are unchanged.
An actual 7.605h first training bank was frozen and used in new ordinary
Adam isolated training on the existing signed causal stereo U-Net heads.
Training population is not equivalent to the recordings already seen at
each update, and optimizer loss is not generalization. Independent
actual renderer baseline and subsequent fixed checkpoints measure
physical/quiet retention, dialogue/music suppression and timing.
Additional source-bank acquisition is ongoing separately; no change to
the original first development panel or frozen official mixture gate.

See [actual expansion census](research/prototype/EXPANDED_PHASE1_FIRST_CENSUS.json),
[expanded physical bank receipt](research/prototype/expanded_data/effects/EFFECTS_EXPANSION_RECEIPT.json),
and [speech sources](research/prototype/expanded_data/speech/SPEECH_BANK_RECEIPT.md).
N3 expanded to legitimate distinct paired physical sources rather than
repeated PMA experiments: calibrated ZeMA data, printer vibration/audio
and OFFIS authored material signals. Actual 96 optimizer updates improved
relative proxy on two held-out material families, but resulted in
**identical rendered output across all 17 comparisons**. A separate
actual renderer route Jacobian found one modest safe ceramic result
and no safe cross-source target. This is not N3 enhancement proof.
See [reproducible N3 scope and full receipts](research/prototype/n3_cross_source/RESEARCH_SUMMARY.md).
Continue investigating independent device-relevant supervision, not
same-panel proxy tuning or removing the existing renderer thresholds.

### Phase 1 learning at N1 additional update 200

The original signed head and Adam state continued, not retrained from
scratch. 200 successful additional updates, 200 actual speech and 200
effect sample draws, 50 music replay examples. The first two roles
each reached 200 distinct index records and sampling groups; speech
56 conservative leakage components, effect 200. Actual unique interval
union per index record: speech185.20s, effects161.74s, music43.71s.
This is *actual exposure*, not the entire bank duration. Independent
development plan held fixed: 106 effect, 58 speech, 22 intermediate
music examples; 53 effect groups, 8 conservative speech groups, 11
music groups; no source-generation failures or invalid PCM.

| Actual renderer observation | Parent | Additional 200 |
|---|---:|---:|
| Strict physical block retention | 501/2713 (18.47%) | 1602/2713 (59.05%) |
| Quiet effect recall | 53/1196 (4.43%) | 522/1196 (43.65%) |
| Strict family macro | 9.79% | 43.78% |
| Quiet family macro | 4.66% | 36.15% |
| Onset recall | 161/271 (59.41%) | 204/271 (75.28%) |
| Dialogue suppression pooled | 1.885 dB | 0.246 dB |
| Dialogue suppression positive family median | 12.128 dB | 6.247 dB |
| Dialogue unwanted output blocks | 1529 | 1880 |
| Unsupported physical active blocks | 32 | 27 |

Actual effect learning is materially better, but it does not meet the
90% physical/quiet and 15dB nuisance acceptance gates. Speech rejection
regressed; meaningful effect retention cannot substitute for both-role
acceptance. Direction not established on center-only isolated effect
panel. Continue the valid ordinary learning experiment to matched
planned evaluations; independently diagnose source/exposure and digital
activation errors before adopting a new objective. No phase promotion.
Exact evaluated checkpoint
d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9,
sanitized receipt [here](research/prototype/EXPANDED_PHASE1_N1_EVAL200.json).

A further train-only additive bank passed exact five-index closure and
original-recording identity checks, keeping all first development rows
and census unchanged: 954 effect rows (2.13h; 500 actual acquired
FSD/DnR distinct train uploader groups plus legacy/Meta variant
groups), 1685 speech rows (3.10h; 313 sampling groups, 85 conservative
components), and 69 music records (3.90h; 20 known contributor
components). Actual total 9.124h. Historical 2-channel transfers are not
native stereo evidence. New VCTK independent ordinary speech panel
has 108 real recordings/36 speakers/35 connected groups, 34 positive
baseline groups; no candidate scores or training use. Keep second
corpus independent rather than retune repeatedly on it.

### Phase 1 independent N2 learning at additional update 200

N2 was evaluated with legitimate isolated music/effects inputs, so no
N1 suppression or residual artifact explains this result. Exact
original200 N2 model/Adam state plus 200 ordinary additional updates;
200 effect draws covering 200 index records/sampling components and
200 music draws covering 33 distinct index records/12 contributor
components. Unique index-record interval unions 161.74s effects and
167.30s music; not total available source duration. Exact same
existing development effects panel as N1, separate nuisance music
panel of 22 cases/11 conservative components.

| Actual renderer observation | Parent | Additional 200 |
|---|---:|---:|
| Strict physical retention | 1089/2713 (40.14%) | 57/2713 (2.10%) |
| Quiet effect recall | 688/1196 (57.53%) | 53/1196 (4.43%) |
| Strict family macro | 60.19% | 10.32% |
| Quiet family macro | 68.51% | 11.84% |
| Onsets retained | 218/271 | 127/271 |
| Music pooled attenuation | 24.25dB | 39.27dB |
| Music positive family median attenuation | 0.106dB | 10.132dB |
| Music unwanted output blocks | 1301 | 887 |
| Physical unsupported active blocks | 11 | 4 |

N2 learned stronger music suppression but severely regressed physical
retention; parent also failed family-level music suppression. Both
remain NO-GO, no stage advancement. Training loss is not a substitute
for actual rendered output (waveform error FX .1136→.2014).
Retain actual checkpoints and continue the remaining matched-budget
ordinary experiment; independent source-level diagnosis and expanded
recording exposure before a justified objective correction. No
per-update monotonic veto or threshold change. Exact evaluated N2
checkpoint SHA1a3ee0c0c99964ad4f01789c24e006d2452166865f677799aa0c335670a55590,
[receipt](research/prototype/EXPANDED_PHASE1_N2_EVAL200.json).

### N1 expanded run: additional update 400

Fixed-panel learning continued with no source/index or optimizer
changes. Actual exposure across the 400 successful updates now covers
all 310 speech and 368 physical sampling groups on the first bank,
335 distinct speech index records and 375 effect records; 100 music
replay examples, 25 music index records. Unique index-record interval
union 351.24s speech, 314.98s effects, 86.49s music. This still leaves
many multi-utterance recordings unexposed. The actual fixed renderer
panel was unchanged; all output PCM valid.

Physical retention 1,289/2,713 =47.51% and quiet 351/1,196=29.35%
regressed from +200 (59.05%,43.65%) but remain above initial
18.47%,4.43%. Onset188/271=69.37%; family macro strict30.11% and
quiet25.15%. Dialogue pooled suppression1.384dB improved from +200
.246dB, but remains below original1.885; family median5.413dB,
unwanted speech blocks1805. No component acceptance. This preserves
evidence of nonmonotonic learning without imposing per-step veto.
Complete actual +600; compare all exact evaluated checkpoints on the
joint physical, quiet, temporal, nuisance and family-level measures.
Next materially changed experiment uses the evaluated selected
ancestor, exact Adam lineage and expanded mixed recording/family
exposure; no mask/capacity change justified. Exact checkpoint SHA
d62df4462e31d7646313e6c7d677ff11e77512d732e96e9fbfeff53f35b65060;
[receipt](research/prototype/EXPANDED_PHASE1_N1_EVAL400.json).

Independent music nuisance evaluation support has materially
expanded, not scored: first 11 known connected groups/10 positive
baselines; 3 second and 22 third independently attributed eligible
recordings, 23/25 additional positive, now **33/36 positive
components** with exact unchanged renderer baseline. New third bank
65m46s of actual original pre-1923 instrumental recordings.
No candidate model has seen these development outputs.
Independently sourced Commons physical extension 30 actual verified
original recordings/30 declared creator families, 18 native stereo,
744.36s. Actual clean renderer 23 active families/20 quiet-supported,
919 active/283 quiet blocks; 7 silent cases not discarded.
Additional diagnostics complement existing frozen FSD family support,
not standalone representative DnR or full gate passes.

Novel source-level QA infrastructure directly addresses N2's
measured natural level/occupancy imbalance. A tiny actual six-source
training-only smoke produced 48/48 valid original-generator windows.
Five real PCM WAV/FLAC sources yielded bit-exact parity to existing
decode path (0 maximum delta, sampled 0.130s versus4.038s decode);
guarded alternate only for supported PCM, original fallback for
unsupported or mismatching geometry. Full train-only N2 scope should
execute once valid current CPU runs finish, before symmetric
level-stratified learning if evidence justifies it. No changes to
current trainer, actual evaluation thresholds, or gain policy.

Additional synchronized motor source acquired by exact official
selective retrieval, 2 seven-channel recordings/35.88s from one
CC BY4 physical mechanism; native mic energy very low, no calibrated
controller output or activation claim. Full actual trained cascade
streaming harness built and metadata-validated; dedicated CPU
benchmark pending completion of original learning runs, not claimed
latency qualification.

### N2 complete matched +400 ordinary-learning experiment

The actual N2 process exited successfully after 400 additional
optimizer updates and all frozen evaluation replays. Training exposure:
400 physical draws across all368 original sampling groups/375 index
records, 400 music draws across 12 known connected groups/50 records.
Actual interval unions314.98s FX and326.94s music, no invalid PCM.
Last50 mean spectral/wave .19462/.19250, versus .16044/.15790 in
+201–250. The joint physical/music failure persisted; no early stop
or artificial per-case optimizer veto.

| Metric | Original | +200 | +400 |
|---|---:|---:|---:|
| Strict physical | 1089/2713 | 57/2713 | 77/2713 |
| Quiet effects | 688/1196 | 53/1196 | 58/1196 |
| Family macro strict | 60.19% | 10.32% | 6.04% |
| Family macro quiet | 68.51% | 11.84% | 6.96% |
| Onsets | 218/271 | 127/271 | 151/271 |
| Music pooled suppression | 24.25dB | 39.27dB | 21.01dB |
| Music positive-family median | .106dB | 10.13dB | 9.92dB |
| Music unwanted-positive blocks | 1301 | 887 | 882 |

All component gates remain failed aside from validity and direction
nonsupport. The +400 is not a justified learning continuation despite
some nuisance improvement; the original state preserves substantially
more useful output and pooled music suppression recovers no advantage.
Original actual evaluated baseline was preserved before updates:
all model tensors and Adam states/group parameters independently
equal to the exact original N2 Adam200 ancestor. Use that baseline
for a separate data-balanced ordinary learning research branch after
actual train-only level/occupancy census establishes shared strata and
the appropriate controls. No claim that baseline itself qualifies,
no automatic use of the latest collapsed model, no changes to
thresholds or architecture. All states remain saved.
Exact +400 SHA6029bc850926c47ce3869d788d335a336592a5cde3f575757c9ef1a75a87f1cf;
[receipt](research/prototype/EXPANDED_PHASE1_N2_EVAL400.json),
[baseline recovery check](research/prototype/N2_ORIGINAL_BASELINE_RECOVERY.json).

New synchronized motor source native-level actual baseline: all7176
aligned 5ms hops rendered zero digital output despite nonzero measured
acceleration. This source cannot establish native active-route
enhancement under the unchanged profile; its absolute mic pressure
to PCM/controller mapping is unconfirmed, so arbitrary level
amplification would not resolve the qualification problem.

### Original expanded Phase1 N1 +600 complete; new data-driven learning active

The original first-bank N1 run finished all 600 additional ordinary
Adam updates. With N2's independent 400 updates, these are 1,000 real
optimizer updates with fixed actual renderer checkpoints, not
qualifying model performance. N1 cumulative exposure: 600 DX draws,
395 distinct speech index records / all310 sampling groups; 600 FX
draws,421 records / all368 groups;150 music replay draws,28 records.
Only a small portion of original utterance audio was actually seen.
Unique index-record interval union497.31s speech,442.34s FX,129.77s
music; do not equate bank duration to actual exposure.

N1 +600 actual physical306/2713=11.28%, quiet86/1196=7.19%,
onset174/271, Pooled dialogue2.200dB, family median6.677dB,
unwanted speech1663. Compared with +200's 1,602/2,713 strict
and522/1196 quiet, physical output deteriorated substantially despite
similar acoustic relative error. All checkpoints fail the joint gate.
Independent review found no overall Pareto winner. Per preregistered
decision, select +200 as physical-retention research parent and keep
original/+400/+600 separately for diagnostic/rollback. This is not a
qualification or production selection. Exact +600
dab55eea0b25861b1671c92c2fb4dedc8c3b793319ee78e61fe7c51631c0839c;
[actual receipt](research/prototype/EXPANDED_PHASE1_N1_EVAL600.json).
The next real mixed recording/family deck N1 training launched from
exact evaluated+200/Adam920 with 9.124h bank, exact prior exposure,
same model/gain/loss and original development plan, nominal1440
additional updates contingent on measured curves and actual exposure.
Evaluation every200; no phase advance until gates. N2 measured train-
only source level and occupancy census actually launched; exact
baseline rollback state verified by separate validation-only helper
(14 model tensors/42 Adam tensors, all exact, Adam200).
No fresh independent extension candidate scores yet.

### Actual trained N1/N2 architecture-only streaming benchmark

Dedicated training processes had both completed. Actual benchmark
used both exact failed +200 states, 164,172 parameters, original
real mixed train-only stereo input 563×5ms callbacks, unchanged
renderer and bounded queues. The intended isolated timing condition
was not fully achieved: 8-worker FSD remote original acquisition
and per-file SHA/WAV verification remained concurrent; a very short
checkpoint summary overlapped setup. Therefore these are actual
**co-loaded feasibility measurements**, not CPU-isolated timing.

- Actual full-sequence/available-hop max difference7.45e-8,
  matched live5.96e-8; input consistency8.94e-8, scored causal
  prefix difference0. Exact digital pipe/file rendering parity.
- T1 compiled callback median5.161ms versus already-available T1/T2
  median4.253ms; P95 11.306ms versus10.105ms. Eager median5.416ms.
  188/563 optimized service callbacks exceeded5ms; old305/563.
  Worst optimized callback303.621ms. No 5ms deadline qualification.
- With fixed15ms playout, 560 selected callbacks; optimized0 neural
  and560 fallback, T1 one neural and559 fallback. Main capture wake
  P95 396.26ms optimized /89.93ms T1 due contention/jitter, worker
  median7.87/6.35ms respectively. Not attributable solely to
  model compute or solely to scheduling. Bounded queues and aligned
  deterministic fallback used; no stale/invalid output.
- Pytorch CPU provisional alloc profile 37.33MB positive events
  per16 optimized callbacks vs53.50MB T1; persistent tensor120,448B
  both, not allocation-free. Process peak RSS1,119,908KiB includes
  both graphs and diagnostic state, not isolated device RAM.
- Repeat once source acquisition and training CPU slot can be
  explicitly quiesced; do not silently increase playout delay or
  assert actual wireless/controller latency on cloud.

[Sanitized actual benchmark receipt](research/prototype/TRAINED_CASCADE_STREAMING_ACTUAL_RECEIPT.json).
The numerical engineering scope passes, paced latency remains NO-GO.

### Second actual data-driven learning and measured N2 source QA

N1 new mixed recording/family continuation has genuinely executed
the first 50 successful additional Adam updates (global970) from
exact selected original+200 parent. 50 previously unseen speech
recording keys, including 21 LibriSpeech utterances, compared with
only 12 LibriSpeech draws across all first200 original updates.
50 physical draws cover48 new original recording keys/48 groups;
13 music replay draws cover12 new recording keys. These are measured
successful training exposures, not a claim of improved model quality.
The original frozen independent panel remains the same and the next
actual evaluation is at mixed+200. Exact recovery checkpoint
9658bbf41c76233742bbcf8febf565f87e307b8c66804832a171d8c79b9fb76e;
[aggregate exposure](research/prototype/N1_MIXED_ACTUAL_EXPOSURE50.json).

Full actual N2 train-only source census completed, 1,023/1,023 input
intervals, representing 951 FX original recording identities/719
sampling components plus 69 music identities/20 connected
components. Generated8,184 legitimate windows (7,632 FX,552 music)
using the same variable-length geometry and role-independent gain,
zero failures. All source bytes verified (1.115GB), elapsed262.44s
with narrow fast native path and original compressed fallback.
955 direct PCM attempts,72 original calls including4 exact
first-format parity checks. No evaluation media/model read.

| Natural score per recording | Effects | Music |
|---|---:|---:|
| Native RMS median | -34.66dBFS | -25.22dBFS |
| Post-gain RMS median | -47.58dBFS | -37.94dBFS |
| Native score RMS p10 | -56.86 | -30.78 |
| Native score RMS p90 | -20.80 | -17.40 |
| Active occupancy median | .580 | .686 |

The actual imbalance is material even after broad acquisition,
not inferred solely from previous failed examples. FX has native
score windows below-45dBFS 2,187 vs only9 music; middle -35..-25
FX2,095/music216, -25..-15 FX1,507/music260. Do not remove sparse
quiet FX or amplify source audio to force common support. Revised
separate ordinary N2 research branch will use measured natural-
level/occupancy strata on half of draws where both roles have
independent support, with remaining unconditional mixed family/
recording draws retaining tails. Same gain policy, original
architecture/loss and exact original Adam200 starting state.
Preserve an ordinary mixed-deck matched-control experiment definition;
do not ascribe any improvement to balancing without that comparison.
No representative Phase3 qualification or gate change.
[Actual census](research/prototype/N2_ACTUAL_TRAIN_SOURCE_QA_CENSUS.json).

### First actual checkpoint of expanded N1 mixed-deck correction

Mixed +200/Adam1120 on 9.124h bank: 200 successful speech draws,
191 previously unused original recordings,85 LibriSpeech draws;
200 physical draws,185 new originals/176 conservative components;
50 music draws,43 original recording identities,20 known components
in use. The measured source-exposure deficiency improved, not
merely a metadata count.

| Actual renderer | Selected +200 original parent | New mixed +200 |
|---|---:|---:|
| Strict physical | 1602/2713 | 153/2713 |
| Quiet recall | 522/1196 | 64/1196 |
| Onsets | 204/271 | 155/271 |
| Dialogue pooled suppression | .246dB | 5.164dB |
| Dialogue family median | 6.247dB | 15.563dB |
| Dialogue unwanted output | 1880 blocks | 1626 blocks |
| FX waveform mean relative error | .12506 | .13503 |

Dialogue recognition/suppression did learn materially, but physical
preservation failed severely. The relatively modest acoustic FX error
increase versus strict renderer collapse strengthens the need for
physically measured renderer fidelity in the training objective.
Preserve exact mixed evaluated checkpoint
c0731413e09e2556da09df47c9a8f0bb818008705421a119ab21815c259df5c4;
[actual receipt](research/prototype/N1_MIXED_ACTUAL_EVAL200.json).
No phase advancement. Current matched valid learning continues at
least to next evaluation; assess actual broad-data results and
specific renderer/scale evidence before a justified objective
correction, not a wider model, gain boost, or threshold adjustment.
Fresh extension candidates remain unscored.

N2 actual first50 balanced rollback updates achieved 16/25 shared
FX and19/25 shared music native target strata, not forced matches.
Shared subset median native score -24.78/-22.50dBFS, difference
2.28dB, versus unrestricted subset -37.61/-23.41 difference14.21dB.
Post-gain shared -38.40/-35.93 vs unrestricted -49.85/-34.39.
Actual 47 distinct FX/37 music original keys. Same source-gain policy;
observed shared-role gain medians -12.76/-11.29dB, both no boost.
Unmatched draws retained. This proves measured level exposure
correction, not source recognition or rendered quality.
[Actual balance receipt](research/prototype/N2_BALANCED_ACTUAL_EXPOSURE50.json).
Continue valid 800-budget balanced run and first actual +200
evaluation; matched control defined but not yet executed.

All approved FSD first-pass acquisition complete: 1,468 verified
actual originals from 1,351 distinct train uploader families and 117
dev recordings/54 uploader families, zero failures. Cumulative
effects dataset 1,825 media rows /1,811 original identities /4.840h
including Meta/DnR; additional train-only 867 original recordings
2.77h over current 500+ add-on. Final actual future bank closure
11.894h across speech/music/effects; exactly unchanged original
dev/reserve census and original-recording split checks. Current
9.124h learning jobs do not change. Future category coverage
caveat: remaining large increment primarily environment, controls,
impacts, engine; rare footsteps/tools/whoosh are not broad
because the first-uploader pass exhausted eligible families in
those categories. The additional bank is optional for later
justified training, not independent qualified model exposures.
[Final actual acquisition receipt](research/prototype/expanded_data/effects/EFFECTS_EXPANSION_FULL_FIRSTPASS_RECEIPT.json),
[future bank census](research/prototype/EXPANDED_PHASE1_FULL_FUTURE_CENSUS.json).

## 2027-01-01 09:40 Pacific — maintainer POC clarification
The POC is an **incomplete methodology validation**, not a production model
qualification. Prospectively distinguish scientific stage-learning and
scaling evidence from the unchanged final 90/90/15/15 plus spatial/timing/runtime
requirements. Existing failed results are not retroactively promoted.
Independent research review, eleven-dimension current verdict and prospective
stage protocol: [POC methodology gate](NEURAL_POC_METHODOLOGY_GATE.md).
Both existing frozen-data experiments resume under their recorded protocols.

## 09:47 Pacific — actual balanced N2 evaluation
200 real ordinary Adam updates from independently proved zero-local baseline,
after exact recovery, using the same frozen dev and actual renderer. Shared
training arm native RMS medians FX −24.185/MX −22.571 dBFS (gap1.614) vs
unconditional −34.531/−23.291 (gap11.239). Shared target hits59/100 FX and68/100
MX, unmatched retained; unrestricted retained29 quiet draws/27 records.
Actual training exposure170 original FX/163 components and64 original music/20.
Despite corrected exposure, actual strict physical4/2713 and quiet0/1196
(vs baseline1089/2713 and688/1196), onsets80/271 vs218/271; pooled music15.923dB
vs24.25, family median12.749 vs.106; physical waveform relative error .239,
music .189. Paired family diagnostics physical Δ−.601 (44 groups; exploratory
95% CI −.718 to−.480), quiet Δ−.685 (40; −.803 to−.558), nuisance family median
+12.644dB (10; +6.766 to+20.051). No invalid or unavailable cases, limited
independent nuisance support. No joint methodology benefit even under clarified
POC, not just a production threshold failure. No causal claim relative to
unrun matched mixed-control. Preserve this checkpoint and current learning
curve; diagnose before another architecture or objective change.
[Actual result](research/prototype/N2_BALANCED_ACTUAL_EVAL200.json);
[paired family evidence](research/prototype/N2_BALANCED200_PAIRED_FAMILY_DIAGNOSTIC.json).

## 09:50 Pacific — N1 broad mixed-recording continuation +400
Actual frozen data/renderer, 400 additional updates / Adam1320. Strict physical
450/2713 vs153 at +200 and1602 parent; quiet184/1196 vs64 and522; onsets187/271
vs155 and204. Pooled speech7.017dB vs5.164 and.246; family median14.262 vs15.563
and6.247. Physical waveform error .112 vs.135 and.125.
New original recording keys relative to parent: 303 speech,347 effects,49 music.
Paired family estimates vs+200: physical +9.53pp (95% exploratory CI+3.79–16.20),
quiet+9.57pp (+3.27–16.94), onsets+6.22pp (+2.25–10.99), nuisance family median
−1.30dB (−13.78–+6.97, 8 positive clusters). Parent still significantly better
for physical and quiet. Second200 natural post-gain speech/FX gap remains5.08dB,
near first200's5.11, while retention recovers: increasing useful exposure is
plausible, level imbalance alone cannot explain all behavior.

Independent reviewer supports completing next +600 checkpoint rather than
reactive model/loss change or claiming unconditional 1440 success. The new
prospective methodology gate is not met; this remains same-panel learning-curve
evidence, not fresh confirmation. Original production results unchanged.
[actual checkpoint](research/prototype/N1_MIXED_ACTUAL_EVAL400.json),
[paired vs parent](research/prototype/N1_MIXED400_FROM_PARENT_PAIRED_FAMILY.json),
[paired vs +200](research/prototype/N1_MIXED400_FROM200_PAIRED_FAMILY.json).

Independent N2 actual diagnostic: 41/44 active effect families at +200 retain
zero strict blocks; all tested native and post-gain levels and occupancy strata
lose retention. Median FX waveform error .253 (a half-amplitude residual is
.25 for isolated inputs under this metric) and music median .166 (median actual
residual RMS fraction .407). Those metrics are consistent with broad attenuation
but do not prove a uniform mask or specific spectral mechanism. Physical
candidate renderer energy is9.75% of clean reference. Source stereo/corpus
confound remains: observed train160/200 music vs4/200 FX encoded stereo;
dev20/22 music vs0/106 FX. This is a possible shortcut, not proof of learned
stereo dependence. Do not infer that level matching alone solves role
discrimination; compare the preregistered ordinary mixed-control after the
active balanced learning interval. User's research-methodology clarification
requires prior hypotheses/competing predictions and controlled designs before
new substantive branches, not repeated narrow failed optimizer attempts.

Maintainer's 09:51 scientific strategy clarification: maintain a falsifiable,
prioritized hypothesis tree and prospectively specify research question,
mechanism/evidence, alternatives, prediction, design/controls, criteria and
decision consequences before major branches. Independent scientific review
required (not merely reproducibility). See [living hypothesis register](NEURAL_RESEARCH_REGISTER.md)
and [primary literature applicability](NEURAL_RESEARCH_LITERATURE.md).
The two active intervals continue without reactive design changes.

## 10:07 Pacific — N1 +600 and balanced N2 +400 actual evaluations

N1 mixed+600 / Adam1520: strict735/2713, quiet204/1196, onsets181/271,
pooled speech2.849dB, family median10.006dB, FX waveform relative error .1703.
Compared to +400, pooled strict+285/quiet+20 but nuisance attenuation regresses,
waveform worsens and timing mixed. Paired FX +6.67pp (95% exploratory CI
−.94 to13.88), quiet+2.19pp (−4.93 to8.08), median nuisance−4.256dB
(−21.69 to6.71; 8 clusters), none securely joint. Compared to Adam920 parent,
FX macro −21.99pp (−30.71 to−13.93), quiet−17.87pp (−26.61 to−9.62).
New original recording keys vs parent398 speech,479 effects,49 music. No
joint methodology pass; independent scientific review of next H3/H4 diagnostic
before a new architecture or objective change.

N2 balanced+400 / Adam600: strict23/2713 and quiet11/1196, onsets115/271.
Music pooled35.889dB, family median9.862, unwanted795; FX waveform .2088,
music .1954. Shared native medians −23.46/−22.81, post-gain−36.81/−36.01,
128/129 of200 shared FX/MX draws achieved target stratum, unmatched retained.
Actual compared with +200 macro FX+0.64pp (CI .216–1.150), quiet+0.60pp
(.114–1.210), nuisance family median−2.887dB (−9.20–10.88). Parent effect
and quiet macro deficits remain −59.43pp and−67.91pp, independently supported.
Training error decreases, not proven convergence. Level balancing did not
produce joint learning to date even after materially improved common support.
Independent reviewer recommends pause at safe archived boundary and execute
the preregistered matched mixed-control from exact original Adam200, nominal
800 with matched +200/+400 evaluations, rather than automatically spend another
400 identical balanced updates. Validate-only on restored true indices passed;
config differs **only** design, candidate geometries and selection schema.
Record actual source exposure/compute and retain balanced state for later
justified resumption. No causal balanced-vs-control conclusion yet.
See [register](NEURAL_RESEARCH_REGISTER.md), actual N1/N2 receipts and paired
comparisons in the prototype folder. Original production gates unchanged.

10:12 PT independent scientific decision executed: balanced N2 paused safely
after local450/Adam650 exact durable checkpoint, prior local400 actual scored.
The scheduled ordinary mixed-control C1 has launched from original Adam200
with identical true source index bindings, QA, loss, optimizer, model,
renderer and frozen panel; matched only sampler design. Actual preflight WOLA
max difference0 and legal PCM. N1 continues one bounded +800 interval; only if
tradeoff persists, first test historical context availability/semantic evidence
with train-only families before a prospective matched causal-tap experiment.
See [register](NEURAL_RESEARCH_REGISTER.md). No new learned control result yet.

## 10:24 Pacific — N1 +800 and H3 diagnostic launch
Actual frozen renderer: physical754/2713, quiet214/1196, onsets159/271,
speech pooled3.130dB, family median5.434dB, FX waveform .1250.
Although pooled strict rose19, independent family macro **fell** from .218
at +600 to .141 (paired −.0767 CI−.148 to−.014). Quiet family macro fell
.183→.137. No joint learning trend. Actual frozen same-panel result, not
independent confirmation or production qualification. Preserve exact +800
optimizer and history, deliberate safe pause. Independent GO to execute the
pre-frozen train-only H3 historical information diagnostic, not new separator
training. [Exact evaluated receipt](research/prototype/N1_MIXED_ACTUAL_EVAL800.json),
[paired vs +600](research/prototype/N1_MIXED800_FROM600_PAIRED_FAMILY.json),
[conditional diagnostic protocol](research/prototype/H3_TRAIN_HISTORY_PROTOCOL.md).
Ordinary N2 C1 actual training continues; no quality output yet.

10:25 PT prospective H3 train-only probe completed (128 verified originals,
actual history occupancy >94% for both roles; 42 fit groups/role, 21 FX/22 DX
matched probe). Short role-balanced .7414→long .7750, +3.36pp CI+.077–6.95pp
falls below preregistered 7.51pp practical resolution. True/unrelated
descriptive direction positive in both assignments, with connected donor
dependency; role/corpus shortcut ambiguity remains. Formal **inconclusive**,
not architecture change. No retune/rerun; actual beneficial information is
modest on this diagnostic. Independent review recommends next H4/H6 actual
frozen checkpoint decomposition and renderer mechanism question before
proposing any supervision change. [Result](research/prototype/H3_TRAIN_HISTORY_ACTUAL_DIAGNOSTIC.json).

## 10:38 Pacific — checkpoint recovery and next diagnostic

A cloud execution reset interrupted the matched N2 control after the 200
updates completed but before its renderer evaluation completed. Recovering
the exact source indices, authorized media, renderer and optimizer/RNG
checkpoint succeeded. The original run resumed at local 200/Adam 400 with
its pending evaluation, not from an earlier optimizer step. N1 +800 and
N2 balanced +450 remain separately preserved. No new quality result is
claimed yet.

The independent H4/H6 train-only mechanism protocol is implemented and
frozen at 42 conservative source groups (21 each for DX/FX; excludes the
previous H3 groups); no new optimization or held-out draw. The reviewer
rechecked the reconstructed source and frozen metadata after reset.
[Protocol](research/prototype/H4H6_N1_RESIDUAL_MECHANISM_PROTOCOL.md).

## 10:43 Pacific — actual mechanism and N3 source reachability

N1 isolated train-only H4/H6: 42 actual recordings, 21 separate groups each.
Matched conditions retain partial role discrimination, but FX is attenuated
and timing/quiet detail lost even as waveform error falls. Actual renderer
strict322/497 parent,10/497 +200,214/497 +800; quiet13/158,1/158,7/158.
Scalar diagnostic does not reproduce actual tactile behavior. Independent
review supports a specific tactile-relevance preservation hypothesis before
new architecture/capacity changes, preserving full-band signed complex
stereo/intermediate source targets. [Actual H4/H6](research/prototype/H4H6_TRAIN_RESIDUAL_ACTUAL_DIAGNOSTIC.json).

N2 ordinary matched control actual +200: 14/2,713 strict, 8/1,196 quiet,
134/271 onsets, 11.129dB median music digital attenuation by positive
family. Balanced same budget 4/2,713 and 0/1,196. Both fail the combined
learning requirement; continuing preregistered +400 control comparison.
[Result](research/prototype/N2_MIXED_CONTROL_ACTUAL_EVAL200_PAIRED.json).

N3 actual native X-Capture 23/24 train objects yielded digital reference
activation (298/24,000 hops), no artificial scale, no held-out use. Hammer
support/timing is ambiguous and not response ground truth. LARCO actual
one lab cycle offers complementary sustained contact pickup + acceleration,
but coarse uncertain alignment. [N3 actual native renderer](research/prototype/n3_cross_source/XCAPTURE_NATIVE_RENDERER_ACTUAL.json).
Neither qualifies an N3 learned enhancement; user’s fullband audio-only,
~1M total starting-capacity and task-specific objective clarification
recorded in the research register. No new training objective or production
gate is silently adopted.

## 10:59 Pacific — actual preflight and matched experiments

Actual N1 tactile-envelope preflight passed bounded gradient and renderer
sensitivity checks, with important brightness/orthogonal detail and sparse
mixed/attack limitations. Original spectral/complex/waveform supervision
remains; fixed coefficient .4852015. Both actual matched control and candidate
launched from exact Adam920 parent, same recording deck and 200-update
interim budget. No quality result yet.
[Actual preflight](research/prototype/N1_TACTILE_ENVELOPE_ACTUAL_PREFLIGHT.json).

N2 ordinary and level-balanced matched +400 both fail combined preservation
and nuisance rejection; ordinary19/2713 strict8/1196 quiet, balanced23 and11;
family music attenuation10.092 vs9.862dB (large pooled difference not
generalized). Both paused and exact checkpoints preserved; next independent
N2 hypothesis conditional on H4. [Actual matched result](research/prototype/N2_SHARED_LEVEL_MATCHED400_RESULT.md).

N3 rebuilt same-source bridge with recovered exact historical Core achieved
full byte-exact native reference output in all24 X-Capture clips. One bounded
model-free route contrast is preregistered and requires exact identity
receipt, still not enhancement/target accuracy. [Identity proof](research/prototype/n3_cross_source/XCAPTURE_REBUILT_IDENTITY_ACTUAL.json).
Sony primary research and N3 audio-only auxiliary hypotheses documented,
not architecture replacement; HAVdb official file access blocked by actual
403 despite range header. All current gates unchanged.

## 11:38 Pacific — paired N1 verdict and new diagnostic

Both H4 arms finished the exact matched 200-update interim. Ordinary
control retained 153/2,713 physical and 64/1,196 quiet blocks; envelope
candidate retained 136 and 64, respectively. Onsets 155/271 versus
162/271. Both substantially regressed from the retention parent
(1,602 and 522). Independent family bootstrap found no credible joint
advantage, including nuisance attenuation and music preservation.
The planned +400 continuation is stopped; both evaluated checkpoints
and optimizer state are preserved. No architecture abandonment,
production qualification, or conclusion about all tactile supervision.
[Matched actual report](research/prototype/N1_TACTILE_MATCHED200_RESULT.md).

Under the permanent workflow, fresh initially independent reviews
reframed the isolated-role failure rather than adding another loss.
The next bounded diagnostic asks whether a frozen model's local
internal features contain source-role information that its actual output
does not use. No separator update, development/test tuning, or curriculum
advance is authorized by this diagnostic. Equal temporal support and
corpus-confound controls must be reviewed before real execution.
[Research reassessment](research/prototype/ISOLATED_ROLE_FAILURE_REASSESSMENT.md).

N3 completed the preregistered X-Capture reciprocal spectral contrast.
Only 14/24,000 native hops were jointly eligible; 10/24 objects changed.
Seven versus three changed objects passed the descriptive energy and
event preservation checks; reverse perturbation lost four quiet hops.
Stop this fixed contrast, not N3 as a whole. Hammer excitation is not
vibration-response or controller ground truth.
[Actual contrast](research/prototype/n3_cross_source/XCAPTURE_CAUSAL_REACHABILITY_RESULT.md).
A fresh independent review identified Cluster Haptic Texture Dataset as a
potential complementary airborne-audio/acceleration source; actual
rights, selective acquisition, alignment and native reachability remain
to be demonstrated. N1, N2 and N3 production gates remain NO-GO; no
held-out DnR panel files were read or added in this milestone.

## 11:50 Pacific — source-corpus confound and actual N3 paired-data test

Across all eight frozen expanded training indexes, 85 speech, 719
physical and 20 music conservative groups have **zero common constituent
corpora between roles**. The preplanned frozen-feature probe would
conflate learned bank/recording identity with acoustic role. Independent
review stops it before real decode, not after a misleading score. An
eligible same-Freesound-corpus paired speech/effect metadata selection is
being reviewed against current and historical family/holdout exclusions;
no role-probe fitting or new training yet. Corpus identity could be
a shortcut, not established causation or proof of architecture failure.

Cluster cohort: five actual paired development trials across four
materials, 25 source files hash-verified, 2,263,792 bytes. Actual unchanged
renderer 15/15 byte-exact identity comparisons. Cleaned input 1/2,442
active hop (1 LSB) and zero during 2,144 nominal movement/contact hops;
raw main 92 during nominal contact and machine reference 13. Independent
reaggregation confirms. No native-level clean support for this tested
route, no calibrated controller target, no artificial amplification,
no more same-policy trials. The dataset remains conditional auxiliary
physical evidence, not a demonstrated N3 training or general infeasibility
result. [Actual result](research/prototype/n3_cluster/CLUSTER_NATIVE_RESULT.md).

## 12:14 Pacific — actual same-corpus frozen N1 readout

Acquired 12 exact publisher-verified original FSD speech WAVs (19.9995s);
11 numeric eligibility, one preregistered overload quarantine, no
replacement. Together with 12 existing eligible FSD physical-effect
originals, 23 actual samples and 368 aligned frames were processed using
the exact three frozen N1 checkpoints. Recovery-only per-source feature
serialization independently confirmed actual nonzero-draw equivalence
and zero weight updates. All completed traces survived subsequent resets.

The all-corpus matched cohort has 11 uploader groups/role, nuisance-only
65.15% balanced accuracy, input54.61%, control/candidate pre-output
64.57/65.48%, actual residual decisions53.14/53.89%. In the paired
same-uploader cohort (5 groups/role), nuisance55%, pre-output57.64/60.73%
below paired null maxima68.73/64.73%, actual decisions58.58/60.39%.
All 19 nulls scored (17 unique paired label patterns, 14 unique paired
matched-source assignments). Independently reaggregated, both small
cohorts inconclusive: no actionable role localization, no new
architecture/head/loss selected, not evidence of incapacity.
[Actual report](research/prototype/H5_FSD_SAME_CORPUS_RESULT.md).

Next independent evidence-driven action: substantial, source-specific
rights-reviewed same-corpus speech expansion matching eligible native FX
and actual level/history/occupancy support. Freeze family-disjoint new
development extension before acquisition; no reuse of the exposed H5
panel as final evaluation. Only if sufficient actual common support is
established, prospectively matched ordinary reconstruction training from
the same parent, objective, optimizer, same FX/music replay and level
conditions, varying the speech corpus exposure alone. Full DnR and
unchanged actual renderer acceptance gates still mandatory. No new
training or production model activated at this checkpoint.

N3's distinct paired De Pra audio/object vibration/measured display
impact source metadata verified CC BY 4.0, but official named download,
record API and cloud browser all HTTP500; no actual audio acquired.
[Source access report](research/prototype/n3_cluster/DE_PRA_SOURCE_ACCESS.md).

## 12:43 Pacific — first same-corpus training acquisition complete

All 54 approved original FSD speech WAVs matched publisher hashes.
53 passed numeric QA (87.9162 s; 12 uploader groups, five already
represented by FX). The clipping-quarantine is explicit; no replacement.
Independent re-verification passed actual bytes, numeric QA,
role/split membership and raw archive. Download concurrency benchmark
approximately doubled throughput without a provider rate-limit error.
The remaining exact training-only queue is being pursued for additional
utterance diversity; existing families dominate it, so this cannot
alone establish representative generalization.
[Actual acquisition and prospective matched design](research/prototype/FSD_SPEECH_EXPANSION_RESULT.md).
No training update or active-source-bank inclusion yet. Next comparison
must match data exposure and replace old speech examples rather than
merely append additional volume, preserve exact physical/music draws
and existing model/objective, and not claim fresh independent dev
where none is established.

### 2027-01-01 13:27 Pacific — independent actual expanded speech evaluation
Ordinary isolated N1 +200 from the retention parent has material new
source exposure (100 supplemental draws, 87 unique original recordings,
22 uploader groups) and 200 verified Adam updates. Actual renderer
speech suppression improved but strict and quiet retention severely
regressed; retained music also regressed. Independent paired-family
analysis confirms the tradeoff. No isolated-stage methodology GO, no
automatic +400 on the same schedule, and no production/representative
GO. See [actual result](research/prototype/N1_DX290_ORDINARY200_RESULT.md).
Source acquisition completed all400 approved originals, 399 eligible;
the frozen DX290 run is unchanged. Fresh mechanism research and
independent unaffected tasks continue.

### 2027-01-01 16:53 Pacific — actual matched N1 outcome and paired N3 continuation
Both matched 200-update arms independently failed actual retention, quiet and nuisance gates. Preserve original parent; cease this isolated conditional-loss variant, not the approved architecture. Actual N3 noncommercial acquisitions, baseline audit, route-aware preference diagnostic and new CC BY ADL physical response evidence are recorded in the [matched N1 and N3 research checkpoint](research/prototype/CLOUD_MATCHED_N1_AND_N3_PAIRED_RESULT_20270101.md). Maintainer explicitly rejects baseline inactivity as a veto on independently measured physically justified enhancement; paired scratch learning and separate relative-preference model research now take priority. No production or POC GO.
