# Stock OpenRA: targeted actual world-position follow-up

## Scope and setup

Follow-up to the 315 positive all-zero-coordinate observations in
`game-observation-receipt.md`. Same independently developed OpenRA Red
Alert release-20250330 Linux x64 AppImage, official Quick Install data,
same previously controlled-qualified OpenAL Soft 1.23.1 observation-only
candidate SHA-256 `3d8b1b2a4c15038b370b957162c72bd47a1c2292d798421eeed292b654752197`.
Stock bundled runtime SHA-256 `8f284ef74e7f2dce92d35401d90c4f69b94753e5f88fc3613cc4fb790731ef83`.
No candidate code or game content change. Private fresh copy and support,
normal app-local replacement, authenticated private Xvfb, software GL,
paced null sound sink, no raw audio or model, no music/video package or
capture, no downloads or external network game. Telemetry explicitly
declined; persisted `SendSystemInformation=False`, `MusicVolume=0`,
`VideoVolume=0`, `MuteBackgroundMusic=True`, `AllowDownloading=False`,
`FetchNews=False`, `EnableDiscordService=False`. Screen edge panning
unchecked during first launch to keep camera fixed.

## Predeclared scenario and independent source rationale

[Exact release PlaceBuilding.cs](https://github.com/OpenRA/OpenRA/blob/release-20250330/OpenRA.Mods.Common/Traits/Player/PlaceBuilding.cs)
validates normal placement and uses the newly created building's center for
world sound playback; new-options speech is a separate notification.
[Exact release Building.cs](https://github.com/OpenRA/OpenRA/blob/release-20250330/OpenRA.Mods.Common/Traits/Buildings/Building.cs)
computes the actual building center from its map cell and shape offset.
The shipped `mods/ra/rules/defaults.yaml` (SHA-256
`fdd6caa9513544a08b5e3e33363683a1b153d11c2e94a860ae638ac65e2ba469`)
authors two build sounds under the normal basic building rule. These
sources establish why building placement, rather than unit selection or
movement-order acknowledgment, should produce actual positioned audio.
Neither supplied semantic labels nor identity-to-asset maps are given to
the adapter. No game source was modified, compiled or instrumented.

Fresh actual skirmish in Operation: Goldmine map, local human and Rush AI,
MCV-only, default normal speed, no debug/cheat menu. In actual visible
window 1024x768 on 1280x800 display, selected MCV, right-clicked self to
deploy the displayed construction yard at x640, queued ordinary Power
Plant, waited for READY. First attempted preview was invalid on terrain;
moved to valid preview, placed building at x553,y339. Screen shows actual
completed left building and power 100. With unchanged camera and yard,
queued second same-type plant, waited READY, placed x727,y340 on right.
Actual two buildings visible and power 200. Normal Escape → Abort Mission
→ Leave → lobby Back → main Back → Quit. Settled process exit **0**.
No forced stop; game clock advanced from 00:02 to 01:22 and beyond. The
control was a visible world event, not a speculative association with UI
click, frequency, event name, or an arbitrary time after play began.

## Exact private artifact hashes (only sanitized metadata retained here)

| Artifact | SHA-256 |
|---|---|
| Stock 1,350-file manifest before and after | `1cde5b51ca1a358cc68673c7e6882d6ffa96377250e3aaf60322993d80b5be3e` |
| Private 1,311-file candidate manifest before and after | `f47bc57f4bb6e33a8b20db96e4fa108e61660b8b899f48489745ef225280f7d7` |
| 39-file private content manifest (39/39 checks passed) | `c99a0ddbd69746ec21034907aac294192acb41ec986cd956c9fc33cd7e468a81` |
| Actual game child app-local runtime mapping | `752c520625a55d3793f7a0c8152afa1cc18f2027a17d7eb1429da786eeb2e553` |
| Exact ordinary metadata feed | `f344ff8cc7158131e71b15439feef16a77bbaeecdfb67aa2d327c066b423fe49` |
| Private host action/feed byte-offset markers | `260242793ae3c42a22721e1e9aaae9b5251f3ff4c1b6dcbd1344309e2d13b032` |
| Valid left preview screenshot | `365b9d62242c6609af38decbb4dc5e7d639581e39133c3c0073f0d913d5b699e` |
| Completed left building screenshot | `4ea7722c0f81f6b3aae4dcd48ec2da40a3e61d6e4782f877e089bcc426375671` |
| Valid right preview screenshot | `53e68c1afba574b90932d5f4bb00ec09ddf03acc840b9929bc1d2ac78d22de49` |
| Completed right building screenshot | `7519ee2a3538e75b57c7fb6b70f0a9de47473c68657222d0d65ba1c3bf95bf47` |

## Actual observation results

Producer: blocks=7931, published=1430, dropped=0, unsupported=0,
overflow=0, contention=0, partial-coverage-only. Same shared packet
reader `tests/Oal123ObservationAudit` exited 0, no model/profile.

| Measure | Actual |
|---|---:|
| Accepted wire records, starts, updates, stops | 1650 / 434 / 996 / 220 |
| Refresh starts | 214 |
| Positive measured records | 1430 |
| Zero / nonzero source coordinates | 1027 / 403 |
| Negative / positive horizontal projection | 140 / 123 |
| Opaque static source IDs / noncentral IDs | 14 / 3 |
| Distinct closed positive instances / noncentral instances | 220 / 8 |
| Instances displaying changing coordinates | 0 |
| Max concurrent observed instances | 3 |
| Rejects / gaps / orphans / ownership heartbeats | 0 / 0 / 0 / 0 |

The feed contains no producer timestamps. Private harness recorded file
byte offsets before and after each ordinary mouse/key/wait/screenshot
operation. Writer flushes after each record. A complete-row-only selection
between before-placement-click offset and after-settled screenshot offset
provides arrival bounds, not measured 5ms event synchronization. Menu
control before the Start Game click (byte 0..21655) contains 41 positive
records, all zero coordinate, none noncentral. In both world intervals,
listener=(0,0,0), right=(1,0,0). The two mirrored placement windows yield
exact same two opaque static identities, separate runtime instances:

| Placement window | Opaque suffix | Instance | Positive records | Source coordinate | First positive seq / stop seq |
|---|---|---:|---:|---|---|
| Left, bytes 327913..433635 | b2f9621761fd218d | 111 | 35 | (-3584,+2560,+2133) | 735 / 818 |
| Left, same | b198bd6639aef131 | 112 | 88 | (-3584,+2560,+2133) | 736 / 925 |
| Right, bytes 615448..677167 | b2f9621761fd218d | 211 | 35 | (+3584,+2560,+2133) | 1376 / 1446 |
| Right, same | b198bd6639aef131 | 212 | 88 | (+3584,+2560,+2133) | 1377 / 1500 |

Left additionally contains 90 positive records with an unrelated center
identity (the visible new-options notification was shown, but opaque
source ID alone does not establish its exact semantic label). Right has
only the 123 positive positioned records. Both sides have complete stops,
not truncated clips. Same two source fingerprint IDs and same counts on
both sides, with equal and opposite horizontal direction and identical
other coordinates; all corresponding source records on each side agree.
Actual fixed viewport building locations independently support the sign.

The following diagnostics reproduce window membership and signed listener
relative position from a private actual feed, following successful shared
packet decoding above (paths are local placeholders):

```python
import json, collections
rows, offset = [], 0
for line in open('/private/session/live.hbevent', 'rb'):
    row = json.loads(line)
    start = offset
    offset += len(line)
    if row.get('Level',0)>0 and row.get('Spectrum') is not None:
        rows.append((start,offset,row))
for name, lo, hi in [('menu',0,21655),('left',327913,433635),('right',615448,677167)]:
    selected = [r for a,b,r in rows if a>=lo and b<=hi]
    counts = collections.Counter((r['Id'],r['Instance'],tuple(r['Source']),
                                  tuple(r['Listener']),tuple(r['ListenerRight']))
                                 for r in selected)
    print(name, len(selected), counts)
```

## Qualification boundary

The prior all-zero run was a real failure to establish spatial evidence,
not proof that this version of the adapter or title cannot expose world
positions. The same unchanged runtime now acquired actual world-positioned
source records with correct opposing horizontal signs during genuine
observable building events. This establishes **scoped actual-game source
positional and left/right directional acquisition**. It does not establish
moving source tracking, full coverage, exact per-actor identity, semantic
classification, event-time alignment, adaptive profile, renderer/controller
provider output, physical fidelity, exclusive ownership, automatic
activation, latency or actual-game listening waveform parity. Source
fingerprints remain opaque, version-specific and not raw-audio permission.

Independent fresh-context review inspected actual private screenshots,
arrival offsets (newline aligned), raw metadata feed counts and complete
lifecycle records. It independently reproduced the matching source
positions, verified the opposite visual placements and confirmed the
normalized horizontal position projection of approximately ±0.73237.
That projection is a geometric result, not rendered left/right intensity
or physical actuator output. Reviewer scoped GO only for positional and
directional acquisition and retained the above limitations.
