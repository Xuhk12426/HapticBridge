# Offline teacher-assisted learning checkpoint (2026-12-29)

Owner's objective: establish credible mixed-source learnability before
expensive local training. No deployed changes, no 48-hour campaign.
Offline teacher may use future audio; deployed causal student must not.
SPEC.md unchanged. Current experiments use full source labels, clean-source
tactile targets, and actual unchanged NeuralLab observer, guard and renderer.

## Sources and reference models
The prior 1,039 usable records were expanded with 300 pinned original source
assets (100% acquired): 0 A.D. game voice commands and physical effects,
OpenTTD licensed OpenSFX effect files, and explicitly public-domain original
CC0 tracks. After combined audit 1,329 eligible records, 43 quarantined;
55.09 min physical, 46.96 min dialogue, 104.42 min music/percussion. No
protected music fetched or distributed. Source licensing, exact revisions
and SHA values are in evidence/semantic/teacher-sources.json and
evidence/teacher/corpus.jsonl.gz. Training and evaluation families separated.
Audio remains private.

Research references:
* BandIt: https://github.com/kwatcharasupat/bandit-v2, official multi checkpoint
  https://zenodo.org/records/12701995 (CC-BY-SA 4.0; no redistribution of weights).
* TIGER: https://github.com/JusperLee/TIGER; weight card
  https://huggingface.co/JusperLee/TIGER-DnR (Apache 2.0 checkpoint);
  paper https://arxiv.org/abs/2410.01469.
* DBS-TIGER: https://github.com/JusperLee/Dynamic-Band-Splitting and
  https://huggingface.co/JusperLee/DBS-TIGER-DnR (Apache 2.0).
* Pretrained cinematic separation uses speech/music/effects targets, not
  exact game physical significance; direct tactile supervision remains
  necessary. Model size constraints apply only to the eventual deployed
  student, not these offline references.

## Reference experiments and native semantic guidance
Official 37,022,688-parameter BandIt v2 multi model, four CPU workers,
176.1 s for 275.2 s audio, exact optimized/unoptimized output parity,
silence null checked, full 171-measurable held-out same-side panel:
8/171 strict, 0/85 quiet. V2 26/171, clean-informed direct 161/171.
DBS-TIGER 1,013,535 params, official model, 4 threads ~1.84 s median per
0.8 s clip; first 24-case predeclared balanced subset strict 2/24,
quiet 0/12. TIGER 1,407,282-parameter effect branch, 3/24, quiet 0/12;
same set V2 5/24. Not adequate to use pretrained stems alone.

Astra High saved predictions on a small eight-scene blind semantic panel.
8/8 exact role sets, each role 6 true positive, 0 false positive/negative.
Physical onset within 100 ms on 3/6, within 5 ms on 0/6. This is promising
semantic annotation evidence, not waveform separation or tactile fidelity.
The task hit the Codex usage limit after saving the artifacts; the exact
native listening route was not independently verified. Native Dot route
rejects GPT-6.3 Astra with the ChatGPT account; no attempts to bypass or
use it after the owner explicitly prohibited additional calls. Semantic
annotation evidence, keys, hashes and predictions saved in evidence/teacher.

## Transfer and direct tactile supervision
An initial frozen TIGER mask-decoder fit used 553,557 trainable parameters
on a 72-scene training / 18-scene development cache, 200 steps, with source
magnitude and envelope targets. Source-only model training first failed
on an infinite derivative at zero envelope; corrected with epsilon,
successful actual backward preflight and domain-balanced sample selection.
The completed decoder transfer did not improve the short held-out result
(3/24 normal+quiet, quiet 0/12). Frozen pretrained encoder features were
retained, not reset or replaced.

The direct tactile decoder reuses the same pretrained latent features,
72 ground-truth physical source training targets, matching nuisance-only
counterfactuals, and mix observer state. 646,591 trainable decoder
parameters, 600 updates per arm, identical seed/primary data/batch sequence.
Both arms use clean-source labels; one also receives the eight Astra role
annotations as an auxiliary clip-level BCE term (.15), no invented fine
timestamps or magnitude labels. Dev median amplitude returns to near
1.0 in both arms, but aggregate dev loss/classification is not acceptance.

The unseen contextual test excludes **all** Astra annotation recording
families (not merely exact clips). Training families, annotated groups and
test groups do not intersect. Same physical events over simultaneous
dialogue and music on a single grip; 24 pairs, 21 measurable. Three-second
mixture presented to the teacher, center 0.8s scored through actual renderer.
Separate short-context diagnostic uses identical scored PCM.

| model | strict/21 | relaxed/21 | relaxed quiet/9 | background attenuation |
|---|---:|---:|---:|---:|
| unfiltered V2 | 2 | 7 | 2 | 0 dB |
| clean-informed bound | 19 | 21 | 9 | numerical silence |
| no-Astra short | 1 | 2 | 0 | 17.76 dB |
| Astra short | 1 | 2 | 0 | 16.56 dB |
| no-Astra contextual | 0 | 5 | 2 | numerical silence |
| Astra contextual | 1 | 5 | 2 | 35.18 dB |

Relaxed metric (.5–1.5 paired amplitude, cosine >=.65, onset within
20 ms, off-target ratio <=1) is only a predeclared prototype diagnostic.
It does not replace strict production acceptance. Both original arms fail
the preliminary criterion, so cannot yet distill or start full training.
Long-context output improves event retention compared to short, but the
encoder was initially trained with short context. Continue both same
decoder weights using long-context paired scenes and a balanced active-bin
target penalty; this is a continuation of the existing strategy, not
another model architecture or restart.

All teacher and candidate weights/checkpoints stay private;
only verified source metadata, code, JSON scores are committed.
