# H5 same-corpus preregistered bounded diagnostic (not a qualification)

The previous H5 was deferred without actual execution because all 85 DX/719
FX/20 MX indexed training groups had structurally disjoint constituent corpora.
The independent source review verified this on all eight indexes. No clean
same-scene DnR speech+FX pairing was available. Avoid repeating that panel.
This replacement uses exactly the prereviewed 12 FSD50K speech candidates and
12 existing original FSD50K physical effects (seven shared uploader pairs,
five additional groups per role, 17 total uploader groups). Same FSD ground
truth training partition, same original mono 44.1kHz PCM16 distribution format,
source-specific license/provenance; no audio from official or project
val/test/quarantine. Nine speech source hashes have historical train exposure;
the whole model may have encountered source relatives. This is not
unseen-family generalization. Metadata labels and numeric PCM QA do not
validate semantic purity; same uploader is not necessarily same microphone,
room, capture processing or underlying speaker. No protected music.

The question is location of accessible role information versus the actual
frozen N1 decision, not separation quality. Compare exact N1 parent d24c0d7,
ordinary eb61292 and envelope candidate 40bb198. No updates to these weights,
no separator optimizer, no release/activation, no DnR or production claims.
Build metadata-only run plan with exact source plan/receipt/index/protocol/code
pins and source identities. Assert each conservative bank leakage component
and each uploader (including both roles for the seven pairs) stays wholly
within its preregistered fold. Source failures remain listed; no replacement.

For every available exact isolated source use direct frozen generator
Phase1 geometry, true context, source gain/placement, no role-specific
normalization; same input and timestamps for all three checkpoints. Score the
actual 512/128 STFT analysis windows with full real scene support and
positive exact Hann-weighted spectral energy; select at most 16 by source
ID/frame stable hash before any activation. Current RMS bins and measured
ILD/scene occupancy/history activity bins define common support, matching
independently within each fixed fold. No matching on labels' acoustics or
checkpoint predictions. For actual roles balance frame counts by stratum
and round-robin contributor uploader groups. Report matched frames and
source/fold IDs, not frame pseudoreplication. Because all 24 sources are
native mono and duplicated stereo by the existing generator, this is not
native stereo or spatial effect qualification.

Use unchanged real Head.forward hooks: input features, entry and encoder
each use the same five-frame stack (four past plus current actually consumed
by temporal block); integrated bottleneck (encoder + SiLU temporal response)
and pre-output use current already contextualized activation. Fixed eight
frequency bins via average pooling and seeded Rademacher projection to 24
dimensions at every stage. Reduced diagnostic dimension avoids high capacity
on 12 source groups per role; projection can lose usable information and a
negative result cannot prove absence. Input projected features must match
exactly between checkpoints. Actual N1 residual energy fraction (postmask
/ input) is read from aligned STFT frame; threshold .5 labels speech as
suppressed versus retained, descriptive decision only, not tactile fidelity.
Report actual residual ratios by role and uploader, not solely classification.

Fixed linear logistic readout, weighted mean cross entropy + L2=1,
fit-fold-only standardization, equal role/uploader weights and 100 maximum
L-BFGS-B iterations. Three fixed uploader-disjoint folds, no model selection
or dev/test labels. Nuisance-only input controls measured level, ILD,
occupancies, applied gain and relative score position. 19 seeded null
permutations preserve fold structure: pair label swaps within paired uploader
groups; singleton labels permuted in fold. Re-match under each null, report
support failures and no formal significance. No corpus-only classifier is
needed because archive corpus is constant. Two descriptive analyses:
(1) all same-corpus matched support, (2) within paired uploader matched
role support; each fitted separately on its corresponding folds. If either
role is missing in a fold after matching, report insufficient for that
analysis; no replacement or relaxed post-hoc matching.

Interpretation preregistered: >10-point group-macro readout difference
relative to nuisance/null direction and across successive activation layers
is only a mechanism lead; actual lower decision score despite accessible
hidden role information suggests a head/training objective mismatch on this
panel. If scores follow nuisance control or differ greatly between broad
and paired sensitivity, inference is limited by source-production confounds.
If no matched support/weak readout, no conclusion about representation or
capacity. Report both role group macro scores and exact cohort sizes, all
null results, no pseudostatistical confidence from shared crossfit weights.
A positive role readout never proves physical-effect waveforms, texture,
quiet recovery or actual renderer performance. No curriculum advancement
from this diagnostic; any training change needs new preregistered evidence
and actual unchanged renderer qualification.

Independent source and code review and parent approval required before
actual forward/readout fitting. Synthetic shape/future-prefix/group matching
verification only may run first.

Primary data: https://zenodo.org/records/4060432 and paper
https://arxiv.org/abs/2010.00475 . Original architecture context:
https://arxiv.org/html/2609.23453v1 . FUSS explicit isolated reconstruction:
https://arxiv.org/abs/2011.00803 . DnR v3 corpus/role methodology:
https://arxiv.org/abs/2407.07275 . These do not establish our tactile goals.
