# Neural Cloud handoff

This is the current continuation point for Dot Cloud. The original
[master prompt](NEURAL_MASTER_PROMPT.md), the
[correction addendum](NEURAL_MASTER_PROMPT_CORRECTIONS.md), historical
[SPEC](SPEC.md), and final architecture decision remain authoritative.
Nothing here relaxes the mandatory official DnR v3 foundation, rights and
provenance requirements, frozen-heldout rules, renderer scoring, production
thresholds, no-production-training gate, or eventual physical qualification.

## Current architecture

N1 remains an independent causal joint-stereo frequency U-Net for dialogue
versus non-dialogue. N2 remains an independent causal joint-stereo frequency
U-Net on N1's actual residual for music versus effects. N3 remains the
six-block gated multiscale causal residual TCN over physical-effect evidence.
The deterministic renderer retains ownership of tactile synthesis and device
adaptation. Current small N1/N2 parameter counts and N3 implementation details
are in [NEURAL_ARCHITECTURE.md](NEURAL_ARCHITECTURE.md). The multiscale N1/N2
head is only a comparison arm; POC4 does not justify changing the selected
production architecture.

## Completed experiments

Both POC4 variants completed 200 updates with the same class-balanced,
per-example energy-normalized complex STFT objective and source panel. The
baseline has 82,086 parameters per head and the multiscale arm 84,126.
Family-macro complex output errors (train to validation) were:

| Variant | N1 DX | N1 FX | N1 MX | N2 FX | N2 MX |
|---|---:|---:|---:|---:|---:|
| Baseline | 0.1252 → 0.3235 | 0.0697 → 0.2104 | 0.0166 → 0.2053 | 0.0028 → 0.1104 | 0.0070 → 0.1920 |
| Multiscale | 0.1162 → 0.3918 | 0.0372 → 0.1322 | 0.0067 → 0.2073 | 0.0005 → 0.2262 | 0.0029 → 0.2711 |

Both variants fit the small training set; the held-out gap is large and the
results vary by role. The multiscale run helps N1 FX but worsens N1 DX/MX and
both N2 categories. There is only one music family in each split. No mixed
cascade or actual renderer/tactile gate was measured. This is not a POC GO or
official DnR v3 qualification.

The 41-row panel has 12 train DX families, 12 train FX families, six
validation families for each, and one music family per split; its three-row
exploratory test partition is not the official DnR v3 test set. A separate
standard-library audit verified all panel source-file hashes and zero family
or source-hash overlap across the panel partitions. The exact source
manifest, selected panels, run configs, seeds, commands, logs and checksums
are in the private handoff artifact. Raw audio is not included.

## CPU findings

The Cloud guest exposes three CPU slots with affinity 0–2 but has a two-CPU
cgroup quota and an 8 GiB memory limit. The completed training runs used two
intra-op and one inter-op thread. Their end-to-end harness rates, including
scheduled validation and checkpoint I/O, were 0.296 paired updates/s for the
baseline and 0.157/s for multiscale. Source decode/hash validation took
17.2 seconds and isolated mixture/STFT construction 0.26 seconds; both occur
before the trainer's elapsed timer.

A small sequential benchmark found the fastest measured configuration for
both heads to be one intra-op thread, one inter-op thread, and two
class-balanced microbatches with gradient accumulation: 0.3387 paired
updates/s baseline and 0.2832/s multiscale. The full-batch-4 gradients and
accumulated-microbatch-2 gradients differed by relative L2 1.8e-5 to
2.8e-5. More threads were slower and incurred cgroup throttling. This is a
training-step harness result, not renderer or final streaming latency.

## Exact next experimental plan

1. Import and verify the private artifact and committed source revision. Check
   checkpoint, optimizer, RNG, source-code and manifest hashes before using
   any state.
2. Have an independent reviewer challenge the POC4 metric aggregation,
   family split audit, source eligibility, architecture comparison and
   streaming assumptions before any gate advancement. The separate
   standard-library split parser is not a reviewer.
3. Keep raw audio out of Git and the private checkpoint archive. Before Dot
   decodes or transfers it, verify rights, attribution and eligible
   acquisition for every source row. The selected panel contains speech with
   CC BY-SA 4.0 or Apache-2.0 declarations, per-clip FSD effects with
   license-URL metadata, and three independently generated original music
   sources. A declared license or CC0 URL alone is not complete rights
   clearance. The WAV files must be transferred or reacquired separately
   through authorized access.
4. Expand the eligible official DnR v3 training diversity, especially FX and
   MX source families, without substituting a different primary dataset.
   Preserve source-family independence and keep the official validation and
   test partitions frozen. The current 41-row panel's exploratory test bucket
   cannot replace either official partition.
5. Before changing model capacity or optimizer budget, evaluate N2 on exact
   clean residual targets for diagnosis and on actual N1 residuals. Report
   per-source and per-family complex output error, source retention/leakage,
   role confusion, feature scales, gradients and intermediate residuals.
   Continue to treat isolated 0/1 masks as representable by the signed
   complex head.
6. Once the expanded panel is rights-eligible and its split audit passes,
   use the measured one-thread/microbatch-2 starting configuration for the
   next bounded diagnostic. First verify its implementation and exact
   checkpoint-resume behavior. Do not blindly increase parameter counts or
   update budgets.
7. Advance only after isolated recognition passes. Then test comparable-volume
   separation, the actual N1→N2 cascade and the original acoustic, tactile
   retention and nuisance-rejection gates with the actual renderer and frozen
   data. Do not infer acceptance from training loss or weighted bin accuracy.
8. Continue N3 separately when aligned, authorized physical-effect targets
   and genuinely independent material evaluations exist. Existing glass and
   velvet results remain development evidence only.
9. Continue streaming work independently: compiled stateful inference,
   allocation/cache behavior, deterministic deadline replay and actual
   renderer integration. Compare quality at candidate analysis windows; do
   not call CPU training-step throughput deployment latency.

No further training was launched in this checkpoint. Work is paused for Dot
Cloud to continue; the POC is not complete and no POC GO is recorded.

## Dot takeover status (2027-01-01 UTC)

The user authorized Dot to take over after Luna stopped. The exact code commit
above was recovered and verified. The original checkpoint and source archives
remain separate private artifacts in Luna's task, pending transfer. Their
reported SHA-256 values are respectively
`6fb177088a96079e7d239407f1095395fdde132d784930c45739096a189ccca1` and
`2fdcb8b2b18aaffeb992e26dba8ab469330b03279da0e3ee7919b264e728742b`.
These are Luna's verified reported values, not yet Dot-verified file hashes.
The source archive contains 41 selected WAVs; do not open or decode audio
before independent provenance and eligible-transfer checks. No protected
music is to be acquired externally, no data is to be committed to the repo,
and no production training or activation is permitted.

Independent reviewer findings: the old legacy N2 residual diagnostic was
incompatible with POC4 checkpoint layout and introduced an extra N1 PCM
synthesis/re-analysis before N2. The new diagnostic uses the actual cascade
in a single WOLA pass and a separate clean-residual counterfactual. Its paired
and connected-component metrics are diagnostic only. POC4's short crops do
not fully exercise multiscale causal history; do not discard the architecture
based on that comparison. Compare longer real context or valid carried state
on the same predeclared family panel, once permitted media are recovered.
The current compiled streaming repair is scoped to fixed hop shapes and exact
POC4 variants. Native execution and learned-quality gates remain open.

At the next transfer checkpoint, the user uploaded the source archive to
Space; Dot materialized it, verified the archive SHA-256 and all supplied
checksum entries, and retained its 41 WAV files privately. The separate
checkpoint archive was not yet found. No audio decoding or new training was
performed before source eligibility review.

## Current verified cloud continuation

See the current [integrated POC audit](NEURAL_POC.md), not the historical
paused/untested statements above. The original private archives were
recovered, and numerous exact CPU training and actual renderer experiments
completed. The measured N1/N2 learning, mixed-source quiet failures,
constrained Adam rollback, synchronized N3 measurement availability and
bounded actual-renderer reachability results are in that audit. None passes
representative POC acceptance. The existing causal U-Net/TNC direction is
not established impossible; the particular repeated same-panel interventions
are exhausted. Model training remains suspended pending new representative
data and supervision. No local setup, production campaign, activation,
signing or release.

The exact original official DnR candidate manifest has been regenerated from
fresh publisher metadata, and a mutable API envelope defect fixed without
changing a single selected source identity, file SHA, family or acceptance
gate. The [630-file checksum checklist](research/DNR_105_OFFICIAL_FILES.csv)
is available, with exact candidate hash recorded in the
[metadata recovery and validation guide](research/DNR_SELECTIVE_ACQUISITION_CHECKPOINT.md).
The operator can supply independently authorized official files as grouped
private archives preserving the published path structure; no per-file
manual classification or laptop setup is required. Keep official train,
validation and test separated, reserve actual independent stereo evidence,
and do not start production until the full original POC and owner approval.
