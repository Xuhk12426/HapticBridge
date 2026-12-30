# Exact stock managed direct-edge feasibility (diagnostic only)

The previous actual authorized isolated Unity session joined 17/19 stack-sampled
contexts to independently decoded positive complete source instances. All
reported offsets were 0, and sampled diagnostic P95/max was 11.4876 ms
(game thread, not a haptic renderer interval). Neither method names nor sampled
offsets establish an exact authored audio edge. This pass reads the exact stock
game PE and exact Unity AudioModule PE, validates assembly reference identities
and MethodDef/MemberRef signatures, and hashes complete original IL bodies.
It does not load the stock assembly, invoke its methods or install any hook.

| Observed game MethodDef | Direct exact managed callvirt offsets (decimal) | Other calls | Whole-method scoped attribution |
| --- | --- | ---: | --- |
| 100669149 | 1222, 1258, 1507, 1539 (two-argument overload) | 70 | Reject |
| 100677794 | 35 (one-argument overload) | 3 | Reject |
| 100668227 | 61, 101 (two-argument overload) | 9 | Reject |

The first and third methods have several syntactic candidate edges and
conditional execution. The second has a direct single-argument edge but other
calls can execute before it. Exact Unity MethodDef 100663412 delegates once to
100663413 with the original source/clip and default volume 1, no branches;
100663413 is the existing observed two-argument shim (null-check branch and
actual helper call). Target PE SHA/MVID, original method body SHA, exact
MemberRefs and resolved MethodDefs are in the adjacent compact receipt.
No exception handlers in these three stock caller bodies does not prove
absence of runtime exceptions or reentrant intervening callbacks.

Reproduce with .NET SDK and an authorized installed stock game:
```sh
dotnet run --project tests/UnityAuthoredCallEdges \
  -p:CecilPath=/authorized/stock/BepInEx/core/Mono.Cecil.dll -- \
  /authorized/stock/Game_Data/Managed/Assembly-CSharp.dll \
  /authorized/stock/Game_Data/Managed/UnityEngine.AudioModule.dll \
  100669149 100677794 100668227
```
The tokens are measured previous diagnostic inputs, not built-in adapter or
classification rules. Wrong declaring assembly, same-name wrong-version assembly,
wrong clip assembly, static lookalike, wrong second argument and wrong return
negative controls passed. Full diagnostic output SHA256
c05a1eac8fdabb495fc9d70d489a6c3ee0040bcc2a3f097aeb608f474a2fc6ae.
The committed compact receipt intentionally omits game IL listings and names.

## Decision and next safety gate

Do not use a whole-method prefix to infer any of these edges. A narrower
authorized diagnostic may someday bracket the actual verified call instruction
itself, preserving the evaluation stack, argument ordering, original callvirt
null behavior, branches/labels and exception semantics. It must independently
verify exact loaded game assembly SHA/MVID, current method body SHA, exact Unity
audio DLL SHA/MVID and method definitions, no conflicting patch, supported
control flow and one actual expected callback association. It must fail closed
on unknown indirect calls, branch/exception complexity, unsupported ABI,
modded target, overflow/reentry/ambiguity or unproven compiler transformation.
Do not patch the assembly file or arbitrary methods; no runtime work has been
approved in this static pass. Capturing source and clip as arguments already
on the exact verified edge could permit strict same-reference association, not
arbitrary inspection of argument/locals. It would still require isolated runtime
tests, proper cleanup after exceptions, bounded thread-local state and an
asynchronous fixed-size diagnostic ledger. Do not treat static proof as
runtime activation, semantic classification or physical output.

An offline diagnostic-only initial-observation ledger can join prior successful
samples by exact run/session, installed game build and adapter fingerprint,
loaded assembly pin, stable source ID and decoded accepted nonzero instance ID.
The observed 17 complete positive joins establish a limited method-level
advisory descriptor, not exact offset, semantic category or persistent
source meaning. A single source may play through several paths, an instance
ID is session-scoped, and the same clip may have different semantic use.
Unjoined, truncated, duplicate, conflicting, stale or unmatched instances
must not contribute. Existing sample rows have no proof of all competing
calls or unobserved contexts; a successful join cannot establish absence of
contradictions. The current diagnostic rows lack a production-authoritative
session authenticated binding and consumer-side typed validation, so they remain
separate from actual Qwen inputs. Even once those gaps close, authored method
metadata can only be evidence alongside actual measured histories, not
classification labels or autonomous permission to route an effect.
