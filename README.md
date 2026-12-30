# PrimerOS

Primer is a picture book that opens at boot on a Rabbit R1 running a modified Haretic release. The supervised test R1 runs [stage 5](docs/HARDWARE_SESSION.md#stage-5-linked-side-button-update) with the separately installed `voiceLab` reader. All five incremental builds booted on this unit. The earlier monolithic [012447 build](docs/INSTALL_VALIDATION.md) boot-looped and remains quarantined.

**[Read together with your child](docs/KIDS.md)** · **[Parent guide](docs/PARENTS.md)** · [Printable family guide](output/pdf/primer-family-guide.pdf)

**Adult supervision required.** This development build generates unreviewed images and speech with no app spending cap. Anyone who knows the exit gesture can reach the launcher.

## R1 controls with the stage 5 reader

| Action | Expected behavior on the supervised R1 |
| --- | --- |
| Start or restart | The [early R1 splash](docs/BOOT_REVIEW.md) still appears before the fox. Primer sets brightness to 100% when it first opens. |
| Press once while asleep | Wake only. The display normally sleeps after 60 seconds of inactivity. |
| Tap or click once after narration | Continue the story with automatic page turns. A tap on an earlier page starts a new branch. |
| Double-click / triple-click while reading | Two quick clicks do nothing. Three start a new story. |
| [Suggest a story idea](docs/PUSH_TO_TALK.md) | Click, then immediately press again and hold. Wait for **Listening**, speak and release before eight seconds. |
| Turn the wheel during automatic narration | Pause after the current page. |
| Turn the wheel up / down after narration | Browse previous / next saved pages offline. |
| **Wait one second, then hold the side button for 10 seconds** | Request an orderly power-off. Wait for any update to finish first. |
| Swipe almost the full width from left to right, then slide the arrow right | Leave the book. Tap the Primer fox in the app drawer to return. |

See [R1 controls and test coverage](docs/R1_CONTROLS.md) for timing, brightness, narration, what “Paused” means and which physical controls still need verification.

## The connected reader

The [on-device reader](docs/R1_BOOK.md) uses one OpenRouter key for writing, illustrations and Eleven v4 Turbo narration. Each seed picks Sarah, George or Lily and keeps that voice through the story. Automatic reading can continue to order new pages. Turn the wheel during narration to pause after the current page. Requests already sent can still be billed. The current experiment has no image screening, object labeling or fixed ending.

The [voice build](docs/PUSH_TO_TALK.md#build-and-check) transcribes short English suggestions on the R1. Only filtered story words go to the online writer with a note that the speaker may be a toddler. Those words can appear in saved stories. The regular `connectedLab` and offline readers have no microphone permission.

## How the supervised reader works

Run `make build-voice-lab` for the updated APK. It works with the older stage 4 voice relay and the [new stage 5 relay](haretic/increments/voice/STAGE5.md). In 1750-primerlink, Android identifies which presses belong together and confirms a single click. The reader [binds gestures](docs/BUTTON_GESTURES.md) and renews listening while the second press remains down. A lone ten-second hold still requests shutdown. **Keep the second hold under eight seconds until the physical button has been tested on this pair.**

- A reset starts a [fresh story](docs/SEED_STORIES.md) with Maple the bear, Moss the dinosaur or Pip the bunny. Each story has its own voice.
- Muse Ember 1.1 writes [eight pages together](docs/R1_BOOK.md#preparing-eight-pages-at-a-time). Muse Image 2 draws [two sheets of four](docs/SHEET_TRIAL.md). Primer can show the first picture once the first sheet is ready. It completes this set and prepares one more set ahead. **Autoplay can keep spending without further taps.** Unused drafts can still incur charges.
- After each narration the [bottom-right corner curls up and left](docs/PAGE_TURN.md). The illustration shows through the paper as it tears across the top. The next narration starts once the new picture settles. Turn the wheel during narration to stop after that page. A tap or click continues. A speech suggestion or a tap in history changes the continuation.
- Wait for the storyteller to finish. Early taps play a [soft reminder](android/app/src/connectedLab/res/raw/wait_soft.wav) and queue nothing. A tap during **Thinking** waits for the voice result and can produce at most one turn.
- See the [image and playback trials](docs/BATCH_EVAL.md), [six matched scenes](docs/evidence/illustrations-sequence.jpg) and [high-resolution sheets](docs/evidence/illustrations-sheets.jpg).

The app bundles [Primer Story](tooling/lettering/README.md), a variable typeface drawn from the boot wordmark. [Compare weights and italics](docs/evidence/primer-story-variable.png), [try the controls](tooling/lettering/preview.html) or [get the TrueType file](android/app/src/main/res/font/primer_story.ttf).

The [story and narration evaluation](docs/STORY_EVAL.md) compares editable prompts, rolling memories and read-aloud lines on the host. Run `make test-story-eval` for the offline tests. The connected reader uses a version of the open-ended notes prompt. Running the evaluation itself leaves the installed reader unchanged.

The [18-model writer comparison](docs/WRITER_COMPARISON.md) includes blind reviews, per-page costs, ten-page generation times and a [complete 24-page story](docs/WRITER_SAMPLE.md). The [drawing review](docs/WRITER_ART.md) checks how well the resulting pictures match the words.

Run `make build-stock-lab` to build and inspect the app family. The [earlier integrated OS](docs/CONNECTED_OS.md) is a separate engineering experiment. Firmware release and child-use gates remain blocked.

Run `make check-upstream` to look for Haretic updates. The [upstream guide](haretic/UPSTREAM.md) covers the full source lock, kernel and vendor updates, and replaying Primer's four project patches on a fresh tree.

## Build the R1 components

After local toolchain setup, run `make fetch-haretic` once, then `make test-haretic` to assemble the appliance and lab variants, apply the pinned patches, compile three overlays and run host checks. `make build-haretic` builds the same source bundle without the extended tests. See [Haretic integration](haretic/README.md) for the guarded API 36 virtual reader, source inputs and Linux builder prerequisites. The [test ledger](docs/STATUS.md) separates host results from stock emulator and physical evidence.

The offline test book below has a fixed ending. The connected R1 story can keep going.

| The little rabbit and the moon | Last picture | Finite ending |
|---|---|---|
| ![Opening](docs/evidence/primer-r1-api33-start.png) | ![Night](docs/evidence/primer-r1-api33-page99.png) | ![Ending](docs/evidence/primer-r1-api33-end.png) |

## Earlier Linux VM experiment

Run `make demo-os` on this Apple Silicon Mac. It creates and opens **PrimerOS VM.app**. Click to advance, use the wheel or arrows in either direction, tap Space for logical sleep or wake, or hold Space at least two seconds and release to power off. Each cold boot starts on page one. The Mac window is closable.

`make build-os` packages without opening. `make test-os` runs the virtual escape, recovery, rendering and signed book tests. The VM uses Go 1.26, Apple Virtualization and the pinned Linux kernel already on this Mac. The ISO is a virtual root filesystem. **Never flash it to an R1.** See [virtual Linux](docs/MINIMAL_OS.md) for the exact boundary and blockers.

## Run the native Android demo

Use an Apple Silicon Mac, JDK 17, Node 24.11.1, npm 11 and Python 3.11+. Set `PRIMER_JDK` to the JDK home if outside Homebrew's openjdk@17 location. Project-local SDK/AVDs, Gradle caches and logs live under ignored `.local/`. First setup downloads several GB. Only run bootstrap after approval to install dependencies and accept the applicable Android SDK licenses. It does not fetch firmware or touch an attached R1.

The image tests require Pillow. Install FFmpeg and FFprobe on your PATH for the audio tests. Keep the virtual environment active when running the Make targets. Run `make build` before the offline Haretic targets to populate the Android dependency cache.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install Pillow==12.1.1
make bootstrap APPROVE_SETUP=yes  # first setup only
make doctor
make test-host
make lint
make build
make emulator SERIAL=emulator-5570
make demo SERIAL=emulator-5570
```

The demo opens the 100-page TEST book and resets its bookmark. Click once to advance. Left and Right arrows simulate previous and next detents. Leave 100 ms between gestures. At the ending a tap does nothing. Press Left to revisit the last picture. Rerun the demo for an adult restart. No autoplay or background work is required.

The installable debug APK lives in `android/app/build/outputs/apk/debug/app-debug.apk`. The separately inspected `release/app-release-unsigned.apk` has no trust key or ingress and only renders a neutral placeholder. The isolated fault APK deliberately crashes when armed by its dedicated test harness. Never use it as the demo. Only use the guarded commands on these disposable emulators.

```sh
make test-emulator SERIAL=emulator-5570
make bench-emulator SERIAL=emulator-5570
make stop SERIAL=emulator-5570
```

Only one visible ADB target is accepted. A physical USB entry, another emulator, an unknown identity or a remote server override blocks execution. Start with no ADB targets. Startup waits for the specified local AVD to become online. Stop uses a guarded emulator console shutdown after sync. No snapshots or automated resets. Keep the project at the same path while using generated AVD descriptors. Never use broad connected Gradle tasks.

## Offline TEST fixtures

The [fixture signing key](tooling/fixtures/test/TEST-private.fixture) is intentionally public. Anyone can sign a TEST pack. Never trust this key in a release. Keep real credentials, device profiles, firmware backups and signing material outside Git. The [ignore rules](.gitignore) cover local workspaces and build output.

The checked-in fixtures are ready to use. Run `make fixtures` to regenerate the synthetic book and signed test vectors. Signature bytes can change. To try a different signed TEST pack, use `make demo SERIAL=emulator-5574 PACK=/absolute/path/to/book.primer` on the non-kiosk API 36 AVD. A stale revision cannot replace a different active collection.

## Lockdown lab

Only provision a **fresh, disposable, project-created** API 34 AVD. Provisioning persists and restricts subsequent installs. Keep normal reader tests on another profile. These examples are separate sessions, run one at a time. The harness expects standard test provisioning to permit a single user and no accounts. No user or policy workarounds.

```sh
make emulator SERIAL=emulator-5578 HEADLESS=yes
make provision-kiosk SERIAL=emulator-5578 PROVISION=yes
make test-stress SERIAL=emulator-5578
make test-boots SERIAL=emulator-5578 HEADLESS=yes
make test-kiosk SERIAL=emulator-5578  # known failure, inspect capture before continuing
make stop SERIAL=emulator-5578

make emulator SERIAL=emulator-5582 HEADLESS=yes
make provision-kiosk SERIAL=emulator-5582 PROVISION=yes
make stop SERIAL=emulator-5582
make emulator SERIAL=emulator-5582 HEADLESS=yes  # test after persistent HOME takes effect
make test-crashes SERIAL=emulator-5582
make stop SERIAL=emulator-5582
```

For the combined API 34 run, use a fresh `emulator-5584` or spare `emulator-5586`. Run `make emulator`, `make provision-kiosk PROVISION=yes`, `make test-crashes`, `make test-boots`, `make test-matrix`, `make test-kiosk` and `make stop` with the same explicit SERIAL and HEADLESS=yes on each command. Fresh provisioning includes a cold boot to replace the previous live launcher. Inspect any failure before continuing. These AVDs run the isolated fault build. Older AVDs retain previously installed APKs.

The stress suite samples window focus after 1,000 navigation actions. The independent probe attempts additional system keys including Recents and fails if a system dialog interrupts the book. Boot tests verify focus, HOME resolution, lock state and a logged draw after startup. They cannot rule out a transient escape before observation. Crash tests require the test-only fault build, its private one-shot marker and a new reader PID. Profiles 5572, 5576 and 5580 preserve earlier failed experiments and are outside the normal run sequence.

## Evidence and handoff

- [Status, command history and gate decisions](docs/STATUS.md) · [Architecture](docs/DECISIONS.md) · [Threat model](docs/THREAT_MODEL.md)
- [Pack contract](docs/PACK_FORMAT.md) · [Importer](docs/IMPORT.md) · [Replay](docs/REPLAY.md) · [Measurements](docs/BENCHMARK_PROTOCOL.md)
- [Physical checklist](docs/HARDWARE_SESSION.md) · [Recovery prerequisites](docs/RECOVERY.md) · [Firmware inventory](firmware/source-manifest.json)
- `make battery-model` writes hypothetical CSV and JSON. `make hardware-plan` only prints proposed read-only diagnostics. `make evidence` writes a local run and artifact index to `bench/results/evidence.json`. Raw test captures remain local. See `make help` for the command list.

## Third-party material

The [Haretic patches](haretic/UPSTREAM.md) show PrimerOS changes against upstream source. The patches preserve upstream notices, including the LibreMobileOS Foundation copyright in the hardware face patch. The [Apache 2.0 license](docs/licenses/Apache-2.0.txt) accompanies upstream material marked Apache-2.0. The Gradle wrapper also includes its license in the JAR. The hardware vendor files, private build cache and installable firmware are separate from this repository.
