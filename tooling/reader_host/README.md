# Reader host tests

From the repository root with the pinned JDK, SDK 36 and cached Gradle dependencies, including Robolectric and its API 34 runtime:

```sh
source tooling/env.sh
android/gradlew -p tooling/reader_host --offline --no-daemon test
```

The isolated JVM project compiles the main reader sources with fake edition, story and narration implementations. A resource shadow loads the bundled font for the production StoryLabel. Tests drive BookActivity with a paused main looper and native graphics. The HTML report is in `build/reports/tests/test/index.html` under this directory.

## Replay a supervised reader trace

The supervised connected APKs retain up to 128 events in RAM. The buffer resets when the process exits. There is no recording in the offline or connected OS edition. With an authenticated shell on the individually verified R1, substitute its transport number for T. From the repository root run

```sh
source tooling/env.sh
.local/sdk/platform-tools/adb -t T shell content query --uri content://org.primer.book.setup/diagnostics |
    android/gradlew -p tooling/reader_host --offline -q replay
```

The shell query is read-only. Each v1 row shows milliseconds since the oldest retained event and a signal or an input, snapshot and decision. Snapshot flags in order are active, slider, waiting, revealing, cooling, cached, visible, narrating and able to pause. The last digit is 0 for no turn, 1 for manual and 2 for automatic. Records contain no page numbers, story content, device identifiers, touch locations or audio. No background worker exports them. The existing supervised inference archive is separate.

Replay verifies ordering and runs each decision through the production controller on the host. It fails on mismatches, unrecognized events or malformed data. It never injects device input or makes a provider request. The activation checks, audio and frame callbacks that produced the snapshots are exercised separately by the activity tests. A trace with only lifecycle signals can be valid and contain zero decisions.
