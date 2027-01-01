# X-Capture native causal spectral contrast — actual result

**Scoped NO-GO for the tested fixed spectral redistribution**. One actual two-arm model-free contrast on the entire fixed 24 train-object cohort passed all input, dependency, identity, and evidence parity checks. Result receipt SHA af119e30441757080c2e33c0b08e70f28254b2d44b703e53542ba7759b15b8ee; prior identity receipt SHA 4fc88b4fa377cedb785a3edff1642711fc256f4801f008d19f68028d8fc86fce. The result was computed from the actual digital observer/renderer reference output; no held-out recording, hammer target, learned model, hardware provider or controller response used.

Exact code SHA 8d38a2f5332272754606c50726c14601238d2eaa26a749b88d5ba2fcb806ee61. Source command and frozen bridge/source dependencies are documented in XCAPTURE_CAUSAL_REACHABILITY_PLAN.md and script pins. The two predeclared gain schedules (+log1.05 Low/−log1.05 Body or reciprocal reverse) operated solely on both-eligible native ordinary-route frames, retaining all observed pan/correlation/timing fields and the unchanged renderer.

|Actual metric|Low + / Body −|Low − / Body +|
|---|---:|---:|
|Joint gate hops / all 5ms hops|14/24,000|14/24,000|
|Joint gate object coverage / all|10/24|10/24|
|Reference active hops within/outside gate|14/284|14/284|
|Both gains actually changed after cap|14|14|
|PCM-changed objects|10|10|
|Changed objects passing descriptive no-miss/no-new and whole-clip energy .9–1.1 criterion|7/10|3/10|
|Changed objects violating energy range|3/10|5/10|
|Changed objects missing old active hops|0/10|3/10|
|Reference / candidate active hops|298 / 298|298 / 294|
|Reference / candidate quiet active hops|235 / 235|235 / 231|
|Changed subset reference / candidate quiet active|150 / 150|150 / 146|
|New active / quiet active hops|0 / 0|0 / 0|
|Changed-object whole-clip energy ratio min / median / max|.89739 / .94183 / 1.00663|.99820 / 1.06624 / 1.11347|
|Changed-reference-active-hop individual ratio min / max|.82791 / 3.07143|0 / 3.27919|
|Changed-object normalized digital texture shape L1 min / median / max|.000239 / .001602 / .014227|.000297 / .001532 / .011248|
|Changed-object strong transient relative error min / median / max|.000461 / .032053 / .058593|.002332 / .034757 / .093873|
|Changed-object PCM difference RMS (int16 numerical units), min / median / max|.10905 / .69797 / 1.28752|.10368 / .88095 / 1.45286|

All 24 mono-duplicated references and both arms have identical left/right output; this is not a directional test. Strong transient scoring uses nonzero identity rises and falls as predeclared (42 reference strong hops across all objects, 24 among changed objects). Whole-clip energy and texture summaries can conceal severe sparse local errors, particularly quiet threshold crossings: normalized texture shape change was small and did not imply improved tactile quality. No claim can be made that measured extreme per-hop ratios correspond to physically large changes; sparse reference near-zero energy can magnify ratios. Four missed quiet hops are nevertheless direct evidence of support loss. Both arms change only 0.0583% of all observed hops, 4.70% of existing active hops; any propagated release/history is part of actual response, not evidence of new source support.

**Decision.** Stop this fixed X-Capture policy experiment. It demonstrates a measurable actual digital response on scarce joint-route support, but the tested reciprocal change is neither uniformly safe nor a demonstrated improvement. Do not reuse unchanged/silent 14 objects as evidence of safe intervention, retune the same panel, choose a favorable arm, increase gain, or train an N3 proxy on this evidence. X-Capture remains supplementary relative contact-excitation evidence; its synchronized hammer channel is not resulting vibration or controller target. The experiment does not establish that another ordinary/fine route, independently justified target, source/time-aware enhancement, or the intended gated residual TCN is impossible. A genuinely new complementary experiment requires independently authored tactile targets or calibrated/relative synchronized output vibration across appropriate mechanisms, a justified baseline-to-target mapping, and proof that the existing renderer can represent the relevant target at native signal levels. No threshold change, production acceptance or physical claim.
