# Actual renderer qualification of frozen POC4 development diagnostics

**NO-GO.** No model training, final test decode, product activation,
controller transport or physical tests. This is the actual deterministic
Universal full-spectrum renderer at strength 0.35 on the previously selected
validation-only cases. Direction evidence is matched mono, not a stereo
qualification.

## Reproducibility and scope

Built the unchanged `tests/NeuralLab/NeuralLab.csproj` Release from
`b8ef0aaee63b53241e53b40b86ebc497f7412dcd` using official Microsoft SDK 10.0.405
(linux-x64, host runtime 10.0.16; zero compiler warnings/errors).
Publisher release metadata:
<https://dotnetcli.blob.core.windows.net/dotnet/release-metadata/10.0/releases.json>
and the pinned official archive
<https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/dotnet-sdk-10.0.405-linux-x64.tar.gz>.
Publisher SHA-512 independently verified:
`04194d97c08e371b9a91fa0617ad23dc6b228d3f7c776201c01af1433d569f95f3f30c88c6617c3bbc70f54eb8b4c4333a8b02bdb3ec80fb684dce54e2a37da5`.

Assembly SHA-256:
- NeuralLab.dll: `652f82b5c0fa902e329666bb46fcbcafe8fae55ee2f8d6c45964a3d431781872`
- HapticBridge.Core.dll: `6639bd48a38e9c0fb9ac05db74f4eb13440bd7c64001aa76e8115d89f374231c`
- tests/NeuralLab/static.json: `dc3c192eab0cea72b04a53c4706c666b2b1ecde571a74c7333c6113562b11672`

The POC4 evaluation uses the verified original private source snapshot
(source SHA-256 `dbfc306af0b0399f3a70790f6ae85016361d73149fbf15c9649ab292628a3805`),
not the changed trainer source in the current checkout. The private handoff's
original checkpoint hashes, exact manifest/panel, decode receipts, frozen
case transforms/seed, model state and prior acoustic aggregate metrics were
all checked. Both POC4 variants complete 30 cases each: 18 isolated
(6 each DX/FX/MX), 12 comparable pairs (6 DX+FX, 6 MX+FX).
The 13 authorized validation sources are six DX, six FX and one MX; the
six MX cases and six MX+FX cases each form just one declared recording-family
component because the music source is reused. The source-family groups are
not independent frame counts.

Uses the existing `actual_renderer()` unchanged, which sends real 4800-sample
left context and 9600 scored samples (40 five-ms stereo blocks) to the actual
NeuralLab reference CLI. No candidate-specific attenuation, alignment, peak
normalization, gain adjustment or clipping. The strict retention threshold is
the existing <=10% relative digital RMS-vector distortion. Quiet overlap
requires clean digital-active blocks with FX RMS at least -70 dB, nuisance
RMS at least .001 and FX <= nuisance -6 dB. Temporary PCM directories were
removed; receipts contain numeric data, hashes and counts only.

The common baseline and clean renderer metrics were identical for every
matched case across POC4 variants. All 60 candidate waves were PCM16-valid.

## Measured POC4 results

| Digital strict retention | Unfiltered V2 | POC4 baseline | POC4 multiscale |
|---|---:|---:|---:|
| Isolated FX | 133/133 | 33/133 | 55/133 |
| DX+FX | 29/77 | 11/77 | 27/77 |
| MX+FX | 35/97 | 15/97 | 16/97 |
| Quiet DX+FX | 2/2 | 0/2 | 2/2 |
| Quiet MX+FX | 3/9 | 1/9 | 2/9 |

Nuisance-only digital energy attenuation versus unfiltered V2 (10 log10 of
summed per-block, per-grip digital RMS squared energy):
- Baseline: DX 25.6 dB, MX 21.4 dB; nonzero unwanted output in 3/6 DX and 5/6 MX cases.
- Multiscale: DX 28.1 dB, MX 5.8 dB; nonzero unwanted output in 3/6 DX and 6/6 MX cases.

Multiscale improves some digital retention over the simpler learned arm but
fails isolated/pair retention against unchanged V2 and music suppression.
Both learned arms strongly under-retain MX+FX physical intensity (output
energy 20.9% and 19.2% of clean rendered FX respectively). These results do
not qualify either model and do not alter the selected production architecture.
Whole-case clean-silent unwanted energy is measured; mixed-case
reference-inactive frame energy is not separately measured by the existing
helper. Quiet denominators are very small and cannot support broad recovery
claims.

## Additional N1 isolated 0dB diagnostic

The two rejected matched gain-diversity pilot checkpoints were evaluated on
their exact original 0dB validation crops (six DX, six FX; no MX).
The actual N1 residual was passed to the same renderer solely for this
isolated DX/FX check, not as an N2 or mixed-source qualification.
Case hashes and all baseline/clean renderer measurements match.

| Metric | Unfiltered V2 | Native N1 | Matched N1 |
|---|---:|---:|---:|
| Isolated FX strict retention, all-case lower bound | 151/151 | 29/151 | 14/151 |
| Isolated FX strict retention, rendered-valid only | 151/151 | 29/143 | 14/151 |
| Isolated FX family-macro all-case lower bound | 100% | 12.08% | 9.17% |
| Invalid FX cases | 0/6 | 1/6 | 0/6 |
| DX-only digital attenuation | 0 dB | 37.58 dB | 36.04 dB |
| DX cases with nonzero output | 6/6 | 5/6 | 5/6 |

The native arm's invalid FX case has eight clean-active blocks; these are
unrendered, explicitly counted as zero credited retention in the full
151-block denominator and failed-family macro lower bound, not silently
treated as successful, rendered as silence or clipped. Independent
single-case repeat found input peak .903198, candidate residual range
-1.103993 to .479368, 170 over-range signed PCM16 samples in the routed
14,400-sample interval and zero nonfinite. Both arms fail strict retention;
matched is worse (46.17% clean physical output energy vs native's 87.97% on
its valid-case denominator). This panel has no overlap or quiet-effect
retention gate, no stereo or tactile hardware claim.

## Commands

Install the exact verified SDK above in an authorized development workspace,
then build the exact repository checkout:

```bash
dotnet build tests/NeuralLab/NeuralLab.csproj -c Release --nologo -m:2
python -m unittest test_poc4_renderer_diagnostic
```

For POC4, the current working directory must be the verified original runtime
source snapshot. Place the current research prototype directory on PYTHONPATH
after that directory. Use private authorized paths and exact prior residual
and checkpoint receipt SHA values, never fetch protected media:

```bash
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 DOTNET_PROCESSOR_COUNT=2 \
PYTHONPATH="$REPO/neural/research/prototype" \
python -B -m poc4_renderer_diagnostic --root "$AUTHORIZED_DATA" \
 --manifest "$ORIGINAL_MANIFEST" --run-folder "$POC4_RUN" \
 --prior-residual "$FROZEN_PRIOR_RESIDUAL_JSON" --checkpoint-sha256 "$CURRENT_PT_HASH" \
 --variant poc4-baseline --renderer-dll "$LAB_DLL" --renderer-profile "$STATIC_PROFILE" \
 --dotnet "$DOTNET" --threads 2 --output "$PRIVATE_RESULT"
```

Repeat with the matched original multiscale run and its receipt/variant.
For the original N1 gain pilot, run in this exact b8ef0aa prototype source:

```bash
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 DOTNET_PROCESSOR_COUNT=2 \
python -B n1_gain_renderer_diagnostic.py --root "$AUTHORIZED_DATA" \
 --manifest "$ORIGINAL_MANIFEST" --selection "$REVIEWED_PILOT_SELECTION" \
 --run-folder "$PILOT_RUN" --checkpoint-sha256 "$CURRENT_PT_HASH" \
 --renderer-dll "$LAB_DLL" --renderer-profile "$STATIC_PROFILE" \
 --dotnet "$DOTNET" --threads 2 --output "$PRIVATE_RESULT"
```

The output directory must be private. No new source files are acquired or
raw audio retained by either diagnostic. Production and official DnR
representative acceptance remain unresolved.

## Independent aggregate re-audit and sanitized evidence

No successful renderer case was rerun. The original per-case metrics were
re-grouped using the exact prior source-family aliases; every pre-existing
aggregate was reproduced identically. The corrected aggregate also includes
all-case strict/quiet denominators and family-macro lower bounds: invalid
candidate cases receive zero credited retention against their clean-active
references without inventing digital output. The native N1 FX all-case
family macro is 12.0833%, versus valid-only 14.5%. The independently
re-inferred invalid case statistics are recorded in the audited receipt.
The two focused aggregation regressions passed, covering invalid case
denominators and reference-silent false output.

Sanitized audited JSON SHA-256:
- POC4 baseline: `6b7cd5f825548898925acdea587619825eecdf1f355dda26e4dbd5d10952fb2b`
- POC4 multiscale: `7b1313a9a203c535ba3dc563b1e8670d49011ff7bd250688fe641390a55b3424`
- N1 native: `f046433b6cc1648e49ba19d53d8318607fbc28815f1eebdf707eedf99dfe55e9`
- N1 matched: `59780fb874f48e3999c7a1a4ad762c2d51db09863b1b536e7e6e04a6e0b2aa54`
