# N1 H4 tactile-envelope auxiliary: actual matched +200 result

**Scoped Phase 1 research: no demonstrated joint benefit; preserve both checkpoints and stop this registered comparison at its paired interim boundary.** The preflight established useful gradient sensitivity but not renderer equivalence. The actual training comparison establishes no material advantage from this specific auxiliary under the tested population, objective, checkpoint and budget. It does not demonstrate convergence, neural architecture infeasibility, or the impossibility of tactile-aware supervision.

## Exact lineage, controlled execution and recovery

Both arms start from the same actual evaluated N1 retention-parent checkpoint `d24c0d78005c8f817bc58df237bc7fedc08f1ab67c998d107b3f7d5a9cd180b9` (global Adam 920), same expanded source bank, original signed-complex full-band stereo model and regular base objective, Adam, seed, role deck and gain/geometry. Only the selected residual RMS envelope and signed adjacent-5ms RMS delta auxiliary differs, with N1 target clean MX+FX and absent residual nuisance term. The coefficient was fixed from actual train-only preflight to .48520151474070805; see `N1_TACTILE_ENVELOPE_AUXILIARY_PROTOCOL.md`. Original preflight SHA `516c387258cd48ceae8a856f5b6501e936e1ada6bf676069c5a6699851d9cf05`. Following cloud reset, both exact +100 states were restored; conservative recovery-only runner cadence50→25 was independently reviewed, preserving original states, exact model/Adam/RNG/history/evaluation and discarded next-update clone equality. Migration receipt SHA `c65d14808491ceb2d931c39d59a4542e3e5892301dc7faec3b09316522633c89`; no accepted additional training step at migration. Derived preflight SHA `41ec61426f632abf8b9b47b5830021de3969cf19ad77de67614536a1c4f0f956`, same actual preflight data/result, only documented runner/plan metadata binding change. Evaluation remains at the original +200/+400 boundaries.

- Control +200, global Adam1120 SHA `eb61292f5514161845c2fc8b0d725b3cb3415555074ae292c5c243dbc09d536d`.
- Candidate +200, global Adam1120 SHA `40bb1980cb62390e32af12b85467b12a770df318f601f35e999ab2372bebd3e6`.
- Independent exact paired history check: 200 attempts/200 successful updates each, source/geometry/history exposure SHA `4672ba57c93f5915e9822b174d1395fb38f6fb2c502ea76b3fcfb1c144682ed3`, equal frozen parent evaluation and original dev plan. No final test or fresh extension read.

| Identical actual continuation exposure | Speech | Physical effects | Retained music |
|---|---:|---:|---:|
| Successful source draws |200|200|50|
| Distinct original recording keys |191|185|43|
| Conservative independent components |42|176|20|
| Actual source crop duration, s |185.202|166.551|44.586|
| Source crop overlapping scored span, s |134.601|120.164|34.142|
| Total scored scene duration, s |204.460|198.450|51.790|

Music is retained by N1, not suppressed; N2 owns music separation. Repeated or overlapping inspected crops do not imply independent new recordings or new audio duration. Speech 191 and FX185 recording keys were new relative to the selected original parent exposure; music29 new. DnR representative qualification remains separate and unmet.

## Actual unchanged digital renderer

| Frozen primary dev metric | Retention parent | Ordinary control +200 | Tactile candidate +200 |
|---|---:|---:|---:|
| FX strict/2713 |1602|153|136|
| FX quiet/1196 |522|64|64|
| FX onsets/271 |204|155|162|
| Music strict/550 (N1 should retain) |94|24|23|
| Music quiet/171 |24|7|7|
| Music onsets/139 |80|50|52|
| Music digital attenuation dB (undesired) |1.708|3.984|4.311|
| Speech pooled digital attenuation dB |.246|5.164|5.095|
| Speech positive-family median attenuation dB |6.247|15.563|15.824|
| Speech unwanted positive blocks |1880|1626|1646|
| Speech unsupported active blocks |1228|1037|1052|
| FX unsupported active blocks |27|28|27|
| Music unsupported active blocks |55|35|37|
| Invalid examples (all role groups) |0|0|0|

Both +200 arms have zero unavailable rows and zero entirely silent-baseline false-active clips. All eight positive-baseline speech components have positive attenuation for both arms; four attain ≥15dB in either arm; candidate improves three and worsens five relative to control (component difference range −.951..+.298dB). The weakest family is approximately 3.83dB candidate versus 3.91dB control. The largest baseline speech family contributes 67.56% of baseline energy, while the largest candidate residual contribution is over 90%; neither pooled nor family-median score alone represents the actual distribution. The existing production requires simultaneous preservation and suppression and has not been met. No directional-eligible FX group in this isolated panel; for retained music both arms have one retained and four reversed out of 60 directional blocks, compared with three parent reversals. Direction is not qualified.

## Independent paired family analysis

Exact checkpoint-stored actual renderer rows were compared using existing `paired_family_learning.py` family-cluster bootstrap (10,000 replicates). No new media decode, model inference or renderer execution. Intervals are exploratory paired uncertainty on the reused development panel, not a fresh confirmatory generalization claim.

| Candidate minus control, +200 both | Supported independent groups | Mean family/median delta | Paired 95% interval |
|---|---:|---:|---:|
| FX strict |44|−.001492|[−.010820,+.008491]|
| FX quiet |40|−.003312|[−.019701,+.009817]|
| FX onset |41|+.005261|[−.006911,+.017162]|
| Speech median attenuation dB |8|+.260765|[−.729452,+.297915]|
| Retained music strict |10|+.001205|[−.006710,+.011713]|
| Retained music quiet |9|−.106481|[−.333333,+.013889]|
| Retained music onset |10|+.016202|[−.005114,+.040737]|

All intervals span zero. FX and retained music strict/quiet readouts and speech nuisance metrics do not demonstrate joint improvement. The modest onset difference is not sufficient. Retained music family quiet decreased from .16561 to .05912 although pooled quiet counts are equal; do not hide that distributional difference.

| Candidate +200 minus exact retention parent | Groups | Delta | Paired 95% interval |
|---|---:|---:|---:|
| FX strict |44|−.383483|[−.491447,−.275329]|
| FX quiet |40|−.299581|[−.400881,−.202420]|
| FX onset |41|−.133829|[−.207136,−.069270]|
| Speech median attenuation dB |8|+9.577193|[+1.848326,+20.083968]|

Ordinary control versus parent similarly regresses strict −.381991, quiet −.296269 and onset −.139090 while speech family median improves +9.316429dB. This documents a destructive objective/optimization tradeoff, not an across-role learning success. The old retention parent is a comparator, not a model to deploy.

## Actual learning curve and decision

The selected auxiliary is mathematically active. Mean actual last50 training primary spec/wave losses: ordinary .179072/.175714 versus candidate .181462/.177790; first50 .189457/.187095 versus .190059/.187584. Candidate auxiliary physical RMS falls .078929→.061313 and adjacent-delta .015892→.010833, but nuisance envelope rises .097225→.104983. Ordinary computed-but-not-optimized auxiliary last50 .061149/.010761/.104304. Median summaries are not a convergence test. Actual development waveform errors slightly improve candidate relative to ordinary for FX (.13503→.13164) and music (.26618→.26115), but tactile metrics do not; speech residual acoustic error .13855→.13863. Better acoustic reconstruction or decreasing local loss must not override the actual renderer evidence.

The preregistered continuation condition is a meaningful jointly favorable trend versus matched original control and parent, with both arms equal exposure and no asymmetric selection. That condition is not established at +200; stop **both** at the durable paired checkpoint, rather than spend the optional +400 run merely hoping convergence or tune the coefficient against this development result. This is a bounded negative/inconclusive objective experiment, not proof that continued training or other physically justified supervision is impossible. Do not transfer this objective blindly to N2, widen architecture, reduce the full-band signed representation, change renderer thresholds or tune the same exposed panel. Preserve both checkpoints and all failed evidence.

Apply the maintainer's new permanent research-engineering failure-trigger loop to the recurring separation tradeoff: reconstruct actual objective and competing hypotheses from first principles, use sufficiently broad current primary research spanning separation, semantic acoustic discrimination, tactile perception/actuation and real-time DSP, obtain initially unanchored independent recommendations, and preregister a new materially discriminating direction before another consequential adjustment. The Sony/SupCon reference review is evidence, not a required preferred solution. No new architecture or objective has been chosen by this report. Continue independently authorized data/streaming/N3 work where feasible. Existing acceptance criteria, representative DnR requirement, no laptop, no production training/activation and no release remain unchanged.
