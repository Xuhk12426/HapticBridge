# Independent N2-specific analytic signed mask bound capacity

Same frozen16 true music+FX fixed train cases as the prior learned run, same
actual clean physical reference renderer and source receipts. Source-only
joint signed correction quantiles derived from these music/FX source spectra,
not N1's population; finite q97.5 R=.604332381521027 and q99
R=1.0589635582702326. Scope privileged non-model source knowledge, no new
audio, no development/test media, no actual cascade or optimizer updates.

| Actual clean-input renderer | Strict active | Quiet | Onsets | Output/clean energy |
|---|---:|---:|---:|---:|
| Legacy R=.353553 |285/328|79/99|22/25|1.009|
| N2 q97.5 R=.604332 |298/328|82/99|25/25|.993|
| N2 q99 R=1.058964 |321/328|96/99|25/25|.995|
| Exact tied unbounded / independent / direct clean |328/328|99/99|25/25|1|

All16 both role estimates PCM legal. N2 q99 family-macro strict95.52%,
quiet95.0%; each of4 pairs gains strict blocks and quiet never drops.
Native quiet isolated previously collapsed9/9→0/9 in learned N2; exact
zero-music mask independently yields9/9. Thus the same-domain isolated
quiet suppression is a learned role/scale regression, **not** a bound
capacity limit. In mixed music/effects the narrower bound is demonstrably
limiting. The exact data-derived N2 range is smaller than N1 q99;
do not transfer bounds between networks. This warrants a bounded
matched learned correction diagnostic preserving isolated physical
and nuisance-only acceptance. It does not qualify learned N2/cascade,
unseen music families, actual stereo, representative DnR or production.
