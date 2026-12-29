# Final-prototype campaign checkpoint (Dec 29)
Source baseline: 1b3fd6859aa611b817324d878118f8d679600428. SPEC.md unchanged.
No live model activation, signed package, public release, or production claim.

## Corpus expansion
Reproduced all 565 previously eligible source recordings. Acquired all 494
new pinned files. The combined decoded/fingerprint audit retains 1,039 usable
recordings (952 train, 87 validation); 33 records quarantined in total.
36.09 minutes physical effects (previously 6.05), 45.68 minutes genuine dialogue
(previously 35.55), 88.26 minutes music/percussion (previously 56.37).
New sources: original Warzone 2100 licensed voice/effect data (official
README-LICENSING.md, COPYING.ORIGRELEASE and COPYING.NONGPL inspected; no
music or video from this game downloaded); BigSoundBank 92 individually
dedicated CC0 foley/field/percussion recordings with each source page checked;
seven original CC0 recordings with creator-specific public-domain dedication
and pinned Git blob identity. No protected music fetched. 22 isolated
percussion recordings are supplemental ambiguous hard negatives, excluded
from isolated semantic training by default: naturally identical percussion
and physical impacts cannot be distinguished from a single sound in isolation.
They may be included only in appropriately contextualized mixtures.
Related music aliases conservatively grouped together. All source bytes remain
private. This is still a development corpus rather than production-scale data.
For exact identities, licensing and partition see
`evidence/semantic/final-sources.json`, `final-corpus.jsonl.gz`, and
`final-acquisition.json`. The compressed corpus contains metadata only,
not audio. Paths normalized to base/extra directory names.

## Fixed same-corpus hard-negative ablation
Actual reference comparison to the preceding 1,500-step combined texture
model, same 86 held-out source identities and same reference energies.
New term: 0.5 normalized BCE on physical negatives during active
speech/music, doubled weights on the first two hops. It does not penalize
frames with simultaneously labeled physical activity. Unchanged network,
features, sample distribution, optimization steps and actual renderer.

| Metric | Previous | New |
|---|---:|---:|
| Physical frame precision | 72.52% | 81.94% |
| Physical frame recall | 97.29% | 87.31% |
| Normal physical clip retention | 41/43 | 10/43 |
| Quiet physical clip retention (measurable) | 27/28 | 6/28 |
| Dialogue attenuation, hard gate | 4.05 dB | 8.91 dB |
| Music attenuation, hard gate | 2.55 dB | 4.41 dB |

This **fails** the prototype decision: nuisance attenuation increases, but
the renderer loses physical effects. The fixed predeclared diagnostic
thresholds .25, .35, .50, .65 establish the failure is not solely a threshold
calibration issue. At .25, only 26/43 normal and 17/28 quiet effects survive;
dialogue/music attenuation is 6.31/3.63 dB. No threshold tested restores
the former retention while achieving useful suppression. Thus do not
increase negative weighting or train the unchanged gate for 48 hours.
Full report and matching paired-energy comparator in evidence/semantic.

## Reproduction
```sh
python neural/semantic_acquire.py BASE --expanded
python neural/final_acquire.py BASE EXTRA COMBINED
dotnet build tests/NeuralLab -c Release -m:1 -p:UseSharedCompilation=false
python neural/semantic_train.py BASE --features texture --diverse-crops --hard-negative --steps 1500
python neural/semantic_render.py BASE --features texture
python neural/semantic_render.py BASE --features texture --quiet
python neural/final_compare.py neural/evidence/semantic/combined-render.json neural/evidence/semantic/combined-render-quiet.json BASE/semantic/render.json BASE/semantic/render-quiet.json
python neural/final_threshold_probe.py BASE
python -m unittest discover -s neural -p semantic_test.py -v
```
Reference .NET 10.0.405, Python 3.12, PyTorch 2.7.1+cpu.
10 semantic regression tests passed; NeuralLab Release build 0 warnings/errors.
Cloud CPU-only (9 logical CPU, ~9.7 GiB RAM), 20 GiB scratch at attach. No CUDA.
Cloud scratch was empty at reattachment; do not assume its lifetime is
48 hours. Retain exact checkpoints privately and pin manifests for recovery.
Local 175 GB maximum and 25 GB free D-drive policy remains unchanged.

The expanded-data correction and mixed source-conditioned candidate are
separate in-progress experiments. Full production training not started.
