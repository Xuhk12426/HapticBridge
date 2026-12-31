# Private Unity FIFO comparison — decoder, not product qualification

`queue_actions.py RUN PHASE` contains the exact predeclared 960x540 stock
DFU movement batch (intro, load-menu, workload, return-menu, exit). A human
or operator must verify actual visible screen before issuing each UI phase,
never force game actions into an unrelated screen, and may take an `inspect`
screenshot as needed. `ui-actions.py` from the existing private game runner
executes the bounded commands and logs actual action timestamps. This is not
an exact deterministic game simulation replay. Preserve actual divergences.

Build both adapter candidates with `build-single-publisher-candidate.py` as
described in the producer evidence report. Use two private identical stock
copies plus the individually pinned binaries, same unchanged save, game
settings and mode; capture separate fresh ordinary JSONL feeds through
`HB_GENERIC_EVENT_FEED`, no ownership nonce, raw-audio grant, model or
provider, no external audio capture/haptics playback. Use an isolated local
X display and normal game UI, then visible Exit. The production package
catalog is **not** changed or bypassed for a live renderer; these are
standalone observation-only research captures, not integrated product
runtime activation.

`post_pair.py` is the private receipt verifier used after the actual pair.
Run from the private workspace root containing `hb-fifo-ordinary-run` and
`hb-fifo-spsc-run`, the `hb-unity-stock/dfu-fifo-{ordinary,spsc}-private`
roots, and the independently prepared `hb-unity-stock-downloads/fifo-{ordinary,spsc}-before.json`
file hashes. The run scope must name the actual candidate fingerprint,
launch filename and `NoRawCapture: true`; keep ordinary final diagnostics,
normal `game-exit`, original-before and original-after-check receipts.
It verifies full immutable inventory, compares admission/population counts
and independently parsed provisional wire lifecycle counts; it does **not**
replace the production packet decoder. No raw/private game material belongs
in the repository.

The standalone C# program consumes the two actual closed ordinary feed
files directly with the shared production `AuthorizedEventFeed.TryDecodePacket`.
It reports packet acceptance, sequence/lifecycle integrity, observed positive
and positioned measurements, complete positive instances and stable-ID
overlap. It does not execute the live feed reader, renderer or hardware
provider. This is independent offline wire verification, not runtime
qualification. Build and run:

```sh
dotnet build tests/UnityFifoPairEvidence -c Release -m:1
dotnet tests/UnityFifoPairEvidence/bin/Release/net10.0/UnityFifoPairEvidence.dll \
  /private/ordinary/launch.jsonl /private/spsc/launch.jsonl
```

The actual comparison used these exact checker source bytes in a separate
private project referencing Core from combined main integration commit
`ae4530dff981d22f549ae5f62d31f663a5b4ac2f` (successful build, 0 warnings/errors).
For exact reproduction use that Core checkpoint as the project reference;
this isolated SPSC source branch has the same V3 ordinary wire schema but is
not the same full Core tree. Keep actual game receipts privately.
