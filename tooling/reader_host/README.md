# Reader host tests

From the repository root with the pinned JDK, SDK 36 and cached Gradle dependencies, including Robolectric and its API 34 runtime:

```sh
source tooling/env.sh
android/gradlew -p tooling/reader_host --offline --no-daemon test
```

The isolated JVM project compiles the main reader sources with fake edition, story and narration implementations. A resource shadow loads the bundled font for the production StoryLabel. Tests drive BookActivity with a paused main looper and native graphics. The HTML report is in `build/reports/tests/test/index.html` under this directory.
