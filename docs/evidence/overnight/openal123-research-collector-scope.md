# OpenAL 1.23.1 exact selected source collector/issuer research variant

Status: source-only; independent static review, no compiled collector or
actual raw gameplay proof yet. Separate isolated research branch based on
Liquid research checkpoint `cfeb56b45f7a7fd243b37f9026f0d9ab0b750537`.
Do not merge into the product automatically. The stock runtime research
controls and actual hash-only source acquisition are the separate
checkpoint `01e41ee16bbc38ade3f53a6998f64ba73446cee3`.

## Problem and boundary

The existing `RuntimeSourceIdentity.OpenALQualification` accepts the
1.25.2 Linux runtime basename, and public `RuntimeSourceIdentity.Matches`
accepts only its qualified version. OpenRA's proven 1.23.1 app-local
`soft_oal.so` is loaded by a managed game apphost. Relabeling it 1.25.2,
adding unsupported static import evidence, or broadening public runtime
identity matching would falsely qualify a production route. Instead this
isolated build uses an internal sealed token solely for actual private
ObserveOnly collection and host issuer. Its truthfully labeled
`OpenAL Soft 1.23.1 (research-only)` runtime remains rejected by unchanged
public `Matches`, `OpenALQualification` and playable-profile ownership.
No production catalog, normal runtime identity, profiler, provider or
controller path has been enabled. No raw content or semantic labels are
committed. Local content rights/selected source authorization remain
independent from proof of legitimate ordinary game play.

## Exact host scope and collection

`OpenAL123ResearchScope` validates Linux ELF x64, actual exact registered
apphost, named app-local research library `soft_oal.so`, full byte hashes
and five exact managed release assemblies (apphost may be byte-identical
across different managed versions). It verifies current actual Core
`Game.Manual` build, private run and scope path, exact original grant hash
and canonical host-scope fields, selected full SHA/mono or stereo shape,
active nonrevoked retention, and actual opened ELF/library inode match.
The existing independent host supervisor separately validates actual
mapped device/inode and normal process exit. No fake `DT_NEEDED` proof
or broad game authorization. The token cannot be obtained from model
response or public runtime factory. Internal `Observations` overload
permits only Engine observation cache under the same private run;
standard public constructor still rejects this legacy identity.

Two explicit research-only CLI modes use actual `AuthorizedGameLive`,
`ResearchCollectorReceipt` and `OpenALResearchGrantIssuer`. The collector
must arm before the fresh one-use grant begins; no primary/profile input,
no engine ownership, no physical output, same exact loss/stale/silence/
complete positive-history acceptance. Only this token permits bounded
300-second research session (ordinary 120-second cap unchanged). A
background off-clock host-grant/inode/revoke/retention guard exits early
only after exact settled normal host exit feed bytes and received count,
then allows 500 ms existing clock drain without modifying event 5ms timing
or stale thresholds. Bounded 2s partial receipt publication retry only
for freshly empty/growing nonterminal host exit metadata; terminal
collector and host issuer still require strict normal exit, PID gone,
exact feed hash and received count. Research receipt/wave issuer does
not replace raw finalizer or infer instance identity from fingerprint.
Existing 64 history retention unchanged; any missing selected exact
complete lifecycle history fails the actual join. No production buffer,
retention, threshold, freshness or scheduling changes.

The prior accepted deferred transient terminal-order correction
`015dd9efcb0df83c257d9c062e5bba111d2353d1` (independent remote
`46b43fb` / `afebd867`) is copied exactly into this isolated branch,
including targeted regression. `Live.cs` Git blob
`53c2ad99c1ee015551b419c88c387dbec0213571`: do not allow a later Start
past a deferred earlier terminal and fabricate overlap. Actual lifecycle
order, genuine simultaneous effects and final silence test preserved.

## Private cleanup and staging

Same exact verified `scope.py` creates the independently authorized raw
scope, supervises actual game process, finalizes full selected source
hash/shape and exact ordinary join, and purges raw/WAV/proofs on expiry or
revoke. No raw recording outside the scope. Additional research-only
outer-retention helper protects named outer receipts (`collector.json`,
`decoder.json`, issuer hash and independent decode/logs) and research-ready
profile marker under the exact owner-private run. It never recurses or
follows links and leaves ordinary compact observation cache private and
separate; after revocation no model-ready marker remains. A synthetic
metadata-only control passed revoke cleanup, ordinary compact cache
preservation and suspect symlink isolation. The host must also explicitly
verify purge and rerun the bounded cleanup if necessary on failure,
revoke or expiry. The old hash-only attribution receipt containing
source identities/digests remains private under the earlier scope; its
independent proof is verified locally when issuing a new selected grant
and must receive explicit cleanup when no longer needed. No source role
names are passed into the raw grant or collector/issuer.

## Required build/tests and actual qualification

Compile only isolated `tests/SpatialLab`, not an installer or product.
Run `feed-lifecycle-order`, `liquid-profiler-research` (controlled tests,
not model) and applicable actual legacy scope negatives. The command
`verify-openal123-research-scope <exe> <library> <private-scope> <grantSHA>`
uses an already freshly authorized exact scope but opens no raw, starts
no game and writes no observation. It requires the exact scoped host
identity, rejects changed game build/runtime/grant/feed/proof/cache path,
rejects public 1.25 relabel and ordinary observation constructor, and
asserts unchanged production ownership denial. In actual game run execute
this test before launching the real collector.

```
SpatialLab runtime-game-observe-research123 <scope/ordinary-feed.jsonl> \
 <exact-game-elf> <exact-private-soft_oal.so> <private-run/profile> 300 \
 <private-run/decoder.json> <private-run/collector.json> <grantSHA>
# Launch actual exact game under the verified host scope supervisor only
# after collector reports ready. Finish normal game exit, scope finalizer,
# and independent exact packet decoder before issuing semantic proof:
SpatialLab issue-liquid-openal123-research-grant <exe> <library> <scope> \
 <integritySHA> <originalGrantSHA> <collector.json> <collectorSHA>
```

Explicitly authorized source selection comes from sealed independent
in-memory attribution and previous raw-free hash preflight. User scenario
repeats two real mirrored power plant placements, first-only authored
new-options notification, no music/video/downloads/network/other source
capture. All three selected families <1.8 seconds; this does not create a
long-source panel. Require no dropped/rejected/gap/stale, normal process
settlement, zero ownership/output, unchanged original/content and actual
mapped research library, and exact raw-to-retained history matching. If
collector drops or selected history pruned, no qualified comparison.
Record no raw or private source SHA in Git. No model inference or actual
raw run has occurred in this collector variant. Build/controlled negative/
actual qualification pending explicit execution-window clearance.
