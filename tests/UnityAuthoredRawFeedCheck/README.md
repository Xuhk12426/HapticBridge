# Private research feed validation

`dotnet run --project tests/UnityAuthoredRawFeedCheck -p:CorePath=/exact/built/HapticBridge.Core.dll -- /private/baseline/events.jsonl /private/enabled/events.jsonl`

This uses the real production packet decoder but deliberately does not confer a runtime package receipt, descriptor, ownership or activation. It rejects an authored diagnostic hint in the production packet; every event must remain Unknown, with contiguous sequence, complete lifecycle and positive measured spectrum. No labels/diagnostic logs are fed to profiling.
