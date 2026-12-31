# Preliminary CPU curriculum (separate from representative DnR gate)

**Continuation change.** The CLI now treats steps per stage as an evaluation interval. A failed development verdict stops the trial. The CLI only permits isolated and comparable-level pairs, with isolation replay and regression checks. The older triple-pattern generator remains available to diagnostics. The historical procedure below describes the previous checkpoint.


User-directed research continuation; no shipping activation, model export, or
production training. The independently reviewed representative DnR launcher
and gate at 762544f are untouched. This entry point accepts a bounded, separate
preliminary panel of authorized local PCM/FLAC sources. It is not a means of
declaring the representative gate passed.

## Actual behavior

- Verify local source bytes and explicit provenance, reject duplicate source
  IDs, byte-identical files, duplicate decoded PCM and declared recording
  families crossing train/development/test. Declared metadata is not proof of
  unknown alias independence or legal authorization. Real rights/family review
  is still required outside the script.
- Decode PCM/FLAC from local bytes via ffmpeg, preserve mono/stereo and original
  rate provenance. Resample to 48 kHz without per-source gain normalization.
  Apply random scalar gain and one shared headroom factor across all stems;
  no clipping or independent channel normalization. Native resampler
  overshoot is preserved before common headroom scaling.
- Deterministic on-demand isolated, speech+FX / music+FX, then triple
  combinations, retaining earlier mixtures. Some overlaps deliberately reduce
  physical effects below nuisance. Only the input sum reaches the model.
- Matched-mono condition is an explicit preliminary control for channel
  shortcuts, NOT a production or native-stereo model requirement. The separate
  controlled synthetic stereo evaluation applies the same pan distribution
  across all roles. Native condition exists for genuinely independent native
  stereo files. Synthetic music domain and source recording bandwidth may
  remain shortcuts even in matched mono.
- Reuse causal Cascade, Direct and BoundedComplex and exact WOLA/GRU streaming
  implementations. Each source crop has 100 ms actual preceding context,
  200 ms scored interval, and 640 real suffix samples. Crop-reset RNN history
  is not equivalent to indefinite real gameplay state. The actual trained
  model is checked against 5 ms and irregular Stream chunks and fixed future
  perturbation beyond the 511-sample bound.
- Active role loss normalizes inside objective with source-sensitive floors.
  Absent roles use shared mixture scale instead of an unrelated tiny
  denominator. Report output gradients by role, finite parameter gradients,
  actual parameter update, and actual optimizer recovery.
- Atomic checkpoint+hash pointer, source/input/model configuration identity;
  immutable cursor filenames keep previous checkpoint until new pointer is
  installed. Explicit stop/resume supported, test starts only after final
  checkpoint freeze. Failure during frozen test does not permit another
  unfrozen 'fresh' test run. All weights, local audio and detailed receipts
  remain private.
- Heldout reports separated isolated, pairs, full; diagnostic 20 ms
  envelope retention, actual quiet denominator, true target-absent nuisance
  attenuation and scale-sensitive waveform errors vs unmodified audio,
  silence and seeded untrained network. Each clip contributes independently
  scheduled crops, but correlated bins are **not independent observations**.
  Exact actual deterministic NeuralLab reference renderer optional for digital
  5 ms amplitude, direction and visible onset comparisons. These limited
  crop-level data do not prove tactile event recall, independent hardware
  response or real game generalization.

## Reproduction

Use a private source root with a JSON manifest `{"schema":
"HB-PRELIMINARY-CURRICULUM-1","sources":[...]}`. Each source record includes
`id`, `role` (dx/mx/fx), `family` or `families`, `split` (train/val/test),
relative local `path`, SHA256 `sha256`, and `provenance` describing the
actual original source and authorization. No remote acquisition is performed.

```sh
python -m unittest discover -s neural/research/prototype -p test_train_preliminary.py -v
python neural/research/prototype/train_preliminary.py \
  --root PRIVATE_SOURCES --manifest PRIVATE_MANIFEST.json \
  --output PRIVATE_RUN --model cascade --steps-per-stage 90 --threads 2 \
  --batch 2 --eval-repeats 6 --channel-mode matched_mono \
  --renderer-dll tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll \
  --renderer-profile tests/NeuralLab/static.json
# Exact same arguments plus --stop-after N to checkpoint, --resume to continue.
```

A small original procedural score helper generates original synthetic music
for diagnostics only; no third-party music recording or composition enters it.
This music generator is **not** a representative nuisance dataset, and
composition-specific split names do not eliminate shared synth-family/domain
shortcuts. Actual heldout results from this panel may motivate engineering
but must never substitute for the official representative DnR pilot.

The representative source-family, rights, quiet-overlap and native-stereo
qualification requirements, and the existing separate local resumption
launcher, remain unchanged.

## Measured initial failure and targeted development ablation

The exact source manifest is preserved as metadata only in
`PRELIMINARY_SOURCE_MANIFEST.json` (no audio). Original author-reviewed
manifest hash and derived schema envelope are recorded in the sanitized
`PRELIMINARY_DIAGNOSTIC_RECEIPT.json`.

A separately executed interrupted/restarted CLI numerical smoke completed six
actual optimization updates, showed trained chunk parity within 1.49e-8,
unchanged future prefix and identical next Adam update on restore. It was not
a semantic learning experiment. The subsequent real-source/synthetic-original
music panel ran 187 Adam updates; isolated physical development retention was
0/120 bins at step 90, with .74213 mean relative envelope error (pass-through
0). Quiet full-mixture development relative envelope error after pairs was
1.9324, worse than silence's 1.0. The run was interrupted at a valid
checkpoint before any test evaluation, rather than interpreting nuisance
attenuation alone as success.

The checkpoint-187 dev-only probe found N1 dialogue input-dependent
projection mean absolute values of .000176/.000414/.001233 for speech/music/FX
versus .045426 mean absolute bias. Mean isolated output ratios are in the
receipt. This supports an input-conditioning hypothesis; it does not prove
that conditioning solves generalization. A second analytical problem is that
the prior loss's FX2 weighting created a constant-output allocation penalty
that favored suppressing FX even when no source discrimination was available.
The regression test now directly rejects that bias in equally balanced
isolated examples.

The narrowly scoped alternatives retain the exact stream architecture:
signed fixed `asinh(256*x)` features (invertible, no waveform gain), optional
additional log magnitude (phase-invariant spectral evidence) and balanced
active/absent role objective. The original loss remains selectable for
development comparison only. Stage checkpoint files are retained immutably
for diagnosis. Keep test data frozen; use explicit `--stop-after 90` on a
90-step-per-stage configuration for isolated-development ablations.

### Isolated learning actually improved, but the gate has not passed

The 90-update loss-only, signed-feature-only, and conditioned-magnitude +
balanced-objective dev-only arms each retained **0/120 strict physical
bins**, although the combined arm reduced mean relative envelope error to
.6595. The measurements do not isolate each effect in a complete factorial
ablation (batch and model initialization differ from the original arm).

An explicitly supervised categorical source-role mask objective uses only
energy-weighted occupied spectral bins within real scored frames. On three
fixed real-source training crops, 120 optimizer updates reduced balanced
waveform/envelope objective 1.3414→.11045 and mask CE 1.1665→.06749. Correct
dominant training role 3/3, desired RMS ratios .983/.960/.916. This proves
learnability of selected crops, not transfer: distinct development dominant
role was only 13/36 (FX 0/12).

The same method across diverse training clips (240 Adam updates) achieved
28/36 development role decisions, including DX12/12, synthetic MX9/12 and
FX7/12. FX desired RMS ratio .588, waveform relative error .4245, and
64/120 strict 20 ms physical bins. Failed quiet clock/fire cases went
predominantly to dialogue. Median source RMS was approximately 14.5 times
higher among correct than incorrect FX development recordings.

The targeted changed-distribution warm start reused the exact private
optimizer checkpoint and global source cursor. Half of each role's training
examples retain original level; half receive a common role-independent target
RMS distribution, applying the same scalar to clean targets and mixture (no
inference normalization or output amplification). Achieved augmented RMS
medians DX .01455, MX .01213, FX .01451, with bounds counted; see receipt.
After another 180 updates, FX dominant decision improved to 10/12 and
80/120 strict physical bins, desired RMS .775 and relative waveform error
.2319. Unwanted FX leakage on isolated speech worsened from mean .110 to
.207, despite decreased music leakage .0439→.0110. **Not an isolated gate
pass; no progression to paired qualification or final test.** A representative
real diverse source set (including impacts, footsteps, independently licensed
music, native stereo) remains necessary.

`PRELIMINARY_ABLATION_RECEIPT.json` contains exact aggregate data, the
bounded actual-renderer development microcheck (candidate nearly silent, not
a useful output), and final mini CLI stop/resume evidence. The private model
checkpoints remain outside Git. The final test files are now only byte-hash
checked during development; actual decode and inference are deferred until a
frozen final checkpoint. Earlier exploratory code decoded them for integrity
but did not evaluate them. Strict directional renderer credit now requires
physical output retention as well as direction, so silence cannot qualify.

Dev-only targeted diagnostic reproduction (no representative evaluation):

```sh
python neural/research/prototype/preliminary_isolated_diagnostic.py \
  --root PRIVATE_SOURCES --manifest PRIVATE_MANIFEST.json \
  --output PRIVATE_OVERFIT.json --steps 120
python neural/research/prototype/preliminary_isolated_diagnostic.py \
  --root PRIVATE_SOURCES --manifest PRIVATE_MANIFEST.json \
  --output PRIVATE_DIVERSE.json --steps 240 --diverse
# Optional changed-distribution warm start, not ordinary exact-run resume:
python neural/research/prototype/preliminary_isolated_diagnostic.py \
  --root PRIVATE_SOURCES --manifest PRIVATE_MANIFEST.json \
  --output PRIVATE_AMPLITUDE.json --steps 180 --diverse \
  --amplitude-augmentation --initial-checkpoint PRIVATE_DIVERSE.pt \
  --initial-checkpoint-sha256 VERIFIED_PRIVATE_CHECKPOINT_HASH
```

### Targeted transient diversity and dialogue-only overlap diagnostics

The exact expanded source manifest joins the original 62 immutable rows
with 11 train-only DnR foreground transient source crops (73 rows); actual
source and uploader families, SHA and license receipts are retained.
All 11 added sources and all 12 original training FX were sampled in a
bounded 180-update continuation, 90 additional/90 original FX examples.
A sparse actual door knock was sampled 7 times using independently measured
valid scored-window starts, verified against actual PCM. The original
ultraquiet hammer file and provenance remain retained separately: its
maximum 200 ms RMS was 6.48e-5 FS (below both current -65 dB sampling and
-70 dB evaluation floors), so no fabricated gain or claimed eligible native
tactile reference. No heldout rows changed; new transients are not
independently qualified by the earlier six-category dev panel.

The added source arm improved FX desired ratio .775→.819 and strict
bins80→84/120, but speech dominant 10→8/12 and unwanted speech FX ratio
.207→.366. The arm is preserved privately, not promoted. Joint evidence
favored the preceding 420-update checkpoint for a separately authorized
bounded dialogue-only overlap experiment, with exact train-only expanded
manifest verification.

Actual deterministic renderer dev comparison (prior240→420): FX rendered
energy .591→.732 of exact clean, strict retained 146→166 / 226 thresholded
clean-active 5 ms blocks, onsets12→15/20. There were 347 any-nonzero clean
blocks, **not** the strict threshold denominator. Speech-only digital
nuisance energy1050.95→56.06, despite worse acoustic leakage, showing why
both acoustic and actual digital scores matter. Music-only digital output
was zero in both. Matched-mono only, no native spatial claim.

The 120-update dialogue+FX diagnostic retained isolated replay and directly
supervised the N1 residual relative to exact physical waveform as well as
final FX. At -18/-12/-6 dB, both N1 and final FX relative acoustic errors
improved, but final mean errors remained > silence's 1.0; isolated FX
strict retention80→68/120 and dominant role10→7/12. Its first actual
renderer subset at quiet negative SNRs produced **zero clean quiet active
support**, due to double attenuation in the mixture construction. At 0 dB
actual quiet clean support4 blocks, strict4→0 and candidate energy→0.
The original average-only guard returned false rollback; corrected
integer-count and digital regression adjudication explicitly rolls back
the private paired arm. Raw receipt is preserved separately, digest and
original guard recorded; no activation.

A corrected, distinct renderer dev panel fixed the physical crop at its
predetermined level and adjusted dialogue gain only within1/64–16, with
one common headroom scale. No candidate prediction was consulted during
selection. Of 72 planned (24 base pairs × 3 negative SNRs), 32 were
gain-feasible and 22 had actual clean quiet-active digital support
(5/8/9 at -18/-12/-6 dB). Quiet digital blocks45/61/90; after the rejected
pair arm strict retention0/45,1/61,0/90, with enormous excess nuisance
energy, worse than V2 strict1/45,1/61,7/90. This confirms a real learned
overlap failure, not merely clean-silent artifacts. Remaining gain-feasible
clean-silent cases and exact source-conditioned mask representability
diagnostics remain separate. No music-overlap/full mixed experimental
progression, no final test evaluation and no representative POC claim.

`PRELIMINARY_DIALOGUE_OVERLAP_RECEIPT.json` contains the original guard,
corrected adjudication, actual paired and corrected-panel aggregate results,
raw receipt hashes, and regression scope. The independent same-clip gain
sweep reproducer/receipt show old checkpoint routing depends strongly on
source RMS; neither is an inference normalization proposal.

```sh
python neural/research/prototype/preliminary_dialogue_overlap.py \
  --root PRIVATE_EXPANDED_SOURCES --manifest PRIVATE_EXPANDED_MANIFEST.json \
  --parent PRIVATE_BALANCED_LEVELS.pt --parent-sha256 VERIFIED_PARENT_HASH \
  --parent-manifest PRIVATE_ORIGINAL_MANIFEST.json \
  --output PRIVATE_DX_ONLY.json --steps 120 \
  --renderer-dll tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll \
  --renderer-profile tests/NeuralLab/static.json
```

### Complete corrected feasible panel and privileged representability bound

All 32 gain-feasible corrected dev pairs (five/eight/ten physical source
families across -18/-12/-6dB strata) were scored acoustically and through
the actual unchanged reference renderer; 40 infeasible requested pairs
remain explicit. Candidate full and N1-residual-only (bypass N2 **diagnostic
only**) were compared on exact frozen source crops, along with the V2
pass-through, silence, and clean-informed per-bin real and bounded-complex
projections. Cached actual clean/baseline renders per pair avoid changing
the reference between candidates. Quiet clean-active blocks45/61/90;
including clean-inactive false output separately.

The analytical real projection is the constrained spectral least-squares
optimum independently per observed bin, not a guaranteed global WOLA,
waveform or tactile optimum. Zero observed spectrum cannot reconstruct
canceled sources under a multiplicative mask. The bounded-complex
comparator constructs one feasible signed correction using the existing
rho=.5, real/imaginary square bounds, with all correction on the DX/FX
pair and zero music. Clean FX is supplied only to these diagnostic oracle
calculations, never to learned inference.

Actual mean waveform relative error real oracle .427/.351/.294 vs
bounded-complex .153/.112/.103, and learned full after
3.368/1.892/1.271. Digital strict quiet retention real3/45,9/61,24/90
(36/196) vs feasible bounded-complex24/45,41/61,68/90 (133/196); learned
after0/45,1/61,0/90. Real oracle quiet energy ratios to clean
.108/.073/.259, bounded-complex .663/.748/.629. Complex oracle false
energy in exact clean-inactive blocks below 2.1 summed PCM² units per
stratum, whereas the learned model produced substantial nuisance false
output. Neither analytical oracle is an acceptance pass; the constructive
advantage is evidence that real-only mask phase limitations materially
affect tactile quality in addition to learned semantic/source leakage.

N1 residual bypass did not fix the problem: after mean waveform errors
4.102/2.113/1.387 vs full3.368/1.892/1.271, and huge quiet output relative
to the clean digital reference. N2 suppresses some nuisance; most
interference remains N1. The next justified correction is a tightly
scoped bounded-complex N1 comparison using exact phase-sensitive clean
reference supervision, not arbitrary new architecture or blind repeated
real-mask trials.

`PRELIMINARY_ORACLE_PAIR_RECEIPT.json` contains both models, all feasible
and infeasible counts, family support, waveform and actual digital
statistics, raw receipt SHA, renderer/profile hashes. Identity and exact
cancellation / zero-observation tests passed. Clean=baseline identity
and silence strict-count tests now use explicit clean threshold support.

### Evidence-driven signed-complex N1 correction, actual learned result

The continuous complex oracle advantage justified one narrow comparison:
retain conditioned N1 projection/GRU/real logits, existing mixture-consistent
stage partition, unchanged WOLA/stream and N2. Add only two zero-initialized
N1 signed correction heads matching the existing bounded-complex rho=.5
square bounds and zero imaginary DC/Nyquist endpoints. Actual parent
equivalence was exactly zero. Matching names/shapes transferred 16 previous
Adam parameter states, with fresh state only for the new correction
parameters; not an exact-run optimizer resume under changed architecture.

True clean training references define the phase-sensitive supervised DX
real target (1 - clipped FX real projection) and bounded DX signed
correction with opposite sign to the feasible FX correction. Weight
observed mixture and physical-source energy separately per example, no
inference labels. Optimize actual N1 residual waveform/envelope and phase
target, interleave isolated role-balanced replay with existing supervision.
N2 receives no gradient and changes no parameters at every pair step;
isolated replay changes both existing heads. Actual first complex-head
gradient norms real2.017/imag2.924 and parameter update norms real.1816/
imag.1905; later correction updates remain nonzero.

120 updates, 120 accepted dialogue-only pairs (30 at each -18/-12/-6/0dB,
50 infeasible training attempts skipped under explicit gain bounds).
Actual same 32 feasible development pairs comparison: full FX mean relative
waveform errors parent5.500/2.423/1.449 → 2.801/1.643/1.222 at -18/-12/-6dB;
still worse than silence1. Actual quiet strict0/45,2/61,7/90 vs parent1,1,3;
quiet energy ratio405/16.7/1.74×clean. Isolated FX strict80→44/120, dominant
10→8/12, desired mean RMS .775→.652. **Rollback**; neither parent nor this
complex correction is qualified. N1-only residual retains worse errors
than full two-stage output, further locating remaining nuisance leakage.

Trained streaming chunk parity 2.98e-8, future prefix exactly unchanged,
controlled stereo mixture consistency1.19e-7. Channel-swap equivariance
is not automatic: controlled swap max error.00804, polarity inversion
max error.0532; we explicitly do not claim spatial/polarity equivalence.
No true stereo or physical controller qualification. Existing N1/N2
parameter changes and private model hash recorded in
PRELIMINARY_PHASE_SENSITIVE_RECEIPT.json, no weights committed.

The next single fixed training-only pair memorization diagnostic is
to distinguish capacity/optimization from transfer, not another broad
unmeasured architecture or full-mixture trial. No heldout test was decoded
or inferred during this comparison. Do not bypass the representative gate.

### Fixed training-pair phase memorization diagnostic

Predeclared first clean-renderer-eligible training pair at each of -18/
-12/-6 dB selected the **same** actual FX recording and DnR dialogue source
with three gains (not three independent families). No development or test
PCM decoded. Fresh Adam, 120 N1-only updates, N2 fully frozen. Waveform/
envelope objective1.014→.342; phase mask CE.510→.232 and complex correction
loss.315→.233. Trained streaming4.47e-8/future0. Actual overfit FX relative
waveform error .570/.439/.375 vs phase-trained start1.549/.999/.766 and
privileged real projection .480/.406/.335, but much worse than feasible
bounded complex .148/.117/.098. Actual strict quiet2/6,1/6,0/4 (small
correlated support) vs complex oracle3/6,3/6,2/4; nuisance false output
drops markedly on this memorized pair. This demonstrates functioning
mixed-source fitting, but cannot claim the current tiny N1 predicts
phase corrections robustly or generalizes.

Target preactivation rank diagnostic on these exact frames:
the separate weighted correction target retains residual energy .179 at
rank16 vs .046 at32 on clipped shared-observed columns; only8 common
unsaturated correction columns (rank4), no comparable shared finite base
logit columns. Saturation/tiny-bin rates and clipping must be considered;
this alone is not proof of head capacity or renderer quality. Report
PRELIMINARY_PHASE_RANK_RECEIPT.json contains exact separate-head diagnostic.
A shared all-output rank approximation decoded through identical WOLA and
actual renderer is the next evidence gate for any width change, not
arbitrary architecture accumulation. PRELIMINARY_PHASE_OVERFIT_RECEIPT.json
records actual training-only raw receipt digest and source-level metrics.

### Evidence-limited capacity comparison, not another broad model search

The joint all-frame clipped target preactivation matrix contains 363 frames
×1538 columns (514 DX logits, 514 signed real and 510 interior imaginary
correction coordinates sharing one hidden basis). Invalid/tiny bins .159%
by count/negligible energy, neutral imputation only. Base saturation
47.6% by count (45.9% mixture energy,61.1% physical energy); real correction
5.36%, imaginary10.78%. Approximate column-constant physical+mixture energy
weighting preserves rank; no claim of exact weighted matrix optimization.
At inverse activation epsilon1e-3 weighted residual rank16 .0483→rank32
.0183, epsilon1e-4 .0543→.0214. Numerical centered reconstructed ranks
verified 16/32 at relative1e-5; next singular ratios1.27e-6/9.53e-7.

Decode all columns through actual sigmoid, bounded tanh real/imag correction,
identical WOLA and actual renderer. Same correlated fixed train pair gains:
rank16→32 waveform .627→.321, .356→.178, .237→.141. Digital strict quiet
0→1/6,1→0/6,1→2/4; especially -18dB excess digital energy178×→2.43×
clean, inactive false energy2441.9→2.43; imperfect across strata. The
full clipped target closely reproduces feasible complex oracle. This
constructive result justified one matched width32 N1-only training comparison.

Expand old16 N1 projection and GRU gates exactly: block-copy old weights,
zero new→old links and new output columns, finite new hidden rows; N2
unchanged width16. Starting model waveform parity2.98e-8. New output
columns receive actual gradient .218 at step1; new projection-row
gradient0→.012 step2→.098 step120. Same fixed train pair at three SNRs,
same 120 updates and fresh Adam LR.003; no dev or test PCM decoded.
N2 exactly frozen. Compared with width16, learned waveform error
.570/.439/.375→.486/.360/.297, but actual strict quiet retention
3/16→1/16 and -18dB output energy only .133×clean. Thus wider acoustic
fit does not improve the actual tactile objective. Do not proceed to
width64 or qualify either model.

N1 parameters52,466→106,466, N2 unchanged35,058. Unconstrained CPU
diagnostic on three 1.253s streams: median processing .353→.549s,
5ms call median1.29→1.61ms, P95 1.84→6.38ms, max7.20→15.66ms.
No calibrated sustained host or physical control latency claim.
Trained chunk parity5.96e-8 with unchanged future prefix; controlled
channel-swap and polarity errors .00117/.00441, not equivariance.

PRELIMINARY_JOINT_RANK_RECEIPT.json and PRELIMINARY_WIDTH32_RECEIPT.json
preserve raw receipt hashes, exact fixed-source comparisons and actual
model/renderer results. Current research has demonstrated real CPU
optimization, isolated transfer and partial mixed-source learning; it has
not passed actual tactile separation quality, quiet retention, native stereo,
or representative DnR POC gates. The measured evidence points to unresolved
real nuisance generalization, phase-sensitive physical preservation and
tactile objective alignment, not a license to replace the dataset or start
production training. Continue representative authorized data preparation
independently; any further model intervention must address a newly measured
cause rather than repeat these failed approaches.

### Shared local-bin evidence and independent tactile counterfactual

A single small local-band branch into the existing N1 DX and bounded
complex preactivations tests whether dense global hidden compression
discards local spectral evidence. Shared MLP over ±2 neighboring bins,
joint stereo signed real/imaginary and log-magnitude, frequency coordinate
and original detached causal hidden context. Zero-initialized final layer;
no separate renderer, waveform output gain or temporal lookahead. 438
trainable parameters, every existing global/N2 parameter bit-identical
frozen. Actual parent output error2.98e-8; nonzero output gradient step1,
local projector gradient0→.0157 step2, actual trained stream4.47e-8/future0.
Zero observation, endpoint and rho bound verified after training.

Same exact fixed train pair/three SNRs,120 fresh Adam updates:
parent FX wave error1.549/.999/.766→.761/.614/.551; actual quiet strict
0/6,1/6,1/4 (2/16), not better than width16 full N1 overfit3/16.
Quiet digital energy ratios1.336/1.302/.512×clean, inactive false energy
12.55/4.908/2.704, considerably reduced from parent but not reliable
physical retention. Same model-scope CPU timing under concurrent cloud
work: 1.253s median processing .714→.785s, about1.76→1.60× real-time
throughput; input-call median1.46→2.05ms, P95 8.07→6.94ms, max113→87ms.
Observed scheduling contention, no latency qualification; existing WOLA
lookahead and capture/packetization separate. Controlled stereo swap
.00477 and polarity.0264 errors explicitly nonzero.

Independent real renderer counterfactual (numerical receipt and
reproducer also preserved) on exact selected development cases:
at −18/−12, restoring exact physical FX while retaining projected nuisance
residual still yields approximately1039×/262× intended quiet energy and
zero strict retention. At −6, restoring the clean physical projection
while retaining residual yields15/16 strict blocks and1.14× clean energy
vs original0/16 and.032× clean energy. Thus weak-SNR residual nuisance and
moderate-SNR physical attenuation are distinct causes. Blank boosting
cannot fix both. A calibrated source-relative spectral envelope retention
and false-residual rejection objective comparison on the **same fixed
training-only pair** is now the last narrowly justified alternative; not
another architecture or claim of differentiable actual renderer, no
unqualified activation. See PRELIMINARY_LOCAL_BAND_RECEIPT.json and
PRELIMINARY_RENDERER_COUNTERFACTUAL_RECEIPT.json. No final test, native
hardware, representative DnR or production qualification.

### Final bounded loss-only counterfactual follow-up

No architecture change: identical complex-start width16, same exact fixed
training pair at three correlated gains,120 fresh Adam steps, N2 frozen.
Add one predeclared .5-weighted joint Gram objective to the existing
waveform/envelope and phase targets. In each real 20ms stereo training
window, jointly solve clean FX and DX coefficients from their two-source
Gram matrix (not two independent correlations). Target αFX=1, βDX=0 and
unexplained residual0, per-example normalized source-relative terms,
stable mixture-relative denominator with absolute floor. Valid measured
support: FX≥−70dBFS, DX RMS≥.001, determinant fraction≥.05; skip absent,
tiny or ill-conditioned windows to prior objective. No inference labels,
boost, arbitrary output normalization, or differentiable renderer claim.

Actual 120-update train-only result: valid support27/30 (9 per SNR),
minimum condition .933. Gram term1.704→.658, mean αFX .323→.784,
mean |βDX| .215→.0163, source-relative nuisance error .818→.0416.
However unexplained relative residual worsens .210→.400. Matched
original waveform errors .570/.439/.375→.527/.409/.361, modest.
Actual quiet strict1/6,0/6,0/4 =1/16 versus matched original3/16;
candidate quiet energy relative clean .505/1.483/2.113. Clean-inactive
false energy0/2.879/3.800. Thus improved projected source retention and
nuisance rejection do not establish actual tactile improvement.
Trained stream4.47e-8 and unchanged future prefix; N2 exactly frozen.
Joint projection mechanics tests recover known correlated α=.5/β=.2,
ideal clean target, and safely skip collinear/absent windows with finite
gradient.

Do not launch another diverse Gram experiment, widen again, activate a
model, or declare representative POC completed. This bounded diagnostic
sequence has established real optimizer/train-resume and causal inference
mechanics, genuine isolated role transfer improvements, partial
mixed-source learning and fixed-pair fitting, with specific phase-mask
representability, nuisance residual, physical attenuation and
unexplained tactile-alignment limitations. The final loss-only control
still failed actual strict tactile recovery on even a correlated train
pair. Further effort should target substantially more legitimate
independent source diversity and a newly justified inference/objective
hypothesis, not repeated small-panel tuning. The independent final test
has not been used; the existing representative DnR and native stereo
qualification gates remain unchanged. No production training or release.

PRELIMINARY_GRAM_RETENTION_RECEIPT.json records the exact numerical
matched-loss comparison, support/α/β trace, raw receipt hashes and
regression evidence. All source metadata and public code preserved in
Git; authorized audio and private training weights remain outside it.
