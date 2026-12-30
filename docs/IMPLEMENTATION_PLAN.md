# Implementation and test plan

The working system is a native Kotlin book on a Haretic R1. The [supervised device](HARDWARE_SESSION.md) runs an incremental system image and a separately signed development APK. The offline reader and synthetic TEST books provide reproducible development and fault tests. Only the supervised build can take a spoken idea and generate an open-ended story.

Start with [Mac setup](../README.md#build-and-test-on-a-mac). Review the [trust boundaries](THREAT_MODEL.md) and [acceptance ledger](STATUS.md#acceptance-ledger) before interpreting a test result. Keep hardware, emulator and host evidence separate.

## Work packages

| Area | Implementation and verification |
| --- | --- |
| P0 · Reproducible builds | Use the [Gradle wrapper](../android/gradlew), pinned dependencies, SDK 36 and [project environment](../tooling/env.sh). Run `make doctor`, `make test-host`, `make lint` and `make build`. No credentials needed. |
| P1 · Native book | Exercise the [reader](../android/app) and [state machine](../android/core) with seeded input, bounded decoding, sleep, process death, cancellation and playback. Keep the last settled page across failures. |
| P2 · Offline media | Verify the [pack contract](PACK_FORMAT.md), [transactional store](IMPORT.md) and common Node and Kotlin vectors. Simulate full storage, malformed JPEGs, stale revisions and interruption at every commit step. |
| P3 · Connected reader | Test [story generation](R1_BOOK.md), voice, narration and speculative purchases with fake transports. Keep TEST media and live inference separate. An unknown receipt must block a duplicate purchase. The supervised reader cannot satisfy the reviewed-content gate. |
| P4 · Dedicated device | Exercise real device-owner lock task, persistent Home, the launcher exit, the [side button](BUTTON_GESTURES.md), crash recovery and the watchdog. Record every disruption. A settled window check can miss a transient escape. |
| P5 · Performance and power | Measure bounded work, [page turns](PAGE_TURN.md), wake and endurance using the [benchmark protocol](BENCHMARK_PROTOCOL.md). No permanent wake lock or idle rendering. |
| P6 · System and recovery | Compare the [pinned upstream](../haretic/UPSTREAM.md) and [increments](../haretic/increments/README.md), check kernel compatibility and rehearse both install and return. Retain hardware protections, authenticated USB and a verified route to recovery. |

## Host checks

Run each target from the checkout root. The Android SDK, AVDs, build cache and command logs live under `.local/`. The [task dispatcher](../tooling/task.sh) records target exit codes in `.local/history.tsv`. Tasks defined directly in the [Makefile](../Makefile) may need separate logs.

| Command | Result |
| --- | --- |
| `make test-host` | Offline Python, Node and Gradle suites. Includes emulator and device guard tests with fake transports. |
| `make test-reader` | [Native reader tests](../tooling/reader_host/README.md), supervised JVM tests and the versioned OS contract. Cache the reader and policy test inputs first. |
| `make lint` | Fixture and Android checks, documentation links and Git whitespace. Use `make check-docs` for documentation alone. |
| `make build` | Inspect the offline debug, fault and unsigned release APKs and prepare instrumentation. The isolated fault build can deliberately crash. |
| `make build-stock-lab` | Assemble and inspect stockLab, stockFault and connectedLab. |
| `make build-voice-lab` | Build the separate supervised voiceLab APK, inspect it and test speech and button behavior. Requires the [speech model](PUSH_TO_TALK.md#build-and-check). |
| `make test-story-eval` | Run the story subset offline. See [fresh openings](SEED_STORIES.md) for reader-level checks. |
| `make fetch-haretic` then `make test-haretic` | Fetch pinned source inputs once, then build and check host components using cached dependencies. `make build-haretic` skips the extended checks. The output is a source bundle. |
| `make battery-model` and `make hardware-plan` | Generate hypothetical runtime data and print a read-only hardware plan. Neither measures a device. |
| `make evidence` | After `make test-host`, `make build` and `make build-stock-lab`, write the local run, gate and artifact index to `bench/results/evidence.json`. The voiceLab APK is included when present. Inspect timestamps and hashes before using it. |

Use the checked-in synthetic fixtures by default. `make fixtures` regenerates TEST signatures and can change archive hashes. Review the diff before keeping those changes. Private signing, inference and device records stay outside source control.

For the first Haretic build, run `make fetch-haretic` and populate the Gradle cache with `source tooling/env.sh` followed by `android/gradlew -p android :app:assembleAppliance :app:assembleLab :app:lintAppliance :app:lintLab`. The Make targets build these variants in offline mode. See the [Haretic source guide](../haretic/README.md) for the scope of the bundle.

## Offline reader

Use a single disposable, project-created ARM64 AVD. **Start with no ADB targets.** The [guard](../tooling/emulator/guard.py) rejects physical transports, additional targets, wrong identities and remote server overrides. Choose the exact serial on every command. Never use a broad connected Gradle task. Wait for the previous AVD to stop before starting another one. Keep the checkout path stable while reusing AVD descriptors.

```sh
make emulator SERIAL=emulator-5570
make demo SERIAL=emulator-5570
make test-emulator SERIAL=emulator-5570
make bench-emulator SERIAL=emulator-5570
make bench-tear SERIAL=emulator-5570
make stop SERIAL=emulator-5570
```

The API 33 demo opens a signed 100-page book at page one and resets the bookmark. Click to advance. Left and Right simulate the wheel. Leave 100 ms between actions. The ending stays put until you go back. The [exercise](../tooling/emulator/exercise.py) also checks import, corrupt staging, the fallback, three densities and 20 process restarts. Inspect failures before continuing and stop the verified emulator at the end.

Use `emulator-5574` throughout for API 36. To try a signed TEST pack, supply `PACK=/absolute/path/to/book.primer` to `make demo`. Use an independent profile for conflicting revisions. The public fixture key has no authority in a release.

## Lockdown lab

Provisioning changes device policy persistently. Use a fresh disposable API 34 profile with one user, no accounts and no owner. The harness provisions the test owner, reboots into persistent Home and verifies lock task. It provides no automatic reset. Use `HEADLESS=yes` when running without a window.

```sh
make emulator SERIAL=emulator-5584 HEADLESS=yes
make provision-kiosk SERIAL=emulator-5584 HEADLESS=yes PROVISION=yes
make test-crashes SERIAL=emulator-5584 HEADLESS=yes
make test-boots SERIAL=emulator-5584 HEADLESS=yes
make test-stress SERIAL=emulator-5584 HEADLESS=yes
make test-matrix SERIAL=emulator-5584 HEADLESS=yes
make test-kiosk SERIAL=emulator-5584 HEADLESS=yes
make stop SERIAL=emulator-5584
```

Run one command at a time. The matrix and kiosk probes have exposed persistent system dialogs. Stop testing on failure, save the capture and use the guarded stop command. Boot and crash checks require a new boot or process identity plus settled focus, lock and draw evidence. Stress samples focus after each of 1,000 navigation events. The separate system probe tests additional paths such as Recents.

- `emulator-5586` is a second validation profile. Both validation profiles use the fault build. The dedicated `emulator-5578` navigation profile omits crash injection. `emulator-5582` is a fault profile without the combined matrix.
- For the API 36 Home test, build the lab variant with `make build-haretic`, start `emulator-5596`, then run `make test-home SERIAL=emulator-5596 PROVISION=yes` on first enrollment. Use `make test-home-escape SERIAL=emulator-5596` after verifying Home. Stop the same AVD. API 37 controls need a separate image outside bootstrap.
- The virtual Linux targets in `make help` are host experiments. Never send their ISO or any AVD system image to an R1.

## Hardware and release gates

Use the [installation checks](INSTALL_VALIDATION.md), [handoff](HARDWARE_SESSION.md) and [recovery guide](RECOVERY.md). Before any physical change verify the individual unit, power, data implications, installer, artifacts and available return path. Stop on a mismatch. A stock installer success needs a separate boot and reader check.

The [ledger](STATUS.md#acceptance-ledger) defines H01–H08 and E01–E05. Any unresolved gate blocks a candidate tag. The real-device gates R01–R04 additionally require verified recovery, measured responsiveness and endurance, production security and adult review. Keep the test build under adult control. Record the tested commit, environment, exact commands, outputs, failures and next blocker at each checkpoint.
