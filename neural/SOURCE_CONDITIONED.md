# Source-conditioned acoustic teacher and established datasets (research only)
 
Continuation from d3d47273dbbc3a9a259da956b15389fb6877ae99. SPEC.md is unchanged. No production acceptance, deployed model, student distillation or 48-hour launch.

## Measured foundation selection

Astra saved the verified AudioSep loader before stopping. Dot ran three pretrained models on exactly the same frozen 24 paired development scenes (21 measurable, nine quiet), through the real NeuralLab observer, guarded direct tactile representation and strict renderer scorer. All model inference uses mixture alone. The held-out validation panel was frozen separately; no clean identity or nuisance-control inference is used by the model. Positive extraction = SFX output; negative = mixture minus speech and music; hybrid = mixture phase plus role-energy posterior, retaining a proportional unexplained residual. No model changes listening audio.

| Method | Strict /21 | Quiet /9 | Relaxed /21 | Nuisance reduction |
|---|---:|---:|---:|---:|
| V2 | 4 | 0 | 6 | 0 dB |
| Bounded clean reference | 18 | 9 | 21 | clean control |
| DBS-TIGER positive | 2 | 0 | 4 | 74.79 dB |
| DBS-TIGER negative | 1 | 0 | 4 | 74.85 dB |
| DBS-TIGER hybrid | 1 | 0 | 4 | 71.50 dB |
| MVSEP positive | 4 | 2 | 7 | 58.78 dB |
| MVSEP negative | 4 | 2 | 7 | 57.08 dB |
| MVSEP hybrid | 3 | 1 | 8 | 55.41 dB |
| AudioSep positive | 1 | 0 | 3 | 4.55 dB |
| AudioSep negative | 0 | 0 | 3 | 11.24 dB |
| AudioSep hybrid | 0 | 0 | 5 | 9.03 dB |
| MVSEP learned bounded calibration (step 500 selection) | 5 | 2 | 7 | 29.50 dB |

This modest development-panel advantage is **not** credible generalization. A resampling-only control (48→32→48 and 48→44.1→48 kHz, no model) preserved V2's 4/21 strict and 0/9 quiet: the lost events cannot be explained by resampling alone in this panel. These tests were hard-panned, so they do not qualify stereo spatial preservation or above-16 kHz AudioSep analysis. A direct observer comparison found MVSEP physical source level missed the 0.008 threshold in 40–53% of active target fields; onset/rise failures also occurred. The source adapter learns separate bounded per-band level and rise combinations using mixture observation, positive/negative/hybrid candidates, and explicit nuisance evidence. The guard remains authoritative. It uses 80 training scenes, 600 optimizer updates, and clean targets; the nuisance-only control and clean audio are never inference features. Exact original learnability and production gates remain intact.

**Unseen evaluation:** 32 paired scenes (30 measurable, 14 quiet) in different recording families. V2 2/30 strict, 1/14 quiet, 5/30 relaxed. MVSEP positive/negative 2/30 strict, 0/14 quiet, 4/30 relaxed, 10.6–10.7 dB nuisance attenuation. Learned adapter 1/30 strict, 0/14 quiet, 4/30 relaxed, 10.62 dB. Clean-informed bounded reference 29/30 strict, 14/14 quiet. Reject this candidate. The likely deficiency is domain-dependent separation and quiet source estimation, not a proof of representation failure. New broader training is in progress; the exposed validation panel must not be used for selecting the next candidate. Fresh family/game evaluation required.

## Documented models

- DBS-TIGER: https://github.com/JusperLee/Dynamic-Band-Splitting pin ff526463a58ee0278e7bd05c4b8bce112b743e34; weights SHA-256 3d8205743f2a6f5a6704f5d4104d7cf5bf7bf02dab2fd728da31f4c69225cadb. DnR v2 training overlap possible with FSD50K/LibriSpeech; not independent pretrained validation.
- Cinematic MVSEP HTDemucs: https://github.com/ZFTurbo/MVSEP-CDX23-Cinematic-Sound-Demixing release v1.0.0, commit aaa75640d8fd68418948fe4cd2c2d263d042cbb9, dnr.th SHA-256 dbb4db154df7e45a5cb72d1659c48937e757f6d6b0eef8ca4199e6e38f8d8f37. 26,897,226 parameters, music/SFX/speech. Restrictive weights-only loading; original author model, deterministic no shifts. Research, not redistribution review.
- AudioSep: https://github.com/Audio-AGI/AudioSep pin 944583f18b84589dc965de3ad77525c945334252, model-linked Apache-2.0 checkpoint https://huggingface.co/nielsr/audiosep-demo revision 9188caa202a0d31845367e4dad8bb5549eddb4ba; see AUDIOSEP.md. Dot evaluates fixed category prompts, not identities. Native stereo MVSEP extraction is implemented separately for captured gameplay.

## Established corpus (actual downloaded, audited, not hypothetical)

Official FSD50K metadata and ground-truth archives: https://zenodo.org/records/4060432 and https://fsannotator.upf.edu/fsd/release/FSD50K/. Select physical and spoken categories only (exclude labeled mixed speech/effects and musical content), cap samples per uploader, balance categories, require individual CC0/CC BY. Pinned Fhrozen/FSD50k full WAV mirror rev ccf1acaff12f3f4a4c10052dddafbb6d22152c9b. 512 downloaded, 509 passed checks (457 effects, 52 dialogue; 267 uploader families, 4,030s). Three quarantined. MLS https://openslr.org/94 and https://huggingface.co/datasets/facebook/multilingual_librispeech publisher-restructured train rows: 96 passed, 24 speakers, 1,401.6 s; multiple languages, read speech not game dialogue. The merged audit checks cross-source duplicate fingerprints; the source manifests omit local paths in committed evidence. Original bandwidth/sample rates preserved in source files. MLS source is Opus (not original WAV); FSD50K is mono per publisher. Do not claim stereo richness from mono data.

DnR v3 https://github.com/kwatcharasupat/divide-and-remaster-v3 uses FSD50K, multilingual speech and FMA music; mixed stems may contain protected musical works, even when permissively licensed. Do not fetch full music-containing archives under project rules. MUSAN music similarly requires per-work rights screening; Commons Voice has separate corpus/voice terms and no blanket acquisition. BattleSound https://sites.google.com/view/battlesound has PUBG mixtures and 0.5s hard labels, 16kHz mono; its project page does not establish underlying game/voice content rights for this use. No media acquired. Neither coarse labels nor video establish exact tactile targets. Eligible YouTube/direct streams require both platform permission and soundtrack/recording rights; no arbitrary downloads. Existing verified CC0 music remains supplementary.

Gameplay recorder is an isolated research tool: locally run MIT licensed real games, post-game-mixer audio tapped through a WebAudio AudioWorklet and separately timed licensed overlays, sample-aligned role sum, exact clock gap accounting and screenshot/telemetry. No full video retention. At this checkpoint actual playback and screenshots observed, but first captures failed strict sample-clock continuity. Further capture validation is ongoing, and no gameplay improvement is yet claimed.

## Reproducibility
From repository root with CPU Torch 2.7.1, scipy, numpy, soundfile, demucs 4.0.1, documented AudioSep dependencies, and the current .NET SDK/NeuralLab build. Set HB_DOTNET to verified dotnet executable and PYTHONPATH to pinned DBS upstream checkout. Use a dedicated bounded workspace outside the repository. Restore the original audited corpus from teacher_restore_corpus.py. Example:
```sh
python neural/teacher_source_conditioned.py panel CORPUS DEV --count 24 --split dev --seed 922018
python neural/teacher_source_conditioned.py panel CORPUS TRAIN --count 80 --split train --seed 922019 --diverse
python neural/teacher_source_conditioned.py panel CORPUS HOLDOUT --count 32 --split validation --seed 922020
python neural/teacher_source_conditioned.py infer DEV MVSEP_DEV DNR_TH --kind mvsep --seconds 2.4 --threads 4 --batch 4
python neural/teacher_source_conditioned.py score DEV MVSEP_DEV
# Repeat infer/score for TRAIN and HOLDOUT, with matching caches.
python neural/teacher_source_adapter.py fit TRAIN MVSEP_TRAIN DEV MVSEP_DEV ADAPTER --steps 600 --threads 4
python neural/teacher_source_adapter.py evaluate HOLDOUT MVSEP_HOLDOUT ADAPTER/best.pt RESULTS
python neural/established_acquire.py CORPUS FSD --fsd 512 --mls-per-language 0
python neural/established_acquire.py CORPUS MLS --fsd 0 --mls-per-language 24
```
Audio stays outside Git, as do upstream weights and model checkpoints. Use the exact panel hashes and result rows in evidence/source-conditioned. The FSD50K/MLS script resumes downloaded rows via SHA identity and storage caps; it caches signed URLs only in local request records, not project evidence. The expanded sampler randomizes each role independently (old modulo family selection correlated effect and music families) and balances original game recordings and established datasets. Native stereo capture and an additional per-game training panel are supported in the research harness. No C# production changes.
