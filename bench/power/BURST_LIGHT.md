# Two-second meter bursts on the R1

**Not run on hardware.** The owner chose full brightness on startup during the diagnostic update. No physical burst trial was started. The earlier [continuous measurements](COVERED_LIGHT.md) remain the available R1 data.

This experiment asks how much energy it costs to start the parked camera, read a relative light value and shut down once every five minutes. The [continuous trial](COVERED_LIGHT.md) left the stream open for 60 seconds at a time. Its steady power cannot measure a cold start or a shutdown tail.

## Protocol fixed before the trial

- Use the same parked, scalar-only [meter build](../../haretic/increments/ambient/README.md), a separate foreground diagnostic app and an adult operator. The camera motor can home at boot. Cover both openings with a loose diffuser clear of moving parts. Check that the lens is parked before tapping **Start bursts**. Leave the screen in steady room light. No hand changes.
- The app checks three fresh paired samples while on USB. Keep USB connected until **Unplug USB** appears. The check is excluded from the measurement. A device on external power cannot supply a valid discharge trace. Disconnect once, then leave the R1 still. Reconnect when it says **Done · Reconnect USB** or if it stops early.
- Hold the window at 50% brightness. After a 30-second unplugged warmup, observe five complete 300-second cycles. At 150 seconds in each cycle request the camera, read fresh paired values, and call close two seconds after the request. Planned starts are 3, 8, 13, 18 and 23 minutes after the timer starts. Finish at 25 minutes 30 seconds. The meter stays closed between bursts. The four other minute marks per cycle, at offsets 30, 90, 210 and 270 seconds, serve as controls.
- Sample whole-device battery current and voltage on a separate worker about every 100 ms throughout. Keep the same countdown for the controls. Include the real warning redraws and Android indicators in the cost of the feature. Log the open request, opened callback, first gauge row containing a fresh scalar, close call and device closed callback separately. A closed callback does not establish when power returns to baseline.
- **Primary estimate** — integrate discharge power from one second before the planned start through ten seconds after the planned close. Include the first seconds and the entire shutdown path. For each cycle subtract the mean energy of four equally long camera-off windows. Divide the difference in millijoules by 300 seconds for the average added milliwatts at this cadence. Keep every cycle, including negative differences.
- Compare tails of 5 and 20 seconds. Check time before the burst, the later tail, inner versus outer controls, sample gaps and sensitivity to interpolation. Report current-counter issues. Five cycles only support an exploratory interval. Meter resolution, temperature, normal background activity and sampling load can obscure small differences. This is an estimate from the internal gauge, not external instrumentation or a claim about battery life. A fixed display setting isolates metering cost and does not test automatic brightness switching.

## Reproduce

Use the [offline prerequisites](../../haretic/increments/ambient/README.md) and reviewed diagnostic image. The APK checks the diagnostic marker and rejects the ordinary R1 camera. Omit the burst flag for the earlier continuous test. No user data, picture or recording is needed.

```sh
source tooling/env.sh
android/gradlew -p bench/ambient-app --offline assembleDebug testDebugUnitTest lintDebug \
  -PlightlabBurst=true -PlightlabIncremental=1797958529 \
  -PlightlabHalSha256=c4775aeb701bdaf03546d26f19bd8cb089111b490e1bc00c21e02de1e7568032
python3 -B -m unittest discover -s bench/power
b=.local/increments/burstlab
python3 -B bench/power/burst.py "$b/burst.csv" "$b/events.csv"
```

Use only complete private numeric traces collected from the matching app. Synthetic analyzer tests and the Kotlin fixture have no physical measurement value. See the [session ledger](../../docs/STATUS.md) for package pins, installation and cleanup.
