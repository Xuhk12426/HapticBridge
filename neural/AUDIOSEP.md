# AudioSep preparation and renderer baselines

Stopped at the owner's usage limit. The model loaded successfully and returned
finite waveforms on a noise smoke test. The real panel inference command was
interrupted during initialization, before any clip finished. No separator
scores, strategy comparison, adaptation, or deployment result.

[Upstream MIT code](https://github.com/Audio-AGI/AudioSep/tree/944583f18b84589dc965de3ad77525c945334252)
and [project-linked weights tagged Apache-2.0](https://huggingface.co/nielsr/audiosep-demo/tree/9188caa202a0d31845367e4dad8bb5549eddb4ba).
Verified checkpoint SHA-256
`37f1691fb067e2575f1ad1cfbfe44b7b3da18e52f33fcb2b0937b72952f11ba1`.
The loader uses the checkpoint's CLAP text encoder, projection and ResUNet30,
omitting the unused audio query branch. Input is the left grip alone,
resampled from 48 to 32 kHz. The three fixed prompts are identical on all
mixtures and controls. Inference writes their 48 kHz estimates in prompt order
and records each completed array's digest for resumption.

[Baseline evidence](evidence/audiosep-baselines.json.gz) covers two disjoint
source-family panels from the reviewed corpus, stage 2 same-side physical
effect plus speech and CC0 music, with paired nuisance-only controls.
NeuralLab used the unchanged guard and strict scorer. Training V2 retained
0/12 and bounded clean evidence retained 10/12. Validation V2 retained 4/23
(quiet 0/11), bounded clean evidence 22/23 (quiet 11/11). One quiet clean
reference was unmeasurable. These are controls only.

## Reproduction

From repository root with restored digest-named DATA, fresh output paths,
Python 3.12.14, torch 2.7.1+cpu, numpy 2.5.5, scipy 1.18.1, soundfile 0.14.0
and .NET SDK 10.0.405. MODEL is a private directory for pinned dependencies.
The first two commands provision dependencies if missing. The last command
is the unfinished step. Reuse the same paths to resume it.

```sh
python -m pip install transformers==4.51.3 torchlibrosa==0.1.0 librosa==0.11.0
python neural/teacher_audiosep.py prepare MODEL
dotnet build tests/NeuralLab -c Release -m:1
python neural/teacher_audiosep.py freeze DATA TRAIN --split train
python neural/teacher_audiosep.py freeze DATA VALIDATION --split validation
python -u neural/teacher_audiosep.py infer MODEL TRAIN VALIDATION
```
