# Conditional authored-intent research: Lofelt NiceVibrations

Primary source [NiceVibrations](https://github.com/Lofelt/NiceVibrations), pinned Git commit `5e5866386ffd51a938200299cd5d0a4851dbaa0c`. Metadata-only, blob-filtered clone discovered 123 matching waveform/haptic filenames; no complete repository media clone. Root `LICENSE.md` is MIT and README describes royalty-free prototyping audio+haptics. **HapticSamples/HapticPackCClicense.txt** explicitly declares modified Freesound recordings and lists original sources, with ambiguous generic NC/BY3 header. Independently review only specifically mapped, source-attributed nonmusic items for private exploratory evaluation. Six selected items' named source categories are unique in pack attribution and original publisher record verifies CC0. The package's edited audio/haptic metadata links by matching working filename, not exact published upstream PCM hashes. The pack-level derivative asset license ambiguity is real; no deployable model training or commercial certification was authorized or undertaken. Exclude NC, unverified footsteps, other content, and all music. No protected music was fetched.

Original publisher recording pages:
- Woodsaw / [Pingel #9886](https://freesound.org/people/Pingel/sounds/9886/)
- Hammer / [Dvideoguy #207782](https://freesound.org/people/Dvideoguy/sounds/207782/)
- Cat purr / Freesound #155651, original publisher page recorded in receipt
- Rain on umbrella / [ivolipa #329112](https://freesound.org/people/ivolipa/sounds/329112/)
- Rain in car / [jakobhandersen #73260](https://freesound.org/people/jakobhandersen/sounds/73260/)
- Flashlight click / [Marissrar #366897](https://freesound.org/people/Marissrar/sounds/366897/)

All 12 exact selected publisher blobs and decoded audio verified. Six clips, five mechanism families (the two rain clips are one family), prior expanded FSD training includes #9886, so not independent of previously used audio. No six source IDs in the frozen DnR 105 exact candidate fx ID lists. All six were **diagnostic exposure** only, not independent heldout qualification. Publisher-assigned audio and haptic durations match exactly or have explicit short (10–12.5 ms) authored tails; zero-pad only the tail to preserve authored timeline and 5ms renderer cadence, no clipping or normalization of input.

Follow [device-agnostic haptic format](https://github.com/facebook/meta-haptics-sdk/blob/main/resources/haptic-file-spec.md): normalized amplitude 0..1 with timestamps and discrete emphasis points; normalized frequency depends on hardware actuator configuration. Do not map normalized frequency to physical Hz arbitrarily. No device-specific calibrated amplitude mapping available for HapticBridge provider. Within-source relative comparison uses a fixed native identity output scale, no candidate renormalization; discrete emphasis scored as proximity of digital activation, not rendered pulse reconstruction.

## Reproduction
From checkout root, use same setup as README, then:

```bash
N3=neural/research/prototype/n3_cross_source
python "$N3/acquire_lofelt.py"
python "$N3/authored_reachability.py" --output "$HB_N3_DATA_ROOT/n3-authored-meta/authored-preflight"
```

Exact pinned source hashes and authoring metadata in `lofelt-source-pins.json`, `lofelt-acquisition.json`, untouched actual renderer identities and detailed per-case result in `lofelt-authored-reachability.json`. This is private authored-intent reachability only. No optimizer or trained model uses this data.

## Actual digital outcome — no safe GO

| Source | Quiet target retained baseline | Target-conditioned bounded diagnostic | Quiet target hops |
|---|---:|---:|---:|
| Woodsaw |31|31|56|
| Hammer |33|33|72|
| Cat purr |670|670|703|
| Rain umbrella |302|323|535|
| Rain car |696|714|824|
| Flashlight |2|2|24|
| Total (correlated hops, NOT independent sources) |1734|1773|2214|

Quiet target means 0 < authored normalized amplitude <= .1, excluding one-hop adjacency around emphasis to avoid treating unknown actuator pulse duration as exact continuous support. It is diagnostic, not a calibrated 90% product qualification metric. Actual unchanged reference output compared to privileged target-specific ±10% Low/Body/PresenceDetail/AirDetail finite-difference envelope intervention. Input audio never changed; no threshold adjustment, global pan correction, normalization boost or new model. Relative envelope MAE improved modestly on all six but quiet improvement only from two rain clips; positive target missing 557→506, quiet 78.32→80.08%. Rain car candidate had six actual direction reversals and strong transient relative error .1251; umbrella one lost positive active hop and emphasis activity 55→54/61. Hammer added one target-zero hop. Flashlight quiet remained 2/24. **Not materially safe cross-mechanism enhancement; no additional proxy optimizer.** Existing renderer broad and detail controls can recover some explicit authored quiet activation in rain, which identifies a genuine engineering opportunity but also confirms the need for independently validated device-specific target mapping, source-aware preservation and rights clearance before deployable learning.

### Source/time-aware follow-up (single privileged hypothesis)

Run `python "$N3/source_aware_guard.py" --output "$HB_N3_DATA_ROOT/n3-authored-meta/source-aware-preflight"` after acquisition, once only. The diagnostic protects authored emphasis/strong target-transient neighborhoods and projects only the locally direction-affecting component out of the per-band control vector when native stereo, active route groups, and identity rendering agree. No unconditional global pan or equal-band constraint. Ambiguous groups are unconstrained and not counted as source-direction evidence. Source-specific authored timing used offline, not a causal inference claim.

Car rain (205 reliable direction hops, 1396 ambiguous): unrestricted 6 aggregate reversals (1 source-confirmed), 10 known direction lost/weakened. Guarded 2 aggregate reversals (ambiguous), 0 source-confirmed, 2 known-direction lost/weakened. Quiet 696→714 raw→704 guarded; 8 new positive, 0 lost positive, 0 new target-zero hops; emphasis 284→287 raw→286 guarded; transient relative error .1251→.00974; total energy ratio 1.0157. Umbrella mono: 302→323 raw→315 guarded quiet, emphasis 55→54 raw→55 guarded; transient error .0535→.0305, but 4 positive reference hops lost vs 1 raw. Modulated 564/987 and392/1601 hops, with distinct per-band residual gains. Scoped evidence that source/time guard can improve actual renderer tradeoffs without global flattening, but still not safe independent cross-mechanism learning: useful hop loss, direction weakenings, insufficient coverage and no calibrated stereo/actuator target. No optimizer.
