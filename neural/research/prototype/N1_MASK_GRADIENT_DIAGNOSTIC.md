# Frozen train-only N1 mask and gradient attribution (2027-01-01 UTC)

**Scope:** Diagnose persistent routed PCM excursions and conflict between
speech rejection and effect preservation. No new learning, development/test
media access, output audio, arbitrary gain, clipping, production activation,
or POC advancement. All analysis uses the approved 210-source training bank
and the exact native400 and matched global560 checkpoints. The predeclared
census uses actual eligible source windows, declared starts where available
and 128-sample hop grid plus last boundary otherwise, existing matched-mono
policy and headroom cap without boosting. Near-rail peak ≥.8 and high-crest
≥12dB are diagnostic strata, not acceptance criteria. All private per-source
records and checkpoint associations stay outside Git.

## Natural exposure census

| Role | Families | Candidate windows | Near-rail families | Near/high-crest families |
| --- | ---: | ---: | ---: | ---: |
| DX | 85 | 27,113 | 0 | 0 |
| FX | 124 | 83,792 | 34 | 29 |
| MX | 1 | 2,970 | 0 | 0 |

Across the actual original 400-update plan, only 15/750 FX draws were
near rail (12 families), and only 7/750 high-crest near-rail (7 families).
Zero of 800 DX and 50 MX draws met the near-rail definition. This is a real
training exposure gap and natural class distribution difference; do not
manufacture class-balanced peaks via amplification. Available natural
near/high-crest FX qualify in 3,004/1,626 windows respectively, but correlated
windows are not independent families. The 160-update exposure is not
separately recounted here; its measured rail penalty activated only once.
Reference crop median input RMS DX .02572 vs FX .02471, at −12dB .00646/.00621.
Median within-crop p90 log1p-magnitude feature DX .03657→.00931, FX
.06529→.01680; p99 DX .53864→.16489, FX .50087→.15127. Quiet features are
smaller, and fixed feature scaling does not itself prove recognition.

## Actual component attribution

One frozen forward-hook records raw head output. Three counterfactual masks
use the same logits/backbone, U unsigned sigmoid, S plus signed-real term,
C plus actual imaginary term (DC/Nyquist rules preserved). A single
three-role WOLA emits residuals; C equals actual SoloStage. Identity WOLA,
mixture conservation, and stateful/chunked parity all max ≤4.77e−7. Eight
input-only frozen cases (two DX subrail plus two FX per near/high, near/other,
subrail) represent eight distinct families, not a generalization panel.
Full and routed excursions separately counted. At exact actual C excursion
indices, compare signed and phase contribution deltas; independent peak
locations, cross terms and raw rail counts are not interchangeable.

| Routed invalid samples / mean FX residual power | Parent400 | Control560 | Corrected560 |
| --- | ---: | ---: | ---: |
| U | 0 / .4600 | 0 / .4463 | 0 / .4332 |
| S | 3406 / .9719 | 2524 / .9379 | 1488 / .9146 |
| C actual | 3427 / .9727 | 2513 / .9383 | 1705 / .9176 |

Actual C invalid on same three FX cases in each model. At the same C
excursion indices S already crosses the rail in 3249/3427, 2383/2513,
1348/1705; U never crosses. Signed delta points toward the rail on every
actual routed violation; imag delta toward rail at 1894/3427,1394/2513,
1071/1705. Full-span suffix-only additional invalid samples 123/84/56. U
removes observed overshoot here but also loses more than half useful FX
energy; it is not a suitable validated alternative. Bounded spectral masks
can still create time-domain peaks; no blanket clamp or mask removal.

## Actual local class-gradient competition

Use the exact first two 401/402 continuation updates, each two balanced
DX/FX microbatches, eight approved training families, exact original gains
and a separate fixed train-q10 attenuation-only counterfactual. Reconstruct
per-example spectral, actual WOLA and rail terms, verify objective algebra;
accumulate exact class gradients without optimizer step. Report dot/cosine
and local derivatives along the negative **raw** composite gradient, not
an Adam step or actual change in loss. Model parameters and RNG unchanged.

Native401 DX-vs-FX spectral cosine −.070/−.114/−.044. At train-q10 for same
update −.797/−.642/−.581. Native402 −.654/−.808/−.804; quiet402
−.754/−.742/−.742. Spectral-vs-waveform within each class .996–1.000 across
these actual examples; adding waveform loss alone is nearly collinear, not
a fundamentally different semantic discriminator. Corrected560 native402
combined direction predicts speech error increasing (+.006731) while FX
error decreases (−.075122); quiet401 predicts FX increasing (+.012826)
while speech decreases (−.186075). Local raw direction only, not proof of
causal history or actual future Adam behavior. Limited sample and one music
family; no generalization claim. Short baseline history further constrains
semantic context, not a reason to widen blindly.

Independent preflight, implementation/actual results and adversarial
checks are separate. Six scoped tests (four attribution and two gradient)
passed. Independent numeric review recomputed census denominator, actual
plan matching, frozen lineage, exact paired mask attribution and preserved
reference metrics. Detailed sanitized aggregates in
`N1_MASK_GRADIENT_RECEIPT.json`. Raw private numeric archive SHA256
`c71134f42bd33126efbd8dd2116e51cd3056288f1982440f324f5c7a4566`.

**Decision:** Natural high-risk training exposure is justified; gradient
competition also needs correction/controlled verification. Preserve exact
fixed parent checkpoints and original representative gates. Do not infer
that peak exposure alone fixes semantic separation; predeclare next matched
intervention only after independent review. No production, N2, or POC GO.
