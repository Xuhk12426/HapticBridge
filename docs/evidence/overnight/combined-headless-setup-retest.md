# Combined 3.0.0 headless setup recheck

Base commit: `55c97b4d31f44ec3265a7462075c0655565624a3`.

The combined Windows-targeted Avalonia/Skia headless run previously failed
`WindowsInterfaceTests.HeadlessSpatialDialogsRenderAndInteract`, line 475,
after 17 seconds. The specific assertion was "Explicitly applied authorized
exporter exposes engine-only profile workflow." The 14 separate deterministic
setup tests passed. This failure is retained as evidence, not erased by a
subsequent pass.

## Independent diagnosis

Compared with the earlier successful deterministic-setup branch `60889e6`,
the combined `MainWindow.Games.cs` difference is exclusively fresh runtime
launch feed creation (`AuthorizedEventFeed.ForRuntime`); the headless fixture
never launches its intentionally non-executable sample. Configure/Apply,
setup visibility and exact adapter authorization logic are unchanged. The
following screenshots are byte-identical between the prior successful setup
run and the combined failing run, before the failed transition:

| Capture | SHA-256 |
| --- | --- |
| Feature-compatibility-expanded | `ff1527132a2f9603f77cbe4628af08962e6f713b0ca814cc4ce3028d32882f22` |
| Feature-compatibility / Selected-wide | `c792fa27d324a8ec7d274322e9bcbfec88e4f73557d4000f9a733f73da542ec0` |
| Navigation-return-to-gallery | `656be10371e542f8ebf843052d4a75ebe3cb13d88715f75304b75a39171d9415` |

The previous test asserted only final visibility and did not verify that
Configure/Apply really received the pointer click, that the actual playback
mode was staged, or that the automatic engine preference was persisted. A
center coordinate inside the window is not necessarily a hit-testable target
when a scroll viewer clips its descendants. The existing test separately uses
an explicit scroll helper for other controls for this reason. Nevertheless,
no definitive failed click or failed storage operation has been observed in
the original failing run. Do not infer the root cause from these possibilities.

Retained the exact production pointer path and original waits. Added test-only
hit-target diagnostics, actual Configure/Apply event counts, staged mode
assertion and exact persisted settings assertion before the existing visibility
requirement. A failure now captures the actual post-Apply screen, not just an
assertion at the end. No event injection, test bypass, gate relaxation,
additional pre-click sleep, or change to application behavior was used.

## Actual independent retest

Built the Windows-targeted test project, single MSBuild job, with the .NET
10 SDK (`-p:EnableWindowsTargeting=true`, Release). Build: **0 errors, 22
existing warnings**. Copied only the build output to a disposable test folder
and removed the WindowsDesktop.App runtime framework entry from the copy's
runtimeconfig for the actual Linux headless test. Used an explicit owner-private
HOME, XDG runtime directory and existing private LocalApplicationData folder.
No user installation/profile data was used.

```sh
dotnet build tests/HapticBridge.Tests -c Release -m:1 \
  -p:EnableWindowsTargeting=true -p:NuGetAudit=false --artifacts-path <private-artifacts>
# In an isolated copy of the output, after adapting only the test runtimeconfig:
HB_UI_CAPTURE_DIR=<private-captures> dotnet vstest HapticBridge.Tests.dll \
  --TestCaseFilter:FullyQualifiedName~HeadlessSpatialDialogsRenderAndInteract
```

**PASS 1/1, 52 seconds**, actual Skia frames and pointer input, 36 captures.
The former failure point passed all additional checks, including exact saved
`Enabled`, `AutoExporter`, `PreferEffects` booleans, profile visibility and
optional AI still closed/no worker started. The later `Navigation-engine-setup`
frame is byte-identical to the prior successful isolated setup frame
(`80ac2f68785b6929911a118f65eee37ebf3282f0094c737703dd688a1d15b17f`).
Remaining dialog navigation and profiling presentation checks completed.

**Conclusion:** the failure did not reproduce under this verified test
configuration; no production gate defect has been established. The precise
reason for the intermittent initial failure remains unresolved. Prefer the
instrumented regression because it will distinguish actual pointer failure,
staging, preference persistence and visibility if the problem recurs. Do not
claim the test proves a permanent fix, native Windows runtime rendering, an
actual game feed, model qualification or physical controller behavior.
