# PrimerOS development ledger

2026-12-26. Ground rules and plan at cbf6987. Checkpoints below include concurrent work. Logs live in ignored .local/logs, run index in .local/history.tsv. Task exit codes describe command execution only. Candidate and child use blocked.

## M0 · host and AVD scaffold
- HOST Mac arm64 macOS 27.2.1 (26B131), Homebrew JDK 17.0.19, Node 24.11.1, npm 11.6.2, Python 3.14.3. Owner approved local dependencies and SDK licenses. Project-local CLI tools 19, SDK 36, build tools 35.0.0, Gradle 8.13 checksum pinned, AGP 8.13.2, Kotlin 2.2.21. Setup via APPROVE_SETUP=yes SDK_ONLY=yes bash tooling/bootstrap.sh after command tools checksum verification. android/gradlew -p android :core:test initially NO-SOURCE (dependency check only).
- HOST make doctor initially failed while API 36 was downloading. python3 -m unittest discover -s tooling/emulator passed 2 tests (inventory/identity/transport failure). Makefile dispatch defined, later packages still pending.
- EMULATOR source tooling/env.sh then SERIAL=emulator-5570 HEADLESS=yes python3 tooling/emulator/guard.py start returned primer-r1-api33, 480x640 at 240 dpi. No screen overrides. .local/logs/start. No app test yet.
- REAL_R1 PARTIAL owner-authorized read-only macOS ioreg USB listing reported Rabbit r1 vendor/product 3725/8964 bcdDevice 547. adb devices -l returned no targets before emulator launch. No serial stored, no physical shell commands, no developer activation. Firmware, charging, recovery and power unknown.
