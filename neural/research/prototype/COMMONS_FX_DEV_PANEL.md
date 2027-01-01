# Out-of-corpus development FX acquisition and clean-renderer support

The primary current FX development bank relies on FSD mirror sources. A second development-only cohort challenges corpus/recording shortcuts; it does not replace frozen DnR representative qualification or the existing first development panel, and is never consumed for optimizer updates.

Metadata-first freeze: 35 individually identified original Wikimedia Commons sound recordings; 30 selected (six declared independent creator/uploader clusters each for footsteps, impacts, mechanical motion, engines and environment). Source rights are direct per-file own-work declarations, CC0, PD-self, CC BY 3/4 or CC BY-SA 3/4, with original attribution and revision records preserved. Share-alike assets remain evaluation-only. Exact normalized author/uploader aliases were compared against 51,197 publisher FSD metadata records covering dev/eval and known legacy/expanded indexed FX families. No known identities overlapped; undocumented cross-platform pseudonyms cannot be ruled out.

Primary source: https://commons.wikimedia.org/w/api.php (imageinfo, original SHA1/bytes, license, description, author and source, revision pin). Frozen panel SHA256 `6ebf7c514fa4718bdba1eea2b2c23e8414a5aac75db7f37bf0c2ddff0729f7e6`. Metadata target 36,760,939 bytes / 744.781 s; not acquired-media evidence.

**Actual verified checkpoint:** 16/30 originals and declared creator clusters, 8,106,247 bytes, 225.982678 s native decoded duration, 8 stereo. Distribution: footsteps 6, impacts 6, mechanics 3, engines 1, environment 0. Rights: PD-self 2, CC0 3, CC BY 4.0 1, CC BY-SA 3.0 4, CC BY-SA 4.0 6. All exact expected publisher SHA1/size, local SHA256, single-stream native decode, generator schema pass and zero prior raw SHA overlaps. One publisher duration estimate for the IBM keyboard recording was 0.384 s higher than native decode; seekable container timebase and exact file/pipe PCM agreement established the true 35.336417 s. No normalization or intensity-based source-selection applied.

The official file origin returned HTTP 429 during acquisition. A bounded sequential retry after approximately one minute returned Retry-After: 600; all new retrieval stopped immediately. Fourteen frozen assets remain pending. Respect publisher cooldown; do not bypass throttling or substitute sources. Resume from original verified bytes and frozen metadata only when publisher timing permits.

Independent metadata review identified compound scenes (forest steps plus crickets, rain/thunder/wind, drive belt and blower), authored Foley steps, and one clicker with unintended unknown first noise. Pre-score review explicitly marks these. Preserve the panel and strata; broad physical/nonmusic status is not verified tactile relevance or proof of quiet-effect support.

## Pre-score actual clean renderer support

`score_independent_commons_fx.py --mode freeze` draws once deterministically per acquired original in frozen panel order, existing generator/role-neutral gain policy, using the identical existing Phase1 WOLA timeline/PCM/actual NeuralLab renderer. No trained model is loaded. All 16 yielded a valid frozen source draw. Clean reference hashes and exact renderer identities are pinned before model outcomes; 14 missing original recordings remain visible.

|Category|Available / frozen|Active supported families|Quiet supported families|Active blocks|Quiet blocks|
|--|--:|--:|--:|--:|--:|
|Footsteps|6/6|6|6|139|87|
|Impacts|6/6|5|4|179|31|
|Mechanics|3/6|3|3|76|28|
|Engines|1/6|1|1|95|55|
|Environment|0/6|0|0|0|0|
|Total|16/30|15|14|489|201|

105 directional blocks and 72 active onsets; the clap had no clean renderer output and remains in the panel, not cherry-picked away. This proves support denominators only, not learned retention or qualification. The 30-family/20-quiet-family FX minimum is unmet on this partial panel. Existing first development gate and production thresholds unchanged.

The separate score mode requires the exact frozen support receipt, source/index bindings, evaluated checkpoint hash, stage, same renderer and exact regenerated source/clean-reference hashes. Uses existing strict/quiet/family-macro, direction, timing, false output and invalid PCM metrics. Reports corpus category and predeclared ambiguity strata; FX-only score cannot stand in for nuisance rejection or full Phase1. No model inference started on this cohort while primary N1/N2 optimization was active.

Private source index SHA256 `d8587ed695c77fc047976ce3115bace0b9a196472c4dc0ea69724a2cd6e85f7e`; verified private recovery archive SHA256 `a84f637e82a2b9ce101339ae5df591abc4f838cfdb9318632e4d4d879d304867`; private pre-score renderer support receipt SHA256 `9077cd5736ad4c0ddb41384d097926f2993099412a3b5eb1f2297dce398362d4`. The archive includes primary publisher metadata, frozen panel, verified original files, pre-score review, scripts, logs and acquisition/index validation receipts (no source waveform in Git).

## Exact mixed-deck continuation score adapter

`score_commons_continuation.py` preserves the original clean support freeze and requires the exact evaluated continuation checkpoint, original evaluated parent checkpoint and canonical original development-plan bytes, original parent configuration, current actual continuation/deck source hashes and schemas, exact ordered base/additive train-only indexes, unchanged renderer/Core/profile, and a separately hash-pinned actual evaluation metrics receipt matching the selected checkpoint state. It checks original dev-plan coverage and unchanged gate consistency, plus exact old-bank SHA/identity/alias separation without waveform decode. Validation-only mode performs no model forward or scoring. Four metadata-only tests passed (including nonmultiple final evaluation boundary and rejected schema/config/renderer/receipt/plan/index mutations); these are contract mechanics, not actual continuation inference evidence. Actual score mode requires an explicit preregistered single-checkpoint plan (`stage`, checkpoint and metrics hashes, clean-support panel hash, purpose `independent FX diagnostic; no tuning or checkpoint selection using these outcomes`) pinned before score. Do not evaluate multiple candidate checkpoints and pick the best on this development cohort. No continuation model outputs have been evaluated here.

## Publisher-cooldown resumption to 23 originals

After the full explicit first 600 s cooldown, sequential retrieval acquired seven more pinned original recordings before another HTTP 429 with Retry-After: 600. Stop repeated retrieval; next permitted attempt no earlier than 2027-01-01 16:25:34 UTC. New verified index `4f5600cbe47ca5b05a56ec6afadf555df881f28475a4e755a3729e387c612087`: 23/30 source-disjoint original creator clusters, 18,577,509 bytes, 428.977571 s, 13 native stereo. Rights provenance and source/hash closure reverified; no prior known byte overlap. New private recovery archive `d7032edd9b6bd95244979de27899015160fd74844431474077dc1e9923c0781b`. The 7 pending recordings are 1 engine and 6 environmental originals, not substitutes.

Actual clean support receipt `bfd9f335d5c62840fe8a945003961bed50ec206f44fd75e517c90b7073cfbdf7`; every prior 16 source mixture hash, target hash, score interval, clean reference hash and support record was regenerated identically. No model loaded. New overall: 23 realized, 20 supported families, 17 quiet-supported, 794 active and 230 quiet blocks, 124 directional, 98 onsets. Mechanics now 5/6 supported and 4/6 quiet (169/55 blocks), engines 4/5 supported and 3/5 quiet (307/57 blocks). Three realized silent references remain in the cohort. Even all remaining 7 being active cannot make this standalone 30-family support target pass; this is an additional corpus diagnostic, not a substitute for the broader original independent-support gate. The original 30 source metadata panel remains frozen.
