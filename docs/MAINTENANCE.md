# Maintenance status

**HapticBridge 2.6.4 is the current published stable release. Active development has resumed on the separate 3.0.0 prototype branch.**

The previous maintenance-only decision after 2.6.2 was historical. The stable line still prioritizes reproducible reliability/security fixes. The unpublished 2.6.5 Alpha 1 candidate is maintained independently and must not receive prototype changes. The unpublished 3.0.0 Alpha 1 development line is not production-qualified or a recommendation to replace stable.

## Scope

Use [v2.6.4](https://github.com/Xuhk12426/HapticBridge/tree/v2.6.4) as the exact published baseline; preserve immutable signed assets and release tags. The two separate development lines require maintainer native/physical acceptance and local signing before release. Never overwrite signing identity or commit keys, credentials, model weights, proprietary SDKs or private diagnostic logs.

## Active development

See [3.0.0 architecture](3.0.0_ARCHITECTURE.md), [engine/version compatibility](2.7.0_ENGINE_COMPATIBILITY.md) and [native acceptance](3.0.0_LOCAL_QUALIFICATION.md). Authorized per-effect acquisition is primary, the optional offline LLM is engine-only, and the universal fallback is deterministic until a genuinely qualified lightweight audio separator is available. No active research model is shipped. These are scoped capabilities, not universal compatibility promises.

## Reporting issues

Open a [GitHub issue](https://github.com/Xuhk12426/HapticBridge/issues) with Windows/Android and app versions, phone/controller model, play mode, network route, expected behavior, actual behavior and reproducible steps. Attach redacted logs if useful; exclude PINs, saved pairing tokens and personal information.

[Latest release](https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.4) · [Known limitations](RELEASE_2.6.4.md)
