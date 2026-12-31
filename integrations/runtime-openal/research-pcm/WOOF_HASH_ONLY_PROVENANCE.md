# Actual Woof hash-only source provenance (research only)

Scope: stock Woof 15.2.0+dfsg-1 / Freedoom 0.13.0-2 existing game,
actual supervised ordinary menu/gameplay/movement/quit. Three previously
observed static opaque source IDs selected in a private hash-only grant.
No raw audio windows, music material, model inference, training, or
production activation.

Exact research runtime SHA256
dde65381b8e8dc158ba64b9c0ce5c82a14e400413b1a1794704c8cfbdbebac04
built from verified code checkpoint 6e855dfda2b5b55e3ed88985b0ab99233803b73b
and documented at 8c0b5d5ace5a35a84f91c18b645b92749e1f6473.
Private launch copy preserved original Woof, PK3 and IWAD bytes. Exact
runtime hash and actual mapped device/inode checked against supervisor.
Independent normal process exit and unchanged files verified. Game music
disabled; no additional game/software assets acquired during this trial.

| Stock artifact | SHA-256 |
|---|---|
| Woof executable | ffa49b10a08a8726d307c5490116d260ea1a504fba153b937bd6bde9c6d9fac8 |
| Woof PK3 | 342dc38f7b142bfd86eaec5ba54ec7f5ebb4a8e6318d666afcd48e0f1be4fa64 |
| Freedoom2 IWAD | 92e73a81f75a03e29984e293da040928ddafd1cbad26a629489073a46e475347 |
| official Freedoom Debian package | 2671a19ec2b917e81031ccb067e317d46ea4f3d4591fd8b533248bed7facc4c6 |

Freedoom package copyright (Files: *, copyright 2001–2024 contributors)
BSD-3-clause; upstream [license](https://github.com/freedoom/freedoom/blob/v0.13.0/COPYING.adoc).
Preserve notice and restrictions; game use/research only, no redistribution
of audio or proprietary game files in repository. This evidence is not a
general legal opinion or training/data-sharing permission.

## Actual hash-only pass

Production Game.Build digest suffix
933989108842DEF99AD31E30A85114779BC13AA8C2AF4C9586748214E9E77646.
Supervisor `grant-hash` selected exactly the following IDs, verified
existing stock game SHA and copied runtime SHA/inode, normal exit0,
`finalize` returned 5 hash rows and rawAuthorized=false. No window files.
Native actual runtime:661 mixer blocks,224 published, zero drops,
unsupported, overflow and contention; hash writerFailed=0, revoked=0.
Independent ordinary-feed audit: epoch1, 29 Starts (24 refreshes), 195
Updates, 5 Stops; five lifecycles closed, 3 identities, 224 spectra/positions,
max one active instance, zero orphan/sequence gap/ownership marker.
Production decoder received229, drained29 Start+155 Update+5 Stop,
184 measured records, zero rejected/dropped/stale/gaps, five instances,
597 rendered blocks all silent on Unknown discovery, final silence.
Actual visual menu, new game, move and Quit. This is research acquisition
only; not an automatic production adapter, semantic or physical test.

| selected static identity suffix | exact matching IWAD SFX lump | rows | mono source rate and sample count |
|---|---|---:|---|
| 9359695aa903739d | DSSWTCHN | 2 | 22050 Hz, 17971 |
| b677c48c9cbc93f8 | DSPISTOL | 2 | 22050 Hz, 10994 |
| 114c86aef5c21ba0 | DSPSTOP | 1 | 22050 Hz, 24261 |

Each repeated runtime full digest and shape agreed for the same identity.
Read-only WAD directory parser examined 109 unique DS SFX entries. Only
three candidate headers matched observed shape. Independently replayed
pinned engine's integer DMX conversion in memory (no output audio files,
no music lump data examined): eight-byte header, 16 sample bytes trimmed at
each edge, conditional fade 1000 microseconds toward 128 with C truncation.
Whole-buffer SHA-256 matched each *unique* selected observed digest; no
duplicate WAD name and none overridden by the five DS-named PK3 files.
Reproduce using `verify-woof-sfx-provenance.py <authorized-iwad> <pk3>
<private-hash-preflight.json>`. No privileged source identities given to
any future model; this is independent ground-truth evidence only.

Primary code:
- [I_GetSfxLumpNum DS namespace](https://github.com/fabiangreffrath/woof/blob/woof_15.2.0/src/i_sound.c)
- [I_OAL_CacheSound and FadeInOutMono8](https://github.com/fabiangreffrath/woof/blob/woof_15.2.0/src/i_oalsound.c)
- [FADETIME = 1000 us](https://github.com/fabiangreffrath/woof/blob/woof_15.2.0/src/i_sndfile.h)
- [actual menu uses same families](https://github.com/fabiangreffrath/woof/blob/woof_15.2.0/src/mn_menu.c):
  swtchn menu transitions, pstop menu up/down, pistol menu item confirm.
- [platform stop usage](https://github.com/fabiangreffrath/woof/blob/woof_15.2.0/src/p_plats.c)
- [pistol effect usage](https://github.com/fabiangreffrath/woof/blob/woof_15.2.0/src/p_pspr.c)

All three are exact nonmusic SFX families, but reuse in UI/world means
their individual observed playback role remains Unknown without
independently attributable event context. Do not label one physical
or UI solely from sound bytes, and do not treat this small role-reused
panel as general audio classification or retention qualification.
Independent reviewer verified original license, pinned engine conversion
and evidence/script hashes; separately identified the reused UI roles.

Private derived evidence hashes (source digests and artifacts remain private):
- hash-preflight: df60a542565e90d239679d7e58c5433b5ee4c8adbcffb8d8aa0d840c5ad56d2b
- hash-integrity: 7a72410b70bb62444b954ec0df93a129dc5a27a57be88da24b3f175c978eb6c6
- ordinary feed: 4a244b02f8639b91d2452f031c79af637f5a2a9c8f7b3ac95cd653a64b70e4f5
- production decoder: e7357f6d637a087ceddd87916a477fecf683d5599f861e6a00a8611c3cc9fc91
- independent raw-metadata audit: 3a51abcc3f34174e28ecb3f9e134fd9e3717ad14785348b886ed443eab57de31
- supervised normal exit receipt: 085134d9360f4de48e3c0bc428dcfb8614bebb29c36d9e34991bed09bef93b3c
- exact local provenance proof: e20be18bf1b361f17b8006e1a1ecfbf714d75e87e4b7bb1c5a1ef30efaf5d32e

This receipt authorizes no raw capture by itself. Future source-local audio
capture requires fresh exact game/build/runtime/whole-digest-and-format
grant, independent consent and collector settlement, source role caveat,
bounded retention, verified source joins, and no musical/unselected data.
