# PrimerOS

Primer is a narrated picture book for the Rabbit R1. It opens at boot on a modified Haretic system. The wheel lets you revisit saved pages. A tap can send the story in a new direction.

**[Read together](docs/KIDS.md)** · **[Parent guide](docs/PARENTS.md)** · [Print the two-sided guide](output/pdf/primer-family-guide.pdf) · [All documentation](docs/README.md)

**For supervised development only.** The connected book generates pictures and speech without adult review. One tap can order eight pages and start preparing eight more. The app has no spending cap. Anyone who knows the exit gesture can reach Android. An adult should operate the controls and microphone.

## On the R1

The [verified installation](docs/HARDWARE_SESSION.md) pairs **1750-primerlink** firmware with the separate **voiceLab** Android app. The R1 booted into the locked book and passed the [reader update and launcher return checks](docs/HARDWARE_SESSION.md#reader-architecture-and-compatibility-update). The following controls describe the intended behavior. [Hands-on checks](docs/R1_CONTROLS.md#remaining-checks) remain open on this pair.

| To | What to do |
| --- | --- |
| Wake the screen | Press once. To stop early, pause automatic reading first. The display normally sleeps after 60 idle seconds. |
| Continue reading | After narration, tap or click once. The book reads to the end of the current eight-page set. |
| Start the next set | When the [Keep going fox](docs/evidence/primer-keep-going.png) appears, tap anywhere or click once. The book waits even if all eight new pages are ready. |
| Pause after this page | Turn the wheel once during automatic narration. Wait for the voice to finish. |
| Browse saved pages | When quiet, roll up to go back or down to go forward. Tap an earlier picture to start a new branch. |
| Start a fresh story | Triple-click while awake and quiet. |
| Suggest an idea | Click, press again within 350 ms and hold. Wait for **Listening**, speak and release. Keep it under eight seconds during testing. |
| Leave or return | Swipe almost the full width to the right, then slide the arrow right within eight seconds. Open the Primer fox in the app drawer to return. |
| Power off | Let updates and turns finish. Wait a second after any click, then hold the side button for ten seconds. |

**PrimerLink V3 changes two gestures.** With the new firmware and matching voiceLab reader, hold the first press to speak. To power off in the awake, focused, locked book, click once, press again within 350 ms and hold for ten seconds. The installed V2 pair still uses the table above. An APK update alone cannot switch these controls.

Read the [control guide](docs/R1_CONTROLS.md) for brightness, startup, pause and retry behavior. A new story uses [one of three characters](docs/SEED_STORIES.md). The reader plans [eight pages at a time](docs/R1_BOOK.md#preparing-eight-pages-at-a-time), draws two sheets of four and prepares one set ahead. During automatic reading the [paper tears up and left](docs/PAGE_TURN.md) between narrations.

## Build and test on a Mac

Use Apple Silicon, JDK 17, Node 24.11.1, npm 11, Python 3.11 or newer, FFmpeg and FFprobe. Set `PRIMER_JDK` to the JDK home if it differs from the [Homebrew default](tooling/env.sh). Run from the repository root. The first bootstrap downloads several GB under `.local/` and accepts the Android SDK licenses. Run that step only when authorized.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install Pillow==12.1.1
make bootstrap APPROVE_SETUP=yes
make doctor
make test-host lint build
```

These tests use synthetic fixtures and mocked services. No device or API key is needed. The [offline demo](docs/IMPLEMENTATION_PLAN.md#offline-reader) uses a disposable Android emulator and a finite TEST book. Its unsigned release build displays only a placeholder.

Run [the native reader checks](tooling/reader_host/README.md) with `make test-reader` after caching their dependencies. They exercise playback, transition cleanup, archive scheduling and the [PrimerLink contract](docs/BUTTON_GESTURES.md#compatibility) without connecting to a device or a model.

To build the supervised reader, fetch the [pinned local speech model](tooling/speech/README.md) once, then build the APK. These commands do not install it.

```sh
bash tooling/speech-model.sh
make build-voice-lab
```

The output is `android/app/build/outputs/apk/voiceLab/app-voiceLab.apk`. [Firmware](haretic/increments/README.md) is built and verified separately. Before servicing a unit, read the [installation checks](docs/INSTALL_VALIDATION.md) and [recovery limits](docs/RECOVERY.md). The integrated 012447 image boot-looped and must stay out of service.

## Contributing

Start with the [implementation and test plan](docs/IMPLEMENTATION_PLAN.md), [test results](docs/STATUS.md#acceptance-ledger), [architecture decisions](docs/DECISIONS.md) and [trust boundaries](docs/THREAT_MODEL.md). Run `make help` for targets. Follow the [upstream guide](haretic/UPSTREAM.md) when reviewing Haretic changes.

The [fixture signing key](tooling/fixtures/test/TEST-private.fixture) is public. Anyone can sign a TEST book. Keep real credentials, signing keys, backups, installable firmware and device profiles outside Git. See the [ignore rules](.gitignore).

Haretic patches retain upstream notices, including the LibreMobileOS Foundation notice in the hardware face patch. The [Apache 2.0 license](docs/licenses/Apache-2.0.txt) accompanies upstream material marked Apache-2.0. The Gradle wrapper includes its license in the JAR. Vendor files and private build caches are separate from this checkout.
