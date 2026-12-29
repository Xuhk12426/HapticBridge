# Two-band feasibility experiment • rejected

The balanced model recovered 4/55 quiet crossings on the corrected validation sweep. With access to clean stems, attenuation of private per-grip PCM preserved 54/55, compared with 32/55 from the existing constrained fine-band target. See [the earlier comparison](MEASUREMENT.md). This justified one small CPU test of a different representation. The open question was whether a causal shared grip estimator could separate cue activity from speech using a short spectral history. The data cannot answer that question for a production corpus.

## Design and controls

* A first-order Butterworth low pass at 3,400 Hz and its exact residual form two complementary bands on each channel. The split was chosen to expose the narrow speech bandwidth issue. Only the offline analysis copy passes through this filter. The listening path, authored haptics, application ABI, routing and frequency mapping remain unchanged. One real NeuralLab V2 reference pass renders the filtered copy. No static profile or asynchronous worker is active in this experiment.
* The clean-informed target is the clean/mixed hop RMS ratio per band and channel, capped at one. Link both sides by maximum gain when absolute correlation exceeds 0.9 or estimated directness is below 0.32. Cap hop power on each grip using a common multiplier before PCM16 rounding. These operations can distort pan and lose phase-dependent cues. They are hypotheses for validation, never safety or capability findings.
* A shared 48,706-parameter GRU reads 40 hops of 5 ms, with 25 log spectral features and one level feature per grip. The rows use identical weights. Each hop is available in full before inference. Zero-fill history on startup. Train with gain cross-entropy weighted by active energy and penalties for log band energy and its first difference. No tactile output loss or calibrated uncertainty. Fixed seed 8041, eight scenes per step, 200 CPU updates, three rotating checkpoint slots every 25 steps. Training uses isolated, opposite and overlapping roles from train only, with a 40% chance of a shared 6 kHz sample-rate round trip. No search or selection against the final test.
* Keep the original frozen sweep intact. For two additional diagnostics, take only its 20 measurable pairs. Apply the same offline 6 kHz round trip to both inputs. Repeat with mirrored speech, keeping effect, speech alignment and common peak allowance fixed between variants. The centered resampler is stimulus preparation only. Include isolated controls for both roles and remeasure onsets. One preliminary draft had unequal headroom on one pair. The two committed variants instead have identical clean PCM, V2 references and segment metadata. All 20 passed overlap and side checks, with 57 crossings after filtering. Speech-to-cue RMS must be at least two overall and around the first crossing. This manipulation limits both bandwidths. It cannot equalize recording quality, provenance or corpus composition.
* An adversarial cut exposed a crossover tail which could mute the opposite active channel. Suppress residuals on a fully silent hop per side before applying the common limiter. Replaying the same export recovered 37 instead of 36 original attacks. Avoid calculating ratios above one, including the overflowing intermediate ratio for a vanishing residual. The cap previously mapped those ratios to unity. The regression test requires the unaffected side to survive.

## Evidence

[Rows, failures, timing, identity and controls](evidence/grip) are validation diagnostics. Missing groups in supplemental reports stay missing. The original eight quiet negatives and all 20 exclusions remain in the primary protocol. “Missing” means no associated crossing. “Missed” also includes late, early and insufficient-contrast crossings. The directional statistic is the mean fraction of correctly signed resolvable active frames per clip.

| Quiet fixture | Mixed V2 hits | Stem-informed hits | Learned hits | Missing / missed | Matched lag range | Direction |
|---|---:|---:|---:|---:|---:|---:|
| Original, opposite | 5/55 | 52/55 | 37/55 | 13 / 18 | 0 to 15 ms | 86.44% |
| Band-limited, opposite | 4/57 | 56/57 | 6/57 | 44 / 51 | −45 to 35 ms | 31.99% |
| Band-limited, same | 11/57 | 37/57 | 2/57 | 44 / 55 | −110 to 85 ms | 72.14% |

The last three columns refer to the learned output. Ten thousand source-file bootstrap draws with seed 237 gave descriptive 2.5–97.5 percentiles of 57.1–75.0%, 2.9–22.0% and 0–11.4% recall. Only six effect files from one validation game contribute. One original file scored 0/2. With coincident speech, five files scored zero. The variants reuse those files. The intervals do not measure uncertainty across games.

Original isolated effect retention averaged 97.08% across three measurable clips, with a minimum of 83.10%. The lateral minimum was 0.07%. Six of 12 isolated effect crossings, four of 32 environment crossings, 21 of 41 dense crossings and 45 of 87 procedural five-source crossings were missed. All 31 moving-tone crossings were detected. Even stem-informed gains missed 15 dense crossings. History and nonlinear renderer state remain confounds. Quiet mixture RMS ratios include residual speech and must not be interpreted as cue retention.

The three measurable original dialogue-only clips rendered to zero after estimation. The reported 244 dB is a numerical floor. Pooled speech-control attenuation was 22.27 dB. In the matched opposite-side experiment, dialogue-only attenuation fell to 13.75 dB and isolated effect retention averaged 36.06%, with a zero minimum. The original resolvable opposite off-window statistic reached 35.37 dB on **one** clip, while opposite direction was only 64.71%. No eligible music coverage. No improvement claim across models with different front ends, training scenes and priors.

Exported CPU FP32 ONNX matched PyTorch to maximum absolute gain error 1.20 × 10⁻⁷ over 16 training probes. Fixed shape 2 × 40 × 26 only. No variable batch or application model compatibility claim. ONNX Runtime issued an in-memory telemetry ID warning and the exporter warned about variable-batch GRUs. Python CPU inference-only P99 under varying shared-host contention was 2.202, 3.400 and 6.941 ms for 22,500, 8,400 and 8,400 calls respectively. These exclude feature extraction, history maintenance, limiting and V2. No block, paced, reference laptop or deployment timing qualification.

## Digital packet check

Each 500 ms cue and its 500 ms speech-only partner were sliced from the continuing renderer output and played independently with the production decimator and packet encoders in SpatialProviderAudit, 100% strength and the established medium setting. Java used a fake clock and writer. The CSV contains 6,720 records across three fixtures, four paths, 20 pairs, two roles and 14 encoders. A peak counts as excess only when the cue-side maximum exceeds both the other grip and the same grip during the paired control. This statistic is insensitive to temporal alignment. Peaks cannot be compared in common physical units across encoders.

Profile E produced excess on 20/20 original clean pairs and 13/20 learned pairs, with activity in 15/20 learned speech-only controls. On matched opposite-side learned cues, **no encoder** produced any excess. Even matched clean cues yielded activity in only 6–12 pairs for the other 13 encoders. Same-side learned E showed 20/20 lateral peaks but only 9/20 excess and 2/57 renderer attack detections. Direction alone rewards residual speech. No threshold, calibration, transport or provider limits changed. No physical device was used.

## Reproduction and disposition

Run the balanced validation reproduction in [DOT.md](DOT.md) first. Reuse its folder and the pinned dependencies. The following are offline diagnostics, never installation commands. Skip fitting when the experiment ONNX and identity already verify.

```sh
python neural/check_replay.py
python neural/check_grip.py
python neural/grip_test.py -v
python neural/grip_control.py "$D"
python neural/grip.py "$D"
python neural/grip.py "$D" --controls
python neural/grip_fit.py "$D" fit
python neural/grip_fit.py "$D" evaluate
python neural/grip_providers.py "$D"
python neural/check_grip.py --root "$D"
diff -u neural/evidence/grip/providers.csv "$D/grip/providers.csv"
```

The portable pilot identity removes only absolute path fields and pins row order and metadata. Checkpoint identity still binds the complete local manifest. The scripts never load final test waveforms for measurement. Keep source recordings, checkpoints, ONNX and raw streams outside Git. Checksum verification reads file bytes across partitions for integrity.

Reject this estimator and keep the existing application path. Do not schedule another run of this experiment to chase the same clips. The matched opposite result indicates substantial estimator or domain error with room in the clean-informed target. The same-side and dense results expose limits even with perfect stem information. Challenge the measurement using identical reset histories and compare a direct causal tactile-energy target with calibrated uncertainty on independently eligible broadband speech and quiet effects. Retain the locked-test and deployment gates in [SPEC.md](SPEC.md).

## Independent renderer state check

The supplemental diagnostic in `grip_reset.py` starts a fresh SpatialEngine per 500 ms clip, replaying the same saved PCM before V2. It isolates V2 history while keeping estimates fixed. It does not test application discontinuity handling. The continuous test remains primary. The 20 previously eligible pairs per fixture all remained measurable after reset. Starts, changed onset lists, renderer digests, clip rows and summaries are in `evidence/grip/{original,matched,same}/reset.json`.

| Fixture | Changed onset lists / 20 | New crossings | Mixed V2 hits | Two-band ideal hits | Learned hits |
|---|---:|---:|---:|---:|---:|
| Original opposite | 11 | 53 | 4 | 53 | 35 |
| Matched opposite | 8 | 52 | 3 | 52 | 8 |
| Matched same | 8 | 52 | 10 | 32 | 2 |

All isolated V2 envelopes with identical inputs matched after reset. The learned path still missed 33/52 matched opposite isolated-effect attacks. The original dense two-band ideal missed 17/43. Resetting explains some apparent errors and changes the denominator. It cannot account for the same-side or learned failures.

To repeat only this diagnostic, build NeuralLab Release, verify that the inputs and filtered PCM from the previous section still match the recorded digests, then run `python neural/grip_reset.py "$D"`. The independent [causal target comparison](ATTAINABLE.md) can run without the GRU or its saved output.
