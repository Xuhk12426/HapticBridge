# N2 source-domain reassessment and next prospective control

**Research proposal, not an implemented training change or qualification.**
The prior matched ordinary and balanced +400 experiments failed the combined
physical-preservation and music rejection requirements. The same-corpus H5
N1 readout did not establish an actionable representation bottleneck. A new
architecture, loss or tiny same-panel optimization is not justified.

## Independently reviewed source-bank evidence

The eight exact frozen source indexes, including additive train-only sources,
contain the following historical verified/durably archived preliminary
training population. Immediately after the most recent cloud reset only the
12 selected H5 physical originals were locally restored; these numbers are
not an assertion that all audio is currently present.

| Role and acquisition collection | Original recordings | Conservative groups |
|---|---:|---:|
| Music, LOC Jukebox | 53 | 9 |
| Music, FMA/Citizen DJ | 10 | 6 |
| Music, Wikimedia Commons | 5 | 4 |
| Music, Sound | 1 | 1 |
| Physical, FSD/Freesound | 673 | 606 |
| Physical, Oculus audio collection | 278 | 113 |

Music: 69 originals, 20 groups, 14,022.5 indexed seconds; 60 declared stereo
and 68 compressed. Physical: 954 indexed rows, 951 originals, 719 groups,
7,663.0 indexed seconds; only 18 stereo, all rows WAV. Thus the role is
perfectly associated with constituent collection and strongly associated
with original channel/codec. Decoded common model PCM does not remove
historical compression/recording artifacts. This is a plausible shortcut,
not evidence that the learned model necessarily uses it. The earlier
level-matched experiment also retained unequal native level/support and
quiet-event exposure; this did not isolate a corpus/format intervention.

Exact frozen source index SHA256s (ordered):
```
8c52f2c02ffc2ae02ab10c93d0e76d0eed05e9b9cb656158b437d2061eafa921
5ea504bfb4d9b313ead529e52005b7ee96d8a9d8f1120c44bfe92c74e0e1551d
4e834feb799a0a77b43609820c694ed065ccfa9de537618fdbf89cf4be844265
1d636f53f06612a820333600178b50cd20295370e1a31e73cf897cd4d63c9984
019ac5e8dafea611f7f4973025f127c2d1afe7171cabe282bb4fbd444fd6cc17
97c55a91bf60a8878db1f769ed5cfa03397d2b176eabc13dc3a3e0c319410106
1f12fd97ad4fdba223581fd371b398bd23a4c567beac825ad9e0d6da9e3bb285
928f409776af88be2e4d40b3593084e492a41fd2f2dfbfd8aabf3cb508dbfd64
```
Official FSD metadata publisher MD5 pins reproduced. Relevant SHA256s:
`fsd-dev.json` b31a2eb130aea6d545d4b48511b24dfd0120420567a8d1066c52d54968bb3735,
`collection_dev.csv` 0a210e172dedf8ed4117cb43912c6ec08046c61000ba348d11d216dbe62bd3f9,
pinned HF metadata 0d8c53df48297d3bfc9976ba2d9bd1e0d1b8f852c0f194beedc340751dfcffab,
official groundtruth ce4ab5f01baa5a52b0ec892edaf137a7560743fce3a70155f8bf975c197ded1b,
DnR metadata 777202b3c9d12e610c6f0c6567dbf1a0af5e81c7f02f7ccb4d6f8d390cd4fe05.

## Same-collection music evidence and limitations

Primary FSD50K [official data release](https://zenodo.org/records/4060432)
and [article](https://arxiv.org/abs/2010.00475) describe weak multilabel
annotations and mono 44.1 kHz PCM16 distribution. Music labels do not prove
that an asset is a real musical phrase (rather than isolated instrument
sounds), source originality or recording/composition rights. The
[Freesound original source and licensing documentation](https://freesound.org/help/faq/)
is distinct from dataset metadata.

Independent metadata screen (no music fetched): 11,610 official train
Music-labelled, 3,240 CC0 across 216 uploaders, 3,205 music branch-only
labels across 200, 304 phrase/structure keyword candidates across 65,
182/42 after preliminary embargo, 20/12 first-person source signal.
Review identified 11 prospective author-original phrase recordings,
seven uploader groups, zero matching current FX uploader; genre
coverage narrow. These are **metadata candidates only**, not a verified
music bank or a training result. Author-dedicated original improvisations
or loops require clear composition and recording provenance; copyrighted
samples/remixes, generic instrument one-shots, mere 'recorded by me'
and unverified rights do not qualify for this work. Existing authorized
original music and independent proven public-domain recording sources
remain preferred. Never retrieve external protected music. No need for
a separate tiny optimization on these candidates. There is no new
arbitrary minimum training-family threshold. Existing independent
evaluation support criteria (30 renderer-active physical/nuisance
clusters, 20 quiet clusters) are separate from training corpus size;
latest N2 dev had only 10 nuisance clusters.

## Single prospective data-conditioning hypothesis

After restoring exact authorized sources and completing the N1 data
expansion, consider a **single** matched ordinary training-domain control;
use same exact saved parent/Adam, role balance, source identities and
intervals, sampling/gains/placements, music and FX exposure, objective,
512/128 signed causal geometry, optimizer and matched budgets. Candidate
training conditioning applies identical, role-blind seeded channel
selection and duplication to two channels during the isolated stage,
lossless common 48k PCM resampling and, only if materially justified and
predeclared, one shared source-level codec chain. Do not repair source
artifacts by amplifying weak sounds. Maintain native stereo and raw
sources separately; never modify the native held-out actual renderer
reference. Common conditions do not undo all historic codec/source
signatures or demonstrate source semantics.

Before training, independently verify exact conditioned clean-target
alignment/sample counts/lag and native-vs-conditioned actual renderer
quiet, onset, intensity and false-output consequences for physical
sources. Reject a chain that damages physical fidelity. No searching
multiple chains against development results. Reevaluate both ordinary
matched arms at one fixed meaningful exposure boundary; require
simultaneous physical/quiet and nuisance improvement over same parent
and control and adequate independent support. Do not automatically
continue another budget after an inconclusive result. Keep clean
reference non-dialogue input and actual imperfect N1 residual studies
separate; N2 independent improvement alone cannot qualify the cascade.

No new music payload, model fit, renderer action, held-out access or
changed gate occurred during this review. Full official representative
DnR v3 remains mandatory; supplementary domain controls cannot substitute
for it. Production NO-GO remains unchanged.

## Actual stereo-safety input preflight (2027-01-01 13:33 Pacific)

The exact 8 restored stereo TRAIN FX recordings (all same Oculus/Meta
collection; eight source groups) were prospectively frozen from the
verified sourcebank. Two ordinary isolated draws per source, one
seeded choice of left/right channel per draw with opposite choice on
the second. Both choices rendered independently against the exact
unchanged native mastered waveform, history and score timing. No
altered gain, normalization, clipping, model training or dev/test
access. Plan SHA
`f2b95ad245bf7c3a264d9aae2fca202c90873d465a55dfb8b187bb7049437024`;
actual result SHA
`2f57574cc0b7078f8c7512f13b232569af7a5b929a299de54f0bce8aaead777b`.
Independent source/aggregation review passed.

| Actual renderer | Seeded duplicate | Opposite channel |
|---|---:|---:|
| Strict physical /1041 |236|258|
| Quiet /108 |5|10|
| Onsets /98 |48|47|
| Direction retained /500 |0|0|
| Unsupported active blocks |443|475|
| Valid/available draws |16/16|16/16|

All seven groups with directional support lost every directional
reference under either duplication choice. The symmetric waterfall
dominates a disproportionate share of preserved blocks; family-macro
strict for the seeded pick is only .1533. The limited single-publisher
panel does not establish universal statistics, but actual counterexamples
suffice to reject blanket mono duplication as a replacement of native
stereo targets/inputs for a spatially faithful model. Do not repeat
the remaining ten same-collection examples merely to establish the
same incompatibility. Retain native stereo and the unchanged actual
renderer. This does not exclude distinctly justified supplemental mono
augmentation or stereo-safe anti-shortcut methods, and does not
establish neural learning failure (zero updates). Investigate legitimate
bulk stereo effect sources and whether domain format is causally
relevant rather than merely correlated.

### Bulk source access reassessment (13:42 Pacific)
The creator-owned [Nox Essentials](https://nox-sound-design.itch.io/essentials-series-sfx-nox-sound)
explicitly states CC0 original recordings, 1,644 effects and one
988 MB ZIP. Published inventory includes 23 stereo Iceland water flows,
14 stereo São Miguel flows, 18 mostly stereo nature loops and
161 mostly mono vehicle sounds, plus mono footsteps/voices and
electromagnetic recordings. No music category. One creator and strongly
correlated environmental mechanisms limit independent support. Official
free access page and actual link were verified without donation/login.
Both a normal browser download request and the site's explicit
alternate-download option timed out waiting for the archive; no file
appeared in the workspace, so zero bytes are counted. No further
retry or access workaround. A legitimate user-supplied original
archive remains an option only if needed; do not count as acquired.

The stronger household binaural dataset's official OSF API node
xbvw2 points to license 60bf992258510b0009a5a9a6, explicitly
CC BY-NC 4.0; paper CC BY 4.0 does not clear data. Sonniss explicitly
excludes ML in its [GDC bundle license](https://sonniss.com/gdc-bundle-license/).
Neither is an eligible commercial-oriented training source here.

[FoleySet official Zenodo](https://zenodo.org/records/20735877) metadata
lists FoleySet.zip 2,155,111,130 bytes, MD5
`9eb1b8230abf6741b9daa92fbd118cc5` and collection CC BY 4.0.
[Official metadata CSV](https://github.com/WangSun725/FoleySet-A-Multi-Level-Human-Annotated-Foley-Sound-Dataset/blob/main/metadata/foleyset_metadata.csv)
SHA256 `5f8b58884a9eea57b7e104ec3b94c68b0abd48b2005aaa29ef2b91ac43407495`
actually verified; [paper](https://arxiv.org/abs/2606.25980) describes
CC0 original Freesound recordings, manual exclusion of instruments/loops,
but distributed audio is mono and normalized to −23 LUFS.
One music-tagged original (705509) remains unresolved. No bulk audio
retrieved. 6,800 non-Human train rows/3,678 original IDs/1,284 uploader
aliases; 2,584 rows/1,340 IDs/877 aliases after current-train identifier
and uploader, active development/reserve and FoleySet val/test uploader
exclusion. These are metadata-only upper bounds requiring historical
DnR/quarantine joins and original rights/level/format validation if a
future distinct hypothesis warrants acquisition. Normalized archive
cannot establish native level, quiet fidelity, or stereo reinforcement.

Native stereo imbalance is correlation, not established N2 classifier
causality. A stereo-preserving conditional sensitivity test (swap
channels and compare against swapped clean target; or controlled
mid/side attenuation with its own transformed renderer reference)
could distinguish role bias from legitimate spatial dependence if
the current learning evidence supports a new intervention.
