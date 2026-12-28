# PrimerOS repository instructions

Place this file in the new local repository root as AGENTS.md. Read docs/IMPLEMENTATION_PLAN.md before work. Maintain docs/STATUS.md and DECISIONS.md. Work toward executable prehardware artifacts, not just proposals.

## Mission
One Rabbit R1, offline illustrated book, native Kotlin. Priority: safety and reliable lockdown; battery endurance; responsiveness; maintainability. Adult independently generates and approves original images on Mac through a TypeScript mock/optional explicitly authorized OpenRouter pipeline. Device has no AI credentials, cloud requests, free-form prompt, microphone/camera, browser, accounts, ads, telemetry or manipulative engagement loops. Finite books. All child-facing content must be adult-reviewed; dev fixtures not production-approved. No child personal data in requests/logs.

## Hard execution boundaries
- The owner grants standing permission for work on any Rabbit R1, including installation, updates, tests and recovery. Do not ask for R1 permissions or command confirmations. Carry out the requested work autonomously. Identify each intended R1 individually and stop the operation if the target is ambiguous or a safety check fails. Diagnose the issue and ask for hands-on help only when physically necessary.
- All emulator mutations use an explicitly named, verified disposable AVD serial and a fail-closed device guard. Abort ambiguity, unauthorized/offline targets and physical USB targets. Never run broad connected Gradle tasks with a physical device visible; do not use a first-device default. No fastboot write commands.
- Verify the exact hardware target, prerequisites, expected changes, data loss and recovery path before writing. Record the commands and results. Never modify bootloader/preloader, charging, PMIC, calibration or thermal protections as normal development.
- Do not use persistent root ADB, root socket or unsafe security bypasses. Debug fixtures, signing keys, receivers and ingress must be absent/rejected in release. Keep real keys outside repo.
- Mock provider default. Respect the owner's scope and spending limits for paid services, deployments, remote pushes, large downloads, system changes and credentials. No secret logging. Do not re-run a request with uncertain billing blindly.
- Retain sandbox and platform protections.

## Engineering workflow
1. Use plan P0–P6, native vertical slice first. Pin compatible SDK/Gradle/JDK and Node; commit wrapper/lockfiles. Use deterministic fixtures and fakes; no real R1 needed. Build and test independent tasks even if emulator/network unavailable.
2. Implement Makefile command contract in plan; maintain clear docs, safe device command guards and tests. App cannot require network permission; no permanent wake lock, periodic render/polling or needless services. Bound cache, queues, decoded size, pack sizes and all untrusted input. Fail closed on invalid signature, keys, media or approval. Last-known-good fallback.
3. Test core reducer, cross-language manifest vectors, signature verification, rollback/power loss, API failure/budget, kiosk escape, lifecycle, app memory and trace instrumentation. Cover negative cases; distinguish dedicated-device lock task from screen pinning. Preserve safe physical sleep/power-off behavior.
4. End each milestone with Git checkpoint (local only), exact command results, environment, artifact path and next blockers. Never label HOST or EMULATOR results as measured REAL_R1. No emulator claim about battery current, touch-to-photon, deep sleep, hardware recovery or actual firmware security. Mark NOT_RUN/BLOCKED/PARTIAL honestly. 
5. Run final gate checklist H01–H08 and E01–E05; unresolved tests block prehardware candidate tag. Real R1 gates R01–R04 block child use. Report deviations from design, risks and decisions to owner.

## Working commands (implement first if missing)
make doctor; make test-host; make lint; make build; make emulator; make demo; make test-emulator; make test-kiosk; make bench-emulator; make battery-model; make hardware-plan; make evidence. Full contract and prerequisites in implementation plan. Every target requires truthful failures and safe target selection.
