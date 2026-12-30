# Independent coherence review

Reviewed remote commit `2696cf0630176378485df5b89be6b0352087b9ef`, with selection recorded at `5d634ae385cc2352849aa4b4dd40a1276dae8eb8` before the reserve report appeared in the next commit. The three private archives and selected checkpoint match the recorded SHA-256 digests. All 24 reserve uploader families and source hashes were disjoint from the 96-pair training bank. Rebuilt NeuralLab with .NET 10.0.405 (zero warnings/errors); recreated the train, development and reserve renderer files and checked byte parity with original slices. The four coherence tests passed. The unchanged SPEC hash is `045a098a6703ef8276cbcfde3686b3d9daf0b05986a565b441978afb56d4b023`.

## Independent frozen checkpoint replay

| Actual renderer, 12 held-out dialogue mixtures | Strict | Quiet | Relaxed | Suppression |
|---|---:|---:|---:|---:|
| V2 | 1/12 | 0/6 | 3/12 | 0 dB |
| Phase coherence step 400 | 2/12 | 2/6 | 3/12 | 9.70024 dB |
| Bounded clean-informed | 12/12 | 6/6 | 12/12 | silent controls |

The exact two quiet passes and ten strict failures reproduce. Ordinary strict went from 1/6 to 0/6; observable directional accuracy regressed from 66.46% to 36.71%. No clipping; the same unchanged gate rejects the teacher. Predicted PCM hash did **not** match bit-for-bit across cloud builders (`36fc48eb...` vs `0fccf26e...`); the maximum per-case amplitude-ratio deviation is 9.30e-6, cosine deviation 2.60e-5 and suppression deviation 3.18e-9 dB. No pass/fail changes. Do not call this a bit-exact neural replay: only the original observer/reference slices were bit-exact. See `evidence/coherence-review/replay.json`. Python 3.12.16, Torch 2.7.1+cpu, NumPy 2.5.5, SciPy 1.18.1.

## Independent feasibility challenge on exposed training/development data only

A single mask per 96 spectral groups is potentially too coarse. To falsify that explanation, use exact clean reference information to compute the optimal least-squares complex ratio independently at **every** STFT bin, projected to the identical complementary disk. Reconstruct waveform with the same Hann inverse transform and evaluate through actual NeuralLab; no model trained, no reserve reused for tuning. Compare with Astra's original group-disk projection, again with clean targets. Both are privileged diagnostics, not valid inference strategies.

| Exposed panel | Group disk strict / quiet | Individual-bin disk strict / quiet | Bounded direct tactile reference |
|---|---:|---:|---:|
| Train | 34/46, 11/14 | 34/46, 11/14 | 46/46, 14/14 |
| Dev | 7/10, 2/4 | 7/10, 2/4 | 9/10, 4/4 |

Median relative complex field error decreases only from 0.1291 to 0.1268 train and 0.1185 to 0.1103 dev; neither strict nor quiet count changes. This rejects finer mask binning alone as a sufficient correction. A complementary disk also excludes real cancellation: e.g. complex effect +1 and speech −0.9 sum to +0.1, but neither estimated source may exceed 0.1. Even exact knowledge cannot assign the physical component +1 within the disk. The projection is appropriate if each separated source must strictly conserve observed bin magnitude; that assumption is mismatched to direct controller-bound tactile recovery in overlapping sound. The new test confirms the bound and the impossible cancellation case. This does not authorize arbitrary amplification or private listening-audio changes. Previous direct guarded clean tactile targets remain the stronger feasibility reference; general learned inference remains unsolved.

Reproduction (after restoring the three archives as in COHERENCE.md, from repo root):

```sh
python neural/teacher_coherence.py WORK prepare
python neural/teacher_coherence.py WORK reserved WORK/hb-sixth-untouched-panel
python neural/coherence_limit_audit.py WORK
python -m unittest discover -s neural -p '*test*.py' -v
```

Only the existing frozen checkpoint was replayed on the previously exposed reserve. No new checkpoint selection, no inference on protected music, no production/student training, no activation. A new acoustic method must first establish learnability and physical retention on diverse, separately held-out dialogue, and need not reconstruct audible PCM. Further tiny variants of the failed phase-coherence mask are not justified by this evidence.

Full independent test discovery after restoring the research dependencies: **163 run, 162 passed, one platform skip** (28.116 s). The first discovery in the fresh cloud instance lacked scikit-learn and Demucs and failed five imports; installing the existing dependencies fixed those failures, not code changes. The diagnostic rerun produced byte-identical JSON results. The exact-reference dialogue speed-search work is separate and remains dependent on known assets; it is not counted as general acoustic teacher performance.
