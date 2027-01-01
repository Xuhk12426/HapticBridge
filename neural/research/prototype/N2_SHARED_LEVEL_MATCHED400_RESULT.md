# N2 C1 matched ordinary vs level-balanced: actual +400 result

**Scoped Phase 1 research; both arms fail joint physical preservation/nuisance rejection.** No phase transition, production model acceptance, broad conclusion about all data balancing, or further N2 training authorization. Parent/evaluated checkpoints remain preserved.

## Exact lineage and execution

Both arms ran 400 successful additional Adam updates (400 attempts, global Adam 600) from the same verified zero-local-step renderer-evaluated Adam 200 baseline `ea85edd9ed3eb248e3edc2548ee8ee9b3c8c4f32e222084fc7df63c09213ab0a`; original model/optimizer ancestor `5d5a113d643f207fc07573d7f4332dc8d29c78b31f7685fc36810db99e91ae0e`. The frozen evaluation panel digest is `ab11429c964102aff504f081de86b61d2be44e6305bce66b3729fc57db460f5a`, exact metadata-equivalent recovery QA DB `aa189a46f1c10f151f32562e943ecc760094b2876143c08a904a88cc2a7ad5ef`, level plan `9eddae9ad50c1f564c342676cd0baf12f4b5d252a2f8cb635c96782a8b89f01e`. Both use the same 9.124h bank, original architecture, objective, seed, optimizer, unchanged renderer, evaluation plan, budget and cadence. Independently compared exact config objects: only `design`, `selection_schema`, `candidate_geometries` differ. The sampler changes source selection/placement and exposure together, so this is a comparison of the registered selection interventions, not an isolated causal estimate of loudness effects.

- Ordinary mixed-deck +400 checkpoint `5ccb381212fe831d5919444c40cdd51f469bd09a2fe7f4bc9f06228c6e3ed052`.
- Level-balanced +400 checkpoint `a6178b3832b20c6a2db53b9171804173de2724842971a6c5aaa32e6c9843c6f5`.

| Actual unchanged renderer (frozen dev) | Adam 200 parent | Ordinary +200 | Ordinary +400 | Level-balanced +200 | Level-balanced +400 |
|---|---:|---:|---:|---:|---:|
| Strict FX /2713 |1089|14|19|4|23|
| Quiet FX /1196 |688|8|8|0|11|
| Onsets /271 |218|—|129|80|115|
| Music pooled attenuation dB |24.25|—|9.387|15.923|35.889|
| Music positive-family median attenuation dB |0.106|11.129|10.092|12.749|9.862|
| Unsupported FX output blocks |11|4|2|—|10|
| Unsupported music output blocks |801|360|294|—|374|
| Invalid PCM |0|0|0|0|0|

Dashes indicate figures not needed for this report, not missing tests. Both +400 checkpoints have zero unavailable frozen rows, zero invalid and zero silent-baseline false-positive clips, but substantial unwanted activity and negligible actual tactile retention. No directional-eligible groups in this isolated panel; no directional-preservation claim. Strict counts, pooled dB and family-macro results are separate metrics. Music pooled energy can be dominated by large baseline sources; it is not a generalization statistic.

## Independent paired family audit

Computed from exact checkpoint-stored actual renderer row receipts, using the existing `paired_family_learning.py` matched-family bootstrap (10,000 replicates). No media decode, model inference or new renderer run. Each interval is an exploratory paired family-cluster interval on this reused development panel, not a new independent qualification claim.

| Balanced minus ordinary, +400 both | Independent supported clusters | Mean family/median difference | Paired 95% interval |
|---|---:|---:|---:|
| Strict physical recall |44|−.001915|[−.009391,+.003800]|
| Quiet recall |40|−.002817|[−.011222,+.003820]|
| Onset recall |41|−.070226|[−.150991,−.001259]|
| Nuisance attenuation (median dB) |10|−.23016|[−4.04896,+13.87211]|

Balanced pooled music attenuation is 35.889 versus ordinary 9.387 dB, but independently supported family medians are 9.862 versus 10.092 dB, and balanced yields more unsupported music outputs (374 versus 294). No meaningful joint benefit. The onset contrast favors ordinary in this diagnostic. Direction support is zero and no orientation result can be inferred.

| Ordinary +400 minus original zero-local-step parent | Family clusters | Difference | Paired 95% interval |
|---|---:|---:|---:|
| Strict recall |44|−.592361|[−.709861,−.472853]|
| Quiet recall |40|−.676289|[−.797705,−.547086]|
| Onset recall |41|−.306123|[−.447327,−.159920]|
| Music median attenuation (dB) |10|+9.98633|[+4.05624,+18.59773]|

Ordinary +200→+400: strict +.005255 [−.000605,+.013044], quiet +.005584 [−.002096,+.017320], onset −.011780 [−.044571,+.018912], nuisance median −1.03741 dB [−8.27468,+3.72086]. All intervals include zero. Thus neither matched400 arm demonstrates joint improvement or convergence; ordinary also suffers substantial effect collapse, not solely unbalanced exposure at one early boundary.

Balanced +400 versus zero-parent previously had family-macro strict change −.594277, quiet −.679106, music median +9.75617 dB; the corresponding paired intervals show large losses in strict/quiet retention despite better median nuisance rejection. The original parent itself is a retained comparator, not a qualifying deployed model.

## Actual exposure and confound correction

| 400-step exposure | Ordinary | Level-balanced |
|---|---:|---:|
| FX distinct originals / independent groups |358 /326|301 /269|
| FX quiet-tail draw count |103|51|
| Music distinct originals / independent groups |69 /20|69 /20|
| FX native median dBFS |−35.061|−27.594|
| Music native median dBFS |−22.921|−22.679|
| FX post-gain median dBFS |−48.971|−41.478|
| Music post-gain median dBFS |−35.814|−35.440|
| FX/music requested shared-native placements |0 /0|200 /200|
| FX/music actual matched native strata |0 /0|128 /129|
| Last50 mean clean-relative spectral loss |.195807|.188302|
| Last50 mean aligned waveform loss |.194408|.183911|

Level balancing materially narrows the observed native role median gap from ~12.14 to ~4.92 dB, and post-gain gap from ~13.16 to ~6.04 dB, while retaining some unweighted quiet examples. It does not remove all level or corpus confounds, and the two selection strategies differ in FX diversity and quiet-tail exposure. Thus the result specifically challenges the sufficiency of this measured intervention; it is not proof that level/activity/corpus confounds do not matter, that all balanced training strategies fail, or that the selected network lacks capacity. The lower balanced conventional loss does not predict tactile quality.

## Decision and next discriminating action

Pause both after the paired verified boundary; preserve exact model/Adam/RNG and evaluations. No additional level, gain, optimizer or capacity sweep. Do not switch the default or advance curriculum based on pooled attenuation. The independent H4 matched N1 causal-output envelope/attack experiment is running separately; preserve that exact protocol. If H4 shows simultaneous retained physical/quiet output and nuisance improvement, examine a separately preregistered N2-specific transfer of its bounded objective, with actual clean non-dialogue input, correct FX target and absent music residual penalty. Require independent training-only gradient and actual renderer preflight, fixed coefficient, matched ordinary control from exact Adam200, and appropriate primary/extension independent evaluation; N1 coefficient/results cannot establish N2 efficacy. If H4 is unsuccessful or inconclusive, prioritize one bounded source-local semantic supervision hypothesis as documented in `SONY_SEMANTIC_SUPERVISION_RESEARCH.md`, not blind duplication of the envelope branch. Any future continuation must first satisfy the research register, prospective methodology gate and independent assumption review.

No production thresholds changed. No representative official DnR qualification, user laptop execution, model activation, release or actual controller claim.
