# Neural proof-of-concept status

**Decision: no POC GO.** The isolated mask experiment now demonstrates
fixed-set learning, but it does not demonstrate representative held-out
separation or an integrated renderer benefit. Do not advance to production or
local training, activate a learned model, or relax any original acceptance
threshold.

The original [master prompt](NEURAL_MASTER_PROMPT.md), its
[correction addendum](NEURAL_MASTER_PROMPT_CORRECTIONS.md), historical
[SPEC](SPEC.md), and [final architecture](NEURAL_ARCHITECTURE.md) remain
authoritative. The present report adds measured POC status only.

## Architecture and experiment

The selected direction remains causal joint-stereo frequency U-Nets for N1
and N2, followed by a gated multiscale causal residual TCN for N3. N2 receives
N1's actual residual in the cascade. The deterministic renderer retains
ownership of tactile synthesis and device adaptation.

POC4 directly trained the signed complex N1/N2 heads to select isolated 0/1
source masks. The objective was class-balanced, per-example
energy-normalized complex STFT reconstruction error. It compared the ordered
frequency width-48 baseline (82,086 parameters/head) with a width-40
multiscale temporal variant (84,126 parameters/head), using 200 updates per
variant on the same panel and optimizer budget. The exact source hashes,
seeds, run commands, panel manifests, learning curves and checkpoints are
preserved in a private transfer artifact; they are not committed to the
repository. No raw audio is in that artifact.

## Results

Family-macro complex output error, train to validation:

| Variant | N1 DX | N1 FX | N1 MX | N2 FX | N2 MX |
|---|---:|---:|---:|---:|---:|
| Baseline | 0.1252 → 0.3235 | 0.0697 → 0.2104 | 0.0166 → 0.2053 | 0.0028 → 0.1104 | 0.0070 → 0.1920 |
| Multiscale | 0.1162 → 0.3918 | 0.0372 → 0.1322 | 0.0067 → 0.2073 | 0.0005 → 0.2262 | 0.0029 → 0.2711 |

The baseline validation energy-weighted bin accuracies were 0.4362 for N1
DX, 0.7187 for N1 FX, 0.7601 for N1 MX, 0.8622 for N2 FX and 0.7596 for N2
MX. The multiscale values were 0.4317, 0.8712, 0.7643, 0.7667 and 0.6591.
The multiscale arm improves N1 FX but worsens N1 DX/MX and both N2 groups.
The apparently lower pooled N1 validation error is not a family-balanced
architecture win.

The training panel had 12 train DX families, 12 train FX families, six
validation families for each and one MX family per split. An independent
standard-library audit checked all 41 panel file hashes and found no family
or source-hash overlap among train, validation and exploratory test rows. The
exploratory test rows are not the official DnR v3 test partition. Validation
diversity, particularly for music, remains too small to support generalization
claims.

The two full runs took 675.4 seconds (baseline) and 1,273.9 seconds
(multiscale), including scheduled evaluation and checkpoint I/O. The Cloud
guest exposes three CPU slots with a two-CPU cgroup quota. A sequential
training-step sweep found one intra-op thread, one inter-op thread and
class-balanced microbatch-2 gradient accumulation fastest at 0.3387 paired
updates/s for baseline and 0.2832/s for multiscale. This CPU training result
does not establish streaming or renderer latency.

## Gates not demonstrated

- No independently representative official DnR v3 qualification.
- No integrated mixed-scene N1→N2 separation score or frozen official
  validation/test result.
- No renderer-backed tactile retention, nuisance rejection, timing, spatial
  or physical output acceptance.
- No trained N3 quality result or independent physical-effect supervision.
- No compiled inference, deterministic deadline replay or deployment latency
  qualification.
- No independent reviewer signoff on the final POC4 comparison. The separate
  split parser is not reviewer signoff.

## Next experiment plan

Follow the ordered plan in [NEURAL_CLOUD_HANDOFF.md](NEURAL_CLOUD_HANDOFF.md):
verify private artifacts and authorized data access; expand eligible DnR
source-family diversity; diagnose N2 on clean residuals and actual N1
residuals; then continue gated isolated recognition and comparable-volume
separation, followed by actual cascade and renderer scoring. Continue N3 and
streaming investigations independently under the same frozen acceptance
rules. Do not increase parameter counts or optimizer budgets without measured
evidence. Work is paused for Dot Cloud; this POC is not complete.
