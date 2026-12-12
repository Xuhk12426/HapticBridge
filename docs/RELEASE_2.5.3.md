# HapticBridge 2.5.3

This stable release uses the verified RC3 binaries. The tag and filenames retain the RC3 label to preserve existing download links.

## Apollo integration
- Automatic Apollo host association reads the local identity through the verified local Apollo process connection. Retrying works when Apollo is already running, starts later, or restarts; normal Apollo PIN pairing and controller readiness checks remain in force.
- **Open Apollo** starts an installed stopped service, waits for its web interface, and opens it. An already running service opens directly.

## Android branding
- Replaced inherited Artemis launcher branding with the existing HapticBridge artwork across launcher, adaptive icon, splash and recent-app surfaces. The original image is reused with its transparency and proportions; Artemis attribution is retained where appropriate.

## Automated verification
- Windows/Java integration verification passed 171 tests in the RC2 verification; the Windows RC3 package is carried forward unchanged.
- Android Gradle build, signing-identity preflight for all four ABIs, native-library baseline checks, Mobile host regression suites and API 29 emulator install/launch/branding checks passed.

## Physical verification pending
Physical Apollo association and restart behavior, gameplay, controller operation, pairing retention, Profile E output and latency remain unverified. Integrated Artemis game streaming remains experimental.
