# Same-side speech remains a blocker

**Decision.** Reject all six clean-informed targets for production supervision. The strongest same-side result was 23 of 29 quiet crossings (79.31%). The 90% target requires at least 27 here. The best original opposite-side results were deceptively easy because perfect knowledge can mute the entire speech channel. No model was trained or selected in this continuation. This is a feasibility diagnostic, with no change to the player, frequency mapping, settings, providers or model ABI.

## Inputs fixed before scoring

Commit f94b929eaadb8956a965d052af1d9c55a7c8c94f holds the [validation fixture and source metadata](evidence/attainable). The recording groups differ from the balanced pilot and its previous validation recordings. This is a new validation exercise, not a new locked test or a representative game corpus.

* Twelve effects from [Kenney Impact Sounds](https://kenney.nl/assets/impact-sounds), CC0. Five footstep surfaces and seven impacts. The old direct archive link returned the publisher's HTML page. Its CC0 notice and the [mirror source list](https://github.com/Mcamento8/open-game-sfx-index/blob/34bbe8b525b5ceff3804915ea745532af11f6055/SOURCES.md) agree. Download only the listed individual Ogg files from the pinned mirror. Check their hashes against kenney.json. The original ZIP was unavailable for independent byte comparison.
* [LibriSpeech dev-clean](https://www.openslr.org/12), Panayotov et al., CC BY 4.0. The verified archive matched 76f87d090650617fca0cac8f88b9416e0ebf80350acb97b343a85fa903728ab3. Use the pilot survey's connected reader, project and book split rule. Take the first bounded utterance per validation reader. Three readers in three groups qualified. No other reader's audio was selected. Keep these groups out of any future fitting or locked test. Check connected components again before combining editions.
* Source audit checks levels, clipping, fingerprints and file hashes. Pilot overlap checks use exact file, fingerprint and group identities. They cannot rule out unknown cross-pack reuse. Do not redistribute recordings or weights based on this check. No music source was ingested.
* Average to mono, resample both roles to 12 kHz and back to 48 kHz offline. This equalizes the nominal upper limit, not the useful spectrum. Synthesize placement deliberately. These are not native stereo measurements. Use 500 ms clips, start the effect at hop 8, crop the direct effect at hop 80 and include release. Try peak 0.125 and 0.25. Use the earliest clean V2 crossing to align peak 0.74 speech. Require at least twice effect RMS over the full clip and within two hops of that crossing. Store identical speech alone. Verify exact integer additivity and no clipping.
* Present the effect on one side with speech on the opposite or same side, centered, polarity-inverted across sides, moving over 160 ms, or with three delayed reflections on the other side. Speech stays lateral. There were 144 attempted pairs, 118 eligible. Two centered pairs lacked sufficient overlap. All 24 anti-phase stimuli produced zero clean V2 output. No speech was added there. Count these as unobservable, never correct detections. No spatial recovery is inferred from absence of vibration.

## Representations

Each method gets the same 240-sample hop, including both clean and mixed samples as privileged information. No future hop is read. The target is restricted to existing signal support. Exact cancellation cannot be recovered. Each path produces private PCM16 for **one** SpatialEngine V2 pass using the same device and strength, with a fresh engine per clip. Identical input byte sequences can reuse a measured envelope by SHA-256. The [history diagnostic](GRIP.md#independent-renderer-state-check) explains why resets matter. These alternatives test attainable outputs under particular constraints. They cannot bound every possible representation or establish inference speed.

| Path | Operation per grip | Opposite /29 | Same /29 | Center /26 | Moving /31 | Reflections /25 |
|---|---|---:|---:|---:|---:|---:|
| Mixed V2 | No attenuation | 3 | 6 | 0 | 4 | 3 |
| Activity | Capped clean/mixed RMS gain per hop | 29 | 16 | 21 | 29 | 25 |
| Attack | Five local 1 ms RMS gains per hop | 29 | 19 | 24 | 31 | 25 |
| Magnitude | 16 grouped Fourier energy ratios, keeping mixture phase | 29 | 23 | 23 | 28 | 25 |
| Phase | Complex least-squares coefficient per group, magnitude capped at one | 29 | 10 | 24 | 27 | 25 |
| Confidence | Blend phase with attack using the explained fraction of clean stereo energy, clamped to [0,1] | 29 | 15 | 24 | 27 | 25 |
| Hybrid | Correct the magnitude output's 1 ms envelope to the lesser of mixed and clean energy, zero without support | 29 | 23 | 21 | 27 | 25 |

Only the first two placement columns use the paired contrast and correct-side [quiet recall rule](MEASUREMENT.md). The last three count temporally matched crossings. They can reward speech coincidences. Off-window attenuation remains a proxy and exact muting of isolated speech follows directly from oracle knowledge. Neither establishes practical speech separation. Grouped Fourier methods use rectangular 5 ms transforms without overlap. Boundary artefacts and low-frequency resolution are unresolved. Confidence measures an oracle waveform fit, not calibrated tactile reliability. Where clean power is zero both component outputs are zero.

## Falsification and correction

The first five targets and V2 are recorded at ca6e93b8cd8efae4ee5bb2b404e983839c249377. Magnitude had five missing same-side crossings and six total misses. It kept 98.61% mean directional agreement. Direction is easy to get right when speech is already on that side. Among 133 centered active clean frames, 22 exceeded 25% normalized side imbalance and 19 dropped below threshold. The confidence blend produced imbalance in 54 frames. These counts can overlap.

The hybrid correction was chosen **after** seeing the validation results. It reduced mean normalized same-side envelope error from 0.344 to 0.324. Worst error remained 1.949. It recovered no additional net attacks, still missed four crossings completely, had matched lags from −20 to +5 ms, and increased centered imbalance to 29/133. The same six misses by aggregate count should not be read as identical event assignments. No locked-test result informed this decision.

Both best same-side totals give a descriptive 65.7–95.8% interval under 10,000 bootstrap resamples of effect files with seed 491. Several files achieved only half recall. There is one effect pack and only three voices. The resampling omits between-pack and between-game variability. Additional independent verification is required.

The next design question is whether direct **pre-routing** tactile activity, onset and signed spatial evidence can avoid the limits of reconstructing private PCM. Challenge it with same-band collisions, center versus dropout, uncertain direction, genuine music when eligible, continuous playback, static profiles, provider quantization and timing. Require a clean-informed renderer check first. Do not retrain the rejected heads, modify the strength curves or loosen §27.

## Reproduction and recovery

Use the Linux CPU dependencies and public pilot acquisition commands in DOT.md. The unchanged pilot manifest is needed for disjointness checks. No GRU, checkpoint, pilot fixture generation or optimization is required for this comparison. Set D to the dedicated pilot root outside Git. Use the same pinned library versions, .NET 10 and one BLAS thread.

```sh
dotnet build tests/NeuralLab -m:1 -c Release
python neural/attainable_test.py -v
python neural/attainable_data.py "$D"
python neural/attainable.py "$D"
python neural/check_attainable.py
for f in sources fixture render rows summary; do
  cmp "neural/evidence/attainable/$f.json" "$D/diagnostic/$f.json" || exit 1
done
```

The first five methods and baseline may be reused with `--reuse` only when all six stored envelopes match pinned hashes. New validation groups require a new frozen record. The clean and filtered raw streams belong outside Git. Never replace evidence silently on a mismatch. Check the source digests, decoder version, profile, V2 behavior and split identity first.

The initial scoring command failed on a missing RMS import in exclusion reporting. It was corrected, the dropped diagnostic results were regenerated, and per-method records are now saved. Nine targeted CPU tests passed including an excluded anti-phase case, exact cancellation, a two-tone collision, identity, mute, mirror, no future hops, local energy caps and nonfinite rejection. The consistency checker verified the reset and independent rows. The hybrid replay reused pinned envelopes, and every earlier row, summary and renderer record was compared for equality. No hardware test or real-time deadline validation occurred.
