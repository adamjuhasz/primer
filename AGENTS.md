# PrimerOS repository instructions

Read the [implementation plan](docs/IMPLEMENTATION_PLAN.md) before work. Maintain the [status ledger](docs/STATUS.md) and [architecture decisions](docs/DECISIONS.md). Consult the [hardware handoff](docs/HARDWARE_SESSION.md) before servicing an R1.

## Mission

Build a reliable native Kotlin picture book for the Rabbit R1. Prioritize safety and lockdown, battery endurance, responsiveness and maintainability. Distinguish the supervised Haretic development unit from the offline child-use requirements.

- The experimental `voiceLab` reader can spend money online and use the microphone for adult-operated local recognition. It can show unreviewed content. Its launcher exit has no PIN. Keep it under adult control. See the [trust boundaries](docs/THREAT_MODEL.md).
- Keep the offline reader independent of network permissions. A child release requires finite, adult-reviewed content, safe fallback, production signing, effective lockdown and no AI credentials, cloud calls, free-form prompts, microphone, camera, browser, accounts, ads, telemetry or manipulative engagement loops. Development fixtures have no production approval.
- Keep child personal data out of requests and logs. Use deterministic fixtures and mock providers by default. Respect the owner's scope and spending limits for live services, deployments, remote pushes, large downloads, system changes and credentials. Never log secrets or retry a request with uncertain billing blindly.

## Execution boundaries

- The owner grants standing permission for work on any Rabbit R1, including installation, updates, tests and recovery. Do not ask for R1 permissions or command confirmations. Carry out the requested work autonomously. Identify each intended R1 individually and stop the operation if the target is ambiguous or a safety check fails. Diagnose the issue and ask for hands-on help only when physically necessary.
- Verify the exact target, prerequisites, expected changes, data loss and recovery path before writing. Record commands and results. Never modify bootloader or preloader code, charging, PMIC, calibration or thermal protections as normal development. The stock Haretic installer rewrites both LK copies. Verify unchanged payloads and a stable power and USB connection. No fastboot writes.
- Use an explicitly named, verified disposable AVD and the [device guard](tooling/emulator/guard.py) for emulator mutations. Abort on ambiguity, unauthorized or offline targets and physical USB devices. Never use a first-device default or broad connected Gradle task with a physical device visible.
- Preserve platform protections and the sandbox. No persistent root ADB, root socket or unsafe security bypass. Keep real keys outside the repo. Release builds must exclude debug ingress, test receivers, fixtures and test trust.

## Engineering workflow

1. Follow P0–P6 and the [Makefile](Makefile) contract. Pin the SDK, Gradle, JDK and Node. Commit wrapper and lockfiles. Continue independent host work when a device or service is unavailable.
2. Bound caches, queues, decode sizes, packs and untrusted input. Fail closed on invalid signatures, keys, media or missing approval. Preserve last-known-good content. Avoid permanent wake locks, idle rendering, polling and needless services.
3. Exercise the reducer, shared vectors, rollback and interruption, billing failures, lifecycle, kiosk escapes, memory and traces. Verify dedicated lock task separately from screen pinning. Preserve safe sleep and shutdown.
4. End milestones with a local Git checkpoint, exact command results, environment, artifact paths and blockers. Label HOST, EMULATOR and REAL_R1 evidence separately. An emulator cannot establish battery current, touch-to-photon latency, deep sleep, physical recovery or firmware security.
5. Record PARTIAL, BLOCKED and NOT_RUN explicitly. Unresolved H01–H08 or E01–E05 gates block candidate tagging. The additional R01–R04 gates block child use. Report deviations and risks to the owner.
